import { handleExpired } from "./account";
import axios from "axios";

export const collections = axios.create({ baseURL: "/api/v1/collections", headers: { "X-Mind-Request": "1" } });
collections.interceptors.response.use(undefined, handleExpired);
const states = {
  queued: "排队中",
  running: "处理中",
  ready: "就绪",
  partial: "部分完成",
  failed: "失败",
  pending: "待生成",
  waiting: "等待材料",
};
export const statusLabel = (value) => states[value] || value;
export const clock = (seconds) =>
  Math.floor(seconds / 60) +
  ":" +
  String(Math.floor(seconds % 60)).padStart(2, "0");
export const cover = (cid, aid) =>
  "/api/v1/collections/" + cid + "/videos/" + aid + "/preview.jpg";
export const kindLabel = (kind) => (kind === "author" ? "作者" : "主题");
export function errorMessage(error) {
  const detail = error.response?.data?.detail;
  return Array.isArray(detail)
    ? detail.map((item) => item.msg).join("；")
    : detail || error.message;
}

export function authorMid(link) {
  try {
    const url = new URL(link);
    if (
      !["http:", "https:"].includes(url.protocol) ||
      url.hostname !== "space.bilibili.com"
    )
      return null;
    return (
      /^\/(\d+)(?:\/upload\/video|\/video)?\/?$/.exec(url.pathname)?.[1] || null
    );
  } catch {
    return null;
  }
}
