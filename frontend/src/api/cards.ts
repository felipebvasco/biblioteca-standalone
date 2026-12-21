import type { Branding } from './branding'
import { api, apiUpload } from './client'

/** The member's digital card at one library. */
export interface MyCard {
  library_id: number
  library_name: string
  /** The library's color and logo (palette null: the Hub's colors). */
  branding?: Branding
  /** 8 digits shown as "1234 5678"; also what the QR code holds. */
  number: string
  member_since: string
  blocked: boolean
  block_ends_on: string | null
}

export interface MyCards {
  full_name: string
  is_minor: boolean
  /** Changes when the photo changes (for fresh image URLs); null = no photo. */
  photo_version: number | null
  cards: MyCard[]
}

export const cardsApi = {
  mine: () => api<MyCards>('/cards/'),
  qrUrl: (libraryId: number, number: string) =>
    `/api/cards/${libraryId}/qr.svg?n=${number.replace(' ', '')}`,
  pdfUrl: (libraryId: number) => `/api/cards/${libraryId}/pdf/`,
  photoUrl: (version: number) => `/api/cards/photo/?v=${version}`,
  uploadPhoto: (file: File, consent: boolean) => {
    const form = new FormData()
    form.append('photo', file)
    form.append('consent', String(consent))
    return apiUpload<{ photo_version: number }>('/cards/photo/', form)
  },
  removePhoto: () => api<void>('/cards/photo/', 'DELETE'),
  /** Staff: a member's photo, the card number and the card actions. */
  memberPhotoUrl: (libraryId: number, userId: number) =>
    `/api/libraries/${libraryId}/members/${userId}/photo/`,
  removeMemberPhoto: (libraryId: number, userId: number) =>
    api<void>(`/libraries/${libraryId}/members/${userId}/photo/`, 'DELETE'),
  memberCard: (libraryId: number, userId: number) =>
    api<{ full_name: string; has_photo: boolean; card: MyCard }>(
      `/libraries/${libraryId}/members/${userId}/card/`,
    ),
  memberQrUrl: (libraryId: number, userId: number, number: string) =>
    `/api/libraries/${libraryId}/members/${userId}/card/qr.svg?n=${number.replace(' ', '')}`,
  memberPdfUrl: (libraryId: number, userId: number) =>
    `/api/libraries/${libraryId}/members/${userId}/card/pdf/`,
  regenerate: (libraryId: number, userId: number) =>
    api<{ number: string }>(`/libraries/${libraryId}/members/${userId}/card/regenerate/`, 'POST'),
}

/** "Maria da Silva" -> "MS" (first and last name): shown where there is no photo. */
export function initials(name: string): string {
  const parts = name.split(/\s+/).filter(Boolean)
  const picked = parts.length > 1 ? [parts[0], parts[parts.length - 1]] : parts
  return picked.map((part) => part[0].toUpperCase()).join('')
}
