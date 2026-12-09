<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { clock, collections, errorMessage } from "../services/collections";
import { libraryChanged } from "../services/library";
import EvidenceText from "./EvidenceText.vue";

const props = defineProps({
  endpoint: { type: String, required: true },
  assetId: String,
  position: { type: Number, default: 0 },
});
const emit = defineEmits(["cite"]);
const turns = ref([]),
  before = ref(null),
  ready = ref(false),
  loading = ref(false);
const sending = ref(false),
  question = ref(""),
  pending = ref(""),
  error = ref("");
const attachTime = ref(true),
  transcript = ref(null),
  input = ref(null);
const title = computed(() =>
  props.assetId ? "视频 AI 对话" : "文件夹 AI 对话",
);
let closed = false,
  retry = null;
async function bottom() {
  await nextTick();
  if (transcript.value)
    transcript.value.scrollTop = transcript.value.scrollHeight;
}
async function load(older = false) {
  if (loading.value || sending.value) return;
  loading.value = true;
  error.value = "";
  try {
    const { data } = await collections.get(props.endpoint + "/history", {
      params: older ? { before: before.value } : {},
    });
    if (closed) return;
    const log = transcript.value;
    const height = log.scrollHeight,
      top = log.scrollTop;
    turns.value = older ? [...data.entries, ...turns.value] : data.entries;
    before.value = data.before;
    ready.value = true;
    await nextTick();
    if (older) log.scrollTop = top + log.scrollHeight - height;
    else await bottom();
  } catch (e) {
    if (!closed) error.value = errorMessage(e);
  } finally {
    loading.value = false;
  }
}
async function send() {
  const text = question.value.trim();
  if (!text || !ready.value || sending.value || loading.value) return;
  if (retry?.question !== text) {
    retry = {
      question: text,
      message_id: crypto.randomUUID(),
      playback:
        props.assetId && attachTime.value
          ? { asset_id: props.assetId, seconds: props.position }
          : null,
    };
  }
  sending.value = true;
  error.value = "";
  pending.value = text;
  question.value = "";
  await bottom();
  try {
    const { data } = await collections.post(props.endpoint, retry);
    if (props.assetId) libraryChanged();
    if (!closed) {
      turns.value.push({ role: "user", text }, { role: "assistant", ...data });
      retry = null;
    }
    window.dispatchEvent(
      new CustomEvent("conversation-saved", { detail: props.endpoint }),
    );
  } catch (e) {
    if (!closed) {
      error.value = errorMessage(e);
      question.value = text;
    }
  } finally {
    sending.value = false;
    pending.value = "";
    if (!closed) {
      await bottom();
      input.value?.focus({ preventScroll: true });
    }
  }
}
function keydown(event) {
  if (
    event.key === "Enter" &&
    !event.shiftKey &&
    !event.isComposing &&
    event.keyCode !== 229
  ) {
    event.preventDefault();
    send();
  }
}
function saved(event) {
  if (event.detail === props.endpoint && !sending.value) load();
}
onMounted(() => {
  load();
  window.addEventListener("conversation-saved", saved);
});
onBeforeUnmount(() => {
  closed = true;
  window.removeEventListener("conversation-saved", saved);
});
</script>

<template>
  <section
    id="chat"
    class="terminal-card paper conversation-panel"
    :aria-label="title"
  >
    <h2>{{ title }}</h2>
    <div
      ref="transcript"
      class="conversation-log"
      role="region"
      aria-label="对话记录"
      tabindex="0"
    >
      <button
        v-if="before"
        class="older-turns"
        :disabled="loading || sending"
        @click="load(true)"
      >
        查看更早的对话
      </button>
      <p v-if="loading" role="status" class="meta">正在读取对话…</p>
      <p v-else-if="ready && !turns.length && !pending" class="meta">
        {{
          assetId
            ? "关于这条视频，你想了解什么？"
            : "关于文件夹里的视频，你想了解什么？"
        }}
      </p>
      <article
        v-for="(turn, i) in turns"
        :key="i"
        class="chat-turn"
        :class="turn.role"
      >
        <b>{{ turn.role === "user" ? "你" : "AI" }}</b>
        <EvidenceText
          :text="turn.text"
          :citations="turn.citations?.map((n) => n.id)"
          @cite="
            (id) =>
              emit(
                'cite',
                turn.citations.find((n) => n.id === id),
              )
          "
        />
        <div v-if="turn.citations?.length" class="citation-list">
          <button
            v-for="n in turn.citations"
            :key="n.id"
            @click="emit('cite', n)"
          >
            {{ clock(n.start) }} · {{ n.text.slice(0, 42) }}
          </button>
        </div>
      </article>
      <template v-if="pending">
        <article class="chat-turn user">
          <b>你</b>
          <p>{{ pending }}</p>
        </article>
        <p role="status" class="meta">正在查找证据…</p>
      </template>
    </div>
    <p v-if="error" class="alert" role="alert">
      {{ error }}
      <button v-if="!ready" @click="load()">重新读取</button>
    </p>
    <form class="conversation-compose" @submit.prevent="send">
      <textarea
        ref="input"
        v-model="question"
        rows="2"
        maxlength="4000"
        :disabled="sending"
        :aria-label="assetId ? '关于这条视频的问题' : '关于文件夹的问题'"
        :placeholder="assetId ? '这段讲了什么？' : '向文件夹提问…'"
        @keydown="keydown"
      ></textarea>
      <div>
        <label v-if="assetId"
          ><input type="checkbox" v-model="attachTime" />附上播放位置 ·
          {{ clock(position) }}</label
        >
        <button
          class="terminal-button action"
          :disabled="!ready || sending || loading || !question.trim()"
        >
          发送
        </button>
      </div>
    </form>
  </section>
</template>
