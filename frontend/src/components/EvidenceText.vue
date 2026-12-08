<script setup>
import { computed } from "vue";
import MarkdownIt from "markdown-it";
const props = defineProps({
  text: String,
  citations: { type: Array, default: () => [] },
});
const emit = defineEmits(["cite"]);
const md = new MarkdownIt({ html: false, linkify: false }).disable([
  "image",
  "link",
  "autolink",
]);
md.inline.ruler.before("text", "evidence", (state, silent) => {
  if (state.src[state.pos] !== "[") return false;
  const match = /^\[([0-9a-f]{16}(?:\s*[,，、]\s*[0-9a-f]{16})*)\]/.exec(
    state.src.slice(state.pos),
  );
  if (!match) return false;
  if (!silent) state.push("evidence", "", 0).content = match[1];
  state.pos += match[0].length;
  return true;
});
md.renderer.rules.evidence = (tokens, idx, options, env) =>
  tokens[idx].content
    .split(/\s*[,，、]\s*/)
    .map((id) => {
      const number = env.refs.indexOf(id) + 1;
      return number
        ? '<button type="button" class="inline-ref" data-ref="' +
            id +
            '" aria-label="查看引用 ' +
            number +
            '">' +
            number +
            "</button>"
        : "[" + id + "]";
    })
    .join("");
const html = computed(() =>
  md.render(props.text || "", { refs: props.citations }),
);
function follow(event) {
  const id = event.target.closest("[data-ref]")?.dataset.ref;
  if (props.citations.includes(id)) emit("cite", id);
}
</script>
<template><div class="reading" @click="follow" v-html="html"></div></template>
