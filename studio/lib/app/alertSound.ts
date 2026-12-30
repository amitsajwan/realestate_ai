/**
 * Studio's own sounds while it is open (spec, 6 Dec 2026: one alert is easy to miss). New unread notifications are read every
 * POLL_MS; each new one plays the sound of its kind, made with the Web Audio API (no sound files):
 *   hot         an urgent double chime: a new or hot lead, a buyer passed to you
 *   reply       a message tone: a buyer wrote and waits
 *   escalation  an alarm: a reminder, an overdue lead, a lead moved, a broken promise, a booked call due or missed, the system needing a fix
 * The tab's title shows the unread count, "(3) Studio". Quiet hours (9 pm to 9 am IST) play nothing. An agent can mute hot leads
 * or replies on this device; escalations cannot be muted one by one.
 * The owner's review of 18 Dec 2026: a sound rang with no way to stop it and no word of why. So every sound now says what rang
 * (`rangFor` picks the alert, `rememberRang` keeps it for the sound control), and one switch turns every sound off on this device,
 * escalations too, for an hour or until turned back on (`setSoundsOff`). The badges and phone alerts still carry the alerts.
 * The rules are pure and tested without a browser; `play` and the hook touch browser APIs.
 */
export type Sound = 'hot' | 'reply' | 'escalation'

export const POLL_MS = 30_000
const MUTE_KEY = 'studio_muted_sounds'
const OFF_KEY = 'studio_sounds_off_until'
const LAST_KEY = 'studio_last_sound'
/** Fired on the window when the sound settings or the last sound change, so every control shows the same state. */
export const SOUND_EVENT = 'studio-sound'

/** "Off until I turn it on" is kept as this far-off time, so one number says both ways of turning off. */
export const OFF_FOREVER = 8.64e15

const HOT = new Set(['hot_lead', 'new_lead', 'new_chat_lead', 'new_whatsapp_lead', 'new_dm_lead', 'expression_of_interest', 'buyer_passed', 'callback_unassigned', 'lead_asked',
  'whatsapp_visit', 'whatsapp_callback', 'chat_visit', 'chat_callback', 'visit_today', 'buyer_back'])
const REPLY = new Set(['whatsapp_reply', 'whatsapp_needs_you', 'chat_needs_you', 'dm_needs_you', 'comment_needs_you', 'buyer_waiting', 'lead_update'])
const ESCALATION = new Set(['lead_remind', 'lead_overdue', 'lead_reassigned', 'lead_handed_back', 'buyer_waiting_escalated',
  'lead_checkin_not_reached', 'lead_waiting', 'system_alert', 'callback_due', 'callback_missed', 'promise_due', 'promise_late'])

export function soundFor(kind: string): Sound | null {
  if (ESCALATION.has(kind)) return 'escalation'
  if (HOT.has(kind)) return 'hot'
  if (REPLY.has(kind)) return 'reply'
  return null
}

const RANK: Record<Sound, number> = { escalation: 3, hot: 2, reply: 1 }

/** The one sound for a batch of new alerts: the loudest kind among them that is not muted and not in quiet hours. With every sound
 *  turned off on this device (`offUntil` still ahead), nothing plays, escalations included. */
export function pickSound(kinds: string[], muted: Sound[], at: Date = new Date(), offUntil = 0): Sound | null {
  if (quietHours(at) || offUntil > at.getTime()) return null
  let best: Sound | null = null
  for (const k of kinds) {
    const s = soundFor(k)
    if (!s || (s !== 'escalation' && muted.includes(s))) continue
    if (!best || RANK[s] > RANK[best]) best = s
  }
  return best
}

/** 9 pm to 9 am in India: no sounds (the phone push still shows, silently). */
export function quietHours(at: Date): boolean {
  const ist = (at.getUTCHours() * 60 + at.getUTCMinutes() + 330) % 1440
  return ist < 9 * 60 || ist >= 21 * 60
}

/** "(3) Studio" */
export function titleWith(unread: number, base: string): string {
  const clean = base.replace(/^\(\d+\+?\)\s*/, '')
  return unread > 0 ? `(${unread > 99 ? '99+' : unread}) ${clean}` : clean
}

export function mutedSounds(): Sound[] {
  try {
    const v = JSON.parse(window.localStorage.getItem(MUTE_KEY) || '[]')
    return Array.isArray(v) ? v.filter((x) => x === 'hot' || x === 'reply') : []
  } catch {
    return []
  }
}

export function setMuted(sound: 'hot' | 'reply', muted: boolean): Sound[] {
  const next = new Set(mutedSounds())
  if (muted) next.add(sound)
  else next.delete(sound)
  const out = Array.from(next)
  try { window.localStorage.setItem(MUTE_KEY, JSON.stringify(out)) } catch { /* ignore */ }
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(SOUND_EVENT))
  return out
}

