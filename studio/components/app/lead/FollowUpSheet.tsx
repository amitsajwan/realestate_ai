'use client'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { usePhoneCard } from '@/components/app/PhoneApp'
import { Btn, ErrorBox, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { dateText, fromLocalInput, nextFollowUp, quickTimes, toLocalInput, whenText } from '@/lib/app/followUp'
import { turnOnAlerts } from '@/lib/app/phone'
import type { Lead } from '@/lib/app/types'

/** Whether this phone will ring for the follow-up, and turning that on here instead of on another screen. */
function PhoneAlerts() {
  const { card, status, setSubscribed, redraw } = usePhoneCard()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (!card || !status) return null
  const turnOn = async () => {
    setBusy(true)
    setError(null)
    try {
      setSubscribed((await turnOnAlerts(status)) === 'granted')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
      redraw()
    }
  }
  if (card.alerts === 'on') return <p data-testid="alerts-state" className="text-sm text-green-800">✓ Alerts are on for this phone.</p>
  return (
    <div data-testid="alerts-state" className="space-y-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
      {card.alerts === 'off' ? (
        <>
          <p><b>Alerts are off on this phone.</b> It will not ring; the alert waits inside Studio.</p>
          <Btn variant="secondary" disabled={busy} onClick={turnOn} className="!min-h-[44px]">{busy ? 'Turning on…' : 'Turn on alerts'}</Btn>
        </>
      ) : card.alerts === 'blocked' ? (
        <p><b>Alerts are blocked in this browser.</b> Allow notifications for this site in the browser&apos;s site settings. Until then the alert waits inside Studio.</p>
      ) : card.alerts === 'after_install' ? (
        <p><b>This iPhone will not ring yet.</b> In Safari tap Share, then Add to Home Screen, open Studio from there and turn on alerts.</p>
      ) : (
        <p>This browser cannot ring. The alert waits inside Studio.</p>
      )}
      {error && <p role="alert" className="font-semibold text-red-700">{error}</p>}
    </div>
  )
}

/** Set, move or remove the follow-up: one tap on a ready time saves it, or any date and time. Every choice says when it will ring. */
export function FollowUpSheet({ lead, alertFor, after = false, busy, error, onSave, onDismiss }: {
  lead: Lead
  /** Who the alert goes to when that is someone else ("Priya"). */
  alertFor?: string | null
  /** Asked right after a call or a move, so no lead is left without a next step: it can be passed over. */
  after?: boolean
  busy: boolean
  error: string | null
  /** An ISO time, or null to remove the reminder. */
  onSave: (iso: string | null) => void
  onDismiss: () => void
}) {
  const [own, setOwn] = useState('')
  const [bad, setBad] = useState<string | null>(null)
  const next = nextFollowUp(lead)
  const picked = own ? fromLocalInput(own) : null
  const saveOwn = () => {
    const r = fromLocalInput(own)
    if (r.iso) onSave(r.iso)
    else setBad(r.error ?? null)
  }
  return (
    <BottomSheet title={after ? 'When next?' : 'Follow up when?'} onDismiss={onDismiss}>
      {next ? (
        <div className="items-center justify-between gap-3 rounded-xl bg-gray-50 pl-3 [display:flex]">
          <p className={`py-2 text-sm ${next.overdue ? 'font-semibold text-red-700' : 'text-gray-900'}`}>Now: {whenText(next.iso)}{next.overdue ? ' (overdue)' : next.alert ? ', with an alert' : ''}</p>
          <button type="button" disabled={busy} onClick={() => onSave(null)} className="min-h-[44px] flex-none px-3 text-sm font-semibold text-red-700 underline">Remove</button>
        </div>
      ) : (
        <p className="text-sm text-gray-700">{alertFor ? `${alertFor} gets` : 'You get'} an alert when the time comes.</p>
      )}
      <div className="grid grid-cols-2 gap-2">
        {quickTimes().map((q) => (
          <button key={q.key} type="button" disabled={busy} onClick={() => onSave(q.iso)}
            className="min-h-[60px] rounded-xl border border-gray-300 bg-white px-2 text-center active:bg-gray-100 disabled:opacity-50">
            <span className="block font-semibold text-[#0f2340]">{q.label}</span>
            <span className="block text-xs text-gray-600">{dateText(q.iso)}</span>
          </button>
        ))}
      </div>
      <div className="space-y-2">
        <label htmlFor="fu-own" className="block text-sm font-semibold text-gray-800">Or pick a date and time</label>
        <input id="fu-own" type="datetime-local" className={inputCls} min={toLocalInput(new Date())} value={own}
          onChange={(e) => { setOwn(e.target.value); setBad(null) }} />
        {(bad || picked?.error) && own && <p role="alert" className="text-sm font-semibold text-red-700">{bad ?? picked?.error}</p>}
        {own && <Btn disabled={busy || !picked?.iso} onClick={saveOwn}>{busy ? 'Saving…' : picked?.iso ? `Alert ${alertFor ? alertFor : 'me'} ${whenText(picked.iso)}` : 'Set the alert'}</Btn>}
      </div>
      {error && <ErrorBox message={error} />}
      {next && alertFor && <p className="text-sm text-gray-700">The alert goes to {alertFor}, who works this lead.</p>}
      {after ? <Btn variant="ghost" disabled={busy} onClick={onDismiss}>{next ? 'Keep it as it is' : 'Not now'}</Btn> : !alertFor && <PhoneAlerts />}
    </BottomSheet>
  )
}
