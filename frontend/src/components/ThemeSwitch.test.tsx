import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { NOT_LOGGED_IN, mockApi, renderWithProviders } from '../test/render'

describe('ThemeSwitch', () => {
  it('switches between light and dark and remembers the choice', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />)

    const toggle = await screen.findByRole('switch', { name: 'Tema escuro' })
    expect(toggle).toHaveAttribute('aria-checked', 'false')

    await userEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(document.documentElement).toHaveAttribute('data-mantine-color-scheme', 'dark')
    expect(localStorage.getItem('mantine-color-scheme-value')).toBe('dark')

    await userEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    expect(localStorage.getItem('mantine-color-scheme-value')).toBe('light')
  })
  it('keeps CSS transitions while switching, so the knob animates', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />)
    const toggle = await screen.findByRole('switch', { name: 'Tema escuro' })

    // Mantine's default injects "transition: none" during the change, cancelling the slide.
    const appended: string[] = []
    const observer = new MutationObserver((mutations) =>
      mutations.forEach((m) => m.addedNodes.forEach((n) => appended.push(n.textContent ?? ''))),
    )
    observer.observe(document.head, { childList: true })
    await userEvent.click(toggle)
    await new Promise((resolve) => setTimeout(resolve, 0))
    observer.disconnect()

    expect(appended.some((css) => css.includes('transition: none'))).toBe(false)
  })
})
