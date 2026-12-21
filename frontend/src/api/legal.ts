import { api } from './client'

export type DocumentKind = 'terms' | 'privacy'

export interface LegalDocument {
  id: number
  kind: DocumentKind
  version: number
  title: string
  content: string
  changes: string
  published_at: string
}

/** A document the logged-in user still has to accept. */
export interface PendingDocument {
  id: number
  kind: DocumentKind
  version: number
  title: string
  changes: string
  /** True when the user never accepted any version: the whole text must be read. */
  first_acceptance: boolean
}

export interface PlatformDocument {
  id: number
  kind: DocumentKind
  version: number
  title_pt: string
  title_en: string
  content_pt: string
  content_en: string
  changes_pt: string
  changes_en: string
  published_at: string
  published_by_name: string
}

export type PlatformDocumentInput = Omit<
  PlatformDocument,
  'id' | 'version' | 'published_at' | 'published_by_name'
>

export const legalApi = {
  current: () => api<LegalDocument[]>('/legal/documents/'),
  document: (kind: DocumentKind) => api<LegalDocument>(`/legal/documents/${kind}/`),
  accept: (documentIds: number[]) =>
    api<void>('/legal/accept/', 'POST', { document_ids: documentIds }),
  platformList: () => api<PlatformDocument[]>('/platform/legal/'),
  publish: (data: PlatformDocumentInput) =>
    api<PlatformDocument>('/platform/legal/', 'POST', data),
}

export const DOCUMENT_PATHS: Record<DocumentKind, string> = {
  terms: '/terms',
  privacy: '/privacy',
}
