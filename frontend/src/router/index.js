import { createRouter, createWebHistory } from "vue-router";
import Dashboard from "../views/Dashboard.vue";
const legacy = { legacy: true };
export default createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      component: Dashboard,
      props: { mode: "home" },
    },
    {
      path: "/collections",
      component: Dashboard,
      props: { mode: "library" },
    },
    { path: "/reports", component: Dashboard, props: { mode: "report" } },
    { path: "/chat", component: Dashboard, props: { mode: "chat" } },
    {
      path: "/ingest",
      component: () => import("../views/CollectionImport.vue"),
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