/** The alert a sound rang for: the first new one whose kind makes the sound that played. */
export function rangFor<T extends { kind: string }>(items: T[], sound: Sound): T | null {
  return items.find((x) => soundFor(x.kind) === sound) ?? null
}

/** Words for each sound, so the person knows what the tone means. */
export const SOUND_MEANS: Record<Sound, string> = {
  hot: 'a new or hot lead',
  reply: 'a buyer wrote and is waiting',
  escalation: 'a reminder or an overdue lead',
}

/** Until when every sound is off on this device (ms since 1970; 0 when sounds are on). */
export function soundsOffUntil(): number {
  try {
    const v = Number(window.localStorage.getItem(OFF_KEY) || 0)
    return Number.isFinite(v) && v > 0 ? v : 0
  } catch {
    return 0
  }
}

/** Every sound off until `until` (OFF_FOREVER for "until I turn it on"), or back on with 0. */
export function setSoundsOff(until: number): number {
  try {
    if (until > 0) window.localStorage.setItem(OFF_KEY, String(until))
    else window.localStorage.removeItem(OFF_KEY)
  } catch { /* ignore */ }
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(SOUND_EVENT))
  return until > 0 ? until : 0
}

/** "Sounds off for 42 min", "Sounds off", or null when they are on. */
export function offText(until: number, now: Date = new Date()): string | null {
  if (until <= now.getTime()) return null
  if (until >= OFF_FOREVER) return 'Sounds off'
  const min = Math.ceil((until - now.getTime()) / 60_000)
  return min >= 60 ? `Sounds off for ${Math.floor(min / 60)} h ${min % 60} min` : `Sounds off for ${min} min`
}

/** What rang last on this device, so the sound control can say why. */
export interface LastSound { at: string; sound: Sound; summary: string; href: string | null }

export function rememberRang(last: LastSound): void {
  try { window.localStorage.setItem(LAST_KEY, JSON.stringify(last)) } catch { /* ignore */ }
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(SOUND_EVENT))
}

export function lastRang(): LastSound | null {
  try {
    const v = JSON.parse(window.localStorage.getItem(LAST_KEY) || 'null')
    return v && typeof v.summary === 'string' && typeof v.at === 'string' ? v as LastSound : null
  } catch {
    return null
  }
}

/** Where the alert leads: its lead, else its conversation in the Inbox. */
export function alertHref(ref: { lead_id?: string; conversation_id?: string; team?: string } | null | undefined): string | null {
  const chair = ref?.team ? `?team=${encodeURIComponent(ref.team)}` : ''   // an alert for another chair of theirs opens in that chair
  if (ref?.lead_id) return `/studio/leads/${encodeURIComponent(ref.lead_id)}${chair}`
  if (ref?.conversation_id) return `/studio/inbox${chair}`
  return null
}

// ---- the browser side ------------------------------------------------------------------------------------------------------------
let ctx: AudioContext | null = null

function audio(): AudioContext | null {
  if (typeof window === 'undefined') return null
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctx) return null
  if (!ctx) ctx = new Ctx()
  return ctx
}

/** Browsers allow sound only after the person has touched the page: the first tap anywhere wakes the audio for later alerts. */
export function unlockOnFirstTap(): void {
  if (typeof document === 'undefined') return
  const wake = () => {
    try { void audio()?.resume() } catch { /* ignore */ }
    document.removeEventListener('pointerdown', wake)
    document.removeEventListener('keydown', wake)
  }
  document.addEventListener('pointerdown', wake)
  document.addEventListener('keydown', wake)
}

function tone(a: AudioContext, freq: number, start: number, length: number, type: OscillatorType = 'sine', volume = 0.25): void {
  const osc = a.createOscillator()
  const gain = a.createGain()
  osc.type = type
  osc.frequency.value = freq
  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(volume, start + 0.02)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length)
  osc.connect(gain).connect(a.destination)
  osc.start(start)
  osc.stop(start + length + 0.05)
}

export function play(sound: Sound): void {
  try {
    const a = audio()
    if (!a) return
    void a.resume()
    const t = a.currentTime + 0.02
    if (sound === 'hot') {          // urgent double chime, twice
      for (const off of [0, 0.5]) {
        tone(a, 880, t + off, 0.18)
        tone(a, 1318, t + off + 0.2, 0.25)
      }
    } else if (sound === 'reply') { // a short message tone
      tone(a, 660, t, 0.12, 'sine', 0.18)
      tone(a, 990, t + 0.13, 0.18, 'sine', 0.18)
    } else {                        // alarm: alternating square tones
      for (let i = 0; i < 6; i++) tone(a, i % 2 ? 700 : 950, t + i * 0.22, 0.2, 'square', 0.12)
    }
  } catch {
    /* sound is a bonus: the badge and the phone push carry the alert */
  }
}
