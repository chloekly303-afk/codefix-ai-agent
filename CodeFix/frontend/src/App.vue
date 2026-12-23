<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { api, money } from './api'
import { animationsEnabled } from './motion'

// 全局配置：单价、支付模式、模型状态（页脚与首页会用到）
const meta = ref({ price: 9.9, pay_mode: 'mock', llm_enabled: false })

// ---------------- 主题：明 / 暗 ----------------
const savedTheme = localStorage.getItem('codefix_theme') === 'dark' ? 'dark' : 'light'
const theme = ref(savedTheme)
document.documentElement.dataset.theme = savedTheme

function applyTheme(value) {
  document.documentElement.dataset.theme = value
  try {
    localStorage.setItem('codefix_theme', value)
  } catch (error) {
    // 隐私模式下 localStorage 可能不可用，忽略即可
  }
}

// ---------------- 偏好设置 ----------------
const defaultSettings = { motion: true, compact: false, footer: true }
const settings = ref({ ...defaultSettings })
try {
  const saved = JSON.parse(localStorage.getItem('codefix_settings') || '{}')
  settings.value = { ...defaultSettings, ...saved }
} catch (error) {
  settings.value = { ...defaultSettings }
}

const settingItems = [
  { key: 'motion', label: '界面动效', desc: '列表让位、卡片堆叠与展开收起动画' },
  { key: 'compact', label: '紧凑视图', desc: '压缩页面与列表留白，一屏看到更多记录' },
  { key: 'footer', label: '显示页脚', desc: '在页面底部展示支付模式与模型状态' },
]

const settingsOpen = ref(false)
const rippleKeys = ref([])
let rippleTimers = []

function applySettings() {
  const root = document.documentElement
  root.dataset.motion = settings.value.motion ? 'on' : 'off'
  root.dataset.compact = settings.value.compact ? 'on' : 'off'
}
applySettings()

watch(
  settings,
  () => {
    applySettings()
    try {
      localStorage.setItem('codefix_settings', JSON.stringify(settings.value))
    } catch (error) {
      // 忽略存储失败
    }
  },
  { deep: true },
)

function toggleSetting(key) {
  settings.value = { ...settings.value, [key]: !settings.value[key] }
  // 同组其它开关只做涟漪震动反馈，状态保持不变
  rippleTimers.forEach((timer) => clearTimeout(timer))
  rippleTimers = []
  rippleKeys.value = []
  settingItems
    .filter((item) => item.key !== key)
    .forEach((item, index) => {
      rippleTimers.push(
        setTimeout(() => {
          rippleKeys.value = [...rippleKeys.value, item.key]
          rippleTimers.push(
            setTimeout(() => {
              rippleKeys.value = rippleKeys.value.filter((k) => k !== item.key)
            }, 560),
          )
        }, 90 * (index + 1)),
      )
    })
}

// ---------------- 主题切换：从点击位置圆形裁切扩散 ----------------
function toggleTheme(event) {
  const next = theme.value === 'dark' ? 'light' : 'dark'
  const x = event?.clientX ?? window.innerWidth - 48
  const y = event?.clientY ?? 42

  if (!animationsEnabled()) {
    theme.value = next
    applyTheme(next)
    return
  }

  if (typeof document.startViewTransition === 'function') {
    const transition = document.startViewTransition(async () => {
      theme.value = next
      applyTheme(next)
      await nextTick()
    })
    transition.ready
      .then(() => {
        const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
        document.documentElement.animate(
          {
            clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`],
          },
          {
            duration: 560,
            easing: 'cubic-bezier(.4, 0, .2, 1)',
            pseudoElement: '::view-transition-new(root)',
          },
        )
      })
      .catch(() => {
        // 过渡被浏览器取消时直接结束即可
      })
    return
  }

  // 不支持 View Transitions 的浏览器：用一层纯色圆形遮罩做同样的裁切扩散
  const overlay = document.createElement('div')
  overlay.className = 'theme-ripple'
  overlay.style.background = next === 'dark' ? '#0e1513' : '#f5f6f2'
  overlay.style.clipPath = `circle(0px at ${x}px ${y}px)`
  document.body.appendChild(overlay)
  const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
  const anim = overlay.animate(
    {
      clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`],
    },
    { duration: 480, easing: 'cubic-bezier(.4, 0, .2, 1)' },
  )
  anim.onfinish = () => {
    theme.value = next
    applyTheme(next)
    overlay.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 180 }).onfinish = () => overlay.remove()
  }
}

