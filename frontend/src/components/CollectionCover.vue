<script setup>
import { ref, watch } from "vue";
import { cover } from "../services/collections";
const props = defineProps({ cid: String, asset: String });
const failed = ref(false);
watch(
  () => [props.cid, props.asset],
  () => {
    failed.value = false;
  },
);
</script>
<template>
  <div class="cover">
    <img
      v-if="asset && !failed"
      :src="cover(cid, asset)"
      loading="lazy"
      alt=""
      @error="failed = true"
    />
    <span v-else class="cover-empty">{{
      asset ? "原片预览暂不可用" : "暂无视频"
    }}</span>
    <slot />
  </div>
</template>
