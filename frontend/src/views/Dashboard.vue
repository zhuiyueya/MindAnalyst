<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import {
  collections,
  errorMessage,
  kindLabel,
  statusLabel,
} from "../services/collections";
import CollectionCover from "../components/CollectionCover.vue";
const props = defineProps({ mode: String });
const list = ref([]),
  filter = ref("all"),
  search = ref(""),
  loading = ref(true),
  error = ref("");
const modules = [
  { path: "/ingest", label: "导入资料", icon: "📥", accent: "text-primary" },
  { path: "/collections", label: "浏览资料集", icon: "◈", accent: "text-tertiary" },
  { path: "/chat", label: "资料集问答", icon: "💬", accent: "text-secondary" },
  { path: "/reports", label: "阅读报告", icon: "▤", accent: "text-text-primary" },
];
const title = computed(
  () =>
    ({
      home: "Mind Analyst 工作台",
      library: "资料库",
      authors: "作者资料集",
      report: "研究报告",
      chat: "资料集问答",
    })[props.mode],
);
const visible = computed(() =>
  list.value.filter(
    (c) =>
      (props.mode !== "authors" || c.kind === "author") &&
      (props.mode === "authors" ||
        filter.value === "all" ||
        c.kind === filter.value) &&
      (c.name + " " + (c.author || ""))
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
);
function target(c) {
  return {
    path: "/collections/" + c.id,
    query: ["report", "chat"].includes(props.mode) ? { tab: props.mode } : {},
  };
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    list.value = (await collections.get("")).data;
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    loading.value = false;
  }
}
onMounted(() => {
  load();
  window.addEventListener("focus", load);
});
onBeforeUnmount(() => window.removeEventListener("focus", load));
</script>
<template>
  <header class="page-title">
    <div>
      <h1>{{ title }}</h1>
      <p v-if="mode === 'chat'">选择资料集，向 Agent 提问或发送视频链接。</p>
      <p v-else-if="mode === 'report'">
        按资料集阅读作者报告和跨视频主题报告。
      </p>
      <p v-else-if="!loading && !error">
        {{ list.length }} 个资料集 · 共收录
        {{ list.reduce((n, c) => n + c.video_count, 0) }} 部视频（按资料集计）
      </p>
    </div>
    <router-link to="/ingest?new=1" class="terminal-button secondary-action"
      >新建资料集</router-link
    >
  </header>
  <section v-if="mode === 'home'" class="grid gap-6 xl:grid-cols-3 mb-8">
    <div class="terminal-card xl:col-span-2">
      <h2 class="module-heading"><i class="bg-primary" aria-hidden="true"></i>操作模块</h2>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <router-link v-for="item in modules" :key="item.path" :to="item.path"
          class="module-link" :class="item.accent">
          <span aria-hidden="true">{{ item.icon }}</span>
          <strong>{{ item.label }}</strong>
        </router-link>
      </div>
    </div>
    <div class="terminal-card">
      <h2 class="module-heading"><i class="bg-secondary" aria-hidden="true"></i>资料库概览</h2>
      <p v-if="loading || error" class="meta">{{ loading ? "正在读取…" : "暂时无法读取资料" }}</p>
      <dl v-else class="grid grid-cols-2 gap-6">
        <div><dt>主题资料集</dt><dd class="text-tertiary">{{ list.filter(c => c.kind === 'topic').length }}</dd></div>
        <div><dt>作者资料集</dt><dd class="text-primary">{{ list.filter(c => c.kind === 'author').length }}</dd></div>
        <div><dt>已就绪报告</dt><dd>{{ list.filter(c => c.report_status === 'ready').length }}</dd></div>
      </dl>
    </div>
  </section>
  <h2 v-if="mode === 'home'" class="mb-4 text-xl font-bold">资料库</h2>
  <div class="library-tools">
    <div v-if="mode !== 'authors'" class="filters">
      <button
        v-for="f in [
          ['all', '全部'],
          ['topic', '主题'],
          ['author', '作者'],
        ]"
        :key="f[0]"
        :aria-pressed="filter === f[0]"
        @click="filter = f[0]"
      >
        {{ f[1] }}
      </button>
    </div>
    <input
      type="search"
      v-model="search"
      aria-label="搜索资料集"
      placeholder="搜索资料集或作者"
    />
  </div>
  <p v-if="loading" class="empty">正在加载资料集…</p>
  <p v-else-if="error" class="alert" role="alert">
    {{ error }} <button @click="load">重试</button>
  </p>
  <div v-else-if="visible.length" class="shelves">
    <router-link
      v-for="c in visible"
      :key="c.id"
      :to="target(c)"
      class="terminal-card collection-card"
    >
      <CollectionCover :cid="c.id" :asset="c.cover_asset"
        ><span class="image-label"
          >{{ kindLabel(c.kind) }}资料集</span
        ></CollectionCover
      >
      <div class="card-copy">
        <h2>{{ c.name }}</h2>
        <p>
          {{ c.video_count }} 部视频 ·
          {{
            c.duration < 60
              ? Math.round(c.duration) + " 秒"
              : Math.round(c.duration / 60) + " 分钟"
          }}<span v-if="c.author"> · {{ c.author }}</span>
        </p>
        <div class="card-end">
          <span class="status" :class="c.report_status"
            >报告{{ statusLabel(c.report_status) }}</span
          ><b
            >{{
              mode === "report"
                ? "阅读报告"
                : mode === "chat"
                  ? "开始问答"
                  : "打开资料集"
            }}
            ↗</b
          >
        </div>
      </div>
    </router-link>
  </div>
  <p v-else class="empty">
    {{ list.length ? "没有匹配的资料集。" : "资料库还是空的。" }}
    <router-link to="/ingest">导入资料</router-link>
  </p>
  <router-link v-if="mode === 'authors'" class="text-link" to="/archive/authors"
    >浏览历史作者库 →</router-link
  >
</template>
