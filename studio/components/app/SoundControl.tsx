'use client'
/**
 * The sound switch everyone can find (owner's review, 18 Dec 2026: "I see sound, but no way to stop it, I don't know why it
 * happened"). Three pieces share the settings in lib/app/alertSound.ts:
 *   SoundToast   shows for a short while each time a sound plays: what rang, a link to it, and "Off for 1 hour"
 *   SoundButton  a line in the computer's sidebar and at the top of the phone's More sheet: on or off, opens the settings
 *   SoundPanel   the settings: what rang last, off for an hour or until turned on, which sounds play, what each one means
 * Turning sounds off silences only this device's tones; the badges and the phone alerts still show.
 */
import Link from 'next/link'
import React, { useCallback, useEffect, useState } from 'react'
import {
  lastRang, mutedSounds, OFF_FOREVER, offText, setMuted, setSoundsOff, SOUND_EVENT, SOUND_MEANS, soundsOffUntil,
  type LastSound, type Sound,
} from '@/lib/app/alertSound'

const HOUR = 3_600_000

/** The sound settings as they stand, kept in step with every other control on the page. */
function useSoundState() {
  const [offUntil, setOffUntil] = useState(0)
  const [muted, setMutedState] = useState<Sound[]>([])
  const [last, setLast] = useState<LastSound | null>(null)
  const [now, setNow] = useState(() => new Date())
  const read = useCallback(() => {
    setOffUntil(soundsOffUntil())
    setMutedState(mutedSounds())
    setLast(lastRang())
    setNow(new Date())
  }, [])
  useEffect(() => {
    read()
    window.addEventListener(SOUND_EVENT, read)
    window.addEventListener('storage', read)
    // "off for 42 min" counts down, and an hour off ends by itself
    const id = window.setInterval(() => setNow(new Date()), 30_000)
    return () => {
      window.removeEventListener(SOUND_EVENT, read)
      window.removeEventListener('storage', read)
      window.clearInterval(id)
    }
  }, [read])
  return { offUntil, muted, last, now, off: offText(offUntil, now) }
}

function SpeakerIcon({ off }: { off: boolean }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M11 5L6 9H2v6h4l5 4V5z" />
      {off ? <path d="M23 9l-6 6M17 9l6 6" /> : <path d="M15.5 8.5a5 5 0 010 7M19 5a10 10 0 010 14" />}
    </svg>
  )
}

const ago = (iso: string, now: Date) => {
  const min = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60_000))
  if (min < 1) return 'just now'
  if (min < 60) return `${min} min ago`
  const h = Math.floor(min / 60)
  return h < 24 ? `${h} h ago` : `${Math.floor(h / 24)} d ago`
}

