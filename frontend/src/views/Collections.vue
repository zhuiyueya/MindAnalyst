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
import { libraryChanged, movingVideo, videoLink } from "../services/library";
import CollectionCover from "../components/CollectionCover.vue";
import EvidenceText from "../components/EvidenceText.vue";

const route = useRoute(),
  router = useRouter();
const cid = computed(() => String(route.params.cid || ""));
const tab = computed(() =>
  ["report", "chat", "sources"].includes(route.query.tab)
    ? route.query.tab
    : "videos",
);
const editName = ref("");
const current = ref(null),
  sources = ref([]);
const error = ref(""),
  loading = ref(true),
  history = ref([]),
  versionsOpen = ref(false);
const turns = ref([]),
  question = ref(""),
  thinking = ref(false),
  sending = ref(false),
  chatInput = ref(null);
let pendingMessage = null;
let timer,
  loadId = 0,
  refreshing = false,
  closed = false,
  chatGeneration = 0;
const report = computed(() => current.value?.report);
const active = (status) => status === "queued" || status === "running";
const importLanding = computed(
  () =>
    current.value &&
    !current.value.members.length &&
    sources.value.length > 0 &&
    tab.value === "videos",
);
const importTitle = computed(() => {
  if (sources.value.some((s) => s.status === "running")) return "正在获取视频";
  if (sources.value.some((s) => s.status === "queued")) return "链接已加入队列";
  if (sources.value.some((s) => ["failed", "partial"].includes(s.status)))
    return "视频导入未完成";
  return "暂无可阅读的视频";
});
const reportName = computed(() =>
  current.value?.single_video
    ? "综合报告"
    : kindLabel(current.value?.kind) + "报告",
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
  const query = route.query.batch ? { batch: route.query.batch } : {};
  if (tabName !== "videos") query.tab = tabName;
  else if (route.query.workspace || tab.value !== "videos")
    query.workspace = "1";
  if (asset) return videoLink({ collection_id: cid.value, asset_id: asset });
  return { path: "/collections/" + cid.value, query };
}
async function reload() {
  const id = cid.value,
    n = ++loadId;
  if (!id) return;
  refreshing = true;
  try {
    const [c, s] = await Promise.all([
      api.get("/" + id),
      api.get("/" + id + "/sources"),
    ]);
    if (id !== cid.value || n !== loadId || closed) return;
    const previous = current.value;
    current.value = c.data;
    if (
      previous &&
      c.data.members.some(
        (m) => !previous.members.some((old) => old.asset_id === m.asset_id),
      )
    )
      libraryChanged();
    sources.value = s.data;
    if (
      c.data.single_video &&
      c.data.members.length === 1 &&
      tab.value === "videos" &&
      !route.query.workspace
    ) {
      await router.replace(link("videos", c.data.members[0].asset_id));
      return;
    }
  } catch (e) {
    if (id === cid.value && n === loadId) fail(e);
  } finally {
    if (n === loadId) {
      refreshing = false;
      loading.value = false;
    }
  }
}
async function loadTurns(id, generation) {
  try {
    const r = await api.get("/" + id + "/chat");
    if (
      !closed &&
      cid.value === id &&
      generation === chatGeneration &&
      !thinking.value &&
      !turns.value.length
    )
      turns.value = r.data;
  } catch (e) {
    if (!closed && cid.value === id) fail(e);
  }
}
async function jump(asset, seconds) {
  await router.push(
    videoLink({
      collection_id: cid.value,
      asset_id: asset,
      resume_second: seconds,
    }),
  );
}
async function cite(id) {
  const m = ownerOf.value.get(id);
  if (!m) return;
  try {
    const scope = cid.value;
    const v = (await api.get("/" + scope + "/videos/" + m.asset_id)).data;
    const note = v.notes.find((n) => n.id === id);
    if (note && scope === cid.value) await jump(m.asset_id, note.start);
  } catch (e) {
    fail(e);
  }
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
    libraryChanged();
    await reload();
  } catch (e) {
    fail(e);
  } finally {
    sending.value = false;
  }
}
async function openMove(member) {
  const id = cid.value;
  try {
    const { data } = await api.get(
      "/" + id + "/videos/" + member.asset_id + "/folder",
    );
    if (closed || id !== cid.value) return;
    movingVideo.value = {
      collection_id: id,
      asset_id: member.asset_id,
      title: member.title,
      folder_id: data.folder_id,
    };
  } catch (e) {
    fail(e);
  }
}
async function rename() {
  if (!editName.value.trim()) return;
  await change(() =>
    api.patch("/" + cid.value, { name: editName.value.trim() }),
  );
  if (!error.value) editName.value = "";
}
async function erase() {
  if (!window.confirm("删除这份资料和对应的笔记、报告、对话？此操作无法撤销。"))
    return;
  try {
    await api.delete("/" + cid.value);
    libraryChanged();
    await router.replace("/collections");
  } catch (e) {
    fail(e);
  }
}
async function detach(path) {
  if (window.confirm("从当前资料集移除这项资料？"))
    await change(() => api.delete("/" + cid.value + path));
}
function refreshSource(s) {
  return change(() =>
    api.post(
      "/" + cid.value + "/sources",
      {
        url: s.url,
        policy: s.policy,
        author_limit: authorMid(s.url) ? s.author_limit || 0 : undefined,
      },
      { params: { refresh: true } },
    ),
  );
}
async function chat() {
  const q = question.value.trim(),
    id = cid.value,
    run = chatGeneration;
  if (!q || thinking.value) return;
  const contents = JSON.stringify([id, q]);
  if (pendingMessage?.contents !== contents)
    pendingMessage = { contents, key: crypto.randomUUID() };
  turns.value.push({ role: "user", text: q });
  question.value = "";
  thinking.value = true;
  error.value = "";
  try {
    const r = await api.post("/" + id + "/chat", {
      message_id: pendingMessage.key,
      question: q,
    });
    libraryChanged();
    if (id === cid.value && run === chatGeneration) {
      pendingMessage = null;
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
    if (cid.value) api.put("/" + cid.value + "/position").catch(fail);
    loadTurns(cid.value, chatGeneration);
    reload();
  },
  { immediate: true },
);
function syncCurrent() {
  if (!closed && !refreshing) reload();
}
function resumeSync() {
  if (!document.hidden) syncCurrent();
}
onMounted(async () => {
  window.addEventListener("focus", syncCurrent);
  window.addEventListener("pageshow", resumeSync);
  document.addEventListener("visibilitychange", resumeSync);
  timer = setInterval(() => {
    const importing = sources.value.some((s) => active(s.status));
    if (
      importing ||
      (!document.hidden &&
        (!current.value ||
          current.value.members.some((m) => active(m.status)) ||
          ["pending", "running", "waiting"].includes(
            current.value.report_status,
          )))
    )
      syncCurrent();
  }, 4000);
});
onBeforeUnmount(() => {
  closed = true;
  window.removeEventListener("focus", syncCurrent);
  window.removeEventListener("pageshow", resumeSync);
  document.removeEventListener("visibilitychange", resumeSync);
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
        "
      >
        重试
      </button>
    </p>
    <p v-if="loading && !current" class="empty">正在读取资料集…</p>
    <section
      v-if="importLanding"
      class="terminal-card paper import-status"
      aria-live="polite"
    >
      <header class="page-title">
        <div>
          <div class="kicker">链接导入</div>
          <h1>{{ importTitle }}</h1>
          <p v-if="sources.some((s) => active(s.status))">
            视频就绪后会在这里自动显示。等待期间可以继续阅读历史视频。
          </p>
        </div>
      </header>
      <div v-for="s in sources" :key="s.job" class="source-row">
        <b>{{ s.url }}</b>
        <p>
          {{ statusLabel(s.status) }}
          <span v-if="!active(s.status)">{{ s.message }}</span>
        </p>
        <button
          v-if="['failed', 'partial'].includes(s.status)"
          class="quiet-button"
          :disabled="sending"
          @click="refreshSource(s)"
        >
          重试导入
        </button>
      </div>
      <router-link class="text-link" :to="{ path: '/queue', query: { collection: cid } }"
        >查看处理队列 →</router-link
      >
    </section>
    <template v-else-if="current">
      <header class="page-title">
        <div>
          <div class="kicker">
            {{
              current.single_video
                ? "视频笔记"
                : kindLabel(current.kind) + "资料集"
            }}<span v-if="current.author"> / {{ current.author }}</span>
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
        <router-link
          v-if="!current.single_video"
          :to="{ path: '/ingest', query: { cid } }"
          class="terminal-button"
          >添加资料</router-link
        >
      </header>
      <nav class="workspace-tabs" aria-label="资料集视图">
        <router-link :to="link('videos')" :class="{ active: tab === 'videos' }"
          >视频笔记 <small>{{ current.members.length }}</small></router-link
        >
        <router-link
          :to="link('report')"
          :class="{ active: tab === 'report' }"
          >{{ reportName }}</router-link
        >
        <router-link :to="link('chat')" :class="{ active: tab === 'chat' }"
          >问答 Agent</router-link
        >
        <router-link
          :to="link('sources')"
          :class="{ active: tab === 'sources' }"
          >导入来源</router-link
        >
      </nav>
      <template v-if="tab === 'videos'">
        <div v-if="current.members.length" class="video-grid">
          <article
            class="terminal-card video-card"
            v-for="m in current.members"
            :key="m.asset_id"
            :data-asset="m.asset_id"
            @contextmenu.prevent="openMove(m)"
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
                    m.status === "partial" && m.short
                      ? "摘要可读 · 部分笔记缺失"
                      : statusLabel(m.status)
                  }}</span
                  ><span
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
          资料集中还没有视频。
          <router-link :to="{ path: '/ingest', query: { cid } }"
            >添加视频或链接 →</router-link
          >
        </p>
      </template>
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
        <h2>
          {{ current.kind === "author" ? "基于作者作品回答" : "问问这些资料" }}
        </h2>
        <p class="meta">
          {{ current.name }} · {{ current.members.length }} 部视频
        </p>
        <p v-if="!turns.length" class="empty">
          可以询问视频中的观点、比较不同作品，或粘贴 B 站链接导入新资料。
        </p>
        <article v-for="(turn, i) in turns" :key="i" class="chat-turn">
          <b>{{ turn.role === "user" ? "你" : "Agent" }}</b
          ><EvidenceText :text="turn.text" />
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
          ><button
            class="terminal-button action"
            :disabled="thinking || !question.trim()"
          >
            {{ thinking ? "正在查找证据…" : "发送" }}
          </button>
        </form>
      </div>
      <div v-if="tab === 'sources'" class="terminal-card paper">
        <h2>导入来源</h2>
        <p v-if="route.query.batch" class="meta">
          本次回执 {{ route.query.batch }}
        </p>
        <details class="options">
          <summary>管理这份资料</summary>
          <form @submit.prevent="rename">
            <label
              >新名称<input v-model.trim="editName" maxlength="160" required
            /></label>
            <div class="controls">
              <button :disabled="!editName.trim() || sending">保存名称</button
              ><button type="button" @click="erase">删除资料</button>
            </div>
          </form>
        </details>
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
              ><button :disabled="sending" @click="refreshSource(s)">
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
