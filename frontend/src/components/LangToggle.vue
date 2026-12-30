<script setup lang="ts">
import { lang, toggleLang } from '../i18n'

defineProps<{ compact?: boolean }>()
</script>

<template>
  <button
    class="lang-toggle" :class="{ compact }" type="button"
    :title="lang === 'zh' ? 'Switch to English' : '切换到中文'"
    :aria-label="lang === 'zh' ? 'Switch to English' : '切换到中文'"
    @click="toggleLang"
  >
    <span :class="{ on: lang === 'zh' }">中</span><i>/</i><span :class="{ on: lang === 'en' }">EN</span>
  </button>
</template>

<style scoped>
.lang-toggle {
  display: inline-flex; align-items: center; gap: 2px; height: 30px; padding: 0 8px; flex-shrink: 0;
  border-radius: 9px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.07);
  color: var(--text-3); font-size: 11.5px; font-weight: 650; cursor: pointer; white-space: nowrap;
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}
.lang-toggle:hover { border-color: var(--brand-line); color: var(--text); background: rgba(148, 163, 184, 0.13); }
.lang-toggle span { padding: 1px 4px; border-radius: 5px; transition: background 0.15s, color 0.15s; }
.lang-toggle span.on { background: var(--brand-soft); color: #cdd5ff; }
.lang-toggle i { font-style: normal; opacity: 0.5; }
.lang-toggle.compact { height: 28px; padding: 0 6px; }
</style>
