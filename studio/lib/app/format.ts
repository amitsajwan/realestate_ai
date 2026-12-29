/** INR formatting/parsing, phone normalisation and relative time. Money is always integer rupees. */

const LAKH = 100_000
const CRORE = 10_000_000

function trim(n: number, digits: number): string {
  return String(Number(n.toFixed(digits)))
}

/** 8500000 -> "85 L", 12500000 -> "1.25 Cr", 45000 -> "45,000". Contract style. */
export function formatInr(rupees: number | null | undefined): string {
  if (rupees == null || !isFinite(rupees)) return ''
  const n = Math.round(rupees)
  if (n >= CRORE) return `${trim(n / CRORE, 2)} Cr`
  if (n >= LAKH) return `${trim(n / LAKH, 2)} L`
  return groupIndian(n)
}

/** "₹85 L" / "₹45,000/mo" helper for cards. */
export function formatPrice(rupees: number | null | undefined, rent = false): string {
  const s = formatInr(rupees)
  return s ? `₹${s}${rent ? '/mo' : ''}` : ''
}

/** Indian digit grouping: 8500000 -> "85,00,000". */
export function groupIndian(n: number): string {
  const s = String(Math.abs(Math.trunc(n)))
  const sign = n < 0 ? '-' : ''
  if (s.length <= 3) return sign + s
  const last3 = s.slice(-3)
  const rest = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',')
  return `${sign}${rest},${last3}`
}

const UNITS: Array<[RegExp, number]> = [
  [/^(cr|crore|crores)$/, CRORE],
  [/^(l|lac|lacs|lakh|lakhs|lk)$/, LAKH],
  [/^(k|thousand)$/, 1000],
]

/**
 * Parse free-typed money into integer rupees.
 * '85 lakh' '1.2cr' '₹85,00,000' '85l' '50k' '8500000' -> integers. Returns null when not understood.
 * A bare number is taken as rupees.
 */
export function parseInr(input: string | number | null | undefined): number | null {
  if (input == null) return null
  if (typeof input === 'number') return isFinite(input) ? Math.round(input) : null
  const s = input.toLowerCase().replace(/[₹,]/g, '').replace(/\brs\.?|\binr\b/g, '').trim()
  if (!s) return null
  const m = s.match(/^(\d+(?:\.\d+)?)\s*([a-z]*)$/)
  if (!m) return null
  const value = parseFloat(m[1])
  if (!m[2]) return Math.round(value)
  const unit = UNITS.find(([re]) => re.test(m[2]))
  return unit ? Math.round(value * unit[1]) : null
}

/** Normalise an Indian mobile to +91XXXXXXXXXX, or null when invalid (mirrors backend phone.py). */
export function normalizePhone(raw: string): string | null {
  let digits = (raw || '').replace(/\D/g, '')
  if (digits.length === 12 && digits.startsWith('91')) digits = digits.slice(2)
  else if (digits.length === 11 && digits.startsWith('0')) digits = digits.slice(1)
  return /^[6-9]\d{9}$/.test(digits) ? `+91${digits}` : null
}

/** A buyer's number: an Indian mobile, or one from abroad with + or 00 and its country code (mirrors platform/text.normalize_phone). */
export function normalizeBuyerPhone(raw: string): string | null {
  const d = (raw || '').replace(/[\s\-().]/g, '').replace(/^00/, '+')
  return /^\+(?!91)[1-9]\d{7,14}$/.test(d) ? d : normalizePhone(d)
}

/** '+919876543210' -> '+91 98765 43210' */
export function displayPhone(phone: string): string {
  const p = normalizePhone(phone)
  return p ? `+91 ${p.slice(3, 8)} ${p.slice(8)}` : phone
}

/** Digits only, for wa.me links: '+919876543210' -> '919876543210'. */
export function waDigits(phone: string): string {
  const p = normalizePhone(phone)
  return (p ?? phone).replace(/\D/g, '')
}

