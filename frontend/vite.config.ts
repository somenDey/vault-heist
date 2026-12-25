/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    // A busy laptop can take several seconds over a test that waits for Gus to finish talking.
    testTimeout: 20_000,
    include: ['tests/**/*.test.{ts,tsx}'],
  },
})
