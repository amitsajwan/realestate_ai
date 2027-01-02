'use client'
import { useSearchParams } from 'next/navigation'
import { useCallback, useEffect, useState } from 'react'
import { chairKey } from '@/lib/app/chair'
import { ALL_OPEN, readView, viewFrom, type LeadsView, type SavedView } from '@/lib/app/leadsView'

// _3: a tab open since before 1 Jan 2027 had kept the old order, newest lead first
const VIEW = 'studio_leads_view_3', SAVED = 'studio_leads_saved'
const MAX_SAVED = 8

function read<T>(where: 'sessionStorage' | 'localStorage', key: string, make: (raw: unknown) => T | null): T | null {
  try {
    return make(JSON.parse(window[where].getItem(`${key}:${chairKey()}`) ?? 'null'))
  } catch {
    return null
  }
}
function write(where: 'sessionStorage' | 'localStorage', key: string, value: unknown) {
  try {
    window[where].setItem(`${key}:${chairKey()}`, JSON.stringify(value))
  } catch {
    /* storage blocked: the filters last until the screen closes */
  }
}
const readSaved = (raw: unknown): SavedView[] => (Array.isArray(raw) ? raw.filter((s): s is SavedView => typeof s?.name === 'string' && !!readView(s.view)) : [])

/**
 * The filters and order of Leads, kept while the person moves around: Pipeline and List share them, and they are the same after
 * opening a lead, going to another screen and coming back (the team, 24 Dec 2026). An address that asks for something (a number
 * tapped on the Dashboard, a link from Home) wins once and is then taken off, so going back never undoes a later choice. Filters
 * saved by name stay on this device, for this person and team.
 */
export function useLeadsView() {
  const search = useSearchParams()?.toString() ?? ''
  const [view, setView] = useState<LeadsView>(() => viewFrom(search) ?? read('sessionStorage', VIEW, readView) ?? ALL_OPEN)
  const [fromDashboard, setFrom] = useState(() => new URLSearchParams(search).get('back') === 'dashboard')
  const [saved, setSaved] = useState<SavedView[]>(() => read('localStorage', SAVED, readSaved) ?? [])

  useEffect(() => {
    const asked = viewFrom(search)
    if (!asked) return
    setView(asked)
    setFrom(new URLSearchParams(search).get('back') === 'dashboard')
    window.history.replaceState(window.history.state, '', window.location.pathname)
  }, [search])
  useEffect(() => write('sessionStorage', VIEW, view), [view])

  const change = useCallback((patch: Partial<LeadsView>) => setView((v) => ({ ...v, ...patch })), [])
  const keep = (next: SavedView[]) => { setSaved(next); write('localStorage', SAVED, next) }
  return {
    view, change, setView, fromDashboard, saved,
    canSave: saved.length < MAX_SAVED,
    save: (name: string) => keep([...saved.filter((s) => s.name !== name), { name, view }]),
    forget: (name: string) => keep(saved.filter((s) => s.name !== name)),
  }
}
