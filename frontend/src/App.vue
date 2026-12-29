<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { toasts } from './toast'
import { initTheme } from './themes'
import CommandPalette from './components/CommandPalette.vue'

const paletteOpen = ref(false)

function onKey(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    paletteOpen.value = !paletteOpen.value
  }
}
function openPalette() {
  paletteOpen.value = true
}

onMounted(() => {
  initTheme()
  window.addEventListener('keydown', onKey)
  window.addEventListener('cadforge-open-palette', openPalette)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('cadforge-open-palette', openPalette)
})
</script>

<template>
  <div class="bg-aurora" aria-hidden="true"><i /><i /><i /></div>
  <div class="bg-noise" aria-hidden="true" />
  <div class="app-root">
    <router-view v-slot="{ Component }">
      <transition name="page" mode="out-in">
        <component :is="Component" />
      </transition>
    </router-view>
  </div>
  <CommandPalette v-if="paletteOpen" @close="paletteOpen = false" />
  <div class="toast-wrap">
    <transition-group name="toast">
      <div v-for="t in toasts" :key="t.id" class="toast" :class="'toast-' + t.type">{{ t.text }}</div>
    </transition-group>
  </div>
</template>

<style scoped>
.app-root { position: relative; z-index: 2; height: 100%; }
.toast-wrap {
  position: fixed;
  top: calc(18px + env(safe-area-inset-top));
  left: 50%;
  transform: translateX(-50%);
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  pointer-events: none;
}
.toast {
  padding: 10px 18px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 550;
  background: rgba(20, 28, 50, 0.94);
  border: 1px solid rgba(148, 163, 184, 0.28);
  color: #eef2fb;
  backdrop-filter: blur(10px);
  box-shadow: 0 12px 34px rgba(0, 0, 0, 0.5);
  max-width: 86vw;
  text-align: center;
}
.toast-error { background: rgba(220, 38, 38, 0.94); border-color: rgba(248, 113, 113, 0.6); color: #fff; }
.toast-ok { background: rgba(5, 150, 105, 0.94); border-color: rgba(52, 211, 153, 0.6); color: #fff; }
.toast-enter-active, .toast-leave-active { transition: all 0.22s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateY(-8px); }
</style>
