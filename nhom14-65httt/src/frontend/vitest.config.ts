import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    // Tránh tranh CPU giữa các bộ UI nặng dẫn đến timeout giả khi chạy toàn bộ.
    maxWorkers: 2,
    include: ["tests/**/*.test.{ts,tsx}"],
    environment: "jsdom",
    restoreMocks: true,
    clearMocks: true,
  },
});
