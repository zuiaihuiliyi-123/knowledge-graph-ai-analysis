import { defineConfig } from 'vitest/config'

/**
 * 前端单元测试（不依赖浏览器与后端）。
 *
 * 只覆盖 `src/utils/` 里的纯函数：它们被教师端 / 学生端 / 管理端共用，
 * 一旦回归影响面很大且最容易用单测锁住。组件级交互仍由 Playwright e2e 覆盖。
 * 目录刻意用 `tests-unit/`，避免与 Playwright 的 `tests/` 互相收集。
 */
export default defineConfig({
  test: {
    include: ['tests-unit/**/*.spec.js'],
    environment: 'node',
  },
})
