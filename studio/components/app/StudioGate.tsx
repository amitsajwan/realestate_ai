'use client'
import { usePathname } from 'next/navigation'
import React, { useEffect } from 'react'
import { whenRefused } from '@/lib/app/api'
import { page, tidyAddress } from '@/lib/app/chair'
import { useSession } from '@/lib/app/session'
import { chairMoved, checkChair } from './agents/useIsOwner'
import { AppShell } from './AppShell'
import { LeadPop } from './leads/LeadPop'
import { PhoneAppSetup } from './PhoneApp'
import { Spinner } from './ui'

/** Session guard + phone shell for everything under /studio. */
export function StudioGate({ children }: { children: React.ReactNode }) {
  const session = useSession(true)
  const path = usePathname() || ''
  useEffect(() => {
    whenRefused(() => void checkChair())
    return () => whenRefused(null)
  }, [])
  // an alert's ?team= was read before the page's first request (lib/app/chair.ts); a link inside Studio that names another chair
  // opens the page afresh, so nothing of the first chair stays on it
  useEffect(() => {
    tidyAddress()
    if (chairMoved()) page.open(window.location.pathname + window.location.search)
  }, [path])
  const authed = session.ready && !!session.token
  return (
    <AppShell hideTabs={path.startsWith('/studio/listings/new') || /^\/studio\/agents\/[^/]+\/listings\/new/.test(path)}>
      {authed ? <>{children}<LeadPop /><PhoneAppSetup /></> : <Spinner />}
    </AppShell>
  )
}
