import '@testing-library/jest-dom/vitest'

import { notifications } from '@mantine/notifications'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

import i18n from '../i18n'

// findBy*/waitFor give up after 1 s by default: too short when the whole suite runs on a
// busy machine. A missing element still fails, just later.
configure({ asyncUtilTimeout: 3000 })

beforeEach(async () => {
  await i18n.changeLanguage('pt-BR')
  // A CSRF cookie as set by GET /api/auth/csrf/.
  document.cookie = 'csrftoken=test-csrf-token'
})

afterEach(() => {
  cleanup()
  // Notifications live in a global store: clear them so tests don't fill up its queue.
  notifications.clean()
  notifications.cleanQueue()
  localStorage.clear()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// jsdom does not implement these browser APIs; Mantine relies on them.
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
})

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
window.ResizeObserver = ResizeObserverStub
Element.prototype.scrollIntoView = () => {}

// Autosizing textareas listen for web fonts loading (document.fonts), missing in jsdom.
if (!('fonts' in document)) {
  Object.defineProperty(document, 'fonts', {
    value: { addEventListener: () => {}, removeEventListener: () => {} },
  })
}
