import { Alert, Modal, Stack, Text } from '@mantine/core'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

type Problem = 'denied' | 'unavailable' | null

/**
 * Reads a library card's QR code with the computer's or phone's camera. The picture never
 * leaves the browser: frames are decoded locally and only the number found is passed on.
 */
export function QrScanModal({
  opened,
  onClose,
  onDetected,
}: {
  opened: boolean
  onClose: () => void
  onDetected: (text: string) => void
}) {
  const { t } = useTranslation()
  return (
    <Modal opened={opened} onClose={onClose} title={t('card.scanTitle')} centered>
      {opened && <Scanner onDetected={onDetected} />}
      <Text size="sm" c="dimmed" mt="sm">
        {t('card.scanHelp')}
      </Text>
    </Modal>
  )
}

function Scanner({ onDetected }: { onDetected: (text: string) => void }) {
  const { t } = useTranslation()
  const video = useRef<HTMLVideoElement>(null)
  const [problem, setProblem] = useState<Problem>(null)
  const found = useEffectEvent(onDetected)

  useEffect(() => {
    let stream: MediaStream | null = null
    let frame = 0
    let stopped = false
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d', { willReadFrequently: true })

    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setProblem('unavailable')
        return
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment' },
        })
      } catch (err) {
        const denied = err instanceof DOMException && err.name === 'NotAllowedError'
        setProblem(denied ? 'denied' : 'unavailable')
        return
      }
      if (stopped || !video.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      video.current.srcObject = stream
      await video.current.play().catch(() => undefined)
      const { default: jsQR } = await import('jsqr')

      const scan = () => {
        if (stopped) return
        const v = video.current
        if (v && context && v.readyState >= v.HAVE_ENOUGH_DATA && v.videoWidth > 0) {
          canvas.width = v.videoWidth
          canvas.height = v.videoHeight
          context.drawImage(v, 0, 0)
          const image = context.getImageData(0, 0, canvas.width, canvas.height)
          const code = jsQR(image.data, image.width, image.height, {
            inversionAttempts: 'dontInvert',
          })
          if (code?.data) {
            found(code.data)
            return
          }
        }
        frame = requestAnimationFrame(scan)
      }
      frame = requestAnimationFrame(scan)
    }

    void start()
    return () => {
      stopped = true
      cancelAnimationFrame(frame)
      stream?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  if (problem) {
    return (
      <Alert color="red">
        {problem === 'denied' ? t('card.cameraDenied') : t('card.cameraUnavailable')}
      </Alert>
    )
  }
  return (
    <Stack>
      <video
        ref={video}
        muted
        playsInline
        aria-label={t('card.cameraPreview')}
        style={{ width: '100%', borderRadius: 16, background: '#000' }}
      />
    </Stack>
  )
}
