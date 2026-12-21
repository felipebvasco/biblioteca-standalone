import { useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import classes from './ThemeSwitch.module.css'

function SunIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#A94E3C" strokeWidth="2.2" strokeLinecap="round">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#1F2232" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  )
}

/**
 * Sliding light/dark switch. Starts from the computer's setting; a choice is
 * remembered in this browser (Mantine stores it in localStorage).
 */
export function ThemeSwitch() {
  const { t } = useTranslation()
  // Mantine disables every CSS transition while the scheme changes (to avoid flicker),
  // which would cancel the knob's slide; keep them so the switch animates.
  const { setColorScheme } = useMantineColorScheme({ keepTransitions: true })
  const isDark = useComputedColorScheme('light', { getInitialValueInEffect: true }) === 'dark'

  return (
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      aria-label={t('theme.dark')}
      title={t(isDark ? 'theme.toLight' : 'theme.toDark')}
      className={classes.track}
      onClick={() => setColorScheme(isDark ? 'light' : 'dark')}
    >
      <span className={classes.knob}>{isDark ? <MoonIcon /> : <SunIcon />}</span>
    </button>
  )
}
