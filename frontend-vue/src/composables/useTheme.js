import { computed, ref, watch } from 'vue'

/**
 * 主题偏好：'system' 跟随系统 / 'light' 浅色 / 'dark' 深色。
 * 单例状态，所有 ThemeToggle 与图谱画布共享同一份。
 */
const STORAGE_KEY = 'kg_theme'
const MODES = ['system', 'light', 'dark']
const MODE_LABELS = { system: '跟随系统', light: '浅色', dark: '深色' }
const THEME_COLORS = { light: '#f3f5fb', dark: '#0b1020' }

const mode = ref('system')
const systemDark = ref(false)
let initialized = false
let media = null

function readMode() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return MODES.includes(raw) ? raw : 'system'
  } catch {
    return 'system'
  }
}

function applyToDocument() {
  const dark = mode.value === 'dark' || (mode.value === 'system' && systemDark.value)
  const root = document.documentElement
  root.classList.toggle('dark', dark)
  root.dataset.themeMode = mode.value
  root.style.colorScheme = dark ? 'dark' : 'light'
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute('content', dark ? THEME_COLORS.dark : THEME_COLORS.light)
  return dark
}

function onSystemChange(event) {
  systemDark.value = event.matches
  applyToDocument()
}

/**
 * 在入口处调用一次（可多次安全调用）：
 * 恢复用户偏好，监听系统深色模式，并把变化同步到 <html class="dark">。
 */
export function initTheme() {
  if (initialized || typeof window === 'undefined') return
  initialized = true
  const mediaQuery = window.matchMedia?.('(prefers-color-scheme: dark)')
  media = mediaQuery || null
  systemDark.value = !!media?.matches
  mode.value = readMode()
  applyToDocument()
  if (media?.addEventListener) media.addEventListener('change', onSystemChange)
  else if (media?.addListener) media.addListener(onSystemChange) // Safari < 14
  // 首次初始化后，用户每次点击都持久化；初始化本身不写入，避免替用户“固定”系统模式
  watch(mode, () => {
    applyToDocument()
    try {
      localStorage.setItem(STORAGE_KEY, mode.value)
    } catch {
      /* 隐私模式下不可写时只影响记忆，不影响本次会话换肤 */
    }
  })
}

export function useTheme() {
  initTheme()
  const isDark = computed(() => mode.value === 'dark' || (mode.value === 'system' && systemDark.value))
  const modeLabel = computed(() => MODE_LABELS[mode.value] || MODE_LABELS.system)
  function setTheme(next) {
    if (MODES.includes(next)) mode.value = next
  }
  function cycleTheme() {
    const index = MODES.indexOf(mode.value)
    mode.value = MODES[(index + 1) % MODES.length]
  }
  return { mode, systemDark, isDark, modeLabel, setTheme, cycleTheme }
}
