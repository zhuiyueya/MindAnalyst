<script setup>
import { ref, watch, nextTick } from "vue";
import { accountApi, finishLogin, loginOpen } from "../services/account";
import { errorMessage } from "../services/collections";

const dialog = ref(null),
  email = ref(""),
  code = ref(""),
  factor = ref("");
const sent = ref(false),
  busy = ref(false),
  error = ref(""),
  codeInput = ref(null);
let attempt = 0;
watch(loginOpen, async (open) => {
  attempt++;
  if (!open) {
    dialog.value?.close();
    return;
  }
  sent.value = false;
  busy.value = false;
  code.value = "";
  factor.value = "";
  error.value = "";
  await nextTick();
  dialog.value?.showModal();
});
async function submit() {
  if (busy.value) return;
  const current = attempt;
  busy.value = true;
  error.value = "";
  try {
    if (!sent.value) {
      await accountApi.post("/account/code", { email: email.value });
      if (current !== attempt) return;
      sent.value = true;
      await nextTick();
      codeInput.value?.focus();
    } else {
      const { data } = await accountApi.post("/account/verify", {
        email: email.value,
        code: code.value,
        second_factor: factor.value,
      });
      finishLogin(data);
    }
  } catch (e) {
    if (current === attempt) error.value = errorMessage(e);
  } finally {
    if (current === attempt) busy.value = false;
  }
}
</script>
<template>
  <dialog
    ref="dialog"
    class="login-dialog"
    aria-labelledby="login-heading"
    @cancel.prevent="finishLogin()"
  >
    <button
      type="button"
      class="dialog-close"
      aria-label="关闭登录"
      @click="finishLogin()"
    >
      ×
    </button>
    <h2 id="login-heading">
      {{ sent ? "查看你的邮箱" : "登录 Mind Analyst" }}
    </h2>
    <p>
      {{
        sent
          ? "输入发到 " + email + " 的六位验证码。"
          : "登录后保存笔记，下次可以接着看。"
      }}
    </p>
    <form @submit.prevent="submit">
      <label v-if="!sent"
        >邮箱<input
          autofocus
          type="email"
          v-model.trim="email"
          required
          autocomplete="email"
          placeholder="you@example.com"
      /></label>
      <template v-else>
        <label
          >验证码<input
            ref="codeInput"
            v-model.trim="code"
            required
            inputmode="numeric"
            pattern="[0-9]{6}"
            maxlength="6"
            autocomplete="one-time-code"
        /></label>
        <details>
          <summary>管理员验证</summary>
          <label
            >动态口令<input
              v-model.trim="factor"
              inputmode="numeric"
              maxlength="6"
          /></label>
        </details>
      </template>
      <p v-if="error" role="alert" class="error-msg">{{ error }}</p>
      <button class="primary-button" :disabled="busy">
        {{ busy ? "请稍候…" : sent ? "登录并继续" : "发送验证码" }}
      </button>
      <button
        v-if="sent"
        class="quiet-button"
        type="button"
        :disabled="busy"
        @click="
          sent = false;
          error = '';
          code = '';
        "
      >
        更换邮箱或重新发送
      </button>
    </form>
  </dialog>
</template>