/** The settings, in a panel of its own (the sheet the button opens, and the top of Act now). */
export function SoundPanel() {
  const { offUntil, muted, last, now, off } = useSoundState()
  const toggle = (s: 'hot' | 'reply') => setMuted(s, !muted.includes(s))
  return (
    <div className="space-y-3 text-sm" data-testid="sound-panel">
      <p className="font-semibold text-gray-900">{off ?? 'Sounds are on on this device'}</p>
      {last && (
        <p className="text-gray-700" data-testid="sound-last">
          Last sound, {ago(last.at, now)}: {SOUND_MEANS[last.sound]}.{' '}
          {last.href ? <Link href={last.href} className="font-semibold text-[#0f2340] underline">{last.summary}</Link> : <span>{last.summary}</span>}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {offUntil > now.getTime() ? (
          <button type="button" onClick={() => setSoundsOff(0)}
            className="min-h-[44px] rounded-xl bg-[#0f2340] px-4 font-semibold text-white">Turn sounds on</button>
        ) : (
          <>
            <button type="button" onClick={() => setSoundsOff(Date.now() + HOUR)}
              className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-4 font-semibold text-gray-900">Off for 1 hour</button>
            <button type="button" onClick={() => setSoundsOff(OFF_FOREVER)}
              className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-4 font-semibold text-gray-900">Off until I turn them on</button>
          </>
        )}
      </div>
      <fieldset className="space-y-2" disabled={offUntil > now.getTime()}>
        <legend className="font-semibold text-gray-900">When sounds are on</legend>
        <label className="flex items-center gap-2"><input type="checkbox" checked={!muted.includes('hot')} onChange={() => toggle('hot')} /> New and hot leads: a double chime</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={!muted.includes('reply')} onChange={() => toggle('reply')} /> A buyer wrote and waits: a short tone</label>
        <p className="text-gray-600">Reminders and overdue leads ring an alarm that only the switch above turns off. Nothing rings from 9 pm to 9 am.</p>
      </fieldset>
    </div>
  )
}

/** A dialog with the settings. */
function SoundSheet({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-[70] items-end bg-black/50 lg:items-center [display:flex]" role="dialog" aria-modal="true" aria-label="Sounds" onClick={onClose}>
      <div className="mx-auto w-full max-w-md rounded-t-3xl bg-white p-5 lg:rounded-3xl" onClick={(e) => e.stopPropagation()}
        style={{ paddingBottom: 'calc(1.25rem + env(safe-area-inset-bottom, 0px))' }}>
        <div className="mb-2 items-center justify-between [display:flex]">
          <h2 className="text-lg font-bold text-gray-900">Sounds</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="min-h-[48px] min-w-[48px] text-2xl text-gray-500">×</button>
        </div>
        <SoundPanel />
      </div>
    </div>
  )
}

/** One line that says whether sounds are on and opens the settings. `big` is the phone's More sheet row. */
export function SoundButton({ big = false }: { big?: boolean }) {
  const { off } = useSoundState()
  const [open, setOpen] = useState(false)
  const close = useCallback(() => setOpen(false), [])
  const cls = big
    ? 'min-h-[56px] w-full items-center gap-4 rounded-2xl px-4 text-base font-semibold text-gray-900 active:bg-gray-100 [display:flex]'
    : 'min-h-[42px] w-full items-center gap-3 rounded-xl px-3 text-sm font-semibold text-gray-700 hover:bg-gray-100 [display:flex]'
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={cls} aria-haspopup="dialog">
        <span className={off ? 'text-red-700' : ''}><SpeakerIcon off={!!off} /></span>
        <span className="flex-1 truncate text-left">{off ?? 'Sounds on'}</span>
        {big && <span aria-hidden className="text-xl text-gray-400">›</span>}
      </button>
      {open && <SoundSheet onClose={close} />}
    </>
  )
}

/** Shown for 20 seconds each time a sound plays: what it was for and a way to stop it, right where the person is looking. */
export function SoundToast({ last, onClose }: { last: LastSound | null; onClose: () => void }) {
  useEffect(() => {
    if (!last) return
    const id = window.setTimeout(onClose, 20_000)
    return () => window.clearTimeout(id)
  }, [last, onClose])
  if (!last) return null
  return (
    <div role="status" data-testid="sound-toast"
      className="fixed inset-x-3 top-3 z-[65] mx-auto max-w-md rounded-2xl bg-[#0f2340] p-3 text-sm text-white shadow-lg lg:left-auto lg:right-6 lg:mx-0">
      <div className="items-start gap-2 [display:flex]">
        <SpeakerIcon off={false} />
        <p className="flex-1">
          <span className="font-semibold">That sound was {SOUND_MEANS[last.sound]}.</span>{' '}
          {last.href ? <Link href={last.href} onClick={onClose} className="underline">{last.summary}</Link> : last.summary}
        </p>
        <button type="button" onClick={onClose} aria-label="Close" className="-mt-1 min-h-[32px] min-w-[32px] text-lg">×</button>
      </div>
      <div className="mt-2 flex gap-2 pl-7">
        <button type="button" onClick={() => { setSoundsOff(Date.now() + HOUR); onClose() }}
          className="min-h-[36px] rounded-lg bg-white/15 px-3 font-semibold">Sounds off for 1 hour</button>
        <button type="button" onClick={() => { setSoundsOff(OFF_FOREVER); onClose() }}
          className="min-h-[36px] rounded-lg bg-white/15 px-3 font-semibold">Turn sounds off</button>
      </div>
    </div>
  )
}
