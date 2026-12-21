import { Group, Text } from '@mantine/core'

/** The open book of the logo; colors follow the light/dark theme. */
export function BookMark({ size = 36 }: { size?: number }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 48 36"
      width={size}
      height={(size * 36) / 48}
      style={{ flex: 'none' }}
    >
      <path d="M24 6 C18 1 8 1 2 4 V32 C8 29 18 29 24 34 Z" fill="var(--hub-book-left)" />
      <path d="M24 6 C30 1 40 1 46 4 V32 C40 29 30 29 24 34 Z" fill="var(--hub-book-right)" />
    </svg>
  )
}

/** "Hub dos Livros" with the book beside the name (logo B). */
export function Logo({ size = 'md' }: { size?: 'md' | 'lg' }) {
  const large = size === 'lg'
  return (
    <Group gap={large ? 12 : 8} wrap="nowrap">
      <BookMark size={large ? 52 : 34} />
      <Text
        component="span"
        ff="heading"
        fz={large ? 32 : 22}
        lh={1}
        c="var(--mantine-color-text)"
        style={{ whiteSpace: 'nowrap' }}
        visibleFrom={large ? undefined : 'xs'}
      >
        <b>Hub</b> dos Livros
      </Text>
    </Group>
  )
}
