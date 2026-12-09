<script setup>
import FeedbackPanel from "../components/FeedbackPanel.vue";
import { onMounted, ref } from "vue";
import { accountApi, user, logout } from "../services/account";
import { errorMessage } from "../services/collections";
const code = ref(""),
  sent = ref(false),
  busy = ref(false);
async function removeAccount() {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try {
    if (!sent.value) {
      await accountApi.post("/account/code", { email: user.value.email });
      sent.value = true;
      return;
    }
    await accountApi.delete("/account/me", {
      data: { email: user.value.email, code: code.value },
    });
    await logout();
  } catch (e) {
    error.value = errorMessage(e);
  } finally {
    busy.value = false;
  }
}
const sessions = ref([]);
async function devices() {
  sessions.value = (await accountApi.get("/account/sessions")).data;
}
async function revoke() {
  try {
    await accountApi.delete("/account/sessions/others");
    await devices();
  } catch (e) {
    error.value = errorMessage(e);
  }
}
const usage = ref(null),
  error = ref("");
onMounted(async () => {
  try {
    await devices();
    usage.value = (await accountApi.get("/account/usage")).data;
  } catch (e) {
    error.value = errorMessage(e);
  }
});
</script>
<template>
  <header class="page-title"><h1>我的账户</h1></header>
  <section class="paper">
    <h2>{{ user?.email }}</h2>
    <p>使用邮箱验证码登录</p>
    <h3>今日额度</h3>
    <p v-if="usage">
      导入 {{ usage.imported }} / {{ usage.import_limit }} 部 · 提问
      {{ usage.questions }} / {{ usage.question_limit }} 次（UTC 自然日）
    </p>
    <p role="alert" v-if="error">{{ error }}</p>
    <button class="file-button" @click="logout">退出当前设备</button>
  </section>
  <section class="paper">
    <h2>登录设备</h2>
    <p v-for="(s, i) in sessions" :key="i">
      {{ s.current ? "当前会话" : "其他会话" }} ·
      {{ new Date(s.expires * 1000).toLocaleDateString() }} 到期
    </p>
    <button
      class="file-button"
      v-if="sessions.some((s) => !s.current)"
      @click="revoke"
    >
      退出其他设备
    </button>
  </section>
  <FeedbackPanel />
  <details class="paper">
    <summary>注销账号与删除资料</summary>
    <p>将移除本账号的原片、笔记、报告和对话，退出所有设备。此操作无法撤销。</p>
    <form @submit.prevent="removeAccount">
      <label v-if="sent"
        >邮箱验证码
        <input
          v-model="code"
          pattern="[0-9]{6}"
          inputmode="numeric"
          required /></label
      ><button :disabled="busy" class="file-button">
        {{ sent ? "确认注销并删除" : "向当前邮箱发送确认码" }}
      </button>
    </form>
  </details>
</template>
