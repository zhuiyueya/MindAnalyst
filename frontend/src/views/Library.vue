<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  collections,
  clock,
  errorMessage,
  statusLabel,
} from "../services/collections";
import {
  libraryRevision,
  movingVideo,
  newFolder,
  videoLink,
} from "../services/library";
import ConversationPanel from "../components/ConversationPanel.vue";
import FolderReport from "../components/FolderReport.vue";
import CollectionCover from "../components/CollectionCover.vue";
const route = useRoute(),
  router = useRouter();
const selected = computed(() => String(route.query.folder || "all"));
const folderList = computed(
  () =>
    selected.value === "all" &&
    ["folders", "collections"].includes(route.query.view),
);
const inside = computed(() => selected.value !== "all");
const folder = computed(() =>
  folders.value.find((f) => f.id === selected.value),
);
const inbox = computed(() => selected.value === "inbox");
const tab = computed(() =>
  folder.value && ["report", "chat"].includes(route.query.tab)
    ? route.query.tab
    : "videos",
);
const listLink = { path: "/collections", query: { view: "folders" } };
function folderLink(id, tab = "videos") {
  return {
    path: "/collections",
    query: { folder: id, ...(tab === "videos" ? {} : { tab }) },
  };
}

const folders = ref([]),
  videos = ref([]),
  search = ref(""),
  loading = ref(true),
  error = ref(""),
  creating = ref(false),
  saving = ref(false),
  name = ref("");
