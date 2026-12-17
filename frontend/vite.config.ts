import { defineConfig, loadEnv, type ProxyOptions } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'BOOKTURES_')

  const backend = new URL(
    env.BOOKTURES_BACKEND_URL || 'http://127.0.0.1:8000'
  )

  if (
    !['http:', 'https:'].includes(backend.protocol) ||
    backend.username ||
    backend.password ||
    backend.pathname !== '/' ||
    backend.search ||
    backend.hash
  ) {
    throw new Error('Invalid Booktures backend URL')
  }

  const proxy: Record<string, ProxyOptions> = {
    '^/api(?:/|$)': {
      target: backend.origin,
      changeOrigin: true,
      rewrite: (path) => path.replace(/^\/api/, ''),
    },
  }

  return {
    plugins: [react(), tailwindcss()],

    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,

      proxy,
    },
    preview: { proxy },
  }
})
