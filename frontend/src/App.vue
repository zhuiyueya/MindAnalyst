<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import "./workspace.css";

const route = useRoute();
const { t, locale } = useI18n();
const currentTime = ref(new Date().toLocaleTimeString());
let timer;
onMounted(() => {
  timer = window.setInterval(() => {
    currentTime.value = new Date().toLocaleTimeString();
  }, 1000);
});
onBeforeUnmount(() => window.clearInterval(timer));

const navItems = computed(() => [
  { path: "/", label: t("dashboard.operationModules"), icon: "■" },
  { path: "/collections", label: t("nav.collections"), icon: "◈" },
  { path: "/ingest", label: t("nav.importMaterials"), icon: "📥" },
  { path: "/reports", label: t("nav.reports"), icon: "▤" },
  { path: "/chat", label: t("nav.collectionChat"), icon: "💬" },
  { path: "/llm-calls", label: t("nav.llmLogs"), icon: "⚡" },
]);
const activePath = computed(() => {
  if (route.params.cid) {
    if (route.query.tab === "report") return "/reports";
    if (route.query.tab === "chat") return "/chat";
    return "/collections";
  }
  return route.path === "/authors" ? "/collections" : route.path;
});
function setLocale(value) {
  locale.value = value;
  localStorage.setItem("lang", value);
}
</script>

<template>
  <div class="terminal-shell min-h-screen bg-background text-text-primary font-mono">
    <aside class="command-rail bg-surface border-border flex flex-col">
      <router-link to="/" class="rail-brand block p-6 border-b border-border">
        <span class="text-xl font-bold font-sans text-primary tracking-tighter">MIND_ANALYST</span>
        <span class="block text-xs text-text-secondary mt-1">v2.0.0-beta</span>
      </router-link>
      <nav aria-label="主导航" class="rail-nav flex-1 py-6 px-4 space-y-2">
        <router-link v-for="item in navItems" :key="item.path"
          :to="item.path === '/ingest' && route.params.cid ? { path: item.path, query: { cid: route.params.cid } } : item.path"
          :class="{ selected: activePath === item.path }"
          :aria-current="activePath === item.path ? 'page' : undefined">
          <span aria-hidden="true">{{ item.icon }}</span>{{ item.label }}
        </router-link>
      </nav>
      <div class="rail-footer p-6 border-t border-border text-xs text-text-secondary">
        <div class="flex justify-between"><span>{{ t('app.sysTime') }}</span><time class="text-primary">{{ currentTime }}</time></div>
        <details class="mt-4">
          <summary class="cursor-pointer">历史工具</summary>
          <div class="grid gap-2 pt-3">
            <router-link to="/archive/authors">历史作者库</router-link>
            <router-link to="/archive/ingest">旧版采集</router-link>
            <router-link to="/archive/chat">旧版问答</router-link>
          </div>
        </details>
        <div v-if="route.meta.legacy" class="flex gap-2 mt-4 pt-4 border-t border-border">
          <button v-for="lang in ['zh-CN', 'en-US']" :key="lang"
            class="px-2 py-1 border text-xs" :aria-pressed="locale === lang"
            :class="locale === lang ? 'bg-primary border-primary text-black' : 'border-border'"
            @click="setLocale(lang)">{{ lang === 'zh-CN' ? 'CN' : 'EN' }}</button>
        </div>
      </div>
    </aside>
    <main class="terminal-main">
      <div :class="route.meta.legacy ? 'archive-view' : 'studio-main'">
        <router-view />
      </div>
    </main>
  </div>
</template>
