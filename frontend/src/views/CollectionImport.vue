<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  collections as api,
  errorMessage,
  authorMid,
} from "../services/collections";
import {
  accountApi,
  requireLogin,
  restore,
  initialized,
  user,
} from "../services/account";
import { libraryChanged, videoLink } from "../services/library";
const route = useRoute(),
  router = useRouter();
const links = ref(""),
  files = ref([]),
  name = ref(""),
  policy = ref("auto"),
  selectedLimit = ref(null);
const defaultLimit = ref(null);
const authorLimit = computed({
  get: () => selectedLimit.value ?? defaultLimit.value,
  set: (value) => {
    selectedLimit.value = value;
  },
});
const maximum = ref(1),
  maxFiles = ref(1),
  maxMB = ref(0),
  configReady = ref(false);
const visualModels = ref([]),
  model = ref("");
const folders = ref([]),
  folder = ref("");
const catalog = ref([]),
  target = ref(""),
  picker = ref(null),
  busy = ref(false),
  error = ref("");
const progress = ref(""),
  drag = ref(false),
  missing = ref([]),
  requestKey = ref(crypto.randomUUID());
const pending = computed(() => [
  ...new Set(links.value.trim().split(/\s+/).filter(Boolean)),
]);
const authorCount = computed(
  () => new Set(pending.value.map(authorMid).filter(Boolean)).size,
);
const hasAuthors = computed(() => authorCount.value > 0);
const total = computed(() => pending.value.length + files.value.length);
const singleAuthor = computed(() => total.value === 1 && hasAuthors.value);
const action = computed(() =>
  busy.value
    ? progress.value || "正在准备…"
    : singleAuthor.value && authorLimit.value
      ? "分析最近 " + authorLimit.value + " 条"
      : total.value > 1
        ? "分析 " + total.value + " 项资料"
        : "开始分析",
);
function warnBeforeLeave(event) {
  if (busy.value && files.value.length && user.value) {
    event.preventDefault();
    event.returnValue = "";
  }
}
onMounted(() => window.addEventListener("beforeunload", warnBeforeLeave));
onBeforeUnmount(() =>
  window.removeEventListener("beforeunload", warnBeforeLeave),
);
const draftKey = computed(
  () => "mind-draft:" + (route.query.cid || route.query.folder || "new"),
);
let restoring = false;
let uploadKeys = {};
const batch = ref(null);
let sessionIds = {};
function fileIdentity(f) {
  return JSON.stringify([
    f.name,
    f.size,
    f.lastModified,
    policy.value,
    model.value,
  ]);
}
function save() {
  if (restoring) return;
  const data = {
    folder: folder.value,
    links: links.value,
    name: name.value,
    policy: policy.value,
    target: target.value,
    authorLimit: selectedLimit.value,
    batch: batch.value,
    requestKey: requestKey.value,
    model: model.value,
    uploadKeys,
    sessionIds,
    filenames: [...missing.value, ...files.value.map((f) => f.name)],
    time: Date.now(),
  };
  if (links.value || files.value.length || name.value || missing.value.length)
    sessionStorage.setItem(draftKey.value, JSON.stringify(data));
  else sessionStorage.removeItem(draftKey.value);
}
watch(
  [links, files, name, policy, target, folder, selectedLimit, missing],
  save,
  {
    flush: "sync",
  },
);
async function openDraft() {
  restoring = true;
  let d = null;
  try {
    d = JSON.parse(sessionStorage.getItem(draftKey.value));
  } catch {}
  if (!d || Date.now() - d.time > 30 * 60000) {
    sessionStorage.removeItem(draftKey.value);
    d = {};
  }
  batch.value = d.batch || null;
  sessionIds = d.sessionIds || {};
  uploadKeys = d.uploadKeys || {};
  model.value = d.model || "";
  target.value = String(route.query.cid || d.target || "");
  folder.value = String(route.query.folder || d.folder || "");
  links.value = d.links || "";
  name.value = d.name || "";
  policy.value = d.policy || "auto";
  missing.value = d.filenames || [];
  files.value = [];
  requestKey.value = d.requestKey || crypto.randomUUID();
  selectedLimit.value =
    Number.isInteger(d.authorLimit) && d.authorLimit > 0
      ? configReady.value
        ? Math.min(d.authorLimit, maximum.value)
        : d.authorLimit
      : null;
  restoring = false;
}
async function loadConfig() {
  try {
    const { data } = await accountApi.get("/public/import-options");
    maximum.value = data.author_max;
    maxMB.value = data.upload_mb;
    maxFiles.value = data.items_max;
    defaultLimit.value = data.author_default;
    if (Number.isInteger(selectedLimit.value))
      selectedLimit.value = Math.min(selectedLimit.value, maximum.value);
    configReady.value = true;
    error.value = "";
  } catch (e) {
    error.value = errorMessage(e);
  }
}
async function loadCatalog() {
  if (user.value) {
    try {
      const [c, m, f] = await Promise.all([
        api.get(""),
        api.get("/visual-profiles"),
        api.get("/folders"),
      ]);
      catalog.value = c.data;
      folders.value = f.data;
      visualModels.value = m.data;
    } catch (e) {
      error.value = errorMessage(e);
    }
  } else {
    catalog.value = [];
    folders.value = [];
  }
}
onMounted(async () => {
  await openDraft();
  await loadConfig();
  if (!initialized.value) await restore();
  await loadCatalog();
});
watch(draftKey, openDraft);
watch(user, loadCatalog);
function addFiles(list) {
  if (busy.value) return;
  error.value = "";
  const accepted = [...files.value];
  for (const f of Array.from(list)) {
    if (maxMB.value && f.size > maxMB.value * 1048576) {
      error.value = f.name + " 超过上传大小上限";
      continue;
    }
    if (
      accepted.some(
        (x) =>
          x.name === f.name &&
          x.size === f.size &&
          x.lastModified === f.lastModified,
      )
    )
      continue;
    accepted.push(f);
    missing.value = missing.value.filter((n) => n !== f.name);
  }
  files.value = accepted;
  if (picker.value) picker.value.value = "";
}
async function removeFile(file, index) {
  const name = typeof file === "string" ? file : file.name;
  const candidates = Object.keys(sessionIds).filter((key) =>
    typeof file === "string"
      ? JSON.parse(key)[0] === name
      : key === fileIdentity(file),
  );
  try {
    for (const key of candidates) {
      await api.delete(
        "/" + target.value + "/upload-sessions/" + sessionIds[key],
      );
      delete uploadKeys[key];
      delete sessionIds[key];
    }
    if (typeof file === "string")
      missing.value = missing.value.filter((n) => n !== name);
    else files.value = files.value.filter((_, i) => i !== index);
  } catch (e) {
    error.value = errorMessage(e);
  }
}
function validLink(link) {
  if (authorMid(link)) return true;
  try {
    const u = new URL(link);
    return (
      ["http:", "https:"].includes(u.protocol) &&
      ["www.bilibili.com", "bilibili.com", "m.bilibili.com"].includes(
        u.hostname,
      ) &&
      /^\/video\/(BV[a-zA-Z0-9]+|av\d+)\/?$/.test(u.pathname)
    );
  } catch {
    return false;
  }
}
async function submit() {
  if (busy.value || !total.value) return;
  error.value = "";
  if (missing.value.length) {
    error.value = "请重新选择文件，或移除不再上传的文件。";
    return;
  }
  if (total.value > maxFiles.value) {
    error.value = "单次最多加入 " + maxFiles.value + " 项资料";
    return;
  }
  if (pending.value.some((link) => !validLink(link))) {
    error.value = "请使用 B 站视频或作者主页的完整链接，每行一个。";
    return;
  }
  busy.value = true;
  try {
    if (!initialized.value) await restore();
    if (!(await requireLogin())) return;
    let cid = target.value;
    const isVideo = !cid && total.value === 1 && !hasAuthors.value;
    if (!batch.value) {
      const mid = singleAuthor.value && authorMid(pending.value[0]);
      const data = {
        name:
          name.value.trim() ||
          (mid
            ? "作者 " + mid
            : isVideo
              ? files.value[0]?.name?.slice(0, 160) || "视频笔记"
              : "视频主题"),
        kind: mid ? "author" : "topic",
        author: mid || null,
        single_video: isVideo,
        policy: policy.value,
      };
      const res = await accountApi.post(
        "/api/v2/imports",
        {
          key: requestKey.value,
          target: cid || null,
          folder_id: cid ? null : folder.value || null,
          new_collection: cid ? null : data,
          filenames: files.value.map((f) => f.name),
          sources: pending.value.map((url) => ({
            url,
            policy: policy.value,
            author_limit: authorMid(url) ? authorLimit.value : undefined,
          })),
        },
        { baseURL: "/" },
      );
      batch.value = res.data.id;
      target.value = cid = res.data.collection_id;
      links.value = "";
      save();
    }
    let asset;
    while (files.value.length) {
      const file = files.value[0],
        fingerprint = fileIdentity(file);
      const key = (uploadKeys[fingerprint] ||= crypto.randomUUID());
      save();
      const path = "/" + cid + "/upload-sessions";
      let state = (
        await api.post(path, {
          key,
          filename: file.name,
          size: file.size,
          policy: policy.value,
          model: policy.value === "off" ? null : model.value || null,
        })
      ).data;
      sessionIds[fingerprint] = state.id;
      save();
      while (state.received < file.size) {
        const offset = state.received,
          chunk = file.slice(offset, offset + state.chunk_bytes);
        progress.value =
          "正在上传 " + Math.floor((100 * offset) / file.size) + "%";
        state = (
          await api.put(path + "/" + state.id, chunk, {
            params: { offset },
            headers: { "Content-Type": "application/octet-stream" },
            onUploadProgress(e) {
              progress.value =
                "正在上传 " +
                Math.min(
                  100,
                  Math.floor((100 * (offset + e.loaded)) / file.size),
                ) +
                "%";
            },
          })
        ).data;
        if (state.received <= offset)
          throw Error("上传进度暂未更新，请重新提交以续传");
      }
      progress.value = "正在接收视频…";
      const result =
        state.receipt ||
        (await api.post(path + "/" + state.id + "/complete")).data;
      asset = result.asset_id;
      delete uploadKeys[fingerprint];
      delete sessionIds[fingerprint];
      files.value = files.value.slice(1);
    }
    sessionStorage.removeItem(draftKey.value);
    libraryChanged();
    await router.push(
      isVideo && asset
        ? videoLink({ collection_id: cid, asset_id: asset })
        : { path: "/queue", query: { collection: cid } },
    );
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
    progress.value = "";
  }
}
</script>

