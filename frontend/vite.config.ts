import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
const DEMO = process.env.VITE_DEMO === '1'

export default defineConfig({
  // The public demo build talks to the demo backend (in-memory sample data).
  define: DEMO
    ? { 'import.meta.env.VITE_API_URL': JSON.stringify('https://eduflow-demo-api.vercel.app') }
    : {},
  plugins: [
    react(),
    {
      // The public demo build (VITE_DEMO=1) carries its own page title.
      name: 'demo-title',
      transformIndexHtml: (html) =>
        DEMO
          ? html.replace(/<title>.*<\/title>/, '<title>EduFlow Demo</title>')
          : html,
    },
  ],
})
