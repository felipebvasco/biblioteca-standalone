import {
  AppShell,
  Badge,
  Button,
  Card,
  type CSSVariablesResolver,
  createTheme,
  type MantineColorsTuple,
  Modal,
  NavLink,
  Paper,
  SegmentedControl,
} from '@mantine/core'

// The look of Hub dos Livros: one place for colors, fonts, shapes and shadows.
// Every text/background pair below passes WCAG AA (4.5:1). Libraries will be able to
// swap the primary palette and logo for their own (Phase 3, branding).

/**
 * Primary: Deep Rose (#8E5F5B, shade 7) in light mode, Salmon (#E88873, shade 4) in dark.
 * Terracotta (#A94E3C, shade 6) is the light-mode link/highlight color.
 */
export const hub: MantineColorsTuple = [
  '#FFF4F2',
  '#FDE8E9',
  '#F5CFC8',
  '#EDAA9B',
  '#E88873',
  '#D9765F',
  '#A94E3C',
  '#8E5F5B',
  '#734B48',
  '#5A3A38',
]

/** Dark-mode surfaces: Shadow Grey (#1F2232) background, Soft Blush (#FDE8E9) text. */
const dark: MantineColorsTuple = [
  '#FDE8E9',
  '#E3BAC6',
  '#C3A4B3',
  '#8C91A6',
  '#596475',
  '#4A5068',
  '#2A2E42',
  '#1F2232',
  '#191B28',
  '#12131C',
]

// Status colors, muted to fit the palette (also used for due dates: sage, honey, brick).
const green: MantineColorsTuple = [
  '#EEF6F0',
  '#DCEBDF',
  '#C2DDC8',
  '#9FD3AE',
  '#7DB98E',
  '#5E9C70',
  '#4A8259',
  '#3B6648',
  '#2E5038',
  '#1F3A28',
]
const yellow: MantineColorsTuple = [
  '#FDF6E6',
  '#F7E2B5',
  '#F2D08A',
  '#F2C46D',
  '#E0A93F',
  '#C48A1F',
  '#A06E0F',
  '#7A4F00',
  '#5E3D00',
  '#4E3B17',
]
const red: MantineColorsTuple = [
  '#FCEBE8',
  '#F6D0CA',
  '#F0A99E',
  '#FF8A75',
  '#F06A55',
  '#D9503D',
  '#C04434',
  '#A8382B',
  '#8A2C22',
  '#6E2219',
]
/** Lilac (#BC9EC1): informational notices and badges. */
const lilac: MantineColorsTuple = [
  '#F3EEF5',
  '#E6DCEA',
  '#D4C2DA',
  '#BC9EC1',
  '#A687AD',
  '#8E7096',
  '#765B7F',
  '#5E4766',
  '#4A3850',
  '#3A2C3F',
]

export const theme = createTheme({
  colors: { hub, dark, green, yellow, red, lilac, blue: lilac },
  primaryColor: 'hub',
  primaryShade: { light: 7, dark: 4 },
  // Dark text on light fills (Salmon, Lilac), white on dark ones (Deep Rose, Brick).
  autoContrast: true,
  luminanceThreshold: 0.3,
  black: '#1F2232',
  white: '#FFFFFF',
  fontFamily: 'Nunito, system-ui, -apple-system, "Segoe UI", sans-serif',
  headings: {
    fontFamily: 'Lora, Georgia, "Times New Roman", serif',
    fontWeight: '600',
  },
  defaultRadius: 'md',
  radius: { xs: '6px', sm: '10px', md: '14px', lg: '20px', xl: '28px' },
  shadows: {
    xs: '0 1px 3px rgba(31, 34, 50, 0.08)',
    sm: '0 4px 12px rgba(31, 34, 50, 0.08)',
    md: '0 10px 24px rgba(31, 34, 50, 0.10)',
    lg: '0 16px 36px rgba(31, 34, 50, 0.14)',
    xl: '0 24px 50px rgba(31, 34, 50, 0.18)',
  },
  components: {
    Button: Button.extend({ defaultProps: { radius: 'xl' } }),
    // A badge is never cut ("AGUARDANDO RE…") when its table column narrows.
    Badge: Badge.extend({
      defaultProps: { radius: 'xl' },
      styles: { root: { flexShrink: 0, minWidth: 'max-content' } },
    }),
    Card: Card.extend({
      defaultProps: { radius: 'lg', shadow: 'sm' },
      styles: { root: { backgroundColor: 'var(--hub-surface)' } },
    }),
    Paper: Paper.extend({
      defaultProps: { radius: 'lg' },
      styles: { root: { backgroundColor: 'var(--hub-surface)' } },
    }),
    Modal: Modal.extend({
      defaultProps: { radius: 'lg' },
      styles: {
        content: { backgroundColor: 'var(--hub-surface)' },
        header: { backgroundColor: 'var(--hub-surface)' },
      },
    }),
    SegmentedControl: SegmentedControl.extend({
      defaultProps: { radius: 'xl' },
      styles: { root: { backgroundColor: 'var(--hub-segment-bg)' } },
    }),
    NavLink: NavLink.extend({ styles: { root: { borderRadius: 'var(--mantine-radius-xl)' } } }),
    AppShell: AppShell.extend({
      styles: {
        header: { backgroundColor: 'var(--hub-surface)', borderBottom: 'none' },
        navbar: { backgroundColor: 'var(--hub-surface)', borderRight: 'none' },
      },
    }),
  },
})

/** Colors Mantine does not take from the palettes above. */
export const cssVariablesResolver: CSSVariablesResolver = () => ({
  variables: {},
  light: {
    '--mantine-color-body': '#FDE8E9',
    '--mantine-color-default-border': '#E3BAC6',
    '--mantine-color-dimmed': '#596475',
    '--mantine-color-anchor': '#A94E3C',
    '--hub-surface': '#FFF7F7',
    // Form fields need 3:1 against their background (WCAG 1.4.11).
    '--hub-input-border': '#A87F8A',
    '--hub-segment-bg': '#F5D9DA',
    '--hub-book-left': '#8E5F5B',
    '--hub-book-right': '#A94E3C',
    '--hub-switch-track': '#E3BAC6',
    '--hub-switch-knob': '#FFFFFF',
  },
  dark: {
    '--mantine-color-dimmed': '#E3BAC6',
    '--mantine-color-anchor': '#E88873',
    '--hub-surface': '#2A2E42',
    '--hub-input-border': '#7A8096',
    '--hub-segment-bg': '#1F2232',
    '--hub-book-left': '#E3BAC6',
    '--hub-book-right': '#E88873',
    '--hub-switch-track': '#596475',
    '--hub-switch-knob': '#E3BAC6',
  },
})
