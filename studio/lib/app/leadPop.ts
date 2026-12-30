'use client'
/**
 * A lead opened from any other screen is a pop-up over that screen (owner, 30 Dec 2026: "when we close it should show the parent
 * page not the lead page"). The address stays the screen's own with `?lead=<id>` added, so the screen under it stays mounted, and
 * the phone's or browser's Back closes the lead. Pipeline, List and a lead's own address (/studio/leads/<id>, what alerts and
 * shared links point to) draw their open lead themselves (components/app/leads/LeadsWorkspace).
 */
import { useRouter } from 'next/navigation'
import { useCallback, useEffect } from 'react'

/** Told to the screen under the pop-up when it closes, so what was changed on the lead shows. */
export const LEAD_CLOSED = 'studio:lead-closed'

/** Whether the screen itself is the entry under the open pop-up: then closing is going Back, and leaves nothing extra in history. */
let behind = false
export const screenIsBehind = () => behind
export const noteScreenBehind = (is = true) => { behind = is }

/** What the pop-up adds to a screen's address. */
const OWN = ['lead', 'do', 'view']

export const isLeadsScreen = (path: string) => /^\/studio\/(pipeline|leads)(\/|$)/.test(path)

/** The screen at `here` with the lead `href` points to over it, or null when the link should just be followed: it is not a lead,
 *  this is Leads already, or it names another team (lib/app/chair.ts opens the page afresh for that). */
export function overScreen(href: string, here: { origin: string; pathname: string; search: string } = window.location): string | null {
  if (!here.pathname.startsWith('/studio') || isLeadsScreen(here.pathname)) return null
  let to: URL
  try { to = new URL(href, here.origin) } catch { return null }
  const id = /^\/studio\/leads\/([^/]+)$/.exec(to.pathname)?.[1]
  if (!id || to.origin !== here.origin || to.searchParams.has('team')) return null
  const q = new URLSearchParams(here.search)
  OWN.forEach((k) => q.delete(k))
  q.set('lead', decodeURIComponent(id))
  for (const k of ['do', 'view']) {
    const v = to.searchParams.get(k)
    if (v) q.set(k, v)
  }
  return `${here.pathname}?${q}`
}

/** The screen's own address again. */
export function withoutLead(here: { pathname: string; search: string } = window.location): string {
  const q = new URLSearchParams(here.search)
  OWN.forEach((k) => q.delete(k))
  const rest = q.toString()
  return rest ? `${here.pathname}?${rest}` : here.pathname
}

/** Opens a lead from code, as tapping a link to it does. */
export function useOpenLead() {
  const router = useRouter()
  return useCallback((href: string) => {
    const over = overScreen(href)
    if (!over) router.push(href)
    // a second lead takes the open one's place, so Back still closes to the screen
    else if (new URLSearchParams(window.location.search).has('lead')) router.replace(over, { scroll: false })
    else {
      noteScreenBehind()
      router.push(over, { scroll: false })
    }
  }, [router])
}

export function useAfterLead(reload: () => unknown) {
  useEffect(() => {
    const again = () => { void reload() }
    window.addEventListener(LEAD_CLOSED, again)
    return () => window.removeEventListener(LEAD_CLOSED, again)
  }, [reload])
}
