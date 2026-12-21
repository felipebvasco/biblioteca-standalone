import i18n from '../i18n'

/** Error returned by the API: an optional error code, a message and per-field messages. */
export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly fieldErrors: Record<string, string>

  constructor(status: number, body: unknown) {
    const data = (body ?? {}) as Record<string, unknown>
    const detail = typeof data.detail === 'string' ? data.detail : undefined
    super(detail ?? `Request failed with status ${status}`)
    this.status = status
    this.code = typeof data.code === 'string' ? data.code : undefined
    this.fieldErrors = {}
    for (const [field, value] of Object.entries(data)) {
      if (field === 'detail' || field === 'code') continue
      collectFieldErrors(this.fieldErrors, field, value)
    }
  }
}

/** Nested errors ({guardian: {cpf: [...]}}) become dotted paths ("guardian.cpf"), as in forms. */
function collectFieldErrors(target: Record<string, string>, path: string, value: unknown) {
  if (Array.isArray(value)) {
    if (value.length > 0) target[path] = String(value[0])
  } else if (value && typeof value === 'object') {
    for (const [key, nested] of Object.entries(value)) {
      collectFieldErrors(target, `${path}.${key}`, nested)
    }
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split('; ')
    .find((row) => row.startsWith(`${name}=`))
    ?.split('=')[1]
}

async function ensureCsrfToken(): Promise<string> {
  let token = readCookie('csrftoken')
  if (!token) {
    await fetch('/api/auth/csrf/', { credentials: 'same-origin' })
    token = readCookie('csrftoken')
  }
  return token ?? ''
}

/** Fired when the API refuses a request until the current terms are accepted. */
export const CONSENT_REQUIRED_EVENT = 'consent-required'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export async function api<T>(path: string, method: Method = 'GET', body?: unknown): Promise<T> {
  return send<T>(path, method, body === undefined ? undefined : JSON.stringify(body))
}

/** Sends a file (multipart form). The browser sets the content type and boundary. */
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  return send<T>(path, 'POST', form)
}

async function send<T>(path: string, method: Method, body?: string | FormData): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    // The API answers (messages, emails) in the language chosen in the interface.
    'Accept-Language': i18n.resolvedLanguage ?? 'pt-BR',
  }
  if (method !== 'GET') {
    headers['X-CSRFToken'] = await ensureCsrfToken()
  }
  if (typeof body === 'string') {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body,
  })

  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => undefined)
  if (!response.ok) {
    const error = new ApiError(response.status, data)
    if (error.code === 'consent_required') window.dispatchEvent(new Event(CONSENT_REQUIRED_EVENT))
    throw error
  }
  return data as T
}
