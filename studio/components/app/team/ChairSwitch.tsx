'use client'
/** One login, several chairs (docs/plan/agent-teams.md): our pre-sales person can also be sales in an agent's team.
 *    ChairSwitch   the chair in use and the others, at the top of Studio on a phone and in the computer's sidebar
 *    ChairNotice   a line after Studio left a chair by itself (the agent took it away)
 *    NoChairNote   what someone sees who has no chair left */
import React, { useEffect, useRef, useState } from 'react'
import { useSession } from '@/lib/app/session'
import { chooseTeam, page, takeNotice } from '@/lib/app/chair'
import { turnOffAlerts } from '@/lib/app/phone'
import { chairName } from '@/lib/app/team'
import { t } from '@shared/strings'
import { useChair } from '../agents/useIsOwner'
import { Btn } from '../ui'

/** Shown only to someone with two or more chairs. Switching loads Studio afresh on Home: nothing of the other chair stays. */
export function ChairSwitch({ place }: { place: 'header' | 'sidebar' }) {
  const chair = useChair()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    const onDown = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onDown)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onDown)
    }
  }, [open])
  if (!chair || chair.chairs.length < 2) return null
  const now = chair.chairs.find((c) => c.team === chair.team)
  const pick = (team: string) => {
    setOpen(false)
    if (team === chair.team) return
    chooseTeam(team)
    page.open('/studio')
  }
  return (
    <div ref={box} data-testid={`chair-switch-${place}`}
      className={place === 'header' ? 'relative z-20 border-b border-gray-200 bg-white lg:hidden' : 'relative z-20 px-3 pb-2'}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className={`min-h-[48px] w-full items-center gap-2 text-left text-sm font-semibold text-[#0f2340] [display:flex] ${
          place === 'header' ? 'mx-auto max-w-md px-4' : 'rounded-xl border border-gray-300 px-3'}`}>
        <span className="sr-only">You are working as</span>
        <span className="min-w-0 flex-1 break-words py-1">{now ? chairName(now) : 'Choose where you work'}</span>
        <span aria-hidden className="flex-none text-sm font-semibold underline decoration-[#f0b440] decoration-2 underline-offset-4">Switch</span>
      </button>
      {open && (
        <ul aria-label="Where you work" className={`absolute z-20 overflow-hidden rounded-2xl border border-gray-200 bg-white p-1 shadow-lg ${
          place === 'header' ? 'inset-x-3 top-full mx-auto mt-1 max-w-md' : 'inset-x-3 top-full'}`}>
          {chair.chairs.map((c) => {
            const on = c.team === chair.team
            return (
              <li key={c.team}>
                <button type="button" aria-current={on || undefined} onClick={() => pick(c.team)}
                  className={`min-h-[52px] w-full items-center gap-3 rounded-xl px-3 text-left text-base font-semibold [display:flex] ${on ? 'bg-[#e7ebf2] text-[#0f2340]' : 'text-gray-900 active:bg-gray-100 lg:hover:bg-gray-100'}`}>
                  <span className="min-w-0 flex-1 break-words">{chairName(c)}</span>
                  {on && <span aria-hidden>✓</span>}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

export function ChairNotice() {
  const [text, setText] = useState<string | null>(null)
  useEffect(() => {
    const v = takeNotice()
    if (v) setText(v)
  }, [])
  if (!text) return null
  return (
    <div role="status" data-testid="chair-notice" className="mb-4 items-start gap-2 rounded-2xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 [display:flex]">
      <p className="flex-1 self-center">{text}</p>
      <button type="button" aria-label="Close" onClick={() => setText(null)} className="-my-2 -mr-2 min-h-[44px] min-w-[44px] text-xl">×</button>
    </div>
  )
}

export function NoChairNote({ text }: { text: string }) {
  const { logout } = useSession(false)
  const signOut = async () => {
    await turnOffAlerts().catch(() => undefined)
    logout()
  }
  return (
    <div className="space-y-3 rounded-2xl bg-white p-5 text-center" data-testid="no-chair">
      <h1 className="text-lg font-bold text-gray-900">You are not in a team now</h1>
      <p className="text-sm text-gray-700">{text}</p>
      <Btn variant="secondary" onClick={() => page.open('/studio')}>Check again</Btn>
      <Btn variant="ghost" onClick={() => void signOut()}>{t('logout')}</Btn>
    </div>
  )
}