function onDocPointerDown(event) {
  if (!settingsOpen.value) return
  if (event.target.closest('.header-tools')) return
  settingsOpen.value = false
}

onMounted(async () => {
  document.addEventListener('pointerdown', onDocPointerDown)
  try {
    meta.value = await api.getConfig()
  } catch (error) {
    // 后端未启动时仍然展示页面，交互时再提示
    console.warn('读取配置失败：', error.message)
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointerDown)
  rippleTimers.forEach((timer) => clearTimeout(timer))
})
</script>

<template>
  <div class="app-shell">
    <header class="site-header">
      <div class="container header-inner">
        <RouterLink to="/" class="brand">
          <span class="brand-mark">&lt;/&gt;</span>
          <span class="brand-text">
            CodeFix
            <small>AI 代码诊断智能体</small>
          </span>
        </RouterLink>

        <nav class="nav">
          <RouterLink to="/" exact-active-class="active">首页</RouterLink>
          <RouterLink to="/input" active-class="active">开始诊断</RouterLink>
          <RouterLink to="/history" active-class="active">历史记录</RouterLink>
        </nav>

        <div class="header-badge">
          <span class="badge-dot"></span>
          Skill Pay · 一次买断
        </div>

        <div class="header-tools">
          <button
            class="icon-btn"
            type="button"
            :aria-label="theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'"
            :title="theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'"
            @click="toggleTheme"
          >
            <svg v-if="theme === 'dark'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="4.2" />
              <path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6" stroke-linecap="round" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M20.4 14.6A8.6 8.6 0 0 1 9.4 3.6a8.6 8.6 0 1 0 11 11Z" stroke-linejoin="round" />
            </svg>
          </button>

          <button
            class="icon-btn"
            type="button"
            aria-label="偏好设置"
            title="偏好设置"
            :class="{ active: settingsOpen }"
            @click.stop="settingsOpen = !settingsOpen"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M4 7h9M17 7h3M4 17h3M11 17h9" stroke-linecap="round" />
              <circle cx="15" cy="7" r="2.1" />
              <circle cx="9" cy="17" r="2.1" />
            </svg>
          </button>

          <Transition name="fade">
            <div v-if="settingsOpen" class="settings-pop" @click.stop>
              <div class="settings-head">
                <strong>偏好设置</strong>
                <button class="settings-close" type="button" aria-label="关闭" @click="settingsOpen = false">×</button>
              </div>
              <p class="settings-sub">切换一个开关时，同组其它开关会做涟漪震动反馈，但状态保持不变。</p>
              <div
                v-for="item in settingItems"
                :key="item.key"
                class="setting-row"
                :class="{ ripple: rippleKeys.includes(item.key) }"
              >
                <span class="setting-copy">
                  <strong>{{ item.label }}</strong>
                  <small>{{ item.desc }}</small>
                </span>
                <button
                  type="button"
                  role="switch"
                  class="switch"
                  :class="{ on: settings[item.key] }"
                  :aria-checked="settings[item.key]"
                  :aria-label="item.label"
                  @click="toggleSetting(item.key)"
                >
                  <span class="switch-knob"></span>
                </button>
              </div>
            </div>
          </Transition>
        </div>
      </div>
    </header>

    <main class="site-main">
      <RouterView />
    </main>

    <footer v-show="settings.footer" class="site-footer">
      <div class="container footer-inner">
        <div class="footer-brand">
          <strong>CodeFix</strong>
          <span>支付宝 PAYATHON 2026 · 赛道 Skill Pay · 一次买断 AI 技能</span>
        </div>
        <div class="footer-meta">
          <span>买断 {{ money(meta.price) }} · 永久使用</span>
          <span>{{ meta.pay_mode === 'mock' ? '演示支付模式' : '支付宝真实支付' }}</span>
          <span>{{ meta.llm_enabled ? 'DeepSeek-Coder 已接入' : '本地规则引擎' }}</span>
        </div>
      </div>
    </footer>
  </div>
</template>

