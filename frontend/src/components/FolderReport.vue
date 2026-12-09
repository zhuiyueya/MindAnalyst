<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { clock, collections, errorMessage } from "../services/collections";
import { libraryRevision, videoLink } from "../services/library";
import EvidenceText from "./EvidenceText.vue";

const props = defineProps({ folderId: { type: String, required: true } });
const router = useRouter();
const report = ref(null),
  error = ref(""),
  generating = ref(false);
const edition = computed(() =>
  report.value?.detail ? report.value : report.value?.previous,
);
const busy = ref(false);
let retryManual = false;
let closed = false,
  pendingRefresh = false,
  timer;

// Library keys this reader by folder. The server serializes synthesis for that folder.
function refresh() {
  return update(false);
}
async function update(manual) {
  if (closed) return;
  if (busy.value) {
    if (!manual) pendingRefresh = true;
    return;
  }
  busy.value = true;
  clearTimeout(timer);
  const path = "/folders/" + props.folderId + "/report";
  error.value = "";
  try {
    if (!manual) {
      const { data } = await collections.get(path);
      if (closed) return;
      report.value = data;
    }
    if (
      manual ||
      (report.value.status === "available" && !report.value.processing)
    ) {
      generating.value = true;
      const updated = await collections.post(path, null, {
        params: manual ? { force: true } : {},
      });
      if (!closed) report.value = updated.data;
    }
  } catch (e) {
    if (!closed) {
      retryManual = manual;
      error.value = errorMessage(e);
    }
  } finally {
    busy.value = false;
    generating.value = false;
    if (!closed) {
      if (pendingRefresh && !error.value) {
        pendingRefresh = false;
        refresh();
      } else if (report.value?.processing && !error.value) {
        timer = setTimeout(refresh, 10000);
      }
      pendingRefresh = false;
    }
  }
}
function cite(id) {
  const c = edition.value?.citations.find((c) => c.id === id);
  if (c) router.push(videoLink({ ...c, resume_second: c.seconds }));
}
watch(libraryRevision, refresh);
onMounted(() => {
  refresh();
  window.addEventListener("focus", refresh);
});
onBeforeUnmount(() => {
  closed = true;
  clearTimeout(timer);
  window.removeEventListener("focus", refresh);
});
</script>
<template>
  <section
    class="terminal-card paper folder-report"
    aria-label="文件夹综合报告"
  >
    <header>
      <div class="report-title-row">
        <h2>综合报告</h2>
        <button
          v-if="report && (edition || report.included)"
          class="terminal-button"
          :disabled="busy || !report.included"
          @click="update(true)"
        >
          {{ generating ? "正在生成…" : edition ? "重新生成" : "生成报告" }}
        </button>
      </div>
      <p v-if="report?.status === 'ready'" class="meta">
        已纳入 {{ report.included }} / {{ report.total }} 条视频
      </p>
      <p v-else-if="report?.previous" class="meta">当前显示上一版报告</p>
    </header>
    <p v-if="error" role="alert" class="alert">
      {{ error }} <button @click="update(retryManual)">重试</button>
    </p>
    <p v-else-if="generating" role="status">
      正在汇总 {{ report.included }} 条视频，完成后会自动显示。
    </p>
    <p v-else-if="!report" role="status">正在读取报告…</p>
    <p v-else-if="report.processing && report.status !== 'ready'" role="status">
      <template v-if="report.included"
        >已有 {{ report.included }} /
        {{ report.total }} 条视频可用于生成报告。</template
      >
      {{
        report.included
          ? "其余视频分析完成后会自动更新。"
          : "视频正在分析，笔记就绪后会自动生成报告。"
      }}
    </p>
    <p v-else-if="report.status === 'empty'">
      添加视频后，可在这里查看综合报告。
    </p>
    <p v-else-if="report.status === 'unavailable'">
      当前视频还没有可用于汇总的笔记，请查看视频的分析状态。
    </p>
    <template v-if="edition">
      <EvidenceText
        :text="edition.detail"
        :citations="edition.citations.map((c) => c.id)"
        @cite="cite"
      />
      <details v-if="edition.citations.length">
        <summary>查看原片引用（{{ edition.citations.length }}）</summary>
        <div class="citation-list">
          <button
            v-for="c in edition.citations"
            :key="c.id"
            @click="cite(c.id)"
          >
            {{ c.title }} · {{ clock(c.seconds) }}
          </button>
        </div>
      </details>
    </template>
  </section>
</template>
