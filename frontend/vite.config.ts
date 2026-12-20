import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The SPA always calls same-origin /api/... so session + CSRF cookies are
// first-party. Locally Vite proxies to Django; on Vercel, the root vercel.json
// routes /api/* to the Django service on the same domain.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
})
