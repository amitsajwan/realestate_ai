/** Small typed client for the agent-app API (docs/contracts/listing.md). No legacy AuthManager. */
import { API_BASE_URL } from '@shared/config/api'
import { authHeaders } from './chair'
import { outcomePatchError } from './outcomes'
import type {
  PipelineColumn,
  PipelineTotals,
  Reach,
  ImportResult,
  LeadEditResult,
  Duplicates,
  AskAiAnswer,
  MahareraMismatch,
  AskAiPrompt,
  AIDraft,
  ProjectHit,
  AIDraftRequest,
  AboutSuggestRequest,
  AboutSuggestion,
  AppApi,
  BusinessToday,
  CampaignReport,
  CampaignResult,
  ChatConversation,
  FacebookStatus,
  FollowupDraft,
  Lead,
  LeadDetail,
  LeadPatch,
  Nearby,
  Listing,
  ListingAccounts, ListingActivity,
  ListingInput,
  ListingStatus,
  LoginResult,
  MarketingRun,
  OtpRequested,
  PerformanceItem,
  SiteCreateInput,
  SiteResult,
  SiteUpdateInput,
  Stage,
  UploadedFile,
  WeeklyReport,
} from './types'

/**
 * A read that fails before reaching the server (no response at all) is tried once more after a short pause. On phones the first
 * request after coming back from another app (WhatsApp) often dies on a stale connection, and the screen showed "Try again"
 * although the server was fine (2026-10-17). Writes are never repeated: they might have gone through.
 */
export async function fetchOnceMore(run: () => Promise<Response>, method?: string, waitMs = 700): Promise<Response> {
  try {
    return await run()
  } catch (e) {
    if ((method ?? 'GET').toUpperCase() !== 'GET') throw e
    await new Promise((r) => setTimeout(r, waitMs))
    return run()
  }
}

export class ApiError extends Error {
  status: number
  detail: string
  /** field name -> message, parsed from 422 bodies (FastAPI validation or publish "missing" lists). */
  fields: Record<string, string>
  /** Missing fields reported by publish 422 (or `network` errors have status 0). */
  missing: string[]

  constructor(status: number, detail: string, fields: Record<string, string> = {}, missing: string[] = []) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.fields = fields
    this.missing = missing
  }

  get isNetwork() {
    return this.status === 0
  }
}

/** Told of every 403 an API client gets: it may mean the chair in use was taken away (components/app/agents/useIsOwner.ts asks the
 *  server). Here because every client reads its errors through `parseErrorBody`. */
let onRefused: (() => void) | null = null
export function whenRefused(f: (() => void) | null) {
  onRefused = f
}

/** Turn any error body into {detail, fields, missing}. Tolerant: the 422 shape for publish is not frozen. */
export function parseErrorBody(body: unknown, status: number): ApiError {
  const fields: Record<string, string> = {}
  let missing: string[] = []
  let detail = `Request failed (${status})`
  let b = body as Record<string, unknown> | null
  // The server's global handlers wrap every error as {error: {message, details?: {validation_errors: [{field: 'body -> x', message}]}}}.
  // Unwrap it to the plain FastAPI shape, or every message ("Incorrect code", "Create the marketing pack first") reads "Request failed (NNN)".
  if (b && typeof b === 'object' && b.detail === undefined && b.error && typeof b.error === 'object') {
    const e = b.error as { message?: unknown; details?: { validation_errors?: Array<{ field?: string; message?: string }> } }
    const ve = e.details?.validation_errors
    b = Array.isArray(ve) && ve.length
      ? { detail: ve.map((v) => ({ loc: String(v.field ?? '').split(' -> '), msg: v.message ?? 'Invalid value' })) }
      : { detail: e.message }
  }
  if (b && typeof b === 'object') {
    const d = (b.detail ?? b) as unknown
    if (typeof d === 'string') {
      detail = d
    } else if (Array.isArray(d)) {
      // FastAPI validation: [{loc:['body','price_inr'], msg:'...'}]  or a plain list of missing field names
      const msgs: string[] = []
      for (const item of d) {
        if (typeof item === 'string') {
          missing.push(item)
        } else if (item && typeof item === 'object') {
          const it = item as { loc?: unknown[]; msg?: string }
          const field = Array.isArray(it.loc) ? String(it.loc[it.loc.length - 1]) : ''
          const msg = it.msg ?? 'Invalid value'
          if (field && field !== 'body') fields[field] = msg
          msgs.push(msg)
        }
      }
      if (missing.length) detail = `Missing: ${missing.join(', ')}`
      else if (msgs.length) detail = msgs[0]
    } else if (d && typeof d === 'object') {
      const o = d as { missing?: unknown; message?: string; detail?: string }
      if (Array.isArray(o.missing)) missing = o.missing.map(String)
      detail = o.message ?? o.detail ?? (missing.length ? `Missing: ${missing.join(', ')}` : detail)
    }
    if (Array.isArray(b.missing)) missing = (b.missing as unknown[]).map(String)
  }
  for (const m of missing) fields[m] = fields[m] ?? 'Required'
  if (status === 403) onRefused?.()
  return new ApiError(status, detail, fields, missing)
}

