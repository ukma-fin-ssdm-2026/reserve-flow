import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// VITE_BASE — шлях, з якого сайт роздається (на GitHub Pages: /reserve-flow/app/).
// У розробці запити /api/* проксіюються на локальний FastAPI (порт 3000), тож CORS не потрібен.
export default defineConfig({
  base: process.env.VITE_BASE || "/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:3000" },
  },
  test: {
    environment: "jsdom",
  },
});