<style>
/* ================= 设计变量 ================= */
:root {
  --bg: #f5f6f2;
  --surface: #ffffff;
  --surface-soft: #fafbf7;
  --ink: #1b2320;
  --ink-soft: #3d4a45;
  --muted: #6b7873;
  --line: #e2e6df;
  --line-strong: #cfd6cc;
  --accent: #0f766e;
  --accent-dark: #0b5c56;
  --accent-soft: #e5f3f0;
  --amber: #b45309;
  --amber-soft: #fdf3e3;
  --danger: #b42318;
  --danger-soft: #fdeceb;
  --code-bg: #13201d;
  --header-bg: rgba(245, 246, 242, 0.86);
  --brand-bg: var(--ink);
  --brand-ink: #d9f5ef;
  --nav-active-bg: var(--ink);
  --nav-active-ink: #f4faf8;
  --btn-primary-bg: var(--accent);
  --btn-primary-ink: #ffffff;
  --btn-dark-bg: var(--ink);
  --btn-dark-ink: #f5faf8;
  --stack-top: 80px;
  --shadow-sm: 0 1px 2px rgba(24, 39, 34, 0.06);
  --shadow-md: 0 12px 30px -18px rgba(24, 39, 34, 0.35);
  --radius-sm: 8px;
  --radius: 14px;
  --radius-lg: 20px;
  --font-sans: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", "Source Han Sans SC", system-ui, -apple-system, sans-serif;
  --font-mono: "JetBrains Mono", "Cascadia Code", "SFMono-Regular", Consolas, "Liberation Mono", monospace;
}

html[data-theme='dark'] {
  --bg: #0e1513;
  --surface: #16201d;
  --surface-soft: #1b2724;
  --ink: #e8f0ed;
  --ink-soft: #c2d2cc;
  --muted: #8fa39c;
  --line: #263430;
  --line-strong: #34463f;
  --accent: #2dd4bf;
  --accent-dark: #5eead4;
  --accent-soft: rgba(45, 212, 191, 0.14);
  --amber: #f5b45f;
  --amber-soft: rgba(245, 180, 95, 0.14);
  --danger: #f97066;
  --danger-soft: rgba(249, 112, 102, 0.16);
  --code-bg: #0a1210;
  --header-bg: rgba(14, 21, 19, 0.86);
  --brand-bg: #134e4a;
  --brand-ink: #99f6e4;
  --nav-active-bg: #e8f0ed;
  --nav-active-ink: #0b2b26;
  --btn-primary-bg: #14b8a6;
  --btn-primary-ink: #04221d;
  --btn-dark-bg: #e8f0ed;
  --btn-dark-ink: #10201b;
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.4);
  --shadow-md: 0 18px 40px -22px rgba(0, 0, 0, 0.7);
}

/* ================= 基础重置 ================= */
*,
*::before,
*::after {
  box-sizing: border-box;
}

html {
  scroll-behavior: smooth;
}

body {
  margin: 0;
  background:
    radial-gradient(circle at 12% -8%, rgba(15, 118, 110, 0.08), transparent 42%),
    radial-gradient(circle at 92% 0%, rgba(180, 83, 9, 0.05), transparent 34%),
    var(--bg);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 15px;
  line-height: 1.7;
  -webkit-font-smoothing: antialiased;
}

h1,
h2,
h3,
h4,
p {
  margin: 0;
}

a {
  color: inherit;
  text-decoration: none;
}

button,
input,
textarea {
  font-family: inherit;
  font-size: inherit;
  color: inherit;
}

button {
  cursor: pointer;
}

pre,
code {
  font-family: var(--font-mono);
}

.container {
  width: min(1120px, calc(100% - 48px));
  margin: 0 auto;
}

/* ================= 顶栏 ================= */
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.site-header {
  position: sticky;
  top: 0;
  z-index: 30;
  background: var(--header-bg);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--line);
}

.header-inner {
  height: 68px;
  display: flex;
  align-items: center;
  gap: 32px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 700;
  font-size: 19px;
  letter-spacing: -0.02em;
}

.brand-mark {
  display: inline-grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--brand-bg);
  color: var(--brand-ink);
  font-family: var(--font-mono);
  font-size: 14px;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.08);
  transition: background 0.3s ease, color 0.3s ease;
}

.brand-text {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.brand-text small {
  font-size: 12px;
  font-weight: 500;
  color: var(--muted);
  letter-spacing: 0;
}

.nav {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
}

.nav a {
  padding: 7px 14px;
  border-radius: 999px;
  color: var(--ink-soft);
  font-size: 14px;
  transition: background 0.18s ease, color 0.18s ease;
}

.nav a:hover {
  background: rgba(15, 118, 110, 0.08);
  color: var(--accent-dark);
}

.nav a.active {
  background: var(--nav-active-bg);
  color: var(--nav-active-ink);
}

.header-badge {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--surface);
  font-size: 12px;
  color: var(--ink-soft);
  white-space: nowrap;
}

