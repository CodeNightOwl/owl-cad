<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, ApiError, fmtTime, type BranchItem, type CommentItem, type SnapshotItem } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()

type SubTab = 'branches' | 'snapshots' | 'comments'
const sub = ref<SubTab>('branches')
const loading = ref(false)
const error = ref('')
const busy = ref('')

// ── 分支 ──
const branches = ref<BranchItem[]>([])
const currentLines = ref(0)
const newBranchName = ref('')
const newBranchNote = ref('')
const commitNotes = ref<Record<number, string>>({})
const mergeStrategy = ref<'auto' | 'ours' | 'theirs'>('auto')
const mergeNote = ref('')
interface ConflictItem { base_start?: number; base_end?: number; ours?: string[] | string; theirs?: string[] | string; base?: string[] | string; [k: string]: any }
const conflict = ref<{ branchId: number; branchName: string; items: ConflictItem[] } | null>(null)

async function loadBranches() {
  const r = await api.get<{ branches: BranchItem[]; current_code_lines: number }>(`/api/projects/${ctx.pid.value}/branches`)
  branches.value = r.branches || []
  currentLines.value = r.current_code_lines ?? 0
}

async function createBranch() {
  const name = newBranchName.value.trim()
  if (!name) {
    toast('请填写分支名称', 'info')
    return
  }
  busy.value = 'new-branch'
  try {
    const r = await api.post<{ ok: boolean; branch: BranchItem; branches: BranchItem[] }>(`/api/projects/${ctx.pid.value}/branches`, {
      name,
      note: newBranchNote.value.trim(),
    })
    branches.value = r.branches || branches.value
    newBranchName.value = ''
    newBranchNote.value = ''
    toast(`已创建分支「${r.branch.name}」`, 'ok')
  } catch (e) {
    toast(errText(e, '创建分支失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function removeBranch(b: BranchItem) {
  if (!window.confirm(`删除分支「${b.name}」？`)) return
  busy.value = `del-b:${b.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/branches/${b.id}`)
    toast('分支已删除', 'ok')
    if (conflict.value?.branchId === b.id) conflict.value = null
    await loadBranches()
  } catch (e) {
    toast(errText(e, '删除失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

function noteOf(b: BranchItem) {
  return (commitNotes.value[b.id] ?? '').trim()
}

async function previewCommit(b: BranchItem) {
  busy.value = `pc:${b.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/branches/${b.id}/commit`, {
      note: noteOf(b),
      preview: true,
    })
    ctx.preview({
      preview: r.preview,
      code: r.code,
      source: 'branch',
      title: `分支「${b.name}」提交预览`,
      note: `分支提交：${b.name}${noteOf(b) ? ' — ' + noteOf(b) : ''}`,
      canApply: false,
    })
  } catch (e) {
    toast(errText(e, '分支构建失败'), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function commitBranch(b: BranchItem) {
  busy.value = `cm:${b.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/branches/${b.id}/commit`, {
      note: noteOf(b),
      preview: false,
    })
    if (r.changed === false) {
      toast(r.reply || '分支没有变化', 'info')
    } else {
      toast(r.reply || `已提交到分支「${b.name}」`, 'ok')
      commitNotes.value[b.id] = ''
    }
    await loadBranches()
  } catch (e) {
    toast(errText(e, '提交失败'), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function checkoutBranch(b: BranchItem) {
  if (b.is_default) {
    toast('已在主分支', 'info')
    return
  }
  if (!window.confirm(`将分支「${b.name}」的代码检出一份新版本到主项目？`)) return
  busy.value = `co:${b.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/branches/${b.id}/checkout`, {})
    if (r.changed === false) {
      toast(r.reply || '分支与主代码一致，无需检出', 'info')
    } else {
      toast(r.reply || '已检出分支', 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, '检出失败'), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

function conflictLines(x: unknown): string[] {
  if (Array.isArray(x)) return x.map((s) => String(s))
  if (typeof x === 'string') return x.split('\n')
  return []
}

async function doMerge(b: BranchItem, strategy: 'auto' | 'ours' | 'theirs') {
  busy.value = `mg:${b.id}`
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/branches/${b.id}/merge`, {
      strategy,
      note: mergeNote.value.trim(),
    })
    conflict.value = null
    if (r.changed === false) {
      toast(r.reply || '合并没有产生变化', 'info')
    } else {
      toast(r.reply || '合并成功', 'ok')
      mergeNote.value = ''
      ctx.applied(r)
      await loadBranches()
    }
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      const data = (e.data || {}) as any
      const items: ConflictItem[] = Array.isArray(data.conflicts) ? data.conflicts : []
      conflict.value = { branchId: b.id, branchName: b.name, items }
      toast(e.message || '合并存在冲突，请选择保留当前版本或分支版本', 'error', 5000)
    } else {
      toast(errText(e, '合并失败'), 'error', 6000)
    }
  } finally {
    busy.value = ''
  }
}

async function resolveMerge(strategy: 'ours' | 'theirs') {
  const c = conflict.value
  if (!c) return
  const b = branches.value.find((x) => x.id === c.branchId)
  if (!b) return
  await doMerge(b, strategy)
}

// ── 快照 ──
const snapshots = ref<SnapshotItem[]>([])
const newSnapName = ref('')
const newSnapNote = ref('')

async function loadSnapshots() {
  const r = await api.get<{ snapshots: SnapshotItem[] }>(`/api/projects/${ctx.pid.value}/snapshots`)
  snapshots.value = r.snapshots || []
}

async function createSnapshot() {
  const name = newSnapName.value.trim()
  if (!name) {
    toast('请填写快照名称', 'info')
    return
  }
  busy.value = 'new-snap'
  try {
    const r = await api.post<{ ok: boolean; snapshot: SnapshotItem; snapshots: SnapshotItem[] }>(
      `/api/projects/${ctx.pid.value}/snapshots`,
      { name, note: newSnapNote.value.trim(), version: ctx.version.value || null },
    )
    snapshots.value = r.snapshots || snapshots.value
    newSnapName.value = ''
    newSnapNote.value = ''
    toast(`已保存快照「${r.snapshot.name}」`, 'ok')
  } catch (e) {
    toast(errText(e, '保存快照失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function restoreSnapshot(s: SnapshotItem) {
  if (!window.confirm(`将快照「${s.name}」恢复为新版本？（不会删除当前版本历史）`)) return
  busy.value = `rs:${s.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/snapshots/${s.id}/restore`, {})
    toast(r.reply || '已恢复快照', 'ok')
    ctx.applied(r)
  } catch (e) {
    toast(errText(e, '恢复失败'), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function removeSnapshot(s: SnapshotItem) {
  if (!window.confirm(`删除快照「${s.name}」？`)) return
  busy.value = `ds:${s.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/snapshots/${s.id}`)
    toast('快照已删除', 'ok')
    await loadSnapshots()
  } catch (e) {
    toast(errText(e, '删除失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

// ── 评论 ──
const comments = ref<CommentItem[]>([])
const newComment = ref('')
const newCommentLine = ref('')

async function loadComments() {
  const r = await api.get<{ comments: CommentItem[] }>(
    `/api/projects/${ctx.pid.value}/comments?version=${ctx.version.value}`,
  )
  comments.value = r.comments || []
}

async function addComment() {
  const body = newComment.value.trim()
  if (!body) {
    toast('请填写评论内容', 'info')
    return
  }
  busy.value = 'new-comment'
  try {
    const lineRaw = newCommentLine.value.trim()
    const line = lineRaw === '' ? null : Number(lineRaw)
    await api.post(`/api/projects/${ctx.pid.value}/comments`, {
      body,
      version: ctx.version.value,
      line: line != null && Number.isFinite(line) ? Math.round(line) : null,
    })
    newComment.value = ''
    newCommentLine.value = ''
    toast('评论已添加', 'ok')
    await loadComments()
  } catch (e) {
    toast(errText(e, '添加评论失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function toggleComment(c: CommentItem) {
  busy.value = `tc:${c.id}`
  try {
    const r = await api.patch<{ ok: boolean; comment: CommentItem }>(`/api/projects/${ctx.pid.value}/comments/${c.id}`, {
      resolved: !c.resolved,
    })
    const idx = comments.value.findIndex((x) => x.id === c.id)
    if (idx >= 0) comments.value[idx] = r.comment
  } catch (e) {
    toast(errText(e, '更新评论失败'), 'error')
  } finally {
    busy.value = ''
  }
}

async function removeComment(c: CommentItem) {
  if (!window.confirm('删除这条评论？')) return
  busy.value = `dc:${c.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/comments/${c.id}`)
    comments.value = comments.value.filter((x) => x.id !== c.id)
  } catch (e) {
    toast(errText(e, '删除失败'), 'error')
  } finally {
    busy.value = ''
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    await Promise.all([loadBranches(), loadSnapshots(), loadComments()])
  } catch (e) {
    error.value = errText(e, '加载协作数据失败')
  } finally {
    loading.value = false
  }
}
watch(ctx.version, load)
watch(ctx.pid, () => {
  conflict.value = null
  load()
})
onMounted(load)

const conflictBranch = computed(() => conflict.value && conflict.value.branchName)
const defaultBranch = computed(() => branches.value.find((b) => b.is_default))
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-tabs">
        <button class="btn btn-sm" :class="{ active: sub === 'branches' }" @click="sub = 'branches'">
          <Icon name="share" :size="14" /> 分支（{{ branches.length }}）
        </button>
        <button class="btn btn-sm" :class="{ active: sub === 'snapshots' }" @click="sub = 'snapshots'">
          <Icon name="save" :size="14" /> 快照（{{ snapshots.length }}）
        </button>
        <button class="btn btn-sm" :class="{ active: sub === 'comments' }" @click="sub = 'comments'">
          <Icon name="chat" :size="14" /> 评论（{{ comments.length }}）
        </button>
      </div>
      <span class="grow" />
      <button class="btn btn-sm" :disabled="loading" @click="load"><Icon name="refresh" :size="14" /> 刷新</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !branches.length && !snapshots.length && !comments.length" class="st-empty"><span class="spin" /> 加载中…</div>

    <!-- 分支 -->
    <template v-if="sub === 'branches'">
      <div class="st-card" style="margin-top: 10px">
        <b>新建分支</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field">
            <span>分支名</span>
            <input class="input st-input-sm" v-model="newBranchName" placeholder="例如：尝试圆角方案" @keyup.enter="createBranch" />
          </label>
          <label class="st-field wide">
            <span>说明（可选）</span>
            <input class="input st-input-sm" v-model="newBranchNote" placeholder="这个分支要做什么" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-branch'" @click="createBranch">
            <Icon name="plus" :size="14" /> 创建
          </button>
        </div>
        <div class="st-note">从当前版本 v{{ ctx.version.value }} 创建（{{ currentLines }} 行）；分支上的提交不会影响主代码，确认后可合并或检出。</div>
      </div>

      <div v-if="conflict" class="st-card" style="margin-top: 10px; border-color: var(--err, #e55)">
        <div class="st-row">
          <b style="color: var(--err, #e55)">分支「{{ conflictBranch }}」合并冲突（{{ conflict.items.length }} 处）</b>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="!!busy" @click="resolveMerge('ours')">保留当前版本（ours）</button>
          <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="resolveMerge('theirs')">采用分支版本（theirs）</button>
          <button class="btn btn-sm btn-ghost" @click="conflict = null">关闭</button>
        </div>
        <div class="st-note">自动合并无法同时保留两边修改，请选择整段采用当前主代码或分支代码。也可以先对照下面内容手动修改后再合并。</div>
        <div v-for="(c, i) in conflict.items" :key="i" style="margin-top: 8px">
          <div class="st-mono dim">第 {{ c.base_start ?? '?' }}–{{ c.base_end ?? '?' }} 行</div>
          <div class="diff" style="margin-top: 4px">
            <div v-for="(l, j) in conflictLines(c.ours)" :key="'o' + j" class="d-del">- {{ l }}</div>
            <div v-for="(l, j) in conflictLines(c.theirs)" :key="'t' + j" class="d-add">+ {{ l }}</div>
          </div>
        </div>
      </div>

      <div v-if="!branches.length && !loading" class="st-empty">暂无分支</div>
      <div v-for="b in branches" :key="b.id" class="st-card" :class="{ active: b.is_default }" style="margin-top: 8px">
        <div class="st-row">
          <b>{{ b.name }}</b>
          <span v-if="b.is_default" class="st-pill brand">主分支</span>
          <span v-if="b.merged_into" class="st-pill ok">已合并</span>
          <span class="st-pill">{{ b.lines ?? 0 }} 行</span>
          <span class="dim">基于 v{{ b.base_version }} · {{ fmtTime(b.updated_at) }}</span>
          <span class="grow" />
          <button v-if="!b.is_default" class="btn btn-sm" :disabled="busy === `co:${b.id}`" @click="checkoutBranch(b)">
            <Icon name="download" :size="14" /> 检出
          </button>
          <button v-if="!b.is_default" class="btn btn-sm btn-ghost btn-icon" title="删除分支" :disabled="busy === `del-b:${b.id}`" @click="removeBranch(b)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div v-if="b.note" class="st-note">{{ b.note }}</div>
        <div v-if="!b.is_default" class="st-row st-form" style="margin-top: 8px">
          <label class="st-field wide">
            <span>提交说明</span>
            <input class="input st-input-sm" v-model="commitNotes[b.id]" placeholder="这次改了什么（可选）" />
          </label>
          <button class="btn btn-sm" :disabled="busy === `pc:${b.id}`" @click="previewCommit(b)">
            <Icon name="eye" :size="14" /> 预览提交
          </button>
          <button class="btn btn-sm btn-primary" :disabled="busy === `cm:${b.id}`" @click="commitBranch(b)">
            <Icon name="check" :size="14" /> 提交到分支
          </button>
        </div>
        <div v-if="!b.is_default" class="st-row st-form" style="margin-top: 8px">
          <label class="st-field">
            <span>合并策略</span>
            <select class="select" v-model="mergeStrategy" :disabled="b.is_default">
              <option value="auto">自动合并（冲突时询问）</option>
              <option value="ours">冲突保留当前主版本</option>
              <option value="theirs">冲突采用分支版本</option>
            </select>
          </label>
          <label class="st-field wide">
            <span>合并说明</span>
            <input class="input st-input-sm" v-model="mergeNote" placeholder="合并到主代码的版本说明（可选）" />
          </label>
          <button class="btn btn-sm" :disabled="busy === `mg:${b.id}`" @click="doMerge(b, mergeStrategy)">
            <Icon name="share" :size="14" /> 合并到主代码
          </button>
        </div>
        <div v-if="b.is_default" class="st-note" style="margin-top: 6px">
          主分支跟随项目当前代码（{{ defaultBranch?.lines ?? currentLines }} 行）。
        </div>
      </div>
    </template>

    <!-- 快照 -->
    <template v-else-if="sub === 'snapshots'">
      <div class="st-card" style="margin-top: 10px">
        <b>保存快照</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field">
            <span>名称</span>
            <input class="input st-input-sm" v-model="newSnapName" placeholder="例如：评审通过版" @keyup.enter="createSnapshot" />
          </label>
          <label class="st-field wide">
            <span>备注（可选）</span>
            <input class="input st-input-sm" v-model="newSnapNote" placeholder="备注" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-snap'" @click="createSnapshot">
            <Icon name="save" :size="14" /> 从 v{{ ctx.version.value }} 保存快照
          </button>
        </div>
        <div class="st-note">快照冻结当前版本的完整脚本，可随时恢复为新版本（不会删除历史版本）。</div>
      </div>
      <div v-if="!snapshots.length && !loading" class="st-empty">暂无快照</div>
      <div v-for="s in snapshots" :key="s.id" class="st-card" style="margin-top: 8px">
        <div class="st-row">
          <b>{{ s.name }}</b>
          <span class="st-pill brand">v{{ s.version }}</span>
          <span class="st-pill">{{ s.lines ?? (s.code || '').split('\n').length }} 行</span>
          <span class="dim">{{ fmtTime(s.created_at) }}</span>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="busy === `rs:${s.id}`" @click="restoreSnapshot(s)">
            <Icon name="history" :size="14" /> 恢复
          </button>
          <button class="btn btn-sm btn-ghost btn-icon" title="删除快照" :disabled="busy === `ds:${s.id}`" @click="removeSnapshot(s)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div v-if="s.note" class="st-note">{{ s.note }}</div>
      </div>
    </template>

    <!-- 评论 -->
    <template v-else>
      <div class="st-card" style="margin-top: 10px">
        <b>在 v{{ ctx.version.value }} 添加评论</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field wide">
            <span>内容</span>
            <input class="input" v-model="newComment" placeholder="例如：这里的壁厚改到 2mm" @keyup.enter="addComment" />
          </label>
          <label class="st-field">
            <span>代码行号（可选）</span>
            <input class="input st-input-sm" type="number" min="1" v-model="newCommentLine" placeholder="如 12" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-comment'" @click="addComment">
            <Icon name="send" :size="14" /> 发表
          </button>
        </div>
      </div>
      <div v-if="!comments.length && !loading" class="st-empty">v{{ ctx.version.value }} 暂无评论</div>
      <div v-for="c in comments" :key="c.id" class="st-card" :class="{ active: !c.resolved }" style="margin-top: 8px">
        <div class="st-row">
          <span class="st-pill" :class="c.resolved ? 'ok' : 'warn'">{{ c.resolved ? '已解决' : '待处理' }}</span>
          <span v-if="c.line" class="st-pill">第 {{ c.line }} 行</span>
          <span class="dim">{{ c.author || '我' }} · {{ fmtTime(c.created_at) }}</span>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="busy === `tc:${c.id}`" @click="toggleComment(c)">
            <Icon :name="c.resolved ? 'reset' : 'check'" :size="14" /> {{ c.resolved ? '重新打开' : '标记解决' }}
          </button>
          <button class="btn btn-sm btn-ghost btn-icon" title="删除评论" :disabled="busy === `dc:${c.id}`" @click="removeComment(c)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div style="margin-top: 6px; white-space: pre-wrap">{{ c.body }}</div>
      </div>
    </template>
  </div>
</template>
