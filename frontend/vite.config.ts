import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Inside Docker Compose the API is reachable at http://backend:8000.
// Proxying /api keeps the browser on a single origin, so session and CSRF
// cookies work without CORS.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      // Uploaded files (book covers), served by Django in development.
      '/media': { target: apiTarget, changeOrigin: true },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    // Form tests type a lot; the 5 s default fails on busy machines and CI runners.
    testTimeout: 15000,
  },
})