.badge-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  box-shadow: 0 0 0 3px rgba(15, 118, 110, 0.14);
}

/* ================= 顶栏工具 ================= */
.header-tools {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
}

.icon-btn {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  background: var(--surface);
  color: var(--ink-soft);
  transition: color 0.18s ease, border-color 0.18s ease, background 0.18s ease, transform 0.18s ease;
}

.icon-btn:hover {
  color: var(--accent-dark);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.icon-btn:active {
  transform: scale(0.94);
}

.icon-btn.active {
  color: var(--accent-dark);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.icon-btn svg {
  width: 17px;
  height: 17px;
}

.settings-pop {
  position: absolute;
  top: calc(100% + 12px);
  right: 0;
  width: 304px;
  padding: 16px;
  border: 1px solid var(--line-strong);
  border-radius: 14px;
  background: var(--surface);
  box-shadow: 0 26px 60px -28px rgba(10, 25, 20, 0.45);
  z-index: 40;
}

.settings-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.settings-head strong {
  font-size: 14px;
}

.settings-close {
  width: 26px;
  height: 26px;
  border: 0;
  border-radius: 7px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 16px;
  line-height: 1;
}

.settings-close:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

.settings-sub {
  margin: 6px 0 10px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--muted);
}

.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 6px;
  border-radius: 10px;
}

.setting-row + .setting-row {
  border-top: 1px dashed var(--line);
}

.setting-copy {
  min-width: 0;
}

.setting-copy strong {
  display: block;
  font-size: 13px;
  font-weight: 600;
}

.setting-copy small {
  display: block;
  font-size: 11px;
  line-height: 1.55;
  color: var(--muted);
}

.setting-row.ripple {
  animation: settingShake 0.5s cubic-bezier(0.36, 0.07, 0.19, 0.97);
}

.setting-row.ripple .switch::after {
  content: "";
  position: absolute;
  inset: -6px;
  border-radius: 999px;
  border: 1px solid var(--accent);
  opacity: 0;
  animation: rippleRing 0.55s ease-out;
}

@keyframes settingShake {
  0%,
  100% {
    transform: translateX(0);
  }
  25% {
    transform: translateX(-3px);
  }
  50% {
    transform: translateX(3px);
  }
  75% {
    transform: translateX(-1.5px);
  }
}

@keyframes rippleRing {
  0% {
    opacity: 0.55;
    transform: scale(0.82);
  }
  100% {
    opacity: 0;
    transform: scale(1.3);
  }
}

.switch {
  position: relative;
  width: 42px;
  height: 24px;
  flex: none;
  padding: 0;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--surface-soft);
  transition: background 0.22s ease, border-color 0.22s ease;
}

.switch-knob {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--muted);
  transition: transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1), background 0.22s ease;
}

.switch.on {
  background: var(--accent);
  border-color: var(--accent);
}

.switch.on .switch-knob {
  transform: translateX(18px);
  background: #ffffff;
}

/* ================= 主题切换过渡 ================= */
::view-transition-old(root),
::view-transition-new(root) {
  animation: none;
  mix-blend-mode: normal;
}

::view-transition-old(root) {
  z-index: 1;
}

::view-transition-new(root) {
  z-index: 2;
}

html.theme-ripple,
.theme-ripple {
  position: fixed;
  inset: 0;
  z-index: 200;
  pointer-events: none;
}

/* ================= 主体与页脚 ================= */
.site-main {
  flex: 1;
  padding: 40px 0 72px;
}

.site-footer {
  border-top: 1px solid var(--line);
  background: var(--surface-soft);
  padding: 22px 0;
}

.footer-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 12.5px;
  color: var(--muted);
}

.footer-brand {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.footer-brand strong {
  color: var(--ink);
  font-size: 14px;
}

.footer-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.footer-meta span {
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
}

/* ================= 通用组件 ================= */
.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: 44px;
  padding: 0 22px;
  border: 1px solid transparent;
  border-radius: 11px;
  font-size: 14.5px;
  font-weight: 600;
  transition: transform 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
  white-space: nowrap;
}

.btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.btn-primary {
  background: var(--btn-primary-bg);
  color: var(--btn-primary-ink);
  box-shadow: 0 8px 18px -10px rgba(15, 118, 110, 0.8);
}

