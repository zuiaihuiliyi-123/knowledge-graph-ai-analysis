import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import { fileURLToPath, URL } from 'node:url'

// 前端开发服务器：将 /api 与 /health 代理到 FastAPI 后端，避免跨域问题
export default defineConfig({
  plugins: [
    vue(),
    tailwindcss(),
    // Element Plus 按需引入：模板里用到的组件/指令及其样式由插件自动注入，
    // 不再在 main.js 里整包 app.use(ElementPlus) + 引入全量 CSS。
    Components({
      resolvers: [ElementPlusResolver()],
      dts: false,
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        // 拆分 Vue 核心库，避免单个 chunk 过大。
        // 注意：不要把 @antv/g6 单独列成 manualChunk —— 它自身依赖的公共模块会被
        // 一起划入该块，导致首屏入口为了一个小工具函数就静态引用整个 1.4MB 的 G6 块。
        // 交给 Rollup 处理，G6 只随图谱相关页面按需加载。
        manualChunks: {
          'vendor-vue': ['vue', 'vue-router', 'pinia'],
        },
      },
    },
  },
})
