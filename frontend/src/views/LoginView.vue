<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { ApiError } from '../api'
import Icon from '../components/Icon.vue'
import LangToggle from '../components/LangToggle.vue'
import { lang, tr } from '../i18n'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

// 后端启动时会自动创建默认账号（除非设置了环境变量 CADFORGE_DEFAULT_USER / CADFORGE_DEFAULT_PASSWORD）
const DEFAULT_USER = 'admin'
const DEFAULT_PWD = 'admin123'

const mode = ref<'login' | 'register'>('login')
const username = ref(DEFAULT_USER)
const password = ref(DEFAULT_PWD)
const password2 = ref('')
const displayName = ref('')
const err = ref('')
const loading = ref(false)

async function submit() {
  err.value = ''
  if (!username.value.trim()) { err.value = tr('请输入用户名', 'Please enter a username'); return }
  if (!password.value) { err.value = tr('请输入密码', 'Please enter a password'); return }
  if (mode.value === 'register') {
    if (username.value.trim().length < 2) { err.value = tr('用户名至少 2 个字符', 'Username must be at least 2 characters'); return }
    if (password.value.length < 6) { err.value = tr('密码至少 6 位', 'Password must be at least 6 characters'); return }
    if (password.value !== password2.value) { err.value = tr('两次输入的密码不一致', 'The two passwords do not match'); return }
  }
  loading.value = true
  try {
    if (mode.value === 'login') {
      await auth.login(username.value.trim(), password.value)
    } else {
      await auth.register(username.value.trim(), password.value, displayName.value.trim())
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(redirect || '/')
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : tr('操作失败，请重试', 'Operation failed, please try again')
  } finally {
    loading.value = false
  }
}

function switchMode(m: 'login' | 'register') {
  err.value = ''
  if (m === 'register') {
    // 切到注册时清掉预填的默认账号，避免把默认密码当成新账号密码提交
    if (username.value === DEFAULT_USER) username.value = ''
    if (password.value === DEFAULT_PWD) password.value = ''
    password2.value = ''
  } else if (!username.value.trim() && !password.value) {
    username.value = DEFAULT_USER
    password.value = DEFAULT_PWD
  }
  mode.value = m
}
</script>

<template>
  <div class="login-page">
    <div class="login-lang"><LangToggle /></div>
    <div class="login-left">
      <div class="brand">
        <div class="logo"><Icon name="cube" :size="30" /></div>
        <div>
          <div class="brand-name">Owl-cad</div>
          <div class="brand-sub">{{ tr('AI 驱动的 3D 建模工作台', 'AI-powered 3D modeling workbench') }}</div>
        </div>
      </div>
      <div class="features">
        <div class="feat"><div class="feat-ic"><Icon name="box" :size="20" /></div><div><b>{{ tr('塑胶外壳', 'Plastic Enclosures') }}</b><span>{{ tr('圆角壳体、螺丝柱、加强筋、散热格栅、接口开孔', 'Rounded shells, screw bosses, ribs, cooling vents and port cutouts') }}</span></div></div>
        <div class="feat"><div class="feat-ic"><Icon name="layers" :size="20" /></div><div><b>{{ tr('钣金外壳', 'Sheet Metal Enclosures') }}</b><span>{{ tr('折弯盒体与支架，自动生成展开图 DXF / SVG 与折弯参数', 'Bent boxes and brackets with automatic flat patterns (DXF / SVG) and bend parameters') }}</span></div></div>
        <div class="feat"><div class="feat-ic"><Icon name="gear" :size="20" /></div><div><b>{{ tr('机械零件', 'Mechanical Parts') }}</b><span>{{ tr('法兰、轴、齿轮、带轮、轴承座、散热片，内置 GB 标准孔表', 'Flanges, shafts, gears, pulleys, bearing housings and heatsinks with built-in GB hole tables') }}</span></div></div>
        <div class="feat"><div class="feat-ic"><Icon name="wrench" :size="20" /></div><div><b>{{ tr('支架 / 通用件', 'Brackets / General Parts') }}</b><span>{{ tr('L/U 形支架、安装板、工装夹具与任意创意零件', 'L/U brackets, mounting plates, fixtures and custom parts') }}</span></div></div>
        <div class="feat"><div class="feat-ic"><Icon name="doc" :size="20" /></div><div><b>{{ tr('导出即用', 'Ready-to-Use Exports') }}</b><span>{{ tr('STL 打印、STEP 编辑、展开图下料、带尺寸标注的 2D 工程图', 'STL for printing, STEP for editing, flat patterns for cutting and dimensioned 2D drawings') }}</span></div></div>
      </div>
      <div class="foot">Owl-cad · {{ tr('自用工程建模工具', 'Engineering modeling tool') }} · <a class="gh" href="https://github.com/CodeNightOwl/owl-cad" target="_blank" rel="noopener noreferrer">{{ tr('GitHub 开源仓库', 'GitHub Repository') }}</a></div>
    </div>

    <div class="login-right">
      <div class="login-wrap">
      <div class="m-brand">
        <div class="m-logo"><Icon name="cube" :size="24" /></div>
        <div>
          <div class="m-name">Owl-cad</div>
          <div class="m-sub">{{ tr('AI 驱动的 3D 建模工作台', 'AI-powered 3D modeling workbench') }}</div>
        </div>
      </div>
      <form class="login-card card" @submit.prevent="submit">
        <div class="tabs">
          <button type="button" :class="{ on: mode === 'login' }" @click="switchMode('login')">{{ tr('登录', 'Sign In') }}</button>
          <button type="button" :class="{ on: mode === 'register' }" @click="switchMode('register')">{{ tr('注册新账号', 'Create Account') }}</button>
        </div>

        <label class="field">
          <span>{{ tr('用户名', 'Username') }}</span>
          <input v-model="username" class="input" autocomplete="username" :placeholder="tr('字母、数字、中文均可', 'Letters, digits or Chinese characters')" maxlength="32" :autofocus="mode === 'login'" />
        </label>
        <label v-if="mode === 'register'" class="field">
          <span>{{ tr('显示名称（可选）', 'Display Name (optional)') }}</span>
          <input v-model="displayName" class="input" maxlength="32" :placeholder="tr('例如：张工', 'e.g. Alex Chen')" />
        </label>
        <label class="field">
          <span>{{ tr('密码', 'Password') }}</span>
          <input v-model="password" class="input" type="password" :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" :placeholder="tr('至少 6 位', 'At least 6 characters')" maxlength="128" />
        </label>
        <label v-if="mode === 'register'" class="field">
          <span>{{ tr('确认密码', 'Confirm Password') }}</span>
          <input v-model="password2" class="input" type="password" autocomplete="new-password" :placeholder="tr('再次输入密码', 'Re-enter password')" maxlength="128" />
        </label>

        <div v-if="err" class="err-box"><Icon name="warn" :size="16" />{{ err }}</div>

        <button class="btn btn-primary btn-lg submit" type="submit" :disabled="loading">
          <Icon v-if="loading" name="refresh" :size="18" class="spin" />
          {{ loading ? tr('请稍候…', 'Please wait…') : mode === 'login' ? tr('登录', 'Sign In') : tr('注册并登录', 'Sign Up & Sign In') }}
        </button>
        <div class="hint">
          {{ mode === 'login' ? tr('还没有账号？', "Don't have an account?") : tr('已有账号？', 'Already have an account?') }}
          <a href="javascript:void(0)" @click="switchMode(mode === 'login' ? 'register' : 'login')">{{ mode === 'login' ? tr('注册一个', 'Sign up') : tr('去登录', 'Sign in') }}</a>
        </div>
        <div v-if="mode === 'login'" class="def-hint">
          <Icon name="lock" :size="14" />
          <span v-if="lang === 'zh'">默认账号 <code>{{ DEFAULT_USER }}</code> 密码 <code>{{ DEFAULT_PWD }}</code> 已填好，直接点「登录」即可；登录后可在右上角菜单「修改密码」</span>
          <span v-else>Default account <code>{{ DEFAULT_USER }}</code> / password <code>{{ DEFAULT_PWD }}</code> are pre-filled — just click Sign In; you can change the password from the top-right menu after signing in</span>
        </div>
      </form>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page { display: flex; height: 100%; min-height: 100vh; position: relative; overflow: hidden; }
.login-lang { position: absolute; right: 18px; top: 16px; z-index: 5; }
.login-left {
  flex: 1.08; color: #e2e8f0; padding: 56px 64px; display: flex; flex-direction: column; justify-content: space-between; position: relative; overflow: hidden;
  background:
    radial-gradient(620px 520px at 100% 0%, rgba(99, 102, 241, 0.55), transparent 65%),
    radial-gradient(520px 480px at 0% 100%, rgba(34, 211, 238, 0.28), transparent 62%),
    linear-gradient(160deg, #070b18 0%, #0c1430 48%, #101a44 100%);
  border-right: 1px solid rgba(148, 163, 184, 0.14);
}
.login-left::after {
  content: ''; position: absolute; inset: 0;
  background-image:
    linear-gradient(rgba(148, 163, 184, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(148, 163, 184, 0.07) 1px, transparent 1px);
  background-size: 40px 40px; pointer-events: none;
  -webkit-mask-image: radial-gradient(ellipse 80% 70% at 60% 40%, #000 30%, transparent 100%);
  mask-image: radial-gradient(ellipse 80% 70% at 60% 40%, #000 30%, transparent 100%);
}
.login-left::before {
  content: ''; position: absolute; width: 380px; height: 380px; border-radius: 50%;
  border: 1px solid rgba(148, 163, 184, 0.18); right: -120px; bottom: -120px; pointer-events: none;
  box-shadow: 0 0 0 46px rgba(148, 163, 184, 0.04), 0 0 0 92px rgba(148, 163, 184, 0.025);
}
.brand { display: flex; align-items: center; gap: 16px; position: relative; z-index: 1; }
.logo {
  width: 58px; height: 58px; border-radius: 17px; background: var(--grad); display: flex; align-items: center; justify-content: center;
  color: #fff; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.35) inset, 0 12px 34px rgba(79, 108, 255, 0.55);
}
.brand-name { font-size: 30px; font-weight: 800; letter-spacing: 0.4px; color: #fff; line-height: 1.15; }
.brand-sub { font-size: 14px; color: #9fb0d0; margin-top: 2px; }
.features { display: flex; flex-direction: column; gap: 10px; position: relative; z-index: 1; max-width: 500px; }
.feat {
  display: flex; gap: 14px; align-items: center; padding: 12px 14px; border-radius: 16px;
  background: linear-gradient(120deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.025));
  border: 1px solid rgba(148, 163, 184, 0.16);
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  transition: border-color 0.2s, transform 0.2s, background 0.2s;
}
.feat:hover { border-color: rgba(129, 140, 248, 0.5); transform: translateX(4px); }
.feat-ic { width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--grad-soft); color: #a5b4fc; border: 1px solid rgba(129, 140, 248, 0.3); }
.feat b { display: block; font-size: 15.5px; color: #f1f5f9; margin-bottom: 1px; font-weight: 650; }
.feat span { font-size: 13px; color: #93a4c3; }
.foot { font-size: 12.5px; color: #64748b; position: relative; z-index: 1; letter-spacing: 0.03em; }
.foot .gh { color: #9fb0d0; text-decoration: none; border-bottom: 1px dashed rgba(159, 176, 208, 0.45); }
.foot .gh:hover { color: #fff; border-bottom-color: #fff; }

.login-right { flex: 1; display: flex; align-items: center; justify-content: center; padding: 32px; position: relative; z-index: 1; }
.login-card {
  width: 100%; max-width: 410px; padding: 32px 32px 26px; display: flex; flex-direction: column; gap: 15px;
  position: relative; border-radius: 24px;
  background: linear-gradient(180deg, rgba(26, 36, 64, 0.82) 0%, rgba(12, 18, 34, 0.9) 100%);
  border: 1px solid rgba(148, 163, 184, 0.2);
  box-shadow: 0 40px 100px rgba(0, 0, 0, 0.55), 0 1px 0 rgba(255, 255, 255, 0.06) inset;
  backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
  overflow: hidden;
}
.login-card::before {
  content: ''; position: absolute; left: 0; right: 0; top: 0; height: 2px;
  background: linear-gradient(90deg, transparent, #6366f1 25%, #22d3ee 75%, transparent);
  opacity: 0.9;
}
.login-card::after {
  content: ''; position: absolute; width: 300px; height: 300px; border-radius: 50%; right: -140px; top: -160px;
  background: radial-gradient(circle, rgba(99, 102, 241, 0.3), transparent 70%); pointer-events: none;
}
.tabs { display: flex; background: rgba(148, 163, 184, 0.09); border: 1px solid var(--border); border-radius: 13px; padding: 4px; margin-bottom: 6px; position: relative; z-index: 1; }
.tabs button { flex: 1; height: 38px; border: 0; background: transparent; border-radius: 10px; cursor: pointer; font-weight: 600; color: var(--text-2); transition: color 0.16s, background 0.16s; }
.tabs button:hover { color: var(--text); }
.tabs button.on { background: var(--grad); color: #fff; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.22) inset, 0 4px 14px rgba(79, 108, 255, 0.4); }
.field { display: flex; flex-direction: column; gap: 6px; position: relative; z-index: 1; }
.field span { font-size: 13px; font-weight: 600; color: var(--text-2); }
.field .input { height: 44px; border-radius: 12px; }
.err-box { display: flex; align-items: center; gap: 6px; background: var(--err-soft); color: #fca5a5; border: 1px solid rgba(248, 113, 113, 0.35); border-radius: 10px; padding: 9px 12px; font-size: 13px; position: relative; z-index: 1; }
.submit { width: 100%; margin-top: 8px; position: relative; z-index: 1; font-weight: 650; letter-spacing: 0.04em; }
.hint { text-align: center; font-size: 13px; color: var(--text-3); position: relative; z-index: 1; }
.def-hint { display: flex; align-items: flex-start; gap: 7px; background: rgba(148, 163, 184, 0.07); border: 1px dashed rgba(148, 163, 184, 0.3); border-radius: 12px; padding: 9px 12px; font-size: 12.5px; line-height: 1.65; color: var(--text-2); position: relative; z-index: 1; }
.def-hint :deep(svg) { flex-shrink: 0; margin-top: 3px; color: #8b9bb9; }
.def-hint code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: rgba(109, 124, 255, 0.18); border: 1px solid rgba(129, 140, 248, 0.35); color: #c7d0ff; padding: 1px 6px; border-radius: 5px; font-size: 12.5px; font-weight: 600; }

.login-wrap { width: 100%; max-width: 410px; display: flex; flex-direction: column; gap: 20px; position: relative; z-index: 1; }
.m-brand { display: none; align-items: center; gap: 13px; position: relative; }
.m-brand::before {
  content: ''; position: absolute; left: -90px; top: -60px; width: 260px; height: 200px; pointer-events: none;
  background: radial-gradient(closest-side, rgba(99, 102, 241, 0.35), transparent 75%);
}
.m-logo { width: 50px; height: 50px; border-radius: 15px; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.3) inset, 0 10px 28px rgba(79, 108, 255, 0.5); flex-shrink: 0; position: relative; }
.m-name { font-size: 25px; font-weight: 800; letter-spacing: 0.2px; line-height: 1.2; background: linear-gradient(90deg, #ffffff 20%, #b9c3ff 100%); -webkit-background-clip: text; background-clip: text; color: transparent; position: relative; }
.m-sub { font-size: 13px; color: var(--text-2); position: relative; }

@media (max-width: 860px) {
  .login-left { display: none; }
  .login-page { height: auto; min-height: 100vh; min-height: 100dvh; }
  .login-right {
    flex: 1; align-items: flex-start;
    padding: 20px 16px;
    padding-top: calc(28px + env(safe-area-inset-top));
    padding-bottom: calc(20px + env(safe-area-inset-bottom));
    padding-left: calc(16px + env(safe-area-inset-left));
    padding-right: calc(16px + env(safe-area-inset-right));
  }
  .login-wrap { margin: auto; gap: 20px; }
  .m-brand { display: flex; padding: 0 6px; }
}
@media (max-width: 420px) {
  .login-card { padding: 22px 18px 18px; gap: 13px; border-radius: 22px; }
  .tabs button { height: 40px; }
  .field .input { height: 46px; }
  .m-name { font-size: 23px; }
  .m-sub { font-size: 12.5px; }
}
</style>
