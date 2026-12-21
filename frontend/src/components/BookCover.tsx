import { Box, Image } from '@mantine/core'

import { BookMark } from './Logo'

/**
 * Book cover at 2:3, or a soft placeholder with the book mark when there is no image.
 * The title is always shown next to the cover, so the placeholder doesn't repeat it.
 */
export function BookCover({ src, width }: { src?: string; title?: string; width?: number | string }) {
  return (
    <Box
      w={width ?? '100%'}
      style={{
        aspectRatio: '2 / 3',
        borderRadius: 'var(--mantine-radius-md)',
        overflow: 'hidden',
        boxShadow: 'var(--mantine-shadow-sm)',
        background: 'var(--hub-segment-bg)',
      }}
    >
      {src ? (
        <Image src={src} alt="" h="100%" w="100%" fit="cover" />
      ) : (
        <Box
          h="100%"
          aria-hidden
          style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: 0.85 }}
        >
          <BookMark size={44} />
        </Box>
      )}
    </Box>
  )
}
