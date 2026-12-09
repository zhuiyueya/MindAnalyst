<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import {
  collections,
  errorMessage,
  kindLabel,
  statusLabel,
} from "../services/collections";
import CollectionCover from "../components/CollectionCover.vue";
const props = defineProps({ mode: String, embedded: Boolean });
const list = ref([]),
  filter = ref("all"),
  search = ref(""),
  loading = ref(true),
  error = ref("");
const title = computed(
  () =>
    ({
      home: "Mind Analyst 工作台",
      library: "我的资料",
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
        (filter.value === "video"
          ? c.single_video
          : !c.single_video && c.kind === filter.value)) &&
      (c.name + " " + (c.author || ""))
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
);
function target(c) {
  return {
    path: "/collections/" + c.id,
    query: ["report", "chat"].includes(props.mode)
      ? { tab: props.mode }
      : { workspace: "1" },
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
  <header v-if="!embedded" class="page-title">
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
    <router-link to="/" class="terminal-button secondary-action"
      >分析新资料</router-link
    >
  </header>
  <div class="library-tools">
    <div v-if="mode !== 'authors'" class="filters">
      <button
        v-for="f in [
          ['all', '全部'],
          ['video', '视频'],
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
        ><span class="image-label">{{
          c.single_video ? "视频笔记" : kindLabel(c.kind) + "资料集"
        }}</span></CollectionCover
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