const visible = computed(() =>
  videos.value.filter(
    (v) =>
      (selected.value === "all" ||
        (v.folder_id || "inbox") === selected.value) &&
      (v.title + " " + (v.author || ""))
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
);
const counts = computed(() => {
  const map = new Map();
  for (const v of videos.value) {
    const id = v.folder_id || "inbox";
    map.set(id, (map.get(id) || 0) + 1);
  }
  return map;
});
const directory = computed(() =>
  [{ id: "inbox", name: "未归档" }, ...folders.value].filter((f) =>
    f.name.toLowerCase().includes(search.value.trim().toLowerCase()),
  ),
);
watch([selected, folderList], () => {
  search.value = "";
  creating.value = false;
  name.value = "";
});
let request = 0;
async function load() {
  const seq = ++request;
  try {
    const [f, v] = await Promise.all([
      collections.get("/folders"),
      collections.get("/library-videos"),
    ]);
    if (seq === request) {
      folders.value = f.data;
      videos.value = v.data;
      error.value = "";
    }
  } catch (e) {
    if (seq === request) error.value = errorMessage(e);
  } finally {
    if (seq === request) loading.value = false;
  }
}
async function create() {
  if (!name.value.trim() || saving.value) return;
  saving.value = true;
  try {
    const f = await newFolder(name.value.trim());
    creating.value = false;
    name.value = "";
    await router.push({ path: "/collections", query: { folder: f.id } });
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    saving.value = false;
  }
}
watch(libraryRevision, load);
onMounted(() => {
  load();
  window.addEventListener("focus", load);
});
onBeforeUnmount(() => {
  request++;
  window.removeEventListener("focus", load);
});
</script>
<template>
  <router-link v-if="inside" class="crumb" :to="listLink">‹ 文件夹</router-link>
  <header class="page-title">
    <div>
      <h1>
        {{
          inside ? (inbox ? "未归档" : folder?.name || "文件夹") : "我的资料"
        }}
      </h1>
      <p v-if="inside && !loading && (folder || inbox)">
        {{ counts.get(selected) || 0 }} 条视频
      </p>
    </div>
    <button
      v-if="folderList"
      class="terminal-button"
      @click="creating = !creating"
    >
      ＋ 新建文件夹
    </button>
    <router-link
      v-else-if="!inside || inbox || folder"
      class="terminal-button"
      :to="{ path: '/ingest', query: folder ? { folder: selected } : {} }"
      >＋ 导入视频</router-link
    >
  </header>
  <nav v-if="!inside" class="workspace-tabs" aria-label="资料类型">
    <router-link
      to="/collections"
      :class="{ active: !folderList }"
      :aria-current="!folderList ? 'page' : undefined"
      >全部视频</router-link
    >
    <router-link
      :to="listLink"
      :class="{ active: folderList }"
      :aria-current="folderList ? 'page' : undefined"
      >文件夹</router-link
    >
  </nav>
  <div class="folder-content">
    <nav v-if="folder" class="workspace-tabs" aria-label="文件夹内容">
      <router-link
        v-for="item in [
          { id: 'videos', label: '视频' },
          { id: 'report', label: '综合报告' },
          { id: 'chat', label: 'AI 对话' },
        ]"
        :key="item.id"
        :to="folderLink(selected, item.id)"
        :class="{ active: tab === item.id }"
        :aria-current="tab === item.id ? 'page' : undefined"
        >{{ item.label }}</router-link
      >
    </nav>
    <form v-if="creating" class="folder-create" @submit.prevent="create">
      <label
        >文件夹名称
        <input autofocus maxlength="100" required v-model.trim="name" /></label
      ><button class="quiet-button" :disabled="saving || !name">创建</button
      ><button type="button" @click="creating = false">取消</button>
    </form>
    <div
      v-if="tab === 'videos' && (!inside || inbox || folder)"
      class="library-tools"
    >
      <p class="meta" v-if="!inside">
        {{
          folderList
            ? folders.length + 1 + " 个文件夹"
            : videos.length + " 条视频"
        }}
      </p>
      <input
        type="search"
        v-model="search"
        :aria-label="folderList ? '搜索文件夹' : '搜索视频'"
        :placeholder="folderList ? '搜索文件夹' : '搜索视频或作者'"
      />
    </div>
    <p v-if="error" class="alert" role="alert">
      {{ error }} <button @click="load">重试</button>
    </p>
    <p v-else-if="loading" class="empty">正在读取资料…</p>
    <p v-else-if="inside && !folder && !inbox" class="empty">
      文件夹不存在。<router-link :to="listLink">返回文件夹</router-link>
    </p>
    <div v-else-if="folderList" class="folder-directory">
      <router-link
        v-for="f in directory"
        :key="f.id"
        class="folder-tile"
        :to="folderLink(f.id)"
      >
        <span class="folder-icon" aria-hidden="true"></span>
        <div>
          <h2>{{ f.name }}</h2>
          <small>{{ counts.get(f.id) || 0 }} 条视频</small>
        </div>
        <span aria-hidden="true">›</span>
      </router-link>
      <p v-if="!directory.length" class="empty">没有匹配的文件夹。</p>
    </div>
    <FolderReport
      v-else-if="tab === 'report'"
      :key="selected"
      :folder-id="selected"
    />
    <div v-else-if="tab === 'videos' && visible.length" class="shelves">
      <article
        class="terminal-card collection-card library-item"
        v-for="v in visible"
        :key="v.collection_id + v.asset_id"
        @contextmenu.prevent="movingVideo = v"
      >
        <router-link :to="videoLink(v)">
          <CollectionCover :cid="v.collection_id" :asset="v.asset_id"
            ><span class="time-tag">{{
              clock(v.duration)
            }}</span></CollectionCover
          >
          <div class="card-copy">
            <h2>{{ v.title }}</h2>
            <p>{{ v.author || "视频" }} · {{ statusLabel(v.status) }}</p>
          </div> </router-link
        ><button
          class="item-move"
          :aria-label="'移动 ' + v.title"
          title="移动到文件夹"
          @click="movingVideo = v"
        >
          ⋯
        </button>
      </article>
    </div>
    <p v-else-if="tab === 'videos'" class="empty">
      {{
        search
          ? "没有匹配的视频。"
          : selected === "inbox"
            ? "没有待归档的视频。"
            : "这里还没有视频。"
      }}
      <router-link
        :to="{
          path: '/ingest',
          query: !['all', 'inbox'].includes(selected)
            ? { folder: selected }
            : {},
        }"
        >导入视频 →</router-link
      >
    </p>
    <KeepAlive v-if="folder" :key="folder.id">
      <ConversationPanel
        v-if="tab === 'chat'"
        class="folder-conversation"
        :key="folder.id"
        :endpoint="'/folders/' + folder.id + '/chat'"
        @cite="
          (n) =>
            router.push(
              videoLink({
                collection_id: n.collection_id || folder.id,
                asset_id: n.asset_id,
                resume_second: n.start,
              }),
            )
        "
      />
    </KeepAlive>
  </div>
</template>
