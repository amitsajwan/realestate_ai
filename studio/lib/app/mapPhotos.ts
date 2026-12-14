/** Typed client and fixtures for Studio > Site > Google photos (backend /map-photos, app/modules/mapphotos): the owner turns a
 *  project's "Photos from Google Maps" on after looking at them. Nothing of a photo is kept; only the place id. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, parseErrorBody } from './api'
import { isFixtureMode } from './client'
import { getToken } from './session'

/** A project with a Google Maps pin: turned on, or found by a search. */
export interface MapPhotoPlace {
  regno: string
  place: string
  address: string
  project: string
  place_id: string | null
  on?: boolean
  maps_url?: string | null
}

export interface MapPhotoList {
  on: MapPhotoPlace[]
  found: MapPhotoPlace[]
  today: number
  day_cap: number
  session_cap: number
}

/** One photo as Google gives it for today: a short-lived address, who took it, and its page on Google Maps. */
export interface MapPhoto {
  image: string
  width: number
  height: number
  authors: { name: string; url: string | null }[]
  maps_url: string | null
}

export interface MapPhotosApi {
  list(q: string): Promise<MapPhotoList>
  preview(regno: string): Promise<MapPhoto[]>
  set(regno: string, on: boolean): Promise<MapPhotoPlace>
}

export function createMapPhotosApi(opts: { getToken: () => string | null; baseUrl?: string; fetchImpl?: typeof fetch }): MapPhotosApi {
  const base = opts.baseUrl ?? API_BASE_URL
  async function request<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' }
    const token = opts.getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    let body: string | undefined
    if (init.json !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(init.json)
    }
    let res: Response
    try {
      res = await (opts.fetchImpl ?? fetch)(`${base}/api/v1/map-photos${path}`, { method: init.method ?? 'GET', headers, body })
    } catch {
      throw new ApiError(0, 'Cannot reach the server. Check your internet.')
    }
    const text = await res.text()
    let data: unknown = null
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = { detail: text.slice(0, 200) }
      }
    }
    if (!res.ok) throw parseErrorBody(data, res.status)
    return data as T
  }
  const one = (regno: string) => `/${encodeURIComponent(regno)}`
  return {
    list: (q) => request<MapPhotoList>(`?q=${encodeURIComponent(q)}`),
    preview: async (regno) => (await request<{ photos: MapPhoto[] }>(`${one(regno)}/preview`)).photos ?? [],
    set: (regno, on) => request<MapPhotoPlace>(one(regno), { method: 'PUT', json: { on } }),
  }
}

function createFixtureMapPhotosApi(): MapPhotosApi {
  const places: MapPhotoPlace[] = [
    { regno: 'P52100055555', place: 'Ganga Avanta', address: 'Kharadi, Pune 411014', project: 'GANGA AVANTA A2', place_id: 'ChIJfixture' },
  ]
  const on = new Set<string>()
  return {
    list: async (q) => ({
      on: places.filter((p) => on.has(p.regno)).map((p) => ({ ...p, on: true })),
      found: q ? places.filter((p) => !on.has(p.regno) && (p.project + p.place).toLowerCase().includes(q.toLowerCase())) : [],
      today: 0, day_cap: 230, session_cap: 10,
    }),
    preview: async () => [],
    set: async (regno, v) => {
      if (v) on.add(regno)
      else on.delete(regno)
      return { ...(places.find((p) => p.regno === regno) ?? places[0]), on: v }
    },
  }
}

const real = createMapPhotosApi({ getToken })
let fake: MapPhotosApi | null = null
const impl = (): MapPhotosApi => (isFixtureMode() ? (fake ??= createFixtureMapPhotosApi()) : real)

/** What the screen imports: the fixture API in fixture mode, else the real one. */
export const mapPhotosApi: MapPhotosApi = {
  list: (q) => impl().list(q),
  preview: (r) => impl().preview(r),
  set: (r, v) => impl().set(r, v),
}
