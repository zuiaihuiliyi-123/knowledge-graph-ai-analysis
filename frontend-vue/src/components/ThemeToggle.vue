<template>
  <button
    type="button"
    class="theme-toggle"
    :title="`主题：${modeLabel}（点击切换）`"
    :aria-label="`切换主题，当前模式：${modeLabel}`"
    @click="cycleTheme"
  >
    <el-icon aria-hidden="true">
      <Monitor v-if="mode === 'system'" />
      <Sunny v-else-if="mode === 'light'" />
      <Moon v-else />
    </el-icon>
    <span class="theme-toggle-label">{{ modeLabel }}</span>
  </button>
</template>

<script setup>
import { Monitor, Sunny, Moon } from '@element-plus/icons-vue'
import { useTheme } from '../composables/useTheme'

const { mode, modeLabel, cycleTheme } = useTheme()
</script>

<style scoped>
.theme-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 11px;
  border: 1px solid var(--border-light);
  border-radius: 10px;
  background: var(--bg-card);
  color: var(--text-regular);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition: color .2s ease, border-color .2s ease, background-color .2s ease;
}
.theme-toggle:hover {
  color: var(--brand-600);
  border-color: var(--brand-300);
  background: var(--bg-hover);
}
.theme-toggle .el-icon {
  font-size: 16px;
}
@media (max-width: 600px) {
  .theme-toggle {
    padding: 0 9px;
  }
  .theme-toggle-label {
    display: none;
  }
}
</style>
