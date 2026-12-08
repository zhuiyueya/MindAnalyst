<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  collections as api,
  errorMessage,
  authorMid,
} from "../services/collections";
const route = useRoute(),
  router = useRouter();
const catalog = ref([]),
  models = ref([]),
  target = ref(String(route.query.cid || "")),
  name = ref(""),
  kind = ref("topic"),
  author = ref(""),
  uploader = ref("");
const files = ref([]),
  links = ref(""),
  policy = ref("auto"),
  model = ref(""),
  busy = ref(false),
  error = ref(""),
  progress = ref(""),
  picker = ref(null);
const pendingLinks = computed(() =>
  links.value.trim().split(/\s+/).filter(Boolean),
);
const authorLimit = ref(null);
const allWorks = ref(false);
const hasAuthors = computed(() =>
  pendingLinks.value.some((link) => authorMid(link)),
);
const hasMedia = computed(
  () => files.value.length > 0 || pendingLinks.value.length > 0,
);
watch(target, (id) => {
  policy.value = catalog.value.find((c) => c.id === id)?.policy || "auto";
});
onMounted(async () => {
  try {
    const [list, visual, defaults] = await Promise.all([
      api.get(""),
      api.get("/visual-profiles"),
      api.get("/source-defaults"),
    ]);
    authorLimit.value = defaults.data.author_limit;
    catalog.value = list.data;
    models.value = visual.data;
    if (target.value && !list.data.some((c) => c.id === target.value))
      throw Error("目标资料集不存在");
    policy.value =
      list.data.find((c) => c.id === target.value)?.policy || "auto";
  } catch (e) {
    error.value = errorMessage(e);
  }
});
async function submit() {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    let id = target.value;
    if (!id) {
      const home =
        !files.value.length &&
        pendingLinks.value.length === 1 &&
        authorMid(pendingLinks.value[0]);
      const inferred =
        home && !name.value.trim() && kind.value === "topic" ? home : null;
      const data = {
        name:
          name.value.trim() ||
          (inferred
            ? "作者 " + inferred
            : files.value[0]?.name || "视频资料集"),
        kind: inferred ? "author" : kind.value,
        author:
          inferred || (kind.value === "author" ? author.value.trim() : null),
        policy: policy.value,
      };
      const created = (await api.post("", data)).data;
      catalog.value.push(created);
      target.value = id = created.id;
    }
    while (files.value.length) {
      const file = files.value[0],
        form = new FormData();
      form.append("file", file);
      form.append("policy", policy.value);
      if (uploader.value.trim()) form.append("author", uploader.value.trim());
      if (model.value && policy.value !== "off")
        form.append("visual_model", model.value);
      progress.value = "正在上传 " + file.name;
      await api.post("/" + id + "/uploads", form);
      files.value = files.value.slice(1);
    }
    if (picker.value) picker.value.value = "";
    while (pendingLinks.value.length) {
      progress.value = "正在提交链接";
      await api.post("/" + id + "/sources", {
        url: pendingLinks.value[0],
        author_limit: authorMid(pendingLinks.value[0])
          ? allWorks.value
            ? 0
            : authorLimit.value
          : undefined,
        policy: policy.value,
      });
      links.value = pendingLinks.value.slice(1).join("\n");
    }
    await router.push("/collections/" + id);
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
    progress.value = "";
  }
}
</script>
<template>
  <router-link class="crumb" :to="target ? '/collections/' + target : '/collections'"
    >‹ 返回{{ target ? "资料集" : "资料库" }}</router-link
  >
  <header class="page-title"><h1>导入资料</h1></header>
  <form class="terminal-card paper import-form" @submit.prevent="submit">
    <fieldset :disabled="busy">
      <h2>保存到资料集</h2>
      <label
        >目标资料集<select v-model="target">
          <option value="">新建资料集</option>
          <option v-for="c in catalog" :key="c.id" :value="c.id">
            {{ c.name }}
          </option>
        </select></label
      >
      <div v-if="!target" class="form-grid">
        <label
          >名称<input
            v-model="name"
            placeholder="新资料集名称"
            :required="!hasMedia"
            maxlength="160" /></label
        ><label
          >类型<select v-model="kind">
            <option value="topic">主题资料集</option>
            <option value="author">作者资料集</option>
          </select></label
        ><label v-if="kind === 'author'"
          >目标作者<input v-model="author" required
        /></label>
      </div>
      <h2>视频来源</h2>
      <label
        >选择本地视频<input
          type="file"
          ref="picker"
          accept="video/*,.mkv"
          multiple
          @change="files = Array.from($event.target.files)"
      /></label>
      <ul v-if="files.length" class="file-list">
        <li v-for="f in files" :key="f.name + f.size">{{ f.name }}</li>
      </ul>
      <label
        >视频或作者主页链接<textarea
          v-model="links"
          rows="2"
          placeholder="每行一个 B 站链接"
        ></textarea>
      </label>
      <div v-if="hasAuthors" class="form-grid">
        <label
          >作者作品范围<select v-model="allWorks">
            <option :value="false">限定数量</option>
            <option :value="true">全部可获取作品</option>
          </select></label
        >
        <label v-if="!allWorks"
          >每位作者最多导入<input
            v-model.number="authorLimit"
            type="number"
            min="1"
            step="1"
            max="2147483647"
            required
        /></label>
        <p class="meta">按作者投稿列表顺序计数，多分 P 作品计为一部。</p>
      </div>
      <label v-if="files.length"
        >上传视频的作者（可选）<input v-model="uploader"
      /></label>
      <h2>视觉分析</h2>
      <div class="form-grid">
        <label
          >导入策略<select v-model="policy">
            <option value="auto">智能判断</option>
            <option value="on">全部开启</option>
            <option value="off">全部关闭</option>
          </select></label
        >
        <label v-if="policy !== 'off'"
          >上传使用的视觉模型<select v-model="model">
            <option value="">使用服务端默认配置</option>
            <option v-for="m in models" :key="m.id" :value="m.id">
              {{ m.model }} · {{ m.provider }}
            </option>
          </select></label
        >
      </div>
      <p v-if="error" class="alert" role="alert">{{ error }}</p>
      <div class="form-end">
        <span aria-live="polite">{{ progress }}</span><button
          class="terminal-button action"
          :disabled="busy || (target !== '' && !hasMedia)"
        >
          {{ busy ? "提交中…" : hasMedia ? "开始导入" : "创建资料集" }}
        </button>
      </div>
    </fieldset>
  </form>
</template>