/** "2h ago", "3d ago", "just now". */
export function timeAgo(iso: string, now: Date = new Date()): string {
  // The backend sends naive UTC datetimes; treat a missing zone as UTC.
  const hasZone = /[zZ]|[+-]\d\d:?\d\d$/.test(iso)
  const then = new Date(hasZone ? iso : iso + 'Z').getTime()
  if (isNaN(then)) return ''
  const sec = Math.max(0, Math.round((now.getTime() - then) / 1000))
  if (sec < 60) return 'just now'
  const min = Math.floor(sec / 60)
  if (min < 60) return `${min}m ago`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr}h ago`
  const d = Math.floor(hr / 24)
  if (d < 30) return `${d}d ago`
  return `${Math.floor(d / 30)}mo ago`
}

const IST_DAY = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' })
const IST_CLOCK = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit', hour12: true })
const IST_WEEKDAY = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Kolkata', weekday: 'short' })
const IST_DATE = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short' })

/**
 * The clock time in India, for when something happened (owner, 2026-12-19: "can we show correct time"; "1h ago" read the same
 * for a message 61 minutes and 1 h 59 min old): "10:02 AM" today, "7:42 PM yesterday", "Tue 7:42 PM" this week, else
 * "16 Dec, 7:42 PM". Naive server times are UTC, like timeAgo. '' when unparsable.
 */
export function clockTime(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return ''
  const at = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')
  if (isNaN(at.getTime())) return ''
  const clock = IST_CLOCK.format(at)
  const day = IST_DAY.format(at)
  if (day === IST_DAY.format(now)) return clock
  if (day === IST_DAY.format(new Date(now.getTime() - 24 * 3600 * 1000))) return `${clock} yesterday`
  if (now.getTime() - at.getTime() < 6 * 24 * 3600 * 1000 && at.getTime() <= now.getTime()) return `${IST_WEEKDAY.format(at)} ${clock}`
  return `${IST_DATE.format(at)}, ${clock}`
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('')
}

// What WhatsApp hands us for a message that is not text ("[sticker]"), in words (owner review, 18 Dec 2026: an Act now card and
// a lead said "WhatsApp: [unsupported]"). "unsupported" is WhatsApp's own word for a poll, a reaction to an old message or a
// message the buyer deleted.
const NOT_TEXT: Record<string, string> = {
  image: 'Sent a photo', video: 'Sent a video', audio: 'Sent a voice note', voice: 'Sent a voice note', document: 'Sent a document',
  sticker: 'Sent a sticker', location: 'Sent a location', contacts: 'Shared a contact', reaction: 'Reacted to a message',
  unsupported: "Sent something WhatsApp can't show here, such as a poll or a deleted message",
}
// The tag a project page's WhatsApp button adds to the buyer's first message so we know where they came from:
// "Hi, I am looking at X (page x, src chatgpt, v 3)". It is ours, not theirs, so it is not shown as their words.
// The older buttons wrote only the page's slug: "(page vilas-javdekar-indilife-kharadi)".
const PAGE_TAG = /\s*\(page\s+(?:[\w./-]+,\s*src\b[^)]*|[\w./]+-[\w./-]+)\)/gi
const CHANNEL = /^(instagram|facebook|messenger|whatsapp|website chat)( comment| dm| message)?:\s*/i

/**
 * A buyer's message as a person reads it: no channel prefix (the row says the channel), no tracking tag, and a message WhatsApp
 * could not show as text said in words. `note` is true when the text is our description, not their words, so it is not quoted.
 */
export function buyerText(raw: string | null | undefined): { text: string; note: boolean } {
  const m = String(raw ?? '').trim().replace(CHANNEL, '').replace(/^[“"]|[”"]$/g, '').trim()
  const kind = /^\[([a-z_]+)\]$/i.exec(m)
  if (kind) return { text: NOT_TEXT[kind[1].toLowerCase()] ?? 'Sent something that is not text', note: true }
  return { text: m.replace(PAGE_TAG, '').trim(), note: false }
}

// the whole message is what a project page's button typed for them: nothing of their own before or after it
const ASKED_SHEET = /^hi\b[^.\n]{0,40}please send (?:today['’]s|the) price sheet and floor plans for [^\n]*\(page [^)]*\)[.\s”"]*$/i

/** buyerText for a lead's card: a message our own button wrote is said in a few words, the project being named right above it. */
export function cardText(raw: string | null | undefined): { text: string; note: boolean } {
  return ASKED_SHEET.test(String(raw ?? '').trim().replace(CHANNEL, '').replace(/^[“"]/, ''))
    ? { text: 'Asked for the price sheet and floor plans', note: true } : buyerText(raw)
}
