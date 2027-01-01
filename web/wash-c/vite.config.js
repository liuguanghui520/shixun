import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/pv/', plugins: [vue()],
  cacheDir: '.test-run/vite',
  server: { host: '127.0.0.1' },
  build: { outDir: '../../build/web-wash-c/pv', emptyOutDir: false, chunkSizeWarningLimit: 650 }
})
