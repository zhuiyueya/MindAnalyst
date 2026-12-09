<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { accountApi } from "../services/account";
import {
  authorMid,
  collections,
  errorMessage,
  statusLabel,
} from "../services/collections";
import { videoLink } from "../services/library";

const route = useRoute();
const focus = computed(() => String(route.query.collection || ""));
const groups = ref([]),
  more = ref(false),
  page = ref(0),
  pageSize = 15;
const expanded = ref(new Set()),
  busy = ref(new Set());
const loaded = ref(false),
  loading = ref(false),
  loadError = ref(""),
  actionError = ref("");
let sequence = 0,
  timer;
const needsRetry = (s) => ["partial", "failed"].includes(s);
const reportFailed = (g) => g.report_status.startsWith("failed");
function progress(g) {
  const states = [...g.sources, ...g.videos].map((t) => t.status);
  const problems = states.filter(needsRetry).length + Number(reportFailed(g));
  let label;
  if (states.includes("running")) label = "处理中";
  else if (states.includes("queued")) label = "排队中";
  else if (["pending", "running"].includes(g.report_status))
    label = "正在准备报告";
  else if (problems) label = "需处理";
  else label = "已完成";
  return { label, problems };
}
const rows = computed(() =>
  groups.value.map((group) => ({ group, ...progress(group) })),
);
function toggle(id) {
  if (expanded.value.has(id)) expanded.value.delete(id);
  else expanded.value.add(id);
}
async function load() {
  const request = ++sequence;
  loading.value = true;
  try {
    const { data } = await accountApi.get("/api/v2/imports/queue", {
      baseURL: "/",
      params: {
        focus: focus.value || undefined,
        offset: page.value * pageSize,
        limit: pageSize,
      },
    });
    if (request !== sequence) return;
    groups.value = data.groups;
    more.value = data.more;
    if (!data.groups.length && page.value > 0) {
      page.value--;
      return;
    }
    if (!loaded.value && data.groups.length)
      expanded.value.add(data.groups[0].collection_id);
    loaded.value = true;
    loadError.value = "";
  } catch (e) {
    if (request === sequence) loadError.value = errorMessage(e);
  } finally {
    if (request === sequence) loading.value = false;
  }
}
watch(focus, () => {
  page.value = 0;
});
watch(
  [page, focus],
  () => {
    groups.value = [];
    more.value = false;
    loaded.value = false;
    loadError.value = "";
    actionError.value = "";
    expanded.value.clear();
    load();
  },
  { immediate: true },
);
function refreshVisible() {
  if (!document.hidden && !loading.value) load();
}
onMounted(() => {
  timer = setInterval(refreshVisible, 5000);
  document.addEventListener("visibilitychange", refreshVisible);
});
onBeforeUnmount(() => {
  ++sequence;
  clearInterval(timer);
  document.removeEventListener("visibilitychange", refreshVisible);
});
async function retry(key, path, payload) {
  if (busy.value.has(key)) return;
  busy.value.add(key);
  actionError.value = "";
  try {
    await collections.post(path, payload);
    await load();
  } catch (e) {
    actionError.value = errorMessage(e);
  } finally {
    busy.value.delete(key);
  }
}
function retrySource(g, s) {
  return retry(s.job, "/" + g.collection_id + "/sources", {
    url: s.url,
    policy: s.policy,
    author_limit: s.author_limit ?? undefined,
  });
}
</script>
<template>
  <section class="queue">
    <header class="page-title">
      <div>
        <h1>处理队列</h1>
        <p>查看链接获取、视频分析和报告生成进度。</p>
      </div>
      <button class="quiet-button" :disabled="loading" @click="load">
        刷新
      </button>
    </header>
    <p v-if="loadError" class="alert" role="alert">
      队列加载失败 · {{ loadError }}
    </p>
    <p v-if="actionError" class="alert" role="alert">
      重试未提交 · {{ actionError }}
    </p>
    <p v-if="!loaded && !loadError" class="empty">正在读取队列…</p>
    <div v-if="loaded && !groups.length" class="empty">
      还没有导入记录。<router-link to="/" class="text-link"
        >开始分析 →</router-link
      >
    </div>
    <article
      v-for="{ group: g, label, problems } in rows"
      :key="g.collection_id"
      class="queue-group"
    >
      <h2>
        <button
          class="group-toggle"
          :aria-expanded="expanded.has(g.collection_id)"
          :aria-controls="'tasks-' + g.collection_id"
          @click="toggle(g.collection_id)"
        >
          <span class="group-title"
            >{{ g.name
            }}<small
              >{{ g.sources.length }} 个链接 ·
              {{ g.videos.length }} 条视频</small
            ></span
          >
          <span class="summary"
            ><span>{{ label }}</span
            ><span class="problem" v-if="problems"
              >{{ problems }} 项异常</span
            ></span
          >
          <span class="caret" aria-hidden="true">{{
            expanded.has(g.collection_id) ? "▴" : "▾"
          }}</span>
        </button>
      </h2>
      <div
        v-if="expanded.has(g.collection_id)"
        :id="'tasks-' + g.collection_id"
        class="tasks"
      >
        <section v-if="g.sources.length">
          <h3>获取链接</h3>
          <div v-for="s in g.sources" :key="s.job" class="task">
            <div class="task-copy">
              <strong
                >{{ authorMid(s.url) ? "作者主页" : "视频链接"
                }}{{
                  s.author_limit ? " · 最近 " + s.author_limit + " 条" : ""
                }}</strong
              >
              <small>{{ s.url }}</small>
              <small>{{ new Date(s.created).toLocaleString("zh-CN") }}</small>
              <p v-if="needsRetry(s.status)" class="problem">
                {{ s.message || "未记录具体原因，可重新获取链接。" }}
              </p>
              <p v-else-if="s.status === 'ready' && s.message">
                {{ s.message }}
              </p>
            </div>
            <div class="actions">
              <span class="status" :class="s.status">{{
                s.status === "ready" ? "已获取" : statusLabel(s.status)
              }}</span>
              <button
                v-if="needsRetry(s.status)"
                class="quiet-button"
                :disabled="busy.has(s.job)"
                @click="retrySource(g, s)"
              >
                重试导入
              </button>
            </div>
          </div>
        </section>
        <section v-if="g.videos.length">
          <h3>视频笔记</h3>
          <div v-for="v in g.videos" :key="v.asset_id" class="task">
            <div class="task-copy">
              <router-link class="text-link" :to="videoLink(v)">{{
                v.title
              }}</router-link>
              <p v-if="needsRetry(v.status)" class="problem">
                {{ v.issues.join("；") || "未记录具体原因，可重新分析视频。" }}
              </p>
            </div>
            <div class="actions">
              <span class="status" :class="v.status">{{
                statusLabel(v.status)
              }}</span>
              <button
                v-if="needsRetry(v.status)"
                class="quiet-button"
                :disabled="busy.has(g.collection_id + ':' + v.asset_id)"
                @click="
                  retry(
                    g.collection_id + ':' + v.asset_id,
                    '/' + g.collection_id + '/videos/' + v.asset_id + '/retry',
                  )
                "
              >
                重试分析
              </button>
            </div>
          </div>
        </section>
        <section v-if="g.report_status !== 'waiting' || g.videos.length">
          <h3>综合报告</h3>
          <div class="task">
            <div class="task-copy">
              <span>{{
                reportFailed(g) ? "生成失败" : statusLabel(g.report_status)
              }}</span>
              <p v-if="reportFailed(g)" class="problem">
                {{ g.report_status.replace(/^failed:\s*/, "") }}
              </p>
            </div>
            <router-link
              v-if="g.report_status === 'ready'"
              class="text-link"
              :to="{
                path: '/collections/' + g.collection_id,
                query: { tab: 'report' },
              }"
              >查看报告 →</router-link
            >
            <button
              v-if="reportFailed(g)"
              class="quiet-button"
              :disabled="busy.has(g.collection_id)"
              @click="
                retry(
                  g.collection_id,
                  '/' + g.collection_id + '/reports/refresh',
                )
              "
            >
              重试报告
            </button>
          </div>
        </section>
      </div>
    </article>
    <nav v-if="page || more" aria-label="队列分页" class="actions pages">
      <button class="quiet-button" :disabled="!page || loading" @click="page--">
        上一页
      </button>
      <span>第 {{ page + 1 }} 页</span>
      <button class="quiet-button" :disabled="!more || loading" @click="page++">
        下一页
      </button>
    </nav>
  </section>
