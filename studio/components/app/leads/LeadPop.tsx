'use client'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import React, { Suspense, useCallback, useEffect, useRef } from 'react'
import { LeadPanel } from '@/components/app/leads/LeadPanel'
import { api } from '@/lib/app/client'
import { isLeadsScreen, LEAD_CLOSED, noteScreenBehind, overScreen, screenIsBehind, useOpenLead, withoutLead } from '@/lib/app/leadPop'
import { DEFAULT_COLUMNS } from '@/lib/app/pipeline'
import { useAsync } from '@/lib/app/useAsync'

/** The lead over whatever screen it was opened from (lib/app/leadPop.ts). Mounted once, beside every Studio screen. */
export function LeadPop() {
  return <Suspense fallback={null}><Pop /></Suspense>
}

function Pop() {
  const path = usePathname() ?? ''
  const params = useSearchParams()
  const open = useOpenLead()
  const id = isLeadsScreen(path) ? null : params?.get('lead') ?? null

  // every link to a lead, wherever it is drawn, opens it over the screen: caught before the link itself navigates
  useEffect(() => {
    const tap = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return   // a new tab stays a new tab
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null
      const href = a?.getAttribute('href')
      if (!a || !href || (a.target && a.target !== '_self') || a.hasAttribute('download') || !overScreen(href)) return
      e.preventDefault()
      open(href)
    }
    window.addEventListener('click', tap, true)
    return () => window.removeEventListener('click', tap, true)
  }, [open])

  const was = useRef<{ id: string | null; path: string }>({ id: null, path })
  useEffect(() => {
    if (was.current.id && !id) {
      // closed on its own screen (✕ or Back). Gone to another screen from inside the lead, Back still returns to the lead.
      if (was.current.path === path) noteScreenBehind(false)
      window.dispatchEvent(new Event(LEAD_CLOSED))
    }
    was.current = { id, path }
  }, [id, path])

  return id ? <Open id={id} doing={params?.get('do') ?? null} /> : null
}

function Open({ id, doing }: { id: string; doing: string | null }) {
  const router = useRouter()
  const close = useCallback(() => {
    if (screenIsBehind()) {
      noteScreenBehind(false)
      router.back()
    } else router.replace(withoutLead(), { scroll: false })   // arrived on this address: nothing of the screen is behind it
  }, [router])
  const columns = useAsync(() => api.getColumns().catch(() => DEFAULT_COLUMNS), [])
  return <LeadPanel pop id={id} doing={doing} columns={columns.data ?? undefined} onChanged={() => undefined} nav={{ close, place: null, of: '' }} />
}
