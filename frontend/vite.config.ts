import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      strategies: "injectManifest",
      srcDir: "src",
      filename: "sw.ts",
      injectManifest: { globPatterns: ["**/*.{js,css,html,png,svg,webmanifest}", "**/*latin-{400,600,700,800-italic,900-italic}-*.woff2", "**/*latin-{400,600,700}-normal.woff2", "**/*latin-{800,900}-italic.woff2"] },
      includeAssets: ["icon.svg"],
      manifest: {
        name: "Teachers — Cours à domicile",
        short_name: "Teachers",
        description: "Suivi des cours à domicile au Cameroun",
        lang: "fr",
        theme_color: "#0E1726",
        background_color: "#EEF1EE",
        display: "standalone",
        start_url: "/",
        id: "/",
        scope: "/",
        orientation: "portrait",
        categories: ["education"],
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
    }),
  ],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000", "/admin": "http://127.0.0.1:8000", "/static": "http://127.0.0.1:8000" },
  },
});
