import { Group, Text } from '@mantine/core'
import { useMemo } from 'react'

import type { Branding } from '../api/branding'
import { paletteCss } from '../utils/palette'

/** Swaps the Hub's primary color for the library's while it is the active context. */
export function BrandStyle({ branding }: { branding: Branding | null }) {
  const palette = branding?.palette
  const css = useMemo(() => (palette ? paletteCss(palette) : null), [palette])
  if (!css) return null
  return <style data-library-brand="">{css}</style>
}

/** The library's logo on a white tile (logos may be dark or transparent). */
export function LibraryLogo({ url, size = 34 }: { url: string; size?: number }) {
  return (
    <img
      src={url}
      alt=""
      width={size}
      height={size}
      style={{
        objectFit: 'contain',
        background: '#FFFFFF',
        borderRadius: 8,
        padding: 2,
        flex: 'none',
        boxSizing: 'border-box',
      }}
    />
  )
}

/** First letters of the name's main words, for a library without a logo. */
export function brandInitials(name: string): string {
  return name
    .split(/\s+/)
    .filter((word) => word.length > 2)
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join('')
}

/** A library without a logo: its initials on its color (the Hub's pink without one). */
export function LibraryInitials({ name, size = 34 }: { name: string; size?: number }) {
  return (
    <span
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        flex: 'none',
        borderRadius: size / 4,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontWeight: 800,
        fontSize: Math.round(size * 0.38),
        background: 'var(--mantine-color-hub-filled)',
        color: 'var(--mantine-primary-color-contrast)',
      }}
    >
      {brandInitials(name)}
    </span>
  )
}

/** Header mark: the library's logo (or initials) and its name. */
export function LibraryMark({ branding }: { branding: Branding }) {
  return (
    <Group gap={10} wrap="nowrap" style={{ minWidth: 0 }}>
      {branding.logo_url ? (
        <LibraryLogo url={branding.logo_url} />
      ) : (
        <LibraryInitials name={branding.name} />
      )}
      <Text
        component="span"
        ff="heading"
        fz={20}
        fw={600}
        lh={1.1}
        c="var(--mantine-color-text)"
        truncate
        maw={{ base: 200, sm: 320, md: 480 }}
        title={branding.name}
        visibleFrom="xs"
      >
        {branding.name}
      </Text>
    </Group>
  )
}
