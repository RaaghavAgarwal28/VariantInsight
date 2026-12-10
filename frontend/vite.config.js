import { defineConfig } from 'vite'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

// The real site lives in ../static/index.html (served by FastAPI).
// This config makes `npm run dev` open that same site and proxies
// all /api/* requests to the FastAPI backend running on port 8000.
export default defineConfig({
  // Use the static/ folder as the Vite root — no React bundling needed
  root: path.resolve(__dirname, '../static'),

  server: {
    port: 5173,
    proxy: {
      // Forward all API calls to the FastAPI server
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      // Forward VCF upload endpoint
      '/upload': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },

  build: {
    // Output built files to frontend/dist
    outDir: path.resolve(__dirname, 'dist'),
    emptyOutDir: true,
  },
})

