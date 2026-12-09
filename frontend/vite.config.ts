import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    {
      // The public demo build (VITE_DEMO=1) carries its own page title.
      name: 'demo-title',
      transformIndexHtml: (html) =>
        process.env.VITE_DEMO === '1'
          ? html.replace(/<title>.*<\/title>/, '<title>EduFlow Demo</title>')
          : html,
    },
  ],
})
