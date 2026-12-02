import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// VITE_BASE=/apps/nivesh/ builds for hosting under the hub; the default serves at the root.
export default defineConfig(({ mode }) => ({
  base: loadEnv(mode, ".", "VITE_").VITE_BASE ?? "/",
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
}));
