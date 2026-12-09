<script setup>
import { nextTick, ref, watch } from "vue";
import { collections, errorMessage } from "../services/collections";
import { movingVideo, newFolder, libraryChanged } from "../services/library";
const dialog = ref(null),
  folders = ref([]),
  choice = ref(""),
  name = ref(""),
  error = ref(""),
  busy = ref(false),
  loading = ref(false);
watch(movingVideo, async (item) => {
  if (!item) {
    dialog.value?.close();
    return;
  }
  choice.value = item.folder_id || "";
  name.value = "";
  error.value = "";
  folders.value = [];
  loading.value = true;
  await nextTick();
  if (!dialog.value.open) dialog.value.showModal();
  try {
    const { data } = await collections.get("/folders");
    if (movingVideo.value === item) folders.value = data;
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    if (movingVideo.value === item) loading.value = false;
  }
});
async function move() {
  const item = movingVideo.value;
  if (!item || busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    if (choice.value === "+") {
      const folder = await newFolder(name.value.trim());
      folders.value.push(folder);
      choice.value = folder.id;
    }
    await collections.put(
      "/" + item.collection_id + "/videos/" + item.asset_id + "/folder",
      { folder_id: choice.value || null },
    );
    movingVideo.value = null;
    libraryChanged();
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <dialog
    ref="dialog"
    class="login-dialog move-dialog"
    aria-labelledby="move-title"
    @cancel.prevent="!busy && (movingVideo = null)"
  >
    <h2 id="move-title">移动到文件夹</h2>
    <p>{{ movingVideo?.title }}</p>
    <form @submit.prevent="move">
      <label
        >保存位置<select v-model="choice" :disabled="loading || busy">
          <option value="">未归档</option>
          <option v-for="f in folders" :key="f.id" :value="f.id">
            {{ f.name }}
          </option>
          <option value="+">＋ 新建文件夹</option>
        </select></label
      >
      <label v-if="choice === '+'"
        >文件夹名称<input required maxlength="100" v-model.trim="name"
      /></label>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="folder-actions">
        <button type="button" :disabled="busy" @click="movingVideo = null">
          取消
        </button>
        <button
          class="primary-button"
          :disabled="
            busy ||
            loading ||
            choice === (movingVideo?.folder_id || '') ||
            (choice === '+' && !name)
          "
        >
          移动
        </button>
      </div>
    </form>
  </dialog>
</template>
