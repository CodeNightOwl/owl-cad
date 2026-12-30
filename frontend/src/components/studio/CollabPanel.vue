<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, ApiError, fmtTime, type BranchItem, type CommentItem, type SnapshotItem } from '../../api'
import { tr } from '../../i18n'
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
    toast(tr('请填写分支名称', 'Please enter a branch name'), 'info')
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
    toast(tr(`已创建分支「${r.branch.name}」`, `Branch "${r.branch.name}" created`), 'ok')
  } catch (e) {
    toast(errText(e, tr('创建分支失败', 'Failed to create branch')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function removeBranch(b: BranchItem) {
  if (!window.confirm(tr(`删除分支「${b.name}」？`, `Delete branch "${b.name}"?`))) return
  busy.value = `del-b:${b.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/branches/${b.id}`)
    toast(tr('分支已删除', 'Branch deleted'), 'ok')
    if (conflict.value?.branchId === b.id) conflict.value = null
    await loadBranches()
  } catch (e) {
    toast(errText(e, tr('删除失败', 'Delete failed')), 'error', 5000)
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
      title: tr(`分支「${b.name}」提交预览`, `Commit preview for branch "${b.name}"`),
      note: tr(`分支提交：${b.name}${noteOf(b) ? ' — ' + noteOf(b) : ''}`, `Branch commit: ${b.name}${noteOf(b) ? ' — ' + noteOf(b) : ''}`),
      canApply: false,
    })
  } catch (e) {
    toast(errText(e, tr('分支构建失败', 'Branch build failed')), 'error', 6000)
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
      toast(r.reply || tr('分支没有变化', 'No changes on this branch'), 'info')
    } else {
      toast(r.reply || tr(`已提交到分支「${b.name}」`, `Committed to branch "${b.name}"`), 'ok')
      commitNotes.value[b.id] = ''
    }
    await loadBranches()
  } catch (e) {
    toast(errText(e, tr('提交失败', 'Commit failed')), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function checkoutBranch(b: BranchItem) {
  if (b.is_default) {
    toast(tr('已在主分支', 'Already on the main branch'), 'info')
    return
  }
  if (!window.confirm(tr(`将分支「${b.name}」的代码检出一份新版本到主项目？`, `Check out branch "${b.name}" as a new version of the main project?`))) return
  busy.value = `co:${b.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/branches/${b.id}/checkout`, {})
    if (r.changed === false) {
      toast(r.reply || tr('分支与主代码一致，无需检出', 'Branch matches the main code; nothing to check out'), 'info')
    } else {
      toast(r.reply || tr('已检出分支', 'Branch checked out'), 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, tr('检出失败', 'Checkout failed')), 'error', 6000)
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
      toast(r.reply || tr('合并没有产生变化', 'Merge produced no changes'), 'info')
    } else {
      toast(r.reply || tr('合并成功', 'Merge succeeded'), 'ok')
      mergeNote.value = ''
      ctx.applied(r)
      await loadBranches()
    }
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      const data = (e.data || {}) as any
      const items: ConflictItem[] = Array.isArray(data.conflicts) ? data.conflicts : []
      conflict.value = { branchId: b.id, branchName: b.name, items }
      toast(e.message || tr('合并存在冲突，请选择保留当前版本或分支版本', 'Merge conflicts found; choose to keep the current version or the branch version'), 'error', 5000)
    } else {
      toast(errText(e, tr('合并失败', 'Merge failed')), 'error', 6000)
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
    toast(tr('请填写快照名称', 'Please enter a snapshot name'), 'info')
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
    toast(tr(`已保存快照「${r.snapshot.name}」`, `Snapshot "${r.snapshot.name}" saved`), 'ok')
  } catch (e) {
    toast(errText(e, tr('保存快照失败', 'Failed to save snapshot')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function restoreSnapshot(s: SnapshotItem) {
  if (!window.confirm(tr(`将快照「${s.name}」恢复为新版本？（不会删除当前版本历史）`, `Restore snapshot "${s.name}" as a new version? (Version history will be kept)`))) return
  busy.value = `rs:${s.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/snapshots/${s.id}/restore`, {})
    toast(r.reply || tr('已恢复快照', 'Snapshot restored'), 'ok')
    ctx.applied(r)
  } catch (e) {
    toast(errText(e, tr('恢复失败', 'Restore failed')), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function removeSnapshot(s: SnapshotItem) {
  if (!window.confirm(tr(`删除快照「${s.name}」？`, `Delete snapshot "${s.name}"?`))) return
  busy.value = `ds:${s.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/snapshots/${s.id}`)
    toast(tr('快照已删除', 'Snapshot deleted'), 'ok')
    await loadSnapshots()
  } catch (e) {
    toast(errText(e, tr('删除失败', 'Delete failed')), 'error', 5000)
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
    toast(tr('请填写评论内容', 'Please enter a comment'), 'info')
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
    toast(tr('评论已添加', 'Comment added'), 'ok')
    await loadComments()
  } catch (e) {
    toast(errText(e, tr('添加评论失败', 'Failed to add comment')), 'error', 5000)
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
    toast(errText(e, tr('更新评论失败', 'Failed to update comment')), 'error')
  } finally {
    busy.value = ''
  }
}

async function removeComment(c: CommentItem) {
  if (!window.confirm(tr('删除这条评论？', 'Delete this comment?'))) return
  busy.value = `dc:${c.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/comments/${c.id}`)
    comments.value = comments.value.filter((x) => x.id !== c.id)
  } catch (e) {
    toast(errText(e, tr('删除失败', 'Delete failed')), 'error')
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
    error.value = errText(e, tr('加载协作数据失败', 'Failed to load collaboration data'))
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
          <Icon name="share" :size="14" /> {{ tr(`分支（${branches.length}）`, `Branches (${branches.length})`) }}
        </button>
        <button class="btn btn-sm" :class="{ active: sub === 'snapshots' }" @click="sub = 'snapshots'">
          <Icon name="save" :size="14" /> {{ tr(`快照（${snapshots.length}）`, `Snapshots (${snapshots.length})`) }}
        </button>
        <button class="btn btn-sm" :class="{ active: sub === 'comments' }" @click="sub = 'comments'">
          <Icon name="chat" :size="14" /> {{ tr(`评论（${comments.length}）`, `Comments (${comments.length})`) }}
        </button>
      </div>
      <span class="grow" />
      <button class="btn btn-sm" :disabled="loading" @click="load"><Icon name="refresh" :size="14" /> {{ tr('刷新', 'Refresh') }}</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !branches.length && !snapshots.length && !comments.length" class="st-empty"><span class="spin" /> {{ tr('加载中…', 'Loading…') }}</div>

    <!-- 分支 -->
    <template v-if="sub === 'branches'">
      <div class="st-card" style="margin-top: 10px">
        <b>{{ tr('新建分支', 'New branch') }}</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field">
            <span>{{ tr('分支名', 'Branch name') }}</span>
            <input class="input st-input-sm" v-model="newBranchName" :placeholder="tr('例如：尝试圆角方案', 'e.g. try a fillet variant')" @keyup.enter="createBranch" />
          </label>
          <label class="st-field wide">
            <span>{{ tr('说明（可选）', 'Note (optional)') }}</span>
            <input class="input st-input-sm" v-model="newBranchNote" :placeholder="tr('这个分支要做什么', 'What is this branch for?')" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-branch'" @click="createBranch">
            <Icon name="plus" :size="14" /> {{ tr('创建', 'Create') }}
          </button>
        </div>
        <div class="st-note">{{ tr(`从当前版本 v${ctx.version.value} 创建（${currentLines} 行）；分支上的提交不会影响主代码，确认后可合并或检出。`, `Created from current version v${ctx.version.value} (${currentLines} lines). Commits on a branch do not affect the main code; merge or check out when ready.`) }}</div>
      </div>

      <div v-if="conflict" class="st-card" style="margin-top: 10px; border-color: var(--err, #e55)">
        <div class="st-row">
          <b style="color: var(--err, #e55)">{{ tr(`分支「${conflictBranch}」合并冲突（${conflict.items.length} 处）`, `Merge conflicts on branch "${conflictBranch}" (${conflict.items.length})`) }}</b>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="!!busy" @click="resolveMerge('ours')">{{ tr('保留当前版本（ours）', 'Keep current version (ours)') }}</button>
          <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="resolveMerge('theirs')">{{ tr('采用分支版本（theirs）', 'Take branch version (theirs)') }}</button>
          <button class="btn btn-sm btn-ghost" @click="conflict = null">{{ tr('关闭', 'Close') }}</button>
        </div>
        <div class="st-note">{{ tr('自动合并无法同时保留两边修改，请选择整段采用当前主代码或分支代码。也可以先对照下面内容手动修改后再合并。', 'Auto-merge cannot keep changes from both sides. Choose the main code or the branch code for the whole block, or compare the lines below and edit manually before merging.') }}</div>
        <div v-for="(c, i) in conflict.items" :key="i" style="margin-top: 8px">
          <div class="st-mono dim">{{ tr(`第 ${c.base_start ?? '?'}–${c.base_end ?? '?'} 行`, `Lines ${c.base_start ?? '?'}–${c.base_end ?? '?'}`) }}</div>
          <div class="diff" style="margin-top: 4px">
            <div v-for="(l, j) in conflictLines(c.ours)" :key="'o' + j" class="d-del">- {{ l }}</div>
            <div v-for="(l, j) in conflictLines(c.theirs)" :key="'t' + j" class="d-add">+ {{ l }}</div>
          </div>
        </div>
      </div>

      <div v-if="!branches.length && !loading" class="st-empty">{{ tr('暂无分支', 'No branches yet') }}</div>
      <div v-for="b in branches" :key="b.id" class="st-card" :class="{ active: b.is_default }" style="margin-top: 8px">
        <div class="st-row">
          <b>{{ b.name }}</b>
          <span v-if="b.is_default" class="st-pill brand">{{ tr('主分支', 'Main') }}</span>
          <span v-if="b.merged_into" class="st-pill ok">{{ tr('已合并', 'Merged') }}</span>
          <span class="st-pill">{{ tr(`${b.lines ?? 0} 行`, `${b.lines ?? 0} lines`) }}</span>
          <span class="dim">{{ tr(`基于 v${b.base_version} · ${fmtTime(b.updated_at)}`, `Based on v${b.base_version} · ${fmtTime(b.updated_at)}`) }}</span>
          <span class="grow" />
          <button v-if="!b.is_default" class="btn btn-sm" :disabled="busy === `co:${b.id}`" @click="checkoutBranch(b)">
            <Icon name="download" :size="14" /> {{ tr('检出', 'Check out') }}
          </button>
          <button v-if="!b.is_default" class="btn btn-sm btn-ghost btn-icon" :title="tr('删除分支', 'Delete branch')" :disabled="busy === `del-b:${b.id}`" @click="removeBranch(b)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div v-if="b.note" class="st-note">{{ b.note }}</div>
        <div v-if="!b.is_default" class="st-row st-form" style="margin-top: 8px">
          <label class="st-field wide">
            <span>{{ tr('提交说明', 'Commit note') }}</span>
            <input class="input st-input-sm" v-model="commitNotes[b.id]" :placeholder="tr('这次改了什么（可选）', 'What changed (optional)')" />
          </label>
          <button class="btn btn-sm" :disabled="busy === `pc:${b.id}`" @click="previewCommit(b)">
            <Icon name="eye" :size="14" /> {{ tr('预览提交', 'Preview commit') }}
          </button>
          <button class="btn btn-sm btn-primary" :disabled="busy === `cm:${b.id}`" @click="commitBranch(b)">
            <Icon name="check" :size="14" /> {{ tr('提交到分支', 'Commit to branch') }}
          </button>
        </div>
        <div v-if="!b.is_default" class="st-row st-form" style="margin-top: 8px">
          <label class="st-field">
            <span>{{ tr('合并策略', 'Merge strategy') }}</span>
            <select class="select" v-model="mergeStrategy" :disabled="b.is_default">
              <option value="auto">{{ tr('自动合并（冲突时询问）', 'Auto-merge (ask on conflict)') }}</option>
              <option value="ours">{{ tr('冲突保留当前主版本', 'On conflict, keep main version') }}</option>
              <option value="theirs">{{ tr('冲突采用分支版本', 'On conflict, take branch version') }}</option>
            </select>
          </label>
          <label class="st-field wide">
            <span>{{ tr('合并说明', 'Merge note') }}</span>
            <input class="input st-input-sm" v-model="mergeNote" :placeholder="tr('合并到主代码的版本说明（可选）', 'Version note for merging into main code (optional)')" />
          </label>
          <button class="btn btn-sm" :disabled="busy === `mg:${b.id}`" @click="doMerge(b, mergeStrategy)">
            <Icon name="share" :size="14" /> {{ tr('合并到主代码', 'Merge into main code') }}
          </button>
        </div>
        <div v-if="b.is_default" class="st-note" style="margin-top: 6px">
          {{ tr(`主分支跟随项目当前代码（${defaultBranch?.lines ?? currentLines} 行）。`, `The main branch tracks the current project code (${defaultBranch?.lines ?? currentLines} lines).`) }}
        </div>
      </div>
    </template>

    <!-- 快照 -->
    <template v-else-if="sub === 'snapshots'">
      <div class="st-card" style="margin-top: 10px">
        <b>{{ tr('保存快照', 'Save snapshot') }}</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field">
            <span>{{ tr('名称', 'Name') }}</span>
            <input class="input st-input-sm" v-model="newSnapName" :placeholder="tr('例如：评审通过版', 'e.g. Approved for review')" @keyup.enter="createSnapshot" />
          </label>
          <label class="st-field wide">
            <span>{{ tr('备注（可选）', 'Note (optional)') }}</span>
            <input class="input st-input-sm" v-model="newSnapNote" :placeholder="tr('备注', 'Note')" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-snap'" @click="createSnapshot">
            <Icon name="save" :size="14" /> {{ tr(`从 v${ctx.version.value} 保存快照`, `Save snapshot from v${ctx.version.value}`) }}
          </button>
        </div>
        <div class="st-note">{{ tr('快照冻结当前版本的完整脚本，可随时恢复为新版本（不会删除历史版本）。', 'A snapshot freezes the full script of the current version and can be restored as a new version at any time (version history is kept).') }}</div>
      </div>
      <div v-if="!snapshots.length && !loading" class="st-empty">{{ tr('暂无快照', 'No snapshots yet') }}</div>
      <div v-for="s in snapshots" :key="s.id" class="st-card" style="margin-top: 8px">
        <div class="st-row">
          <b>{{ s.name }}</b>
          <span class="st-pill brand">v{{ s.version }}</span>
          <span class="st-pill">{{ tr(`${s.lines ?? (s.code || '').split('\n').length} 行`, `${s.lines ?? (s.code || '').split('\n').length} lines`) }}</span>
          <span class="dim">{{ fmtTime(s.created_at) }}</span>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="busy === `rs:${s.id}`" @click="restoreSnapshot(s)">
            <Icon name="history" :size="14" /> {{ tr('恢复', 'Restore') }}
          </button>
          <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除快照', 'Delete snapshot')" :disabled="busy === `ds:${s.id}`" @click="removeSnapshot(s)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div v-if="s.note" class="st-note">{{ s.note }}</div>
      </div>
    </template>

    <!-- 评论 -->
    <template v-else>
      <div class="st-card" style="margin-top: 10px">
        <b>{{ tr(`在 v${ctx.version.value} 添加评论`, `Add comment on v${ctx.version.value}`) }}</b>
        <div class="st-row st-form" style="margin-top: 6px">
          <label class="st-field wide">
            <span>{{ tr('内容', 'Comment') }}</span>
            <input class="input" v-model="newComment" :placeholder="tr('例如：这里的壁厚改到 2mm', 'e.g. change the wall thickness here to 2 mm')" @keyup.enter="addComment" />
          </label>
          <label class="st-field">
            <span>{{ tr('代码行号（可选）', 'Code line (optional)') }}</span>
            <input class="input st-input-sm" type="number" min="1" v-model="newCommentLine" :placeholder="tr('如 12', 'e.g. 12')" />
          </label>
          <button class="btn btn-primary btn-sm" :disabled="busy === 'new-comment'" @click="addComment">
            <Icon name="send" :size="14" /> {{ tr('发表', 'Post') }}
          </button>
        </div>
      </div>
      <div v-if="!comments.length && !loading" class="st-empty">{{ tr(`v${ctx.version.value} 暂无评论`, `No comments on v${ctx.version.value} yet`) }}</div>
      <div v-for="c in comments" :key="c.id" class="st-card" :class="{ active: !c.resolved }" style="margin-top: 8px">
        <div class="st-row">
          <span class="st-pill" :class="c.resolved ? 'ok' : 'warn'">{{ c.resolved ? tr('已解决', 'Resolved') : tr('待处理', 'Open') }}</span>
          <span v-if="c.line" class="st-pill">{{ tr(`第 ${c.line} 行`, `Line ${c.line}`) }}</span>
          <span class="dim">{{ c.author || tr('我', 'Me') }} · {{ fmtTime(c.created_at) }}</span>
          <span class="grow" />
          <button class="btn btn-sm" :disabled="busy === `tc:${c.id}`" @click="toggleComment(c)">
            <Icon :name="c.resolved ? 'reset' : 'check'" :size="14" /> {{ c.resolved ? tr('重新打开', 'Reopen') : tr('标记解决', 'Mark resolved') }}
          </button>
          <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除评论', 'Delete comment')" :disabled="busy === `dc:${c.id}`" @click="removeComment(c)">
            <Icon name="trash" :size="14" />
          </button>
        </div>
        <div style="margin-top: 6px; white-space: pre-wrap">{{ c.body }}</div>
      </div>
    </template>
  </div>
</template>
