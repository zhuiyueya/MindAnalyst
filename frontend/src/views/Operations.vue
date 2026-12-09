<script setup>
import FeedbackPanel from "../components/FeedbackPanel.vue";
import { onMounted, ref } from "vue";
import { accountApi } from "../services/account";
import { errorMessage, statusLabel } from "../services/collections";
const usage = ref([]);
const tasks = ref([]),
  busy = ref(false),
  error = ref(""),
  loaded = ref(false);
async function load() {
  busy.value = true;
  error.value = "";
  try {
    const [t, u] = await Promise.all([
      accountApi.get("/ops/tasks"),
      accountApi.get("/ops/usage"),
    ]);
    tasks.value = t.data;
    usage.value = u.data;
    loaded.value = true;
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
  }
}
async function retry(job) {
  busy.value = true;
  try {
    await accountApi.post("/ops/tasks/" + job + "/retry");
    await load();
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
  }
}
onMounted(load);
</script>
<template>
  <header class="page-title">
    <div>
      <h1>运营后台</h1>
      <p>排队、处理中及需要处理的任务</p>
    </div>
    <button class="file-button" @click="load" :disabled="busy">刷新</button>
  </header>
  <section class="paper">
    <h2>今日模型用量</h2>
    <p v-if="loaded && !usage.length" class="meta">今日暂无已记录的调用。</p>
    <article
      v-for="row in usage"
      :key="row.scene + row.model"
      class="source-row"
    >
      <b>{{ row.model }} · {{ row.scene }}</b>
      <p>
        {{ row.complete }} / {{ row.calls }} 次请求成功 · 输入
        {{ row.input_tokens }} / 输出 {{ row.output_tokens }} tokens ·
        {{ row.measured }} 次有计量回执
      </p>
    </article>
  </section>
  <FeedbackPanel admin />
  <p v-if="error" class="error-msg" role="alert">{{ error }}</p>
  <p v-if="loaded && !tasks.length" class="empty">目前没有待处理任务。</p>
  <article class="paper" v-for="t in tasks" :key="t.job">
    <h2>{{ t.stage }} · {{ statusLabel(t.status) }}</h2>
    <p class="meta">任务 {{ t.job }}</p>
    <p v-for="issue in t.issues" :key="issue">{{ issue }}</p>
    <button
      v-if="['failed', 'partial'].includes(t.status)"
      class="file-button"
      :disabled="busy"
      @click="retry(t.job)"
    >
      补跑此任务
    </button>
  </article>
  <router-link to="/llm-calls" class="text-link">模型调用记录 →</router-link>
</template>
