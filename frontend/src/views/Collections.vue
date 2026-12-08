<script setup>
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  collections as api,
  clock,
  errorMessage,
  kindLabel,
  authorMid,
  statusLabel,
} from "../services/collections";
import CollectionCover from "../components/CollectionCover.vue";
import EvidenceText from "../components/EvidenceText.vue";

const route = useRoute(),
  router = useRouter();
const cid = computed(() => String(route.params.cid || ""));
const aid = computed(() => String(route.query.video || ""));
const tab = computed(() =>
  ["report", "chat", "sources"].includes(route.query.tab)
    ? route.query.tab
    : "videos",
);
const current = ref(null),
  sources = ref([]),
  video = ref(null),
  player = ref(null);
const error = ref(""),
  loading = ref(true),
  track = ref("all"),
  reader = ref("notes");
const history = ref([]),
  versionsOpen = ref(false),
  visualModels = ref([]),
  retryModel = ref("");
const turns = ref([]),
  question = ref(""),
  thinking = ref(false),
  sending = ref(false),
  chatInput = ref(null);
const position = ref(0),
  pendingSeek = ref(null);
let timer,
  loadId = 0,
  videoRequest = 0,
  recovery = "",
  closed = false,
  chatGeneration = 0;
const report = computed(() => current.value?.report);
const reportName = computed(() => kindLabel(current.value?.kind) + "报告");
const notes = computed(() =>
  (video.value?.notes || []).filter(
    (n) =>
      track.value === "all" ||
      (track.value === "speech" ? n.track !== "visual" : n.track === "visual"),
  ),
);
const ownerOf = computed(
  () =>
    new Map(
      (current.value?.members || []).flatMap((m) =>
        m.citations.map((id) => [id, m]),
      ),
    ),
);
function fail(e) {
  error.value = errorMessage(e);
}
function link(tabName, asset = "") {
  const query = {};
  if (tabName !== "videos") query.tab = tabName;
  if (asset) query.video = asset;
  return { path: "/collections/" + cid.value, query };
}
async function reload() {
  const id = cid.value,
    n = ++loadId;
  if (!id) return;
  try {
    const [c, s] = await Promise.all([
      api.get("/" + id),
      api.get("/" + id + "/sources"),
    ]);
    if (id !== cid.value || n !== loadId || closed) return;
    current.value = c.data;
    sources.value = s.data;
    const m = c.data.members.find((m) => m.asset_id === aid.value);
    if (video.value && !m && aid.value) {
      await router.replace(link(tab.value));
      return;
    }
    if (
      m &&
      video.value &&
      (m.job !== video.value.job ||
        m.status !== video.value.status ||
        (m.status === "running" && !video.value.notes.length))
    )
      await readVideo();
  } catch (e) {
    if (id === cid.value && n === loadId) fail(e);
  } finally {
    if (id === cid.value && n === loadId) loading.value = false;
  }
}
async function readVideo(renew = false) {
  const id = cid.value,
    asset = aid.value,
    n = ++videoRequest;
  if (!asset) {
    video.value = null;
    return;
  }
  try {
    const v = (await api.get("/" + id + "/videos/" + asset)).data;
    if (n !== videoRequest || id !== cid.value || asset !== aid.value || closed)
      return;
    if (!renew && video.value?.asset_id === asset)
      v.playback = video.value.playback;
    video.value = v;
    await nextTick();
    applySeek();
  } catch (e) {
    if (n === videoRequest && id === cid.value) fail(e);
  }
}
function applySeek() {
  if (
    pendingSeek.value === null ||
    !player.value ||
    player.value.readyState < 1
  )
    return;
  player.value.currentTime = pendingSeek.value;
  position.value = pendingSeek.value;
  pendingSeek.value = null;
}
function seek(seconds) {
  pendingSeek.value = seconds;
  applySeek();
}
async function jump(asset, seconds) {
  await router.push(link("videos", asset));
  await nextTick();
  if (video.value?.asset_id === asset) seek(seconds);
  else pendingSeek.value = seconds;
}
async function cite(id) {
  const m = ownerOf.value.get(id);
  if (!m) return;
  try {
    const scope = cid.value;
    const v =
      video.value?.asset_id === m.asset_id
        ? video.value
        : (await api.get("/" + scope + "/videos/" + m.asset_id)).data;
    const note = v.notes.find((n) => n.id === id);
    if (note && scope === cid.value) await jump(m.asset_id, note.start);
  } catch (e) {
    fail(e);
  }
}
async function renew() {
  if (!video.value || recovery === video.value.asset_id) return;
  recovery = video.value.asset_id;
  pendingSeek.value = position.value;
  await readVideo(true);
}
async function versions() {
  versionsOpen.value = !versionsOpen.value;
  if (!versionsOpen.value) return;
  const id = cid.value;
  try {
    const r = await api.get("/" + id + "/reports");
    if (id === cid.value) history.value = r.data;
  } catch (e) {
    fail(e);
  }
}
async function change(fn) {
  if (sending.value) return;
  sending.value = true;
  error.value = "";
  try {
    await fn();
    await reload();
  } catch (e) {
    fail(e);
  } finally {
    sending.value = false;
  }
}
async function detach(path) {
  if (window.confirm("从当前资料集移除这项资料？"))
    await change(() => api.delete("/" + cid.value + path));
}
async function retry(policy) {
  await change(() =>
    api.post("/" + cid.value + "/videos/" + aid.value + "/retry", null, {
      params: { policy, visual_model: retryModel.value || undefined },
    }),
  );
}
async function chat() {
  const q = question.value.trim(),
    id = cid.value,
    run = chatGeneration;
  if (!q || thinking.value) return;
  const history = turns.value
    .slice(-12)
    .map((t) => ({ role: t.role, text: t.text.slice(0, 8000) }));
  const playback = video.value
    ? { asset_id: video.value.asset_id, seconds: position.value }
    : null;
  turns.value.push({ role: "user", text: q });
  question.value = "";
  thinking.value = true;
  error.value = "";
  try {
    const r = await api.post("/" + id + "/chat", {
      question: q,
      history,
      playback,
    });
    if (id === cid.value && run === chatGeneration) {
      turns.value.push({ role: "assistant", ...r.data });
      await reload();
    }
  } catch (e) {
    if (id === cid.value && run === chatGeneration) {
      fail(e);
      question.value = q;
      turns.value.pop();
    }
  } finally {
    if (run === chatGeneration) {
      thinking.value = false;
      await nextTick();
      chatInput.value?.focus({ preventScroll: true });
    }
  }
}
watch(
  cid,
  () => {
    current.value = null;
    sources.value = [];
    turns.value = [];
    history.value = [];
    versionsOpen.value = false;
    loading.value = true;
    error.value = "";
    thinking.value = false;
    question.value = "";
    chatGeneration++;
    reload();
  },
  { immediate: true },
);
watch(
  [cid, aid],
  () => {
    video.value = null;
    track.value = "all";
    reader.value = "notes";
    position.value = 0;
    pendingSeek.value = null;
    recovery = "";
    retryModel.value = "";
    readVideo();
  },
  { immediate: true },
);
watch(tab, () => {
  player.value?.pause();
});
onMounted(async () => {
  window.addEventListener("focus", reload);
  timer = setInterval(() => {
    if (
      !document.hidden &&
      (!current.value ||
        current.value.members.some((m) =>
          ["queued", "running"].includes(m.status),
        ) ||
        ["pending", "running", "waiting"].includes(
          current.value.report_status,
        ) ||
        sources.value.some((s) => ["queued", "running"].includes(s.status)))
    )
      reload();
  }, 4000);
  try {
    visualModels.value = (await api.get("/visual-profiles")).data;
  } catch (e) {
    fail(e);
  }
});
onBeforeUnmount(() => {
  closed = true;
  window.removeEventListener("focus", reload);
  clearInterval(timer);
});
</script>
<template>
  <div class="collections">
    <router-link to="/collections" class="crumb">‹ 资料库</router-link>
    <p v-if="error" role="alert" class="alert">
      {{ error }}
      <button
        @click="
          error = '';
          reload();
          if (aid) readVideo();
        "
      >
        重试
      </button>
    </p>
    <p v-if="loading && !current" class="empty">正在读取资料集…</p>
    <template v-if="current">
      <header class="page-title">
        <div>
          <div class="kicker">
            {{ kindLabel(current.kind) }}资料集<span v-if="current.author">
              / {{ current.author }}</span
            >
          </div>
          <h1>{{ current.name }}</h1>
          <p>
            {{ current.members.length }} 部视频
            <span class="dot">·</span> 总时长
            {{
              clock(
                Math.round(
                  current.members.reduce((sum, m) => sum + m.duration, 0),
                ),
              )
            }}
            <span class="dot">·</span> {{ reportName
            }}{{ statusLabel(current.report_status) }}
          </p>
        </div>
      </header>
      <nav class="workspace-tabs" aria-label="资料集视图">
        <router-link :to="link('videos')" :class="{ active: tab === 'videos' }"
          >视频笔记 <small>{{ current.members.length }}</small></router-link
        >
        <router-link
          :to="link('report', aid)"
          :class="{ active: tab === 'report' }"
          >{{ reportName }}</router-link
        >
        <router-link :to="link('chat', aid)" :class="{ active: tab === 'chat' }"
          >问答 Agent</router-link
        >
        <router-link
          :to="link('sources', aid)"
          :class="{ active: tab === 'sources' }"
          >导入来源</router-link
        >
      </nav>
      <template v-if="tab === 'videos' && !aid">
        <div v-if="current.members.length" class="video-grid">
          <article
            class="terminal-card video-card"
            v-for="m in current.members"
            :key="m.asset_id"
            :data-asset="m.asset_id"
          >
            <router-link
              :to="link('videos', m.asset_id)"
              :aria-label="'阅读 ' + m.title"
            >
              <CollectionCover :cid="cid" :asset="m.asset_id"
                ><span class="time-tag">{{
                  clock(m.duration)
                }}</span></CollectionCover
              >
              <div class="card-copy">
                <div class="row-meta">
                  <span class="status" :class="m.status">{{
                    statusLabel(m.status)
                  }}</span><span
                    >P{{ m.part }}{{ m.author ? " · " + m.author : "" }}</span
                  >
                </div>
                <h2>{{ m.title }}</h2>
                <p class="clamp">
                  {{ m.short || m.issues.join(" · ") || "等待生成视频笔记" }}
                </p>
              </div>
            </router-link>
          </article>
        </div>
        <p v-else class="empty">
          资料集中还没有视频。<router-link
            :to="{ path: '/ingest', query: { cid } }"
            >添加视频或链接 →</router-link
          >
        </p>
      </template>
      <div v-if="aid" v-show="tab === 'videos'">
        <router-link class="crumb" :to="link('videos')">‹ 全部视频</router-link>
        <p v-if="!video && !error" class="empty">正在读取视频笔记…</p>
        <template v-if="video"
          ><h2 class="reader-title">{{ video.title }} · P{{ video.part }}</h2>
          <div class="reader-grid">
            <div class="player-column">
              <video
                :key="video.asset_id"
                ref="player"
                controls
                playsinline
                preload="metadata"
                :src="video.playback"
                @timeupdate="position = $event.target.currentTime"
                @loadedmetadata="applySeek"
                @error="renew"
              ></video>
              <div class="terminal-card paper">
                <h3>视频摘要</h3>
                <p>{{ video.short || "暂无摘要" }}</p>
                <router-link class="text-link" :to="link('chat', aid)"
                  >结合当前播放位置提问 →</router-link
                >
              </div>
              <details class="terminal-card paper options">
                <summary>分析信息与操作</summary>
                <p>{{ video.reason }} {{ video.visual_model }}</p>
                <p v-for="issue in video.issues" :key="issue">{{ issue }}</p>
                <label
                  >重试时使用的视觉模型<select v-model="retryModel">
                    <option value="">沿用原模型</option>
                    <option v-for="m in visualModels" :value="m.id" :key="m.id">
                      {{ m.model }}
                    </option>
                  </select></label
                >
                <div class="controls">
                  <button
                    v-if="['partial', 'failed'].includes(video.status)"
                    :disabled="sending"
                    @click="retry(video.policy)"
                  >
                    重试缺失部分</button
                  ><button
                    v-if="video.policy !== 'on'"
                    :disabled="sending"
                    @click="retry('on')"
                  >
                    开启全片视觉</button
                  ><button
                    v-if="video.direct"
                    @click="detach('/videos/' + aid)"
                  >
                    移出资料集
                  </button>
                </div>
              </details>
            </div>
            <div class="terminal-card paper notes-panel">
              <div class="filters">
                <button
                  :aria-pressed="reader === 'notes'"
                  @click="reader = 'notes'"
                >
                  原文时间轴</button
                ><button
                  :aria-pressed="reader === 'detail'"
                  @click="reader = 'detail'"
                >
                  单片详细报告
                </button>
              </div>
              <template v-if="reader === 'notes'"
                ><label class="track"
                  >笔记轨道<select v-model="track">
                    <option value="all">全部</option>
                    <option value="speech">只看语音</option>
                    <option value="visual">只看画面</option></select
                  ><span>{{ notes.length }} 条</span></label
                >
                <div class="timeline">
                  <button v-for="n in notes" :key="n.id" @click="seek(n.start)">
                    <span
                      >{{ n.approximate ? "约 " : "" }}{{ clock(n.start) }} ·
                      {{
                        { subtitle: "字幕", asr: "转写", visual: "画面" }[
                          n.track
                        ]
                      }}</span
                    >{{ n.text }}
                  </button>
                </div>
                <p v-if="!notes.length" class="empty">
                  此轨道暂无笔记。
                </p> </template
              ><template v-else
                ><EvidenceText
                  :text="video.detail || '暂无详细报告'"
                  :citations="video.citations"
                  @cite="
                    (id) => seek(video.notes.find((n) => n.id === id).start)
                  "
                />
                <details v-if="video.citations.length">
                  <summary>
                    全部原片引用（{{ video.citations.length }}）
                  </summary>
                  <div class="controls">
                    <button
                      v-for="n in video.notes.filter((n) =>
                        video.citations.includes(n.id),
                      )"
                      :key="n.id"
                      @click="seek(n.start)"
                    >
                      {{ clock(n.start) }}
                    </button>
                  </div>
                </details></template
              >
            </div>
          </div>
        </template>
      </div>
      <div v-if="tab === 'report'" class="terminal-card paper report-page">
        <div class="row-meta">
          <h2>{{ reportName }}</h2>
          <span class="status" :class="current.report_status">{{
            statusLabel(current.report_status)
          }}</span>
        </div>
        <template v-if="report"
          ><p class="meta">
            {{ report.coverage }} ·
            {{ new Date(report.created).toLocaleDateString() }} ·
            {{ report.citations.length }} 个原片引用
          </p>
          <EvidenceText
            :text="report.detail"
            :citations="report.citations"
            @cite="cite"
          />
          <details>
            <summary>全部原片引用（{{ report.citations.length }}）</summary>
            <div class="citation-list">
              <button
                v-for="(id, i) in report.citations"
                :key="id"
                @click="cite(id)"
                :disabled="!ownerOf.has(id)"
              >
                {{ i + 1 }} · {{ ownerOf.get(id)?.title || "原片不可用" }}
              </button>
            </div>
          </details>
        </template>
        <p v-else class="empty">
          {{
            current.report_status.startsWith("failed")
              ? "报告生成失败"
              : "材料处理完成后会在这里显示报告。"
          }}
        </p>
        <button
          v-if="current.report_status.startsWith('failed')"
          @click="change(() => api.post('/' + cid + '/reports/refresh'))"
        >
          重试报告
        </button>
        <button class="text-link" @click="versions">
          报告历史版本 {{ versionsOpen ? "▴" : "▾" }}
        </button>
        <div v-if="versionsOpen">
          <p v-if="!history.length">暂无历史版本</p>
          <details v-for="v in history" :key="v.version">
            <summary>
              {{ new Date(v.created).toLocaleString() }} · {{ v.coverage }}
            </summary>
            <EvidenceText :text="v.detail" />
          </details>
        </div>
      </div>
      <div v-if="tab === 'chat'" class="terminal-card paper chat-page">
        <h2>资料集问答</h2>
        <p class="meta">
          {{ current.name }} · {{ current.members.length }} 部视频<span
            v-if="video"
          >
            · 当前播放 {{ video.title }} {{ clock(position) }}</span
          >
        </p>
        <p v-if="!turns.length" class="empty">
          可以询问视频中的观点、比较不同作品，或粘贴 B 站链接导入新资料。
        </p>
        <article v-for="(turn, i) in turns" :key="i" class="chat-turn">
          <b>{{ turn.role === "user" ? "你" : "Agent" }}</b><EvidenceText
            :text="turn.text"
          />
          <div class="citation-list">
            <button
              v-for="n in turn.citations"
              :key="n.id"
              :data-evidence-id="n.id"
              @click="jump(n.asset_id, n.start)"
            >
              {{ clock(n.start) }} · {{ n.text.slice(0, 42) }}
            </button>
          </div>
        </article>
        <form @submit.prevent="chat">
          <label
            >向当前资料集提问<textarea
              ref="chatInput"
              v-model="question"
              maxlength="4000"
              rows="3"
              placeholder="提问或发送 B 站链接"
              @keydown.ctrl.enter.prevent="chat"
              @keydown.meta.enter.prevent="chat"
            ></textarea></label
          ><button class="terminal-button action" :disabled="thinking || !question.trim()">
            {{ thinking ? "正在查找证据…" : "发送" }}
          </button>
        </form>
      </div>
      <div v-if="tab === 'sources'" class="terminal-card paper">
        <h2>导入来源</h2>
        <p class="meta">
          链接来源 {{ sources.length }} 个 · 直接加入的视频
          {{ current.members.filter((m) => m.direct).length }} 部
        </p>
        <div v-for="s in sources" :key="s.job" class="source-row">
          <b>{{ s.url }}</b>
          <p>
            {{ statusLabel(s.status) }} ·
            <span v-if="authorMid(s.url)"
              >{{
                s.author_limit
                  ? "每次最多 " + s.author_limit + " 部"
                  : "全部可获取作品"
              }}
              · </span
            >{{ s.message }}
          </p>
          <div class="controls">
            <template v-if="['ready', 'partial', 'failed'].includes(s.status)"
              ><button
                :disabled="sending"
                @click="
                  change(() =>
                    api.post(
                      '/' + cid + '/sources',
                      {
                        url: s.url,
                        policy: s.policy,
                        author_limit: authorMid(s.url)
                          ? s.author_limit || 0
                          : undefined,
                      },
                      { params: { refresh: true } },
                    ),
                  )
                "
              >
                刷新来源</button
              ><button @click="detach('/sources/' + s.job)">
                移除来源
              </button></template
            ><router-link
              v-if="s.author_collection_id"
              :to="'/collections/' + s.author_collection_id"
              >作者资料集 →</router-link
            >
          </div>
        </div>
        <div
          v-for="m in current.members.filter((m) => m.direct)"
          :key="m.asset_id"
          class="source-row"
        >
          <router-link :to="link('videos', m.asset_id)"
            >{{ m.title }} →</router-link
          ><span>{{ statusLabel(m.status) }}</span>
        </div>
        <p v-if="!sources.length && !current.members.length" class="empty">
          尚无来源。
        </p>
      </div>
    </template>
  </div>
</template>
