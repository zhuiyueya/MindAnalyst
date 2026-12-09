import { createRouter, createWebHistory } from "vue-router";
import Dashboard from "../views/Dashboard.vue";
const legacy = { legacy: true };
const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      component: () => import("../views/CollectionImport.vue"),
    },
    {
      path: "/collections",
      alias: "/library",
      component: () => import("../views/Library.vue"),
    },
    { path: "/queue", component: () => import("../views/ImportQueue.vue") },
    { path: "/operations", component: () => import("../views/Operations.vue") },
    { path: "/account", component: () => import("../views/Account.vue") },
    { path: "/privacy", component: () => import("../views/Privacy.vue") },
    { path: "/example", component: () => import("../views/Example.vue") },
    { path: "/reports", component: Dashboard, props: { mode: "report" } },
    { path: "/chat", component: Dashboard, props: { mode: "chat" } },
    {
      path: "/ingest",
      component: () => import("../views/CollectionImport.vue"),
    },
    {
      path: "/collections/:cid/videos/:aid",
      name: "video-note",
      component: () => import("../views/VideoNote.vue"),
    },
    {
      path: "/collections/:cid",
      component: () => import("../views/Collections.vue"),
    },
    { path: "/authors", component: Dashboard, props: { mode: "authors" } },
    {
      path: "/archive/authors",
      component: () => import("../views/AuthorList.vue"),
      meta: legacy,
    },
    {
      path: "/authors/:id",
      component: () => import("../views/AuthorDetail.vue"),
      meta: legacy,
    },
    {
      path: "/videos/:id",
      component: () => import("../views/VideoDetail.vue"),
      meta: legacy,
    },
    {
      path: "/archive/ingest",
      component: () => import("../components/IngestPanel.vue"),
      meta: legacy,
    },
    {
      path: "/archive/chat",
      component: () => import("../components/ChatPanel.vue"),
      meta: legacy,
    },
    {
      path: "/llm-calls",
      component: () => import("../views/LlmCalls.vue"),
      meta: legacy,
    },
  ],
  scrollBehavior(to, from, saved) {
    if (saved) return saved;
    if (
      to.path !== from.path ||
      to.query.tab !== from.query.tab ||
      to.query.video !== from.query.video
    )
      return { top: 0 };
  },
});

// Bookmarks created by the earlier combined collection/video reader.
router.beforeEach((to) => {
  if (
    !to.params.cid ||
    to.name === "video-note" ||
    typeof to.query.video !== "string"
  )
    return;
  const { video, tab, at, ...query } = to.query;
  if (["report", "sources", "chat"].includes(tab))
    return { path: to.path, query: { ...query, tab }, replace: true };
  return {
    name: "video-note",
    params: { cid: to.params.cid, aid: video },
    query: at != null ? { at } : {},
    replace: true,
  };
});
export default router;