</template>
<style scoped>
.queue {
  max-width: 960px;
  margin: auto;
  min-width: 0;
}
.queue-group {
  border: 1px solid var(--color-border);
  margin: 12px 0;
  background: #151716;
}
.group-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 14px;
  text-align: left;
  padding: 18px;
  cursor: pointer;
}
.group-toggle:hover {
  background: #1d211c;
}
.group-title,
.task-copy {
  min-width: 0;
  flex: 1;
  overflow-wrap: anywhere;
}
.group-title {
  font-weight: 650;
  font-size: 17px;
}
.queue small,
.queue h3 {
  display: block;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 400;
  line-height: 1.6;
}
.summary {
  display: grid;
  justify-items: end;
  font-size: 13px;
}
.queue .problem {
  color: #f5bb76;
}
.caret {
  color: var(--color-primary);
}
.tasks {
  padding: 0 18px 12px;
}
.tasks section {
  border-top: 1px solid var(--color-border);
  padding: 12px 0 0;
}
.tasks h3 {
  margin-bottom: 5px;
}
.task {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
  justify-content: space-between;
  margin: 6px 0 12px;
  font-size: 14px;
}
.task-copy p {
  margin-top: 6px;
  font-size: 13px;
  white-space: pre-line;
}
.actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.pages {
  justify-content: center;
  margin-top: 20px;
}
@media (max-width: 540px) {
  .group-toggle {
    padding: 12px;
    gap: 8px;
  }
  .tasks {
    padding: 0 12px;
  }
  .task-copy {
    flex-basis: 100%;
  }
}
</style>
