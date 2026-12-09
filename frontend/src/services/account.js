import axios from "axios";
import { ref, shallowRef } from "vue";

export const user = shallowRef(null);
export const initialized = ref(false);
export const loginOpen = ref(false);
export const sessionError = ref("");
export const accountApi = axios.create({
  baseURL: "/api/v1",
  headers: { "X-Mind-Request": "1" },
});
let pending;
let checking;
const updates =
  typeof BroadcastChannel === "function"
    ? new BroadcastChannel("mind-account")
    : null;
if (updates) updates.onmessage = () => location.reload();

export async function restore() {
  if (checking) return checking;
  checking = accountApi
    .get("/account/me")
    .then(({ data }) => {
      user.value = data;
      sessionError.value = "";
    })
    .catch(() => {
      sessionError.value = "暂时无法连接账号服务";
    })
    .finally(() => {
      initialized.value = true;
      checking = null;
    });
  return checking;
}

export function requireLogin() {
  if (user.value) return Promise.resolve(true);
  if (!pending) {
    let resolve;
    const promise = new Promise((done) => {
      resolve = done;
    });
    pending = { promise, resolve };
  }
  loginOpen.value = true;
  return pending.promise;
}

export function finishLogin(account = null) {
  if (account) {
    user.value = account;
    updates?.postMessage("changed");
  }
  loginOpen.value = false;
  pending?.resolve(Boolean(account));
  pending = null;
}

export async function logout() {
  await accountApi.post("/account/logout");
  user.value = null;
  for (const key of Object.keys(sessionStorage)) {
    if (key.startsWith("mind-draft:")) sessionStorage.removeItem(key);
  }
  updates?.postMessage("changed");
  location.replace("/");
}

export function handleExpired(error) {
  if (error.response?.status === 401) {
    user.value = null;
    requireLogin();
  }
  return Promise.reject(error);
}
accountApi.interceptors.response.use(undefined, handleExpired);
