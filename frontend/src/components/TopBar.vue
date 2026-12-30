<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { api, ApiError } from '../api'
import { THEMES, applyTheme, themeState } from '../themes'
import { toast } from '../toast'
import Icon from './Icon.vue'
import LangSelect from './LangSelect.vue'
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
      <router-link to="/" :class="{ on: active === 'projects' }"><Icon name="folder" :size="16" /><span class="nav-lbl">{{ tr('项目', 'Projects') }}</span></router-link>
      <router-link to="/templates" :class="{ on: active === 'templates' }"><Icon name="template" :size="16" /><span class="nav-lbl">{{ tr('模板库', 'Templates') }}</span></router-link>
      <router-link to="/calc" :class="{ on: active === 'calc' }"><Icon name="flask" :size="16" /><span class="nav-lbl">{{ tr('计算', 'Calculator') }}</span></router-link>
    </nav>
    <div class="grow"></div>
    <button class="cmd-search" type="button" :title="tr('命令面板：快速跳转项目 / 切换主题（Ctrl / ⌘ + K）', 'Command palette: jump to projects / switch theme (Ctrl / ⌘ + K)')" @click="openPalette">
      <Icon name="zoom" :size="15" class="cs-ic" />
      <span class="cs-text">{{ tr('搜索或运行命令…', 'Search or run a command…') }}</span>
      <kbd class="cs-kbd">Ctrl K</kbd>
    </button>
    <div class="theme-wrap">
      <button class="tool-btn" :class="{ on: themeOpen }" :title="tr('切换界面主题', 'Switch UI theme')" @click="toggleThemeMenu">
        <Icon name="palette" :size="16" /><span class="tb-label">{{ themeName }}</span>
        <Icon name="down" :size="11" class="tb-chev" :class="{ flip: themeOpen }" />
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
    <LangSelect />
    <a class="tool-btn tool-sq gh-link" href="https://github.com/CodeNightOwl/owl-cad" target="_blank" rel="noopener noreferrer" :title="tr('GitHub 开源仓库：https://github.com/CodeNightOwl/owl-cad', 'GitHub repository: https://github.com/CodeNightOwl/owl-cad')" :aria-label="tr('GitHub 开源仓库', 'GitHub repository')">
      <Icon name="share" :size="16" />
    </a>
    <div class="user" @click="toggleUserMenu">
      <span class="avatar">{{ initial(auth.user?.display_name || auth.user?.username || '') }}</span>
      <span class="uname">{{ auth.user?.display_name || auth.user?.username }}</span>
      <Icon name="down" :size="12" class="u-chev" :class="{ flip: menuOpen }" />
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
  height: 58px; display: flex; align-items: center; gap: 14px;
  padding: 0 22px; position: sticky; top: 0; z-index: 100;
  background: linear-gradient(180deg, rgba(14, 21, 40, 0.92) 0%, rgba(7, 11, 22, 0.84) 100%);
  backdrop-filter: blur(20px) saturate(1.5); -webkit-backdrop-filter: blur(20px) saturate(1.5);
  border-bottom: 1px solid var(--border);
  box-shadow: 0 12px 34px rgba(0, 0, 0, 0.24);
}
.topbar::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; pointer-events: none;
  background: linear-gradient(90deg, transparent, var(--brand-line) 18%, var(--brand-2) 50%, var(--brand-line) 82%, transparent);
  opacity: 0.5;
}
.brand { display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--text); flex-shrink: 0; }
.brand:hover { text-decoration: none; }
.logo {
  width: 34px; height: 34px; border-radius: 10px; background: var(--grad); color: #fff;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.3) inset, 0 6px 18px rgba(99, 102, 241, 0.5);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.brand:hover .logo { transform: translateY(-1px) rotate(-3deg); box-shadow: 0 1px 0 rgba(255, 255, 255, 0.3) inset, 0 10px 24px rgba(99, 102, 241, 0.62); }
.name { font-size: 18px; font-weight: 780; letter-spacing: 0.2px; background: linear-gradient(90deg, #ffffff 30%, #b9c3ff 100%); -webkit-background-clip: text; background-clip: text; color: transparent; }
.ver { font-size: 10.5px; font-weight: 650; color: var(--brand-2); background: var(--brand-soft); border: 1px solid var(--brand-line); border-radius: 6px; padding: 1px 5px; line-height: 1.4; letter-spacing: 0.02em; }

/* 主导航：类似 CAD 菜单标签，底部渐变指示条 */
.nav { display: flex; align-items: center; gap: 2px; height: 100%; margin-left: 4px; }
.nav a {
  position: relative; display: flex; align-items: center; gap: 6px; height: 36px; padding: 0 13px;
  border-radius: 9px; color: var(--text-2); font-weight: 600; font-size: 14px;
  transition: background 0.16s, color 0.16s, box-shadow 0.16s;
}
.nav a:hover { background: rgba(148, 163, 184, 0.09); color: var(--text); text-decoration: none; }
.nav a.on {
  color: #fff; background: linear-gradient(180deg, rgba(109, 124, 255, 0.24), rgba(109, 124, 255, 0.08));
  box-shadow: inset 0 0 0 1px var(--brand-line);
}
.nav a.on :deep(svg) { color: var(--brand-2); }
.nav a.on::after {
  content: ''; position: absolute; left: 14px; right: 14px; bottom: -11px; height: 2px; border-radius: 2px;
  background: var(--grad); box-shadow: 0 0 12px var(--brand);
}

.tool-btn {
  display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 10px; border-radius: 10px;
  border: 1px solid var(--border); background: rgba(148, 163, 184, 0.07); color: var(--text-2);
  font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap;
  transition: border-color 0.15s, color 0.15s, background 0.15s, box-shadow 0.15s;
}
.tool-btn:hover, .tool-btn.on { border-color: var(--brand-line); color: var(--text); background: rgba(148, 163, 184, 0.13); }
.tool-btn.on { box-shadow: 0 0 0 3px var(--brand-soft); }
.tool-sq { width: 34px; padding: 0; justify-content: center; }
.tb-chev { opacity: 0.6; transition: transform 0.18s ease; }
.tb-chev.flip, .u-chev.flip { transform: rotate(180deg); }
.u-chev { opacity: 0.65; transition: transform 0.18s ease; }
.gh-link { text-decoration: none; }
.gh-link:hover { text-decoration: none; }

/* 命令搜索框 */
.cmd-search {
  display: inline-flex; align-items: center; gap: 8px; height: 36px; min-width: 220px; max-width: 280px;
  padding: 0 6px 0 11px; border-radius: 11px; border: 1px solid var(--border);
  background: rgba(6, 10, 20, 0.55); color: var(--text-3); font-size: 13px; font-weight: 500;
  cursor: pointer; box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.35);
  transition: border-color 0.15s, color 0.15s, box-shadow 0.15s;
}
.cmd-search:hover { border-color: var(--brand-line); color: var(--text-2); box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.35), 0 0 0 3px var(--brand-soft); }
.cs-ic { color: var(--text-3); flex-shrink: 0; transition: color 0.15s; }
.cmd-search:hover .cs-ic { color: var(--brand-2); }
.cs-text { flex: 1; min-width: 0; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cs-kbd {
  flex-shrink: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 10.5px;
  color: var(--text-3); border: 1px solid var(--border-strong); border-radius: 5px; padding: 1px 5px; line-height: 1.45;
  background: rgba(148, 163, 184, 0.08);
}

.user {
  display: flex; align-items: center; gap: 8px; cursor: pointer; padding: 4px 10px 4px 5px; border-radius: 999px;
  position: relative; user-select: none; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.05);
  transition: background 0.16s, border-color 0.16s;
  flex-shrink: 0;
}
.user:hover { background: rgba(148, 163, 184, 0.12); border-color: var(--border-strong); }
.avatar { width: 30px; height: 30px; border-radius: 50%; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 13px; box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.12); }
.uname { font-weight: 600; font-size: 13.5px; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.menu { position: absolute; right: 0; top: 46px; width: 210px; padding: 6px; z-index: 120; display: flex; flex-direction: column; gap: 2px; box-shadow: var(--shadow-lg); }
.menu-info { padding: 8px 10px 10px; border-bottom: 1px solid var(--border); margin-bottom: 4px; display: flex; flex-direction: column; font-size: 13px; }
.menu button { display: flex; align-items: center; gap: 8px; height: 36px; padding: 0 10px; border: 0; background: transparent; border-radius: 8px; cursor: pointer; text-align: left; font-size: 13.5px; color: var(--text); }
.menu button:hover { background: rgba(255, 255, 255, 0.07); }
.menu button.danger { color: #fca5a5; }
.menu button.danger:hover { background: rgba(239, 68, 68, 0.14); }
.mask { position: fixed; inset: 0; z-index: 110; }

.theme-wrap { position: relative; }
.tmenu { position: absolute; right: 0; top: 46px; width: 250px; padding: 6px; z-index: 120; display: flex; flex-direction: column; gap: 2px; box-shadow: var(--shadow-lg); background: linear-gradient(180deg, rgba(24, 34, 62, 0.98), rgba(12, 18, 34, 0.99)); }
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

@media (max-width: 1180px) {
  .cmd-search { min-width: 0; width: 190px; }
  .theme-wrap .tb-label { display: none; }
}
@media (max-width: 980px) {
  .cmd-search { width: auto; padding: 0 9px; }
  .cs-text, .cs-kbd { display: none; }
}
@media (max-width: 860px) {
  .nav-lbl { display: none; }
  .nav a { padding: 0 10px; }
}
@media (max-width: 720px) {
  .topbar {
    height: calc(52px + env(safe-area-inset-top));
    padding: env(safe-area-inset-top) calc(10px + env(safe-area-inset-right)) 0 calc(10px + env(safe-area-inset-left));
    gap: 6px;
  }
  .ver { display: none; }
  .tool-btn { height: 36px; padding: 0 9px; }
  .tool-sq { width: 36px; padding: 0; }
  .gh-link { display: none; }
  .tmenu { position: fixed; right: 10px; top: calc(52px + env(safe-area-inset-top)); width: 240px; }
  .titem { padding: 10px 8px; }
  .brand { gap: 7px; }
  .logo { width: 30px; height: 30px; border-radius: 8px; }
  .name { font-size: 15px; }
  .nav { gap: 0; margin-left: 0; }
  .nav a { height: 38px; padding: 0 8px; font-size: 13.5px; gap: 4px; white-space: nowrap; }
  .nav a.on::after { bottom: -6px; left: 10px; right: 10px; }
  .nav-lbl { display: none; }
  .uname { display: none; }
  .user { padding: 3px 6px 3px 3px; gap: 4px; }
  .menu { top: 44px; width: 190px; }
  .menu button { height: 42px; font-size: 14px; }
}
@media (max-width: 360px) {
  .name { display: none; }
  .nav a { padding: 0 7px; }
}
</style>
