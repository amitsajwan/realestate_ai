'use client'
/** Which chair Studio sits in: the person's own desk, or sales in an agent's team (docs/plan/agent-teams.md; backend
 *  onboarding/seats.py). The server reads it from the `X-Studio-Team` header, so every Studio API client sends the headers made
 *  here, by `authHeaders`.
 *
 *  Kept per browser tab, so two tabs can sit in two chairs, with the last one picked remembered for a new tab. Until somebody
 *  picks one there is no header and the server decides. A choice is stored with the account it was made in, so on a shared phone
 *  it never reaches the next person who signs in. */
import { getToken } from '@shared/session'

export const TEAM_HEADER = 'X-Studio-Team'
export const OWN = 'own'
const TAB = 'app_chair'         // sessionStorage: "<account>|<team>", team empty = the server decides
const LAST = 'app_chair_last'   // localStorage: the same, the last chair picked on this device
const NOTICE = 'app_chair_notice'
/** What else belongs to one chair only: who the person is in it (useIsOwner.ts) and a call waiting for its outcome (ActNow.tsx). */
export const CHAIR_CACHE = 'app_chair_me'
const PER_CHAIR = ['app_is_owner', CHAIR_CACHE, 'studio_call_pending']

type Kind = 'sessionStorage' | 'localStorage'

function read(kind: Kind, key: string): string | null {
  try {
    return typeof window === 'undefined' ? null : window[kind].getItem(key)
  } catch {
    return null
  }
}
function write(kind: Kind, key: string, value: string | null) {
  try {
    if (value === null) window[kind].removeItem(key)
    else window[kind].setItem(key, value)
  } catch {
    /* storage blocked: the server picks the chair */
  }
}

/** Only "own" or something shaped like an account id is ever stored or sent; the server still checks that the chair is theirs. */
export function validTeam(v: unknown): v is string {
  return typeof v === 'string' && (v === OWN || /^[A-Za-z0-9_-]{6,64}$/.test(v))
}

/** Who a token belongs to: the account in it, so signing in again keeps the choice; for a token we cannot read, the token itself. */
function accountOf(token: string | null): string {
  if (!token) return ''
  try {
    const { sub } = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))) as { sub?: unknown }
    if (typeof sub === 'string' && sub) return sub
  } catch {
    /* not a JWT */
  }
  let h = 0
  for (const c of token) h = (h * 31 + c.charCodeAt(0)) | 0
  return `t${h}`
}

function stored(kind: Kind, key: string): { account: string; team: string } | null {
  const v = read(kind, key)
  const at = v?.lastIndexOf('|') ?? -1
  if (!v || at < 0) return null
  const team = v.slice(at + 1)
  return team === '' || validTeam(team) ? { account: v.slice(0, at), team } : null
}

/** An alert's link names its chair (`/studio/leads/x?team=<id>`): this tab sits in it from here on. */
function takeFromAddress(account: string) {
  if (typeof window === 'undefined' || !window.location.search.includes('team=') || !window.location.pathname.startsWith('/studio')) return
  const team = new URLSearchParams(window.location.search).get('team')
  if (validTeam(team)) write('sessionStorage', TAB, `${account}|${team}`)
}

/** The chair this tab asked for; null while nobody has picked one. Read before every request, so a link's chair counts from the first. */
export function chosenTeam(token: string | null = getToken()): string | null {
  const account = accountOf(token)
  takeFromAddress(account)
  if (!token) return null
  const tab = stored('sessionStorage', TAB)
  // an alert opened while signed out is kept without an account, and belongs to whoever signs in to read it
  if (tab && (tab.account === account || tab.account === '')) {
    if (tab.account !== account) write('sessionStorage', TAB, `${account}|${tab.team}`)
    return tab.team || null
  }
  const last = stored('localStorage', LAST)
  const team = last?.account === account ? last.team : ''
  write('sessionStorage', TAB, `${account}|${team}`)   // from now on another tab's switch does not move this one
  return team || null
}

/** The login and the chair in use, for a request to our server. */
export function authHeaders(token: string | null = getToken()): Record<string, string> {
  if (!token) return {}
  const team = chosenTeam(token)
  return { Authorization: `Bearer ${token}`, ...(team ? { [TEAM_HEADER]: team } : {}) }
}

/** One value per account and chair: what is remembered about the person is only used while this is the same. */
export function chairKey(): string {
  const token = getToken()
  return `${accountOf(token)}|${chosenTeam(token) ?? ''}`
}

function forgetAnswers() {
  for (const k of PER_CHAIR) write('sessionStorage', k, null)
}

export function chooseTeam(team: string) {
  if (!validTeam(team)) return
  const value = `${accountOf(getToken())}|${team}`
  write('sessionStorage', TAB, value)
  write('localStorage', LAST, value)
  forgetAnswers()
}

/** Back to "the server decides": the chair was taken away, or the person signed out. */
export function forgetTeam() {
  write('sessionStorage', TAB, null)
  write('localStorage', LAST, null)
  forgetAnswers()
}

/** Take `?team=` out of the address once it is read, so a reload or a shared link does not pick the chair again. */
export function tidyAddress() {
  if (typeof window === 'undefined' || !window.location.search.includes('team=')) return
  chosenTeam()
  const url = new URL(window.location.href)
  url.searchParams.delete('team')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}

/** A line to show once after Studio reloads into another chair. */
export function leaveNotice(text: string) {
  write('sessionStorage', NOTICE, text)
}
export function takeNotice(): string | null {
  const v = read('sessionStorage', NOTICE)
  if (v) write('sessionStorage', NOTICE, null)
  return v
}

/** A full page load, so nothing of the other chair stays on screen or in memory. An object so tests can watch it. */
export const page = {
  open(href: string) {
    window.location.assign(href)
  },
}