<template>
  <section class="landing">
    <header class="intro">
      <h1>
        {{ route.query.cid ? "添加资料" : "读懂视频，"
        }}<br v-if="!route.query.cid" /><em v-if="!route.query.cid"
          >从这里开始。</em
        >
      </h1>
      <p>
        {{
          route.query.cid
            ? "新材料会加入当前资料集。"
            : "读笔记、看作者观点，或回到某一秒继续追问。"
        }}
      </p>
    </header>
    <form
      class="composer"
      @submit.prevent="submit"
      @dragover.prevent="drag = true"
      @dragleave.self="drag = false"
      @drop.prevent="
        drag = false;
        addFiles($event.dataTransfer.files);
      "
      :class="{ drag }"
    >
      <fieldset :disabled="busy">
        <label class="input-caption" for="source-links">视频或作者主页</label>
        <textarea
          :disabled="!!batch"
          id="source-links"
          v-model="links"
          rows="3"
          placeholder="粘贴 B 站链接，多个链接可分行输入"
          spellcheck="false"
        ></textarea>
        <div v-if="hasAuthors" class="author-range">
          <span>{{
            authorCount === 1
              ? "已识别作者主页"
              : "已识别 " + authorCount + " 位作者"
          }}</span>
          <label v-if="configReady" for="author-limit">
            {{ authorCount === 1 ? "分析最近" : "每位作者分析最近" }}
            <input
              id="author-limit"
              aria-label="每位作者分析的视频数量"
              type="number"
              v-model.number="authorLimit"
              min="1"
              :max="maximum"
              step="1"
              required
            />
            条视频
          </label>
          <span v-else>正在读取数量设置…</span>
        </div>
        <input
          hidden
          ref="picker"
          type="file"
          accept="video/*,.mkv"
          multiple
          @change="addFiles($event.target.files)"
        />
        <div class="file-row">
          <button type="button" class="file-button" @click="picker.click()">
            ＋ 上传视频</button
          ><small>也可拖入文件</small>
        </div>
        <ul v-if="files.length || missing.length" class="file-chips">
          <li v-for="(f, i) in files" :key="f.name + i">
            {{ f.name }}
            <button
              type="button"
              :aria-label="'移除 ' + f.name"
              @click="removeFile(f, i)"
            >
              ×
            </button>
          </li>
          <li v-for="f in missing" :key="f">
            {{ f }} · 需重新选择
            <button
              type="button"
              aria-label="移除待选文件"
              @click="removeFile(f)"
            >
              ×
            </button>
          </li>
        </ul>
        <details class="preferences">
          <summary>保存位置与分析选项</summary>
          <label v-if="user && !route.query.cid"
            >文件夹（可选）<select v-model="folder" :disabled="!!batch">
              <option value="">不指定 · 未归档</option>
              <option v-for="f in folders" :key="f.id" :value="f.id">
                {{ f.name }}
              </option>
            </select></label
          >
          <label v-if="!target"
            >分析名称（可选）<input
              v-model.trim="name"
              maxlength="160"
              placeholder="按视频或作者自动命名"
          /></label>
          <label
            >画面笔记<select v-model="policy">
              <option value="auto">按内容智能判断</option>
              <option value="on">分析全部画面</option>
              <option value="off">仅整理语音和字幕</option>
            </select></label
          >
          <label v-if="user && files.length && policy !== 'off'"
            >上传使用的视觉模型<select v-model="model">
              <option value="">使用服务端默认配置</option>
              <option v-for="m in visualModels" :key="m.id" :value="m.id">
                {{ m.model }}
              </option>
            </select></label
          >
        </details>
        <p v-if="error" class="error-msg" role="alert">
          {{ error }}
          <button type="button" v-if="!configReady" @click="loadConfig">
            重试
          </button>
        </p>
        <div class="composer-foot">
          <small>{{
            user ? "仅自己可见" : "登录后保存到私人资料库"
          }}</small><button
            class="primary-button"
            :disabled="busy || !configReady || !total"
            aria-live="polite"
          >
            {{ action }} <span aria-hidden="true">↗</span>
          </button>
        </div>
      </fieldset>
    </form>
    <section class="return-shelf" v-if="user && catalog.length">
      <header>
        <h2>{{ catalog.some((c) => c.opened) ? "继续阅读" : "我的资料" }}</h2>
        <router-link to="/collections">查看全部 →</router-link>
      </header>
      <router-link
        v-for="c in catalog.slice(0, 3)"
        :key="c.id"
        :to="
          c.last_asset
            ? videoLink({
                collection_id: c.id,
                asset_id: c.last_asset,
                resume_second: c.last_second,
              })
            : { path: '/collections/' + c.id }
        "
        class="resume-row"
        ><span>{{ c.name }}</span
        ><small>{{ c.video_count }} 部作品 ↗</small></router-link
      >
    </section>
    <router-link v-else to="/example" class="sample-card"
      ><img src="/sample/shutter.jpg" alt="" />
      <div>
        <small>公开示例 · 00:12</small>
        <h2>快门如何改变运动模糊？</h2>
        <span>试读一份时间轴笔记 →</span>
      </div></router-link
    >
  </section>
</template>
