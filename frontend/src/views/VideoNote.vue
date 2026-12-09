<script setup>
import { computed, nextTick, onMounted, onBeforeUnmount, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  collections as api,
  clock,
  errorMessage,
  statusLabel,
} from "../services/collections";
import { libraryChanged, movingVideo } from "../services/library";
import ConversationPanel from "../components/ConversationPanel.vue";
import EvidenceText from "../components/EvidenceText.vue";

const route = useRoute(),
  router = useRouter();
// The route keys this reader by collection and asset; switching videos unmounts its state.
const cid = route.params.cid,
  aid = route.params.aid,
  path = "/" + cid + "/videos/" + aid;
const video = ref(null),
  player = ref(null),
  error = ref(""),
  sending = ref(false);
const visualModels = ref([]),
  retryModel = ref(""),
  reader = ref("notes"),
  track = ref("all");
const notes = computed(() =>
  (video.value?.notes || []).filter(
    (n) =>
      track.value === "all" ||
      (track.value === "speech" ? n.track !== "visual" : n.track === "visual"),
  ),
);
const initial = Number(route.query.at);
const position = ref(Number.isFinite(initial) && initial > 0 ? initial : 0);
let lastSavedAt = 0,
  target = position.value || null,
  recovered = false,
  closed = false,
  request = 0,
  timer;
const active = (status) => status === "queued" || status === "running";
function fail(e) {
  if (!closed) error.value = errorMessage(e);
}
async function readVideo(renew = false) {
  const id = ++request;
  try {
    const { data } = await api.get(path);
    if (closed || id !== request) return;
    if (!renew && video.value) data.playback = video.value.playback;
    video.value = data;
    await nextTick();
    applySeek();
  } catch (e) {
    if (id === request) fail(e);
  }
}
function applySeek() {
  if (target === null || !player.value || player.value.readyState < 1) return;
  player.value.currentTime = target;
  position.value = target;
  target = null;
}
function seek(seconds) {
  if (seconds != null) {
    target = seconds;
    applySeek();
  }
}
function cite(id) {
  seek(video.value?.notes.find((n) => n.id === id)?.start);
}
function renew() {
  if (!recovered) {
    recovered = true;
    target = position.value;
    readVideo(true);
  }
}
function rememberPosition(force = false) {
  if (
    closed ||
    !player.value ||
    player.value.readyState < 1 ||
    (!force && Date.now() - lastSavedAt < 15000)
  )
    return;
  lastSavedAt = Date.now();
  api
    .put("/" + cid + "/position", {
      asset_id: aid,
      seconds: player.value.currentTime,
    })
    .then(libraryChanged)
    .catch(fail);
}
async function retry(policy) {
  if (sending.value) return;
  sending.value = true;
  error.value = "";
  try {
    await api.post(path + "/retry", null, {
      params: { policy, visual_model: retryModel.value || undefined },
    });
    libraryChanged();
    await readVideo();
  } catch (e) {
    fail(e);
  } finally {
    sending.value = false;
  }
}
async function remove() {
  if (!window.confirm("从当前资料集移除这条视频？")) return;
  try {
    await api.delete(path);
    libraryChanged();
    if (!closed) await router.replace("/collections");
  } catch (e) {
    fail(e);
  }
}
async function openMove() {
  try {
    const { data } = await api.get(path + "/folder");
    if (!closed)
      movingVideo.value = {
        collection_id: cid,
        asset_id: aid,
        title: video.value.title,
        folder_id: data.folder_id,
      };
  } catch (e) {
    fail(e);
  }
}
function issueSummary(issues) {
  return [
    ...new Set(
      issues.map((text) =>
        text.startsWith("画面")
          ? "部分画面笔记暂不可用"
          : text.startsWith("ASR")
            ? "部分语音笔记暂不可用"
            : text.startsWith("索引")
              ? "搜索索引尚未完成"
              : text.startsWith("单片报告")
                ? "详细报告尚未就绪"
                : text,
      ),
    ),
  ].join(" · ");
}

async function poll() {
  if (!closed && (!video.value || active(video.value.status)))
    await readVideo();
  if (!closed) timer = setTimeout(poll, 4000);
}
onMounted(async () => {
  poll();
  try {
    visualModels.value = (await api.get("/visual-profiles")).data;
  } catch (e) {
    fail(e);
  }
});
onBeforeUnmount(() => {
  closed = true;
  clearTimeout(timer);
});
</script>
<template>
  <article class="collections video-reader">
    <router-link to="/collections" class="crumb">‹ 我的资料</router-link>
    <p v-if="error" role="alert" class="alert">
      {{ error }}
      <button
        @click="
          error = '';
          readVideo();
        "
      >
        重试
      </button>
    </p>
    <p v-if="!video && !error" class="empty">正在读取视频笔记…</p>
    <template v-if="video">
      <header class="page-title">
        <div>
          <h1>{{ video.title }}</h1>
          <p>
            <span v-if="video.author">{{ video.author }} · </span>P{{
              video.part
            }}
            · {{ clock(video.duration) }} · {{ statusLabel(video.status) }}
          </p>
        </div>
      </header>
      <div class="reader-grid">
        <div class="player-column">
          <video
            :key="video.asset_id"
            ref="player"
            controls
            playsinline
            preload="metadata"
            :src="video.playback"
            @timeupdate="
              position = $event.target.currentTime;
              if (!$event.target.paused) rememberPosition();
            "
            @pause="rememberPosition(true)"
            @seeked="rememberPosition(true)"
            @loadedmetadata="applySeek"
            @error="renew"
          ></video>
          <ConversationPanel
            :endpoint="path + '/chat'"
            :asset-id="aid"
            :position="position"
            @cite="(n) => seek(n.start)"
          />
        </div>
        <aside class="video-reference">
          <div class="terminal-card paper">
            <h3>视频摘要</h3>
            <p>
              {{
                video.short ||
                (active(video.status)
                  ? "正在整理视频笔记，摘要生成后会自动显示。"
                  : "暂无摘要")
              }}
            </p>
            <p v-if="video.issues.length" class="meta">
              {{ issueSummary(video.issues) }}
            </p>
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
                      { subtitle: "字幕", asr: "转写", visual: "画面" }[n.track]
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
                @cite="cite"
              />
              <details v-if="video.citations.length">
                <summary>全部原片引用（{{ video.citations.length }}）</summary>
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
          <details class="terminal-card paper options">
            <summary>分析信息与操作</summary>
            <button type="button" @click="openMove">移动到文件夹</button>
            <p>{{ video.reason }} {{ video.visual_model }}</p>
            <p v-if="video.issues.length">
              {{ issueSummary(video.issues) }}
            </p>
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
              ><button v-if="video.direct" @click="remove">移出资料集</button>
            </div>
          </details>
        </aside>
      </div>
    </template>
  </article>
</template>
