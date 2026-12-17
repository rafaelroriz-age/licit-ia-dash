import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Publicado em https://rafaelroriz-age.github.io/licit-ia-dash/
export default defineConfig({
  base: "/licit-ia-dash/",
  plugins: [react()],
});
