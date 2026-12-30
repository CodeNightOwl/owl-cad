<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { api, ApiError } from '../api'
import { THEMES, applyTheme, themeState } from '../themes'
import { toast } from '../toast'
import Icon from './Icon.vue'
import LangToggle from './LangToggle.vue'
import { tr } from '../i18n'

defineProps<{ active?: string }>()
const router = useRouter()
const auth = useAuthStore()

const menuOpen = ref(false)
const themeOpen = ref(false)
const themeName = computed(() => {
  const t = THEMES.find((x) => x.key === themeState.key)
  return t ? tr(t.name, t.nameEn) : tr('主题', 'Theme')
})

function openPalette() {
  menuOpen.value = false
  themeOpen.value = false
  window.dispatchEvent(new CustomEvent('cadforge-open-palette'))
}
function pickTheme(key: string) {
  applyTheme(key)
  themeOpen.value = false
  const t = THEMES.find((x) => x.key === key)
  if (t) toast(tr(`已切换主题：${t.name}`, `Theme switched: ${t.nameEn}`), 'ok', 1600)
}
function toggleThemeMenu() {
  themeOpen.value = !themeOpen.value
  menuOpen.value = false
}
function toggleUserMenu() {
  menuOpen.value = !menuOpen.value
  themeOpen.value = false
}
function closeMenus() {
  menuOpen.value = false
  themeOpen.value = false
}

const pwOpen = ref(false)
const oldPw = ref('')
const newPw = ref('')
const newPw2 = ref('')
const pwErr = ref('')
const pwBusy = ref(false)

function logout() {
  auth.logout()
  router.replace('/login')
}

function openPw() {
  menuOpen.value = false
  oldPw.value = ''
  newPw.value = ''
  newPw2.value = ''
  pwErr.value = ''
  pwOpen.value = true
}

async function changePw() {
  pwErr.value = ''
  if (!oldPw.value || !newPw.value) { pwErr.value = tr('请填写原密码和新密码', 'Please enter your current and new password'); return }
  if (newPw.value.length < 6) { pwErr.value = tr('新密码至少 6 位', 'New password must be at least 6 characters'); return }
  if (newPw.value !== newPw2.value) { pwErr.value = tr('两次输入的新密码不一致', 'The two new passwords do not match'); return }
  pwBusy.value = true
  try {
    await api.post('/api/auth/change-password', { old_password: oldPw.value, new_password: newPw.value })
    pwOpen.value = false
    toast(tr('密码已修改', 'Password changed'), 'ok')
  } catch (e) {
    pwErr.value = e instanceof ApiError ? e.message : tr('修改失败', 'Failed to change password')
  } finally {
    pwBusy.value = false
  }
}

function initial(s: string) {
  return (s || '?').trim().slice(0, 1).toUpperCase()
}
</script>

