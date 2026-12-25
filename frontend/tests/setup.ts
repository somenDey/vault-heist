// Runs before every test file: adds DOM matchers such as toBeInTheDocument(),
// and cleans up rendered components after each test.
import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach } from 'vitest'

// The end screen waits for the player to read Gus's last words, longer than the usual second.
// On a busy laptop, searching his detailed drawing over and over delays that further.
configure({ asyncUtilTimeout: 10_000 })

afterEach(() => {
  cleanup()
  localStorage.clear()
})

// The test browser has no layout, so nothing ever changes size.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
}
