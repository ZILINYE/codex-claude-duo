import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

// The page lives in ui/; Tauri loads the built files from ui-dist/.
export default defineConfig({
  root: "ui",
  plugins: [svelte()],
  clearScreen: false,
  server: { port: 5173, strictPort: true },
  build: { outDir: "../ui-dist", emptyOutDir: true, target: "es2022", chunkSizeWarningLimit: 600 },
});
