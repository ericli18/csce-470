// Thin wrapper around the Alertr API. In dev, Vite proxies /api to FastAPI.
const BASE = '/api'

export type Health = { status: string; documents: number }

// Mirrors models.Result / models.SearchResponse / models.Alert in src/models.py.
export type Result = {
  pmid: string
  title: string
  date: string // YYYY-MM-DD
  score: number
  pub_types: string[]
  url: string
  abstract: string
  journal: string | null
  keywords: string[]
  mesh: string[]
  n_authors: number | null
  doi: string | null
}

export type SearchResponse = { query: string; total: number; results: Result[] }

export type Alert = { id: number; query: string; created_at: string }

async function get<T>(path: string): Promise<T> {
  const res = await fetch(BASE + path)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json() as Promise<T>
}

async function mutate<T>(path: string, method: 'POST' | 'DELETE', body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const listAlerts = () => get<Alert[]>('/alerts')
export const createAlert = (query: string) => mutate<Alert>('/alerts', 'POST', { query })
export const deleteAlert = (id: number) => mutate<void>(`/alerts/${id}`, 'DELETE')
export const getAlertFeed = (id: number) => get<SearchResponse>(`/alerts/${id}/feed`)

export const getHealth = () => get<Health>('/health')

export const search = (q: string, opts: { limit?: number; since?: string } = {}) => {
  const params = new URLSearchParams({ q, limit: String(opts.limit ?? 15) })
  if (opts.since) params.set('since', opts.since)
  return get<SearchResponse>(`/search?${params}`)
}
