import { describe, expect, it } from 'vitest'

import { contrast, HUB_PALETTE, palette, paletteCss } from './palette'

// The same values are pinned in backend/apps/libraries/tests/test_branding.py.
const PINNED: Record<string, [string[], number, number]> = {
  // Too bright even at the last shade: shade 9 is darkened further (the loop path).
  '#FFFF00': [
    [
      '#FFFFEB',
      '#FFFFD1',
      '#FFFF9E',
      '#FFFF6B',
      '#FFFF38',
      '#FFFF1A',
      '#FFFF00',
      '#D1D100',
      '#A8A800',
      '#666600',
    ],
    9,
    4,
  ],
  '#2F5D8A': [
    [
      '#EEF2F6',
      '#DAE2EA',
      '#B0C1D3',
      '#86A1BB',
      '#5D81A4',
      '#446D96',
      '#2F5D8A',
      '#274C71',
      '#1F3D5B',
      // 0x5D * 0.5 = 46.5: an exact half, rounded to even like Python (46 = 0x2E).
      '#182E45',
    ],
    6,
    3,
  ],
  '#F2D35B': [
    [
      '#FEFBF2',
      '#FDF7E1',
      '#FAEEC1',
      '#F7E5A0',
      '#F5DD7F',
      '#F3D76B',
      '#F2D35B',
      '#C6AD4B',
      '#A08B3C',
      '#796A2E',
    ],
    9,
    4,
  ],
}

describe('palette', () => {
  it.each(Object.keys(PINNED))('matches the backend for %s', (color) => {
    const [shades, light, dark] = PINNED[color]
    expect(palette(color)).toEqual({ shades, light, dark, adjusted: light !== 6 })
  })

  it.each(['#000000', '#FFFFFF', '#FFFF00', '#00FF00', '#E88873', '#8E5F5B', '#7F7F7F'])(
    'always picks readable shades for %s',
    (color) => {
      const p = palette(color)
      expect(contrast(p.shades[p.light], '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
      expect(contrast(p.shades[p.dark], '#1F2232')).toBeGreaterThanOrEqual(4.5)
    },
  )

  it('accepts lower-case input', () => {
    expect(palette('#2f5d8a').shades[6]).toBe('#2F5D8A')
  })

  it('overrides every primary-derived variable in both schemes', () => {
    const css = paletteCss(palette('#2F5D8A'))
    const block = (scheme: string) =>
      css.split('\n').find((line) => line.includes(`scheme='${scheme}'`))!
    expect(css).toContain('--mantine-color-hub-6: #2F5D8A;')
    for (const scheme of ['light', 'dark']) {
      for (const name of [
        'filled',
        'filled-hover',
        'text',
        'light',
        'light-hover',
        'light-color',
        'outline',
        'outline-hover',
      ]) {
        expect(block(scheme)).toContain(`--mantine-color-hub-${name}:`)
      }
      expect(block(scheme)).toContain('--mantine-color-anchor:')
    }
    expect(block('light')).toContain('--mantine-color-hub-filled: #2F5D8A;')
    expect(block('dark')).toContain('--mantine-color-hub-filled: #86A1BB;')
    // Mantine's own blocks are :root[...]; ours must outrank them whatever the order.
    expect(css).toMatch(/^:root:root\[data-mantine-color-scheme\]/)
  })

  it.each(['#F2D35B', '#E08A2E', '#767676', '#2F5D8A'])(
    'keeps badge and menu text readable on the light tint for %s',
    (color) => {
      const css = paletteCss(palette(color))
      const light = css.split('\n').find((line) => line.includes("scheme='light'"))!
      const tint = light.match(/hub-light-hover: (#[0-9A-F]{6})/)![1]
      const text = light.match(/hub-light-color: (#[0-9A-F]{6})/)![1]
      expect(contrast(text, tint)).toBeGreaterThanOrEqual(4.5)
    },
  )

  it('previews the Hub default with the real Hub palette', () => {
    expect(HUB_PALETTE.shades[HUB_PALETTE.light]).toBe('#8E5F5B')
    expect(HUB_PALETTE.shades[HUB_PALETTE.dark]).toBe('#E88873')
  })
})
