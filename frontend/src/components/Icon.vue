<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ name: string; size?: number | string }>(), { size: 18 })

const PATHS: Record<string, string> = {
  box: 'M21 8l-9-5-9 5 9 5 9-5zm0 0v8l-9 5-9-5V8m9 5v8',
  layers: 'M12 3l9 5-9 5-9-5 9-5zm-9 9l9 5 9-5M3 17l9 5 9-5',
  gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zm7.4-3a7.4 7.4 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7.5 7.5 0 00-2-1.2L14.6 3h-4l-.4 2.6a7.5 7.5 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5a7.4 7.4 0 000 2.4l-2 1.5 2 3.4 2.3-.9a7.5 7.5 0 002 1.2l.4 2.6h4l.4-2.6a7.5 7.5 0 002-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z',
  wrench: 'M14.7 6.3a4 4 0 00-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 005.4-5.4l-2.6 2.6-2.4-.6-.6-2.4 2.6-2.6z',
  cube: 'M12 2l8 4.5v9L12 20l-8-4.5v-9L12 2zm0 0v18m8-13.5L12 11 4 6.5',
  plus: 'M12 5v14M5 12h14',
  trash: 'M4 7h16M9 7V4h6v3m-8 0l1 13h8l1-13M10 11v6m4-6v6',
  edit: 'M4 20h4L19 9l-4-4L4 16v4zm9-13l4 4',
  download: 'M12 4v11m0 0l-4-4m4 4l4-4M4 20h16',
  eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zm10 3a3 3 0 100-6 3 3 0 000 6z',
  reset: 'M4 12a8 8 0 108-8 8 8 0 00-6.3 3.1M4 4v4h4',
  grid: 'M4 4h16v16H4zM4 10h16M4 15h16M10 4v16M15 4v16',
  edges: 'M4 4h16v16H4zM4 4l16 16M20 4L4 20',
  rotate: 'M21 12a9 9 0 11-3-6.7M21 4v5h-5',
  fullscreen: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  shrink: 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5',
  doc: 'M6 3h9l4 4v14H6V3zm9 0v4h4M9 12h7M9 16h7',
  code: 'M8 8l-4 4 4 4m8-8l4 4-4 4m-3-11l-2 14',
  history: 'M3 12a9 9 0 109-9 9 9 0 00-7.5 4M3 4v3.5h3.5M12 7v5l3.5 2',
  chat: 'M4 5h16v11H9l-5 4V5z',
  back: 'M15 5l-7 7 7 7',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  close: 'M6 6l12 12M18 6L6 18',
  send: 'M4 12l16-8-6 16-3.5-6.5L4 12z',
  logout: 'M10 4H5v16h5M15 8l4 4-4 4m4-4H9',
  template: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  folder: 'M3 6h7l2 2h9v11H3V6z',
  info: 'M12 8h.01M11 12h1v5h1M12 21a9 9 0 100-18 9 9 0 000 18z',
  warn: 'M12 3l10 18H2L12 3zm0 7v5m0 3h.01',
  refresh: 'M20 12a8 8 0 10-8 8M20 5v5h-5',
  chevron: 'M9 6l6 6-6 6',
  down: 'M6 9l6 6 6-6',
  globe: 'M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3c2.5 2.4 3.8 5.4 3.8 9s-1.3 6.6-3.8 9c-2.5-2.4-3.8-5.4-3.8-9S9.5 5.4 12 3z',
  upload: 'M12 16V5m0 0l-4 4m4-4l4 4M4 20h16',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  ruler: 'M3 17L17 3l4 4L7 21l-4-4zm4-4l2 2m2-6l2 2m2-6l2 2',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zm-8 8a8 8 0 0116 0',
  lock: 'M6 11h12v9H6zM8 11V8a4 4 0 018 0v3',
  play: 'M7 5l12 7-12 7V5z',
  save: 'M5 4h11l3 3v13H5V4zm3 0v5h8V4M8 20v-6h8v6',
  image: 'M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M9 9.5h.01',
  zoom: 'M11 19a8 8 0 100-16 8 8 0 000 16zm10 2l-4.5-4.5M8 11h6M11 8v6',
  home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  // v1.1 新增
  share: 'M18 8a3 3 0 100-6 3 3 0 000 6zM6 15a3 3 0 100-6 3 3 0 000 6zm12 0a3 3 0 100 6 3 3 0 000-6zM8.6 10.5l6.8-4M8.6 13.5l6.8 4',
  sliders: 'M4 6h9m4 0h3M4 12h3m4 0h9M4 18h11m4 0h1M15 4v4M9 10v4M17 16v4',
  flask: 'M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3M7.5 15h9',
  compare: 'M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7',
  qr: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z',
  link: 'M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1',
  clock: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  package: 'M3 7l9-4 9 4v10l-9 4-9-4V7zm0 0l9 4 9-4M12 11v10',
  key: 'M21 3l-3 3m-9.5 9.5L21 6m-12.5 9.5a4.5 4.5 0 11-6.4-6.4 4.5 4.5 0 016.4 6.4z',
  palette: 'M12 21a9 9 0 110-18c5 0 9 3.5 9 8 0 2.5-2 4-4 4h-2a2 2 0 00-2 2c0 1 .5 1.5.5 2.5S13 21 12 21zM7.5 10.5h.01M10.5 7.5h.01M14.5 7.5h.01M17.5 10.5h.01',
  target: 'M12 21a9 9 0 100-18 9 9 0 000 18zm0-5a4 4 0 100-8 4 4 0 000 8zm0-2.5v-.01',
  cubeview: 'M12 2l9 5v10l-9 5-9-5V7l9-5zm0 0v20M3 7l9 5 9-5',
  sparkle: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16z',
  stop: 'M6 6h12v12H6z',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4V8zm8 8a3.5 3.5 0 100-7 3.5 3.5 0 000 7z',
  bolt: 'M13 2L4 14h6l-1 8 9-12h-6l1-8z',
  activity: 'M3 12h4l3-8 4 16 3-8h4',
  file: 'M6 3h9l4 4v14H6V3zm9 0v4h4M9 12h7M9 16h5',
  table: 'M4 5h16v14H4zM4 10h16M4 15h16M10 5v14',
  archive: 'M3 4h18v4H3zM5 8v12h14V8M10 12h4',
  dot: 'M12 12h.01',
}
const d = computed(() => PATHS[props.name] || PATHS.info)
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path :d="d" />
  </svg>
</template>
