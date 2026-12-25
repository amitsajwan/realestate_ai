/** The owner's check of brochure items waiting for a tick before they reach a project page (backend
 *  assistant/brochure_checks.py; owner, 2026-12-25: "what if agent don't tick"). Every tick is logged and can be undone. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, parseErrorBody } from './api'
import { isFixtureMode } from './client'
import { authHeaders } from './chair'
import { getToken } from './session'

export type CheckState = 'confirmed' | 'dropped' | 'pending'

export interface BrochureCheckItem {
  kit_id: string
  regno: string
  project: string
  listing_id: string
  /** "agent": uploaded with a listing in Studio; "builder_site": read off the builder's own site */
  from: 'agent' | 'builder_site'
  pdf_url: string | null
  filename: string | null
  uploaded_at: string | null
  item: 'image' | 'fact'
  id: string
  page: number | null
  /** floor_plan, master_plan or render for a picture; carpet_area, amenities or specifications for a fact */
  kind: string
  configs?: string[]
  url?: string
  value?: unknown
  config?: string | null
  quote?: string | null
}

export interface CheckResult { change_id: string; kit_id: string; item: string; id: string; before: CheckState; after: CheckState }

export interface BrochureChecksApi {
  list(): Promise<BrochureCheckItem[]>
  check(kitId: string, body: { item: 'image' | 'fact'; id: string; state: CheckState; note: string }): Promise<CheckResult>
  undo(changeId: string): Promise<CheckResult>
  image(item: BrochureCheckItem): Promise<string>
}

export function createBrochureChecksApi(opts: { getToken: () => string | null; baseUrl?: string; fetchImpl?: typeof fetch }): BrochureChecksApi {
  const base = `${opts.baseUrl ?? API_BASE_URL}/api/v1/assistant/brochure-checks`
  async function send(path: string, json?: unknown): Promise<Response> {
    const headers: Record<string, string> = { Accept: 'application/json', ...authHeaders(opts.getToken()) }
    if (json !== undefined) headers['Content-Type'] = 'application/json'
    try {
      return await (opts.fetchImpl ?? fetch)(`${base}${path}`, { method: json === undefined && !path.startsWith('/undo') ? 'GET' : 'POST', headers,
        body: json === undefined ? undefined : JSON.stringify(json) })
    } catch {
      throw new ApiError(0, 'Cannot reach the server. Check your internet.')
    }
  }
  async function request<T>(path: string, json?: unknown): Promise<T> {
    const res = await send(path, json)
    const text = await res.text()
    let data: unknown = null
    try { data = text ? JSON.parse(text) : null } catch { data = { detail: text.slice(0, 200) } }
    if (!res.ok) throw parseErrorBody(data, res.status)
    return data as T
  }
  return {
    list: async () => (await request<{ items: BrochureCheckItem[] }>('')).items ?? [],
    check: (kitId, body) => request<CheckResult>(`/${encodeURIComponent(kitId)}`, body),
    undo: (changeId) => request<CheckResult>(`/undo/${encodeURIComponent(changeId)}`),
    image: async (item) => {
      const res = await send(`/${encodeURIComponent(item.kit_id)}/images/${encodeURIComponent(item.id)}.jpg`)
      if (!res.ok) throw new ApiError(res.status, 'The picture could not be shown')
      return URL.createObjectURL(await res.blob())
    },
  }
}

/** A small list like the server returns, for local and fixture mode. */
export function createFixtureBrochureChecksApi(): BrochureChecksApi {
  let items: BrochureCheckItem[] = [
    { kit_id: 'k1', regno: 'P52100026875', project: 'Godrej Green Cove', listing_id: 'site:P52100026875', from: 'builder_site',
      pdf_url: 'https://www.example.com/green-cove-floor-plans.pdf', filename: 'floor-plans.pdf', uploaded_at: null,
      item: 'image', id: 'i5', page: 5, kind: 'floor_plan', configs: ['3 BHK'], url: '' },
    { kit_id: 'k1', regno: 'P52100026875', project: 'Godrej Green Cove', listing_id: 'site:P52100026875', from: 'builder_site',
      pdf_url: 'https://www.example.com/green-cove-floor-plans.pdf', filename: 'floor-plans.pdf', uploaded_at: null,
      item: 'fact', id: 'f1', page: 5, kind: 'carpet_area', value: '1336 sq ft', config: '3 BHK', quote: '3 BHK 1336 SQ.FT. CARPET' },
  ]
  const taken: Record<string, { item: BrochureCheckItem; result: CheckResult }> = {}
  let n = 0
  return {
    list: async () => [...items],
    check: async (kitId, body) => {
      const item = items.find((x) => x.kit_id === kitId && x.id === body.id && x.item === body.item)
      if (!item) throw new ApiError(404, 'No such item')
      if (body.state === 'confirmed' && body.note.trim().length < 3) throw new ApiError(400, 'Say in the note what the page prints')
      const result: CheckResult = { change_id: `c${++n}`, kit_id: kitId, item: body.item, id: body.id, before: 'pending', after: body.state }
      if (body.state !== 'pending') items = items.filter((x) => x !== item)
      taken[result.change_id] = { item, result }
      return result
    },
    undo: async (changeId) => {
      const t = taken[changeId]
      if (!t) throw new ApiError(404, 'No such change')
      items = [t.item, ...items.filter((x) => x !== t.item)]
      delete taken[changeId]
      return { ...t.result, change_id: `c${++n}`, before: t.result.after, after: 'pending' }
    },
    image: async () => '',
  }
}

const real = createBrochureChecksApi({ getToken })
let fake: BrochureChecksApi | null = null
export const brochureChecksApi: BrochureChecksApi = {
  list: () => (isFixtureMode() ? (fake ??= createFixtureBrochureChecksApi()) : real).list(),
  check: (k, b) => (isFixtureMode() ? (fake ??= createFixtureBrochureChecksApi()) : real).check(k, b),
  undo: (c) => (isFixtureMode() ? (fake ??= createFixtureBrochureChecksApi()) : real).undo(c),
  image: (i) => (isFixtureMode() ? (fake ??= createFixtureBrochureChecksApi()) : real).image(i),
}
