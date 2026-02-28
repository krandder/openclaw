import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 3001,
    proxy: {
      "/api/taskcore": {
        target: "http://127.0.0.1:18800",
        rewrite: (pathValue) => pathValue.replace(/^\/api\/taskcore/, ""),
      },
      "/api/dashboard": {
        target: "http://127.0.0.1:18801",
        rewrite: (pathValue) => pathValue.replace(/^\/api\/dashboard/, ""),
      },
    },
  },
});