<template>
  <header class="topbar">
    <router-link to="/" class="brand">
      <span class="logo"><Icon name="cube" :size="19" /></span>
      <span class="name">Owl-cad</span>
      <span class="ver">v1.5</span>
    </router-link>
    <nav class="nav">
      <router-link to="/" :class="{ on: active === 'projects' }"><Icon name="folder" :size="16" />{{ tr('项目', 'Projects') }}</router-link>
      <router-link to="/templates" :class="{ on: active === 'templates' }"><Icon name="template" :size="16" />{{ tr('模板库', 'Templates') }}</router-link>
      <router-link to="/calc" :class="{ on: active === 'calc' }"><Icon name="flask" :size="16" />{{ tr('计算', 'Calculator') }}</router-link>
    </nav>
    <div class="grow"></div>
    <button class="tool-btn pal-btn" :title="tr('命令面板：快速跳转项目 / 切换主题（Ctrl / ⌘ + K）', 'Command palette: jump to projects / switch theme (Ctrl / ⌘ + K)')" @click="openPalette">
      <Icon name="zoom" :size="15" /><span class="tb-label">{{ tr('命令', 'Commands') }}</span><kbd class="tb-kbd">Ctrl K</kbd>
    </button>
    <div class="theme-wrap">
      <button class="tool-btn" :class="{ on: themeOpen }" :title="tr('切换界面主题', 'Switch UI theme')" @click="toggleThemeMenu">
        <Icon name="palette" :size="15" /><span class="tb-label">{{ themeName }}</span>
      </button>
      <div v-if="themeOpen" class="tmenu card" @click.stop>
        <div class="tmenu-title"><Icon name="palette" :size="13" />{{ tr('界面主题', 'UI Theme') }}</div>
        <button v-for="t in THEMES" :key="t.key" class="titem" :class="{ on: themeState.key === t.key }" @click="pickTheme(t.key)">
          <span class="tsw"><i v-for="(c, i) in t.colors" :key="i" :style="{ background: c }" /></span>
          <span class="tinfo"><b>{{ tr(t.name, t.nameEn) }}</b><em>{{ tr(t.desc, t.descEn) }}</em></span>
          <Icon v-if="themeState.key === t.key" name="check" :size="15" class="tok" />
        </button>
      </div>
    </div>
    <LangToggle />
    <a class="tool-btn gh-link" href="https://github.com/CodeNightOwl/owl-cad" target="_blank" rel="noopener noreferrer" :title="tr('GitHub 开源仓库：https://github.com/CodeNightOwl/owl-cad', 'GitHub repository: https://github.com/CodeNightOwl/owl-cad')">
      <Icon name="share" :size="15" /><span class="tb-label">GitHub</span>
    </a>
    <div class="user" @click="toggleUserMenu">
      <span class="avatar">{{ initial(auth.user?.display_name || auth.user?.username || '') }}</span>
      <span class="uname">{{ auth.user?.display_name || auth.user?.username }}</span>
      <Icon name="chevron" :size="14" class="u-chev" style="transform: rotate(90deg)" />
      <div v-if="menuOpen" class="menu card" @click.stop>
        <div class="menu-info">
          <b>{{ auth.user?.display_name }}</b>
          <span class="muted">@{{ auth.user?.username }}<template v-if="auth.user?.is_admin"> · {{ tr('管理员', 'Admin') }}</template></span>
        </div>
        <button @click="openPw"><Icon name="lock" :size="15" />{{ tr('修改密码', 'Change Password') }}</button>
        <button class="danger" @click="logout"><Icon name="logout" :size="15" />{{ tr('退出登录', 'Sign Out') }}</button>
      </div>
    </div>
    <div v-if="menuOpen || themeOpen" class="mask" @click="closeMenus"></div>
  </header>

  <teleport to="body">
    <div v-if="pwOpen" class="modal-mask" @click.self="pwOpen = false">
      <div class="modal" style="width: 380px">
        <div class="modal-head"><h3>{{ tr('修改密码', 'Change Password') }}</h3><button class="btn btn-ghost btn-icon btn-sm" @click="pwOpen = false"><Icon name="close" :size="16" /></button></div>
        <div class="modal-body" style="display: flex; flex-direction: column; gap: 12px">
          <input v-model="oldPw" class="input" type="password" :placeholder="tr('原密码', 'Current password')" autocomplete="current-password" />
          <input v-model="newPw" class="input" type="password" :placeholder="tr('新密码（至少 6 位）', 'New password (at least 6 characters)')" autocomplete="new-password" />
          <input v-model="newPw2" class="input" type="password" :placeholder="tr('确认新密码', 'Confirm new password')" autocomplete="new-password" @keyup.enter="changePw" />
          <div v-if="pwErr" class="badge badge-err" style="height: auto; padding: 6px 10px">{{ pwErr }}</div>
        </div>
        <div class="modal-foot">
          <button class="btn" @click="pwOpen = false">{{ tr('取消', 'Cancel') }}</button>
          <button class="btn btn-primary" :disabled="pwBusy" @click="changePw">{{ tr('确认修改', 'Confirm') }}</button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.topbar {
  height: 60px; background: rgba(8, 12, 24, 0.72); backdrop-filter: blur(18px) saturate(1.4); -webkit-backdrop-filter: blur(18px) saturate(1.4);
  border-bottom: 1px solid var(--border); display: flex; align-items: center;
  padding: 0 24px; gap: 24px; position: sticky; top: 0; z-index: 100;
}
.brand { display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--text); }
.brand:hover { text-decoration: none; }
.logo {
  width: 34px; height: 34px; border-radius: 10px; background: var(--grad); color: #fff;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.3) inset, 0 6px 18px rgba(99, 102, 241, 0.5);
}
.name { font-size: 18px; font-weight: 780; letter-spacing: 0.2px; background: linear-gradient(90deg, #ffffff 30%, #b9c3ff 100%); -webkit-background-clip: text; background-clip: text; color: transparent; }
.nav { display: flex; gap: 4px; padding: 4px; border-radius: 12px; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); }
.nav a { display: flex; align-items: center; gap: 6px; height: 34px; padding: 0 14px; border-radius: 9px; color: var(--text-2); font-weight: 600; font-size: 14px; transition: background 0.16s, color 0.16s; }
.nav a:hover { background: rgba(255, 255, 255, 0.06); text-decoration: none; color: var(--text); }
.nav a.on { background: var(--grad); color: #fff; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.22) inset, 0 4px 14px rgba(79, 108, 255, 0.4); }
.user { display: flex; align-items: center; gap: 8px; cursor: pointer; padding: 4px 10px 4px 5px; border-radius: 999px; position: relative; user-select: none; border: 1px solid transparent; transition: background 0.16s, border-color 0.16s; }
.user:hover { background: rgba(148, 163, 184, 0.1); border-color: var(--border); }
.avatar { width: 32px; height: 32px; border-radius: 50%; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 13px; box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.12); }
.uname { font-weight: 600; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.menu { position: absolute; right: 0; top: 48px; width: 210px; padding: 6px; z-index: 120; display: flex; flex-direction: column; gap: 2px; box-shadow: var(--shadow-lg); }
.menu-info { padding: 8px 10px 10px; border-bottom: 1px solid var(--border); margin-bottom: 4px; display: flex; flex-direction: column; font-size: 13px; }
.menu button { display: flex; align-items: center; gap: 8px; height: 36px; padding: 0 10px; border: 0; background: transparent; border-radius: 8px; cursor: pointer; text-align: left; font-size: 13.5px; color: var(--text); }
.menu button:hover { background: rgba(255, 255, 255, 0.07); }
.menu button.danger { color: #fca5a5; }
.menu button.danger:hover { background: rgba(239, 68, 68, 0.14); }
.mask { position: fixed; inset: 0; z-index: 110; }
.ver { font-size: 10.5px; font-weight: 650; color: var(--brand-2); background: var(--brand-soft); border: 1px solid var(--brand-line); border-radius: 6px; padding: 1px 5px; line-height: 1.4; letter-spacing: 0.02em; }
.tool-btn { display: inline-flex; align-items: center; gap: 5px; height: 34px; padding: 0 10px; border-radius: 10px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.07); color: var(--text-2); font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: border-color 0.15s, color 0.15s, background 0.15s; }
.tool-btn:hover, .tool-btn.on { border-color: var(--brand-line); color: var(--text); background: rgba(148, 163, 184, 0.13); }
.gh-link { text-decoration: none; }
.gh-link:hover { text-decoration: none; }
.tb-kbd { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 10.5px; color: var(--text-3); border: 1px solid var(--border-strong); border-radius: 5px; padding: 0 4px; line-height: 1.5; background: rgba(6, 10, 20, 0.5); }
.theme-wrap { position: relative; }
.tmenu { position: absolute; right: 0; top: 44px; width: 246px; padding: 6px; z-index: 120; display: flex; flex-direction: column; gap: 2px; box-shadow: var(--shadow-lg); background: linear-gradient(180deg, rgba(24, 34, 62, 0.98), rgba(12, 18, 34, 0.99)); }
.tmenu-title { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; color: var(--text-3); padding: 5px 8px 6px; letter-spacing: 0.04em; }
.titem { display: flex; align-items: center; gap: 10px; padding: 7px 8px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text); cursor: pointer; text-align: left; transition: background 0.14s, border-color 0.14s; }
.titem:hover { background: rgba(148, 163, 184, 0.11); }
.titem.on { background: var(--brand-soft); border-color: var(--brand-line); }
.tsw { display: inline-flex; flex-shrink: 0; border-radius: 7px; overflow: hidden; border: 1px solid rgba(255, 255, 255, 0.16); }
.tsw i { display: block; width: 10px; height: 22px; }
.tinfo { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
.tinfo b { font-size: 13px; font-weight: 600; }
.tinfo em { font-style: normal; font-size: 11px; color: var(--text-3); }
.tok { color: var(--brand-2); flex-shrink: 0; }

@media (max-width: 720px) {
  .ver { display: none; }
  .tool-btn { height: 38px; padding: 0 9px; }
  .tb-label, .tb-kbd { display: none; }
  .tmenu { position: fixed; right: 10px; top: calc(48px + env(safe-area-inset-top)); width: 230px; }
  .titem { padding: 10px 8px; }
  .topbar {
    height: calc(52px + env(safe-area-inset-top));
    padding: env(safe-area-inset-top) calc(10px + env(safe-area-inset-right)) 0 calc(10px + env(safe-area-inset-left));
    gap: 6px;
  }
  .pal-btn { display: none; }
  .u-chev { display: none; }
  .brand { gap: 7px; }
  .logo { width: 30px; height: 30px; border-radius: 8px; }
  .name { font-size: 15px; }
  .nav { gap: 2px; }
  .nav a { height: 38px; padding: 0 8px; font-size: 13.5px; gap: 4px; white-space: nowrap; }
  .uname { display: none; }
  .user { padding: 3px; gap: 4px; }
  .menu { top: 44px; width: 190px; }
  .menu button { height: 42px; font-size: 14px; }
}
@media (max-width: 360px) {
  .name { display: none; }
  .nav a { padding: 0 7px; }
}
</style>
