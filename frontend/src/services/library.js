import { ref, shallowRef } from "vue";
import { collections } from "./collections";

export const libraryRevision = ref(0);
export const movingVideo = shallowRef(null);
export function libraryChanged() {
  libraryRevision.value++;
}
export function videoLink(item) {
  const query = {};
  if (item.resume_second > 0) query.at = item.resume_second;
  return {
    name: "video-note",
    params: { cid: item.collection_id, aid: item.asset_id },
    query,
  };
}
export async function newFolder(name) {
  const { data } = await collections.post("/folders", { name });
  libraryChanged();
  return data;
}