.btn-primary:not(:disabled):hover {
  background: var(--accent-dark);
  transform: translateY(-1px);
}

.btn-dark {
  background: var(--btn-dark-bg);
  color: var(--btn-dark-ink);
}

.btn-dark:not(:disabled):hover {
  background: var(--ink-soft);
  transform: translateY(-1px);
}

.btn-ghost {
  background: var(--surface);
  border-color: var(--line-strong);
  color: var(--ink-soft);
}

.btn-ghost:not(:disabled):hover {
  border-color: var(--accent);
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.btn-sm {
  height: 36px;
  padding: 0 14px;
  font-size: 13px;
  border-radius: 9px;
}

.tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  color: var(--ink-soft);
  font-size: 12px;
  font-weight: 500;
  line-height: 1.6;
}

.tag-accent {
  background: var(--accent-soft);
  border-color: transparent;
  color: var(--accent-dark);
}

.tag-amber {
  background: var(--amber-soft);
  border-color: transparent;
  color: var(--amber);
}

.tag-danger {
  background: var(--danger-soft);
  border-color: transparent;
  color: var(--danger);
}

.mono {
  font-family: var(--font-mono);
}

.muted {
  color: var(--muted);
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--accent-dark);
}

.eyebrow::before {
  content: "";
  width: 18px;
  height: 2px;
  background: var(--accent);
  border-radius: 2px;
}

.section-title {
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.page-head {
  margin-bottom: 26px;
}

.page-head h1 {
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.03em;
  margin-top: 8px;
}

.page-head p {
  margin-top: 6px;
  color: var(--muted);
}

.code-panel {
  margin: 0;
  background: var(--code-bg);
  color: #d7e6e1;
  border-radius: var(--radius);
  padding: 18px 20px;
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.75;
  white-space: pre;
}

.code-panel .code-line {
  display: block;
  min-height: 1.75em;
}

.spinner {
  width: 18px;
  height: 18px;
  border: 2px solid rgba(255, 255, 255, 0.35);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* ================= 深色主题局部适配 ================= */
html[data-theme='dark'] body .cta {
  background: #131d1a;
  border-color: #263430;
  color: #eef7f4;
}

html[data-theme='dark'] body .cta p {
  color: #9db4ac;
}

html[data-theme='dark'] body .cta .btn-dark {
  background: #eef7f4;
  color: #10201b;
}

html[data-theme='dark'] body .preview-error span {
  color: #e0a8a2;
}

html[data-theme='dark'] body .preview-fix code {
  color: #9df0e2;
}

html[data-theme='dark'] body .mock-tip {
  color: #f0c890;
}

html[data-theme='dark'] body .tab.active {
  background: #e8f0ed;
  color: #0b2b26;
}

html[data-theme='dark'] body .empty-mark {
  background: #12332c;
  color: #86e8d6;
}

html[data-theme='dark'] body .toast {
  background: #e8f0ed;
  color: #10201b;
}

html[data-theme='dark'] .alipay-mark {
  color: #ffffff;
}

/* ================= 紧凑视图 ================= */
html[data-compact='on'] .site-main {
  padding: 24px 0 48px;
}

html[data-compact='on'] .site-main .history-item {
  padding: 10px 12px;
}

html[data-compact='on'] .site-main .block {
  padding: 18px;
}

html[data-compact='on'] .site-main .stats-row {
  margin-bottom: 12px;
}

/* ================= 动效降级 ================= */
html[data-motion='off'] *,
html[data-motion='off'] *::before,
html[data-motion='off'] *::after {
  animation-duration: 0.001ms !important;
  animation-iteration-count: 1 !important;
  transition-duration: 0.001ms !important;
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: 0.001ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.001ms !important;
    scroll-behavior: auto !important;
  }
}

/* ================= 响应式 ================= */
@media (max-width: 860px) {
  .container {
    width: calc(100% - 32px);
  }

  .header-inner {
    height: auto;
    padding: 12px 0;
    flex-wrap: wrap;
    gap: 10px 16px;
  }

  .header-badge {
    display: none;
  }

  .nav {
    order: 3;
    width: 100%;
    margin-left: 0;
    overflow-x: auto;
  }

  .header-tools {
    margin-left: auto;
  }

  .settings-pop {
    width: min(320px, calc(100vw - 32px));
  }

  .site-main {
    padding: 26px 0 52px;
  }

  .page-head h1 {
    font-size: 25px;
  }

  :root {
    --stack-top: 114px;
  }
}
</style>
