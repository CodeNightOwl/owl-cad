<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { downloadFile, fetchBlob, type SvgDownload } from '../api'
import { toast } from '../toast'
import Icon from './Icon.vue'
import { tr } from '../i18n'

const props = defineProps<{ title: string; subtitle?: string; url: string; width?: string; downloads?: SvgDownload[] }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const objUrl = ref('')
const loading = ref(true)
const err = ref('')
const zoom = ref(1)
const dl = ref('')

onMounted(async () => {
  try {
    const blob = await fetchBlob(props.url)
    objUrl.value = URL.createObjectURL(new Blob([blob], { type: 'image/svg+xml' }))
  } catch (e: any) {
    err.value = e?.message || tr('加载失败', 'Failed to load')
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  if (objUrl.value) URL.revokeObjectURL(objUrl.value)
})

function setZoom(z: number) {
  zoom.value = Math.min(8, Math.max(0.4, Math.round(z * 100) / 100))
}

async function doDownload(d: SvgDownload) {
  dl.value = d.label
  try {
    await downloadFile(d.url, d.filename)
  } catch (e: any) {
    toast(e?.message || tr('下载失败', 'Download failed'), 'error')
  } finally {
    dl.value = ''
  }
}
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @click.self="emit('close')">
      <div class="modal svg-modal" :style="{ width: props.width || '92vw', height: '92vh' }">
        <div class="modal-head">
          <Icon name="image" :size="18" />
          <h3>{{ title }}<span v-if="subtitle" class="sub">{{ subtitle }}</span></h3>
          <div class="zoom">
            <button class="btn btn-sm btn-icon" :title="tr('缩小', 'Zoom out')" @click="setZoom(zoom - 0.25)"><span style="font-size: 16px; line-height: 1">−</span></button>
            <span class="zval mono">{{ Math.round(zoom * 100) }}%</span>
            <button class="btn btn-sm btn-icon" :title="tr('放大', 'Zoom in')" @click="setZoom(zoom + 0.25)"><span style="font-size: 16px; line-height: 1">+</span></button>
            <button class="btn btn-sm" :title="tr('适应窗口', 'Fit to window')" @click="setZoom(1)">{{ tr('适应', 'Fit') }}</button>
          </div>
          <button v-for="d in downloads" :key="d.label" class="btn btn-sm" :class="{ 'btn-primary': d.primary }" :disabled="dl === d.label" @click="doDownload(d)">
            <Icon :name="dl === d.label ? 'refresh' : 'download'" :size="15" :class="{ spin: dl === d.label }" />{{ d.label }}
          </button>
          <button class="btn btn-sm btn-icon" :title="tr('关闭', 'Close')" @click="emit('close')"><Icon name="close" :size="17" /></button>
        </div>
        <div class="svg-body">
          <div v-if="loading" class="svg-state"><Icon name="refresh" :size="24" class="spin" />{{ tr('正在加载图形…', 'Loading graphic…') }}</div>
          <div v-else-if="err" class="svg-state err"><Icon name="warn" :size="20" />{{ err }}</div>
          <div v-else class="svg-scroll">
            <img :src="objUrl" :style="{ width: zoom * 100 + '%' }" alt="preview" draggable="false" />
          </div>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.svg-modal { max-width: 96vw; max-height: 96vh; }
/* 中等宽度（平板 / 窄窗口）时标题栏放不下则自动换行，避免下载按钮被裁掉 */
.svg-modal .modal-head { flex-wrap: wrap; row-gap: 8px; }
.svg-modal .modal-head h3 { min-width: 0; }
.sub { font-weight: 400; color: var(--text-3); font-size: 12.5px; margin-left: 8px; }
.zoom { display: flex; align-items: center; gap: 4px; margin-right: 4px; }
.zval { font-size: 12px; width: 44px; text-align: center; color: var(--text-2); }
.svg-body {
  flex: 1; min-height: 0; overflow: hidden; display: flex;
  background-color: #070b14;
  background-image: radial-gradient(rgba(148, 163, 184, 0.16) 1px, transparent 1px);
  background-size: 22px 22px;
}
.svg-scroll { flex: 1; overflow: auto; padding: 16px; display: flex; align-items: flex-start; justify-content: flex-start; }
.svg-scroll img { display: block; height: auto; margin: 0 auto; background: #fff; box-shadow: 0 16px 50px rgba(0, 0, 0, 0.6), 0 0 0 1px rgba(148, 163, 184, 0.2); border-radius: 6px; flex-shrink: 0; }
.svg-state { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: var(--text-2); }
.svg-state.err { color: var(--err); }

@media (max-width: 640px) {
  .svg-modal .modal-head { gap: 6px; padding: 10px 12px; padding-top: calc(10px + env(safe-area-inset-top)); }
  .svg-modal .modal-head h3 { flex: 1 1 calc(100% - 40px); min-width: 0; font-size: 14px; line-height: 1.4; }
  .sub { display: block; margin-left: 0; font-size: 12px; }
  .zoom { margin-right: auto; gap: 3px; }
  .zoom .btn { height: 36px; }
  .svg-modal .modal-head > .btn { height: 36px; min-height: 36px; }
  .svg-scroll { padding: 8px; }
}
</style>