export interface ClientOptions {
  baseUrl?: string
  getToken: () => string | null
  /** Called on a 401 for an authenticated request (clear the session and go to /join). */
  onUnauthorized?: () => void
  fetchImpl?: typeof fetch
}

export function createApiClient(opts: ClientOptions): AppApi {
  const base = opts.baseUrl ?? API_BASE_URL
  const doFetch = (...a: Parameters<typeof fetch>) => (opts.fetchImpl ?? fetch)(...a)

  async function request<T>(path: string, init: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' }
    const token = opts.getToken()
    Object.assign(headers, authHeaders(token))
    let body: BodyInit | undefined
    if (init.form) {
      body = init.form // browser sets the multipart boundary
    } else if (init.json !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(init.json)
    }
    let res: Response
    try {
      res = await fetchOnceMore(() => doFetch(`${base}/api/v1${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
    } catch {
      throw new ApiError(0, 'Cannot reach the server. Check your internet.')
    }
    let data: unknown = null
    const text = await res.text()
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = { detail: text.slice(0, 200) }
      }
    }
    if (!res.ok) {
      if (res.status === 401 && token) opts.onUnauthorized?.()
      throw parseErrorBody(data, res.status)
    }
    return data as T
  }

  const qs = (params: Record<string, string | number | undefined>) => {
    const p = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') p.set(k, String(v))
    const s = p.toString()
    return s ? `?${s}` : ''
  }

  return {
    requestOtp: (phone) => request<OtpRequested>('/join/otp/request', { method: 'POST', json: { phone } }),
    verifyOtp: (phone, code) => request<LoginResult>('/join/otp/verify', { method: 'POST', json: { phone, code } }),
    createSite: (input: SiteCreateInput) => request<SiteResult>('/join/site', { method: 'POST', json: input }),
    updateSite: (input: SiteUpdateInput) => request<unknown>('/join/site', { method: 'PATCH', json: input }),

    listListings: async (status?: ListingStatus, agent?: string) =>
      (await request<{ items: Listing[] }>(`/listings${qs({ status, limit: agent ? 200 : 100, agent })}`)).items,
    listingAccounts: () => request<ListingAccounts>('/listings/accounts'),
    getListing: (id) => request<Listing>(`/listings/${id}`),
    createListing: (input: ListingInput, agent?: string) => request<Listing>(`/listings${qs({ agent })}`, { method: 'POST', json: input }),
    updateListing: (id, patch) => request<Listing>(`/listings/${id}`, { method: 'PATCH', json: patch }),
    publishListing: (id) => request<Listing>(`/listings/${id}/publish`, { method: 'POST' }),
    setListingStatus: (id, status) => request<Listing>(`/listings/${id}/status`, { method: 'POST', json: { status } }),
    deleteListing: (id) => request<void>(`/listings/${id}`, { method: 'DELETE' }),
    askAiPrompts: async (id, lang = 'en') => (await request<{ prompts: AskAiPrompt[] }>(`/listings/${id}/ask-ai${qs({ lang })}`)).prompts,
    askAiCheck: (id, text) => request<AskAiAnswer>(`/listings/${id}/ask-ai/check`, { method: 'POST', json: { text } }),

    mahareraCheck: async (id) => (await request<{ items: MahareraMismatch[] }>(`/listings/${id}/maharera-check`)).items,

    aiDraft: (req: AIDraftRequest) => {
      const form = new FormData()
      if (req.text && req.text.trim()) form.append('text', req.text.trim())
      if (req.audio) form.append('audio', req.audio, 'voice.webm')
      form.append('image_count', String(req.image_count))
      return request<AIDraft>('/listings/ai/draft', { method: 'POST', form })
    },

    aiDraftProject: (regno: string, agent?: string) =>
      request<AIDraft>(`/listings/ai/draft/project/${encodeURIComponent(regno)}${qs({ agent })}`, { method: 'POST' }),

    searchProjects: (q: string) => request<ProjectHit[]>(`/public/register/search?q=${encodeURIComponent(q.slice(0, 80))}&limit=8`),

    suggestAbout: (req: AboutSuggestRequest) =>
      request<AboutSuggestion>('/listings/ai/about-suggest', { method: 'POST', json: req }),

    // Legacy endpoint: POST /api/v1/uploads/images, multipart field `files`, response {success, files:[{url,...}]}.
    uploadImages: async (files: File[]) => {
      const form = new FormData()
      files.forEach((f) => form.append('files', f, f.name))
      const res = await request<{ files: UploadedFile[] }>('/uploads/images', { method: 'POST', form })
      if (!res.files || res.files.length < files.length) {
        // The endpoint silently skips files it fails to process; do not let a listing go out missing photos.
        throw new ApiError(422, `Only ${res.files?.length ?? 0} of ${files.length} photos uploaded. Try smaller JPG/PNG photos.`)
      }
      return res.files
    },

    listLeads: async (stage?: Stage, opts?: { passed?: boolean }) =>
      (await request<{ leads: Lead[] }>(`/inbox/leads${qs({ stage, limit: 1000, passed: opts?.passed ? 'true' : undefined })}`)).leads,
    getLead: (id) => request<LeadDetail>(`/inbox/leads/${id}`),
    getNearby: (id, km) => request<Nearby>(`/inbox/leads/${id}/nearby?km=${km}`),
    getPipeline: (opts?: { passed?: boolean }) => request<PipelineTotals>(`/inbox/pipeline${qs({ passed: opts?.passed ? 'true' : undefined })}`),
    getColumns: async () => (await request<{ columns: PipelineColumn[] }>('/inbox/pipeline/columns')).columns,
    saveColumns: async (columns) => (await request<{ columns: PipelineColumn[] }>('/inbox/pipeline/columns', { method: 'PUT', json: { columns } })).columns,
    getReach: (days, opts) => request<Reach>(`/inbox/reach${qs({ days, passed: opts?.passed ? 'true' : undefined })}`),
    addLead: (lead) => request<{ id: string; created: boolean }>('/inbox/leads', { method: 'POST', json: lead }),
    importLeads: (body) => request<ImportResult>('/inbox/leads/import', { method: 'POST', json: body }),
    editLead: (id, edit) => request<LeadEditResult>(`/inbox/leads/${id}/details`, { method: 'PATCH', json: edit }),
    mergeLeads: (keepId, otherId) => request<{ id: string; merged: string }>(`/inbox/leads/${keepId}/merge`, { method: 'POST', json: { other_id: otherId } }),
    duplicates: () => request<Duplicates>('/inbox/duplicates'),
    mergeDuplicates: (keepId, otherIds) => request<{ id: string; merged: string[] }>('/inbox/duplicates/merge', { method: 'POST', json: { keep_id: keepId, other_ids: otherIds } }),
    undoMerge: (removedId) => request<{ id: string; restored: string }>(`/inbox/duplicates/${removedId}/undo`, { method: 'POST' }),
    updateLead: (id, stageOrPatch, note) => {
      const patch: LeadPatch = typeof stageOrPatch === 'string' ? (note ? { stage: stageOrPatch, note } : { stage: stageOrPatch }) : stageOrPatch
      // Same rules as the API's 422s (docs/contracts/outcomes.md): fail fast instead of sending a request that is refused.
      const bad = outcomePatchError(patch)
      if (bad) return Promise.reject(new ApiError(422, bad, { outcome: bad }))
      return request<LeadDetail>(`/inbox/leads/${id}`, { method: 'PATCH', json: patch })
    },
    getToday: () => request<BusinessToday>('/inbox/today'),
    getChatConversations: () => request<ChatConversation[]>('/chat/conversations'),
    getFacebookStatus: () => request<FacebookStatus>('/engage/status'),
    getWeeklyReport: () => request<WeeklyReport>('/report/weekly'),
    createFollowupDraft: (id, language) =>
      request<FollowupDraft>(`/inbox/leads/${id}/followup-draft`, { method: 'POST', json: language ? { language } : {} }),

    startMarketingRun: async (listingId, again, language, pick) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign`, {
        method: 'POST', json: { again: !!again, language: language ?? 'en', ...(pick ? { pick } : {}) },
      })).run,
    getMarketingRun: async (listingId) => (await request<{ run: MarketingRun | null }>(`/listings/${listingId}/campaign`)).run,
    sendRunToCalendar: async (listingId) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/calendar`, { method: 'POST' })).run,
    answerRunQuestion: async (listingId, key, value) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/answer`, {
        method: 'POST', json: { key, value },
      })).run,
    editRunPost: async (listingId, angle, caption) => {
      const r = await request<{ run: MarketingRun; problems: string[] }>(`/listings/${listingId}/campaign/posts/${encodeURIComponent(angle)}`,
        { method: 'PATCH', json: { caption } })
      return { run: r.run, problems: r.problems ?? [] }
    },
    redoRunPost: async (listingId, angle, note) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/posts/${encodeURIComponent(angle)}/redo`,
        { method: 'POST', json: { note } })).run,
    getCampaignResults: async (listingId) =>
      (await request<{ items: CampaignResult[] }>(`/listings/${listingId}/campaign/results`)).items ?? [],
    getCampaignReport: async (listingId) => {
      const r = await request<CampaignReport>(`/listings/${listingId}/campaign/results`)
      return { ...r, items: r.items ?? [] }
    },
    markBoosted: async (listingId, dailySpendInr, days) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/boost`, {
        method: 'POST', json: { daily_spend_inr: dailySpendInr, days },
      })).run,
    remakeBoost: async (listingId) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/boost/remake`, { method: 'POST' })).run,
    remakeReels: async (listingId, note = '') =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/reels/remake`, { method: 'POST', json: { note } })).run,
    voiceReel: async (listingId, reel, language, gender, style) =>
      (await request<{ run: MarketingRun }>(`/listings/${listingId}/campaign/reels/${encodeURIComponent(reel)}/voice`, {
        method: 'POST', json: { language, gender, style },
      })).run,
    getPerformance: async () => (await request<{ items: PerformanceItem[] }>('/inbox/performance')).items ?? [],

    getListingActivity: (id, limit) => request<ListingActivity>(`/inbox/listings/${id}/activity${qs({ limit })}`),
    confirmAvailable: (id) => request<Listing>(`/listings/${id}/confirm-available`, { method: 'POST' }),
  }
}
