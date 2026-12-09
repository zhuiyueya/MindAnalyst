<script setup>
import { ref } from "vue";
const player = ref(null);
const notes = [
  {
    time: 0,
    text: "两只指针以相同速度转动。左侧模拟较短的曝光时间，指针边缘清楚。",
  },
  {
    time: 6,
    text: "观察右侧青色指针。较长曝光将一段运动叠在同一帧里，形成扇形拖影。",
  },
];
function seek(t) {
  player.value.currentTime = t;
  player.value.pause();
}
</script>
<template>
  <article class="reader-example">
    <router-link to="/" class="crumb">‹ 开始分析</router-link>
    <header class="page-title">
      <div>
        <p>公开示例 · 自制演示</p>
        <h1>快门如何改变运动模糊？</h1>
      </div>
    </header>
    <div class="reader-grid">
      <div>
        <video
          ref="player"
          controls
          playsinline
          src="/sample/shutter.mp4"
          poster="/sample/shutter.jpg"
        ></video>
        <section class="paper">
          <h2>视频摘要</h2>
          <p>
            同样的转速下，曝光时间越长，每一帧记录的运动轨迹越长。两枚指针并列演示了这种差异。
          </p>
        </section>
      </div>
      <section class="paper">
        <h2>画面笔记</h2>
        <div class="timeline">
          <button v-for="n in notes" :key="n.time" @click="seek(n.time)">
            <span>00:0{{ n.time }} · 画面</span>{{ n.text }}
          </button>
        </div>
      </section>
    </div>
    <router-link to="/" class="primary-button">分析自己的视频 ↗</router-link>
  </article>
</template>
