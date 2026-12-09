<script setup>
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import {
  user,
  initialized,
  sessionError,
  requireLogin,
  restore,
  logout,
} from "./services/account";
import RecentVideos from "./components/RecentVideos.vue";
import MoveVideo from "./components/MoveVideo.vue";
import LoginDialog from "./components/LoginDialog.vue";
import "./workspace.css";
import "./consumer.css";
const route = useRoute();
const error = ref("");
const publicPage = computed(
  () =>
    ["/", "/ingest", "/example", "/privacy"].includes(route.path) &&
    !route.query.cid,
);
const adminPage = computed(
  () => route.meta.legacy || route.path === "/operations",
);
onMounted(restore);
async function leave() {
  try {
    await logout();
  } catch {
    error.value = "退出失败，请重试";
  }
}
</script>
<template>
  <div class="terminal-shell consumer">
    <a href="#content" class="skip-link">跳到正文</a>
    <aside class="command-rail">
      <router-link to="/" class="brand-lockup"
        ><span class="brand-glyph" aria-hidden="true">M</span
        ><strong>MIND_ANALYST</strong></router-link
      >
      <nav aria-label="主导航" class="personal-nav">
        <router-link
          to="/"
          :class="{ selected: ['/', '/ingest'].includes(route.path) }"
          ><span aria-hidden="true">＋</span>开始分析</router-link
        >
        <router-link
          to="/collections"
          :class="{
            selected:
              route.path.startsWith('/collections') ||
              route.path === '/library',
          }"
          ><span aria-hidden="true">▦</span>我的资料</router-link
        >
        <router-link to="/queue" :class="{ selected: route.path === '/queue' }"
          ><span aria-hidden="true">≡</span>处理队列</router-link>
      </nav>
      <RecentVideos />
      <div class="personal-account">
        <router-link v-if="user?.admin" to="/operations">运营后台</router-link>
        <router-link to="/privacy">数据与隐私</router-link>
        <template v-if="user"
          ><router-link to="/account">{{ user.email }}</router-link
          ><button @click="leave">退出</button></template
        >
        <button v-else @click="requireLogin">登录 / 注册</button>
        <p v-if="error" role="alert">{{ error }}</p>
      </div>
    </aside>
    <main id="content" tabindex="-1" class="terminal-main">
      <div :class="route.meta.legacy ? 'archive-view' : 'studio-main'">
        <router-view
          :key="route.name === 'video-note' ? route.path : undefined"
          v-if="publicPage || (user && (!adminPage || user.admin))"
        />
        <section v-else class="gate">
          <h1>
            {{
              !initialized
                ? "正在读取账号…"
                : sessionError ||
                  (user ? "此页面需要运营权限" : "打开你的私人资料库")
            }}
          </h1>
          <p v-if="initialized && !user && !sessionError">
            登录后继续查看笔记、报告和对话。
          </p>
          <button v-if="sessionError" class="primary-button" @click="restore">
            重新连接
          </button>
          <button
            v-else-if="initialized && !user"
            class="primary-button"
            @click="requireLogin"
          >
            使用邮箱登录
          </button>
          <router-link v-else-if="user" to="/">回到首页</router-link>
        </section>
      </div>
    </main>
    <LoginDialog />
    <MoveVideo />
  </div>
</template>
