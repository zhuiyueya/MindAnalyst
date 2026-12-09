<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { user } from "../services/account";
import { collections, errorMessage } from "../services/collections";
import { libraryRevision, movingVideo, videoLink } from "../services/library";
const route = useRoute(),
  items = ref([]),
  error = ref(""),
  expanded = ref(false);
let request = 0,
  timer;
async function load() {
  const generation = ++request;
  if (!user.value) {
    items.value = [];
    error.value = "";
    return;
  }
  try {
    const { data } = await collections.get("/library-videos", {
      params: { limit: 30 },
    });
    if (generation === request) {
      items.value = data;
      error.value = "";
    }
  } catch (e) {
    if (generation === request) error.value = errorMessage(e);
  }
}
watch(
  user,
  () => {
    items.value = [];
    movingVideo.value = null;
    load();
  },
  { immediate: true },
);
watch(libraryRevision, load);
watch(
  () => route.fullPath,
  () => {
    expanded.value = false;
  },
);
onMounted(() => {
  window.addEventListener("focus", load);
  timer = setInterval(() => {
    if (!document.hidden) load();
  }, 15000);
});
onBeforeUnmount(() => {
  ++request;
  window.removeEventListener("focus", load);
  clearInterval(timer);
});
</script>
<template>
  <section
    v-if="user"
    class="recent-videos"
    :class="{ expanded }"
    aria-label="最近视频"
  >
    <h2>最近</h2>
    <button
      class="recent-toggle"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      最近 {{ expanded ? "▴" : "▾" }}
    </button>
    <nav aria-label="最近视频列表" class="recent-list">
      <p v-if="error"><button @click="load">加载失败 · 重试</button></p>
      <p v-else-if="!items.length">导入的视频会出现在这里</p>
      <div
        v-for="v in items"
        :key="v.collection_id + v.asset_id"
        class="recent-item"
        :class="{
          active:
            route.params.cid === v.collection_id &&
            route.params.aid === v.asset_id,
        }"
        @contextmenu.prevent="movingVideo = v"
      >
        <router-link :to="videoLink(v)" :title="v.title">{{
          v.title
        }}</router-link>
        <button
          :aria-label="'移动 ' + v.title"
          title="移动到文件夹"
          @click="movingVideo = v"
        >
          ⋯
        </button>
      </div>
    </nav>
  </section>
</template>
