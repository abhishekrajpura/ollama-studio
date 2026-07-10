import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The dev server proxies all /api calls to the FastAPI backend on :8000,
// so the frontend can use same-origin relative URLs everywhere.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        // 127.0.0.1 (not localhost) avoids Node resolving to IPv6 ::1, where
        // the uvicorn backend isn't listening.
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
