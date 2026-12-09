<script setup>
import { onMounted, ref } from "vue";
import { accountApi } from "../services/account";
import { errorMessage } from "../services/collections";
const props = defineProps({ admin: Boolean });
const entries = ref([]),
  text = ref(""),
  replies = ref({}),
  busy = ref(false),
  error = ref("");
async function load() {
  try {
    entries.value = (
      await accountApi.get(props.admin ? "/ops/feedback" : "/account/feedback")
    ).data;
  } catch (e) {
    error.value = errorMessage(e);
  }
}
async function send(id) {
  const value = (id ? replies.value[id] : text.value)?.trim();
  if (!value || busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    await accountApi.post(
      id ? "/ops/feedback/" + id + "/reply" : "/account/feedback",
      { text: value },
    );
    text.value = "";
    delete replies.value[id];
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
  <section class="paper feedback">
    <h2>{{ admin ? "用户反馈" : "问题反馈" }}</h2>
    <form v-if="!admin" @submit.prevent="send(null)">
      <label
        >遇到了什么问题？<textarea
          v-model="text"
          maxlength="2000"
          rows="2"
          required
          placeholder="可附上任务编号，请勿填写验证码"
        ></textarea></label
      ><button class="file-button" :disabled="busy || !text.trim()">
        提交反馈
      </button>
    </form>
    <p role="alert" v-if="error">{{ error }}</p>
    <article v-for="entry in entries" :key="entry.id" class="chat-turn">
      <p>{{ entry.subject }}</p>
      <small>{{ entry.reply || "待处理" }}</small>
      <form v-if="admin" @submit.prevent="send(entry.id)">
        <label
          >回复<input
            v-model="replies[entry.id]"
            maxlength="2000"
            required /></label
        ><button :disabled="busy" class="file-button">回复用户</button>
      </form>
    </article>
    <p v-if="admin && !entries.length" class="meta">还没有反馈。</p>
  </section>
</template>
