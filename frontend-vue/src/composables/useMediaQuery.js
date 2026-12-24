import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * 响应式媒体查询（组合式 API 版本），供布局与组件按视口切换形态。
 *
 * 用法：
 *   const isMobile = useMediaQuery('(max-width: 900px)')
 *   // 模板中直接使用 isMobile.value（模板自动解包）
 *
 * 说明：
 * - 初始值在模块加载时即按当前视口计算，避免首屏先渲染桌面布局再切换导致闪动；
 * - SSR / 单元测试环境没有 matchMedia 时固定返回 false；
 * - 卸载时移除监听，避免组件销毁后仍持有 mql 引用。
 */
export function useMediaQuery(query) {
  const getInitial = () => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
    return window.matchMedia(query).matches
  }

  const matches = ref(getInitial())
  let mql = null

  const update = (event) => {
    matches.value = event.matches
  }

  onMounted(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    mql = window.matchMedia(query)
    matches.value = mql.matches
    // 兼容旧版 Safari（只支持 addListener）
    if (typeof mql.addEventListener === 'function') mql.addEventListener('change', update)
    else mql.addListener(update)
  })

  onBeforeUnmount(() => {
    if (!mql) return
    if (typeof mql.removeEventListener === 'function') mql.removeEventListener('change', update)
    else mql.removeListener(update)
    mql = null
  })

  return matches
}
