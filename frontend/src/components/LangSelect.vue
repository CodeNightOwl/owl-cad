<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { LANGUAGES, currentLanguage, setLang, tr, type Lang } from '../i18n'
import Icon from './Icon.vue'

withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })

const open = ref(false)
const root = ref<HTMLElement | null>(null)
const cur = computed(() => currentLanguage())

function pick(code: Lang) {
  setLang(code)
  open.value = false
}
function onDocDown(e: MouseEvent) {
  if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') open.value = false
}
onMounted(() => {
  document.addEventListener('mousedown', onDocDown, true)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDocDown, true)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div ref="root" class="lang-select" :class="{ compact, open }">
    <button
      class="lang-trigger" type="button"
      :title="tr('界面语言', 'Language')"
      :aria-label="tr('界面语言', 'Language')"
      aria-haspopup="listbox"
      :aria-expanded="open"
      @click="open = !open"
    >
      <Icon name="globe" :size="15" class="ls-globe" />
      <span class="ls-label">{{ cur.native }}</span>
      <span class="ls-short">{{ cur.short }}</span>
      <Icon name="down" :size="12" class="ls-chev" :class="{ flip: open }" />
    </button>

    <transition name="ls-pop">
      <div v-if="open" class="ls-menu" role="listbox" :aria-label="tr('选择语言', 'Select language')">
        <div class="ls-head">
          <Icon name="globe" :size="13" />
          <span>{{ tr('语言', 'Language') }}</span>
        </div>
        <button
          v-for="l in LANGUAGES" :key="l.code"
          class="ls-item" :class="{ on: l.code === cur.code }"
          type="button" role="option" :aria-selected="l.code === cur.code"
          @click="pick(l.code)"
        >
          <span class="ls-badge">{{ l.short }}</span>
          <span class="ls-info">
            <b>{{ l.native }}</b>
            <em v-if="l.english !== l.native">{{ l.english }}</em>
          </span>
          <Icon v-if="l.code === cur.code" name="check" :size="15" class="ls-check" />
        </button>
      </div>
    </transition>
  </div>
</template>

<style scoped>
.lang-select { position: relative; flex-shrink: 0; }
.lang-trigger {
  display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 10px 0 9px;
  border-radius: 10px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.07);
  color: var(--text-2); font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap;
  transition: border-color 0.15s, color 0.15s, background 0.15s, box-shadow 0.15s;
}
.lang-trigger:hover, .lang-select.open .lang-trigger {
  border-color: var(--brand-line); color: var(--text); background: rgba(148, 163, 184, 0.13);
}
.lang-select.open .lang-trigger { box-shadow: 0 0 0 3px var(--brand-soft); }
.ls-globe { color: var(--brand-2); flex-shrink: 0; }
.ls-label { line-height: 1; }
.ls-short { display: none; }
.ls-chev { opacity: 0.65; transition: transform 0.18s ease; flex-shrink: 0; }
.ls-chev.flip { transform: rotate(180deg); }
.lang-select.compact .lang-trigger { height: 30px; padding: 0 8px 0 8px; font-size: 12.5px; border-radius: 9px; }

.ls-menu {
  position: absolute; right: 0; top: calc(100% + 8px); z-index: 130; min-width: 214px; padding: 6px;
  display: flex; flex-direction: column; gap: 2px;
  border-radius: 14px; border: 1px solid var(--border-strong);
  background: linear-gradient(180deg, rgba(24, 34, 62, 0.98), rgba(12, 18, 34, 0.99));
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(129, 140, 248, 0.14), 0 1px 0 rgba(255, 255, 255, 0.06) inset;
  transform-origin: top right;
}
.ls-head {
  display: flex; align-items: center; gap: 6px; padding: 5px 8px 6px;
  font-size: 11.5px; font-weight: 650; color: var(--text-3); letter-spacing: 0.04em;
}
.ls-item {
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 7px 8px;
  border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text);
  cursor: pointer; text-align: left; transition: background 0.14s, border-color 0.14s;
}
.ls-item:hover { background: rgba(148, 163, 184, 0.11); }
.ls-item.on { background: var(--brand-soft); border-color: var(--brand-line); }
.ls-badge {
  width: 28px; height: 28px; border-radius: 8px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center;
  font-size: 11.5px; font-weight: 700; letter-spacing: 0.02em;
  color: var(--text-2); background: rgba(148, 163, 184, 0.12); border: 1px solid var(--border);
}
.ls-item.on .ls-badge { background: var(--grad); color: #fff; border-color: transparent; box-shadow: 0 3px 10px rgba(79, 108, 255, 0.35); }
.ls-info { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
.ls-info b { font-size: 13px; font-weight: 600; line-height: 1.25; }
.ls-info em { font-style: normal; font-size: 11px; color: var(--text-3); }
.ls-check { color: var(--brand-2); flex-shrink: 0; }

.ls-pop-enter-active, .ls-pop-leave-active { transition: opacity 0.14s ease, transform 0.14s ease; }
.ls-pop-enter-from, .ls-pop-leave-to { opacity: 0; transform: translateY(-4px) scale(0.98); }

@media (max-width: 720px) {
  .lang-trigger { height: 36px; gap: 4px; padding: 0 8px; }
  .ls-label { display: none; }
  .ls-short { display: inline; }
  .lang-select.compact .lang-trigger { height: 34px; }
  .ls-item { padding: 10px 8px; }
}
@media (max-width: 960px) {
  .lang-trigger .ls-label { max-width: 84px; overflow: hidden; text-overflow: ellipsis; }
}
</style>
