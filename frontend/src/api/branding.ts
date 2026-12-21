import { api, apiUpload } from './client'

/** A library's derived palette: ten shades and the one each color scheme uses. */
export interface Palette {
  shades: string[]
  /** Shade used in light mode (white text on it passes 4.5:1). */
  light: number
  /** Shade used in dark mode (dark text on it passes 4.5:1). */
  dark: number
  /** True when the chosen color itself was too light for white text. */
  adjusted: boolean
}

/** A library's look; palette null = the Hub's own colors. */
export interface Branding {
  name: string
  primary_color: string | null
  palette: Palette | null
  logo_url: string | null
}

export interface BrandingAdmin extends Branding {
  display_name: string
  registered_name: string
}

export interface BrandingInput {
  display_name: string
  primary_color: string
}

export const brandingApi = {
  get: (libraryId: number) => api<BrandingAdmin>(`/libraries/${libraryId}/branding/`),
  save: (libraryId: number, body: BrandingInput) =>
    api<BrandingAdmin>(`/libraries/${libraryId}/branding/`, 'PUT', body),
  uploadLogo: (libraryId: number, file: File) => {
    const form = new FormData()
    form.append('logo', file)
    return apiUpload<BrandingAdmin>(`/libraries/${libraryId}/branding/logo/`, form)
  },
  removeLogo: (libraryId: number) =>
    api<BrandingAdmin>(`/libraries/${libraryId}/branding/logo/`, 'DELETE'),
}
