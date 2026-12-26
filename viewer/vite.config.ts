import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  base: "./", // served from the Python package by `infraviz serve` at any path
  server: { fs: { allow: [".."] } }, // schema/ and examples/ live outside viewer/
  test: { include: ["src/**/*.test.ts"] },
});
