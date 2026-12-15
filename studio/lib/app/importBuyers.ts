/** Import buyers (docs/plan/studio-crm.md step 2): turn a pasted list or a CSV into rows for /inbox/leads/import. The server checks
 *  every row again and says what will happen to it; this only finds the columns. */
import { parseInr } from './format'
import type { ImportRow } from './types'

export const IMPORT_MAX = 500

type Col = 'name' | 'phone' | 'note' | 'locality' | 'bhk' | 'budget'
const HEADERS: Array<[Col, RegExp]> = [
  ['phone', /^(phone|mobile|mob|number|contact|whatsapp|cell)/],
  ['name', /^(name|buyer|client|customer|full name)/],
  ['note', /^(note|notes|remark|remarks|comment|comments|details)/],
  ['locality', /^(area|locality|location|place)/],
  ['bhk', /^(bhk|config|configuration|type)/],
  ['budget', /^(budget|price)/],
]
const PHONE = /^[+\d][\d\s\-()]{8,16}$/

/** One line of a CSV or a pasted list, split on tabs (a sheet's copy), else commas (quotes respected), else semicolons. */
export function cells(line: string): string[] {
  if (line.includes('\t')) return line.split('\t').map((c) => c.trim())
  const sep = line.includes(',') ? ',' : line.includes(';') ? ';' : null
  if (!sep) return splitLoose(line)
  const out: string[] = []
  let cur = ''
  let quoted = false
  for (let i = 0; i < line.length; i++) {
    const ch = line[i]
    if (ch === '"') {
      if (quoted && line[i + 1] === '"') { cur += '"'; i++ } else quoted = !quoted
    } else if (ch === sep && !quoted) { out.push(cur.trim()); cur = '' } else cur += ch
  }
  out.push(cur.trim())
  return out
}

/** "Sunita Kulkarni 98220 11223 wants 2BHK": the number in the middle, the name before it, the rest a note. */
function splitLoose(line: string): string[] {
  const m = line.match(/(\+?\d[\d\s-]{8,15}\d)/)
  if (!m || m.index === undefined) return [line.trim()]
  return [line.slice(0, m.index).replace(/[-:–]\s*$/, '').trim(), m[1], line.slice(m.index + m[1].length).replace(/^\s*[-:–]\s*/, '').trim()]
}

function digits(s: string): number {
  return (s.match(/\d/g) ?? []).length
}

function headerOf(row: string[]): Partial<Record<Col, number>> | null {
  const found: Partial<Record<Col, number>> = {}
  row.forEach((c, i) => {
    const k = HEADERS.find(([, re]) => re.test(c.toLowerCase().trim()))?.[0]
    if (k && found[k] === undefined) found[k] = i
  })
  return found.phone !== undefined && found.name !== undefined && row.every((c) => digits(c) < 6) ? found : null
}

/** The rows of a pasted list or CSV text. With a header row (Name, Mobile, Area, ...) its columns are used; without one, the cell
 *  that looks like a number is the phone, the first other cell is the name and the rest is a note. Blank lines are skipped. */
export function parseList(text: string): ImportRow[] {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim())
  if (!lines.length) return []
  const first = cells(lines[0])
  const head = headerOf(first)
  const body = head ? lines.slice(1) : lines
  return body.map((l) => cells(l)).filter((c) => c.some(Boolean)).map((c) => (head ? byHeader(c, head) : byShape(c)))
}

function byHeader(c: string[], h: Partial<Record<Col, number>>): ImportRow {
  const at = (k: Col) => (h[k] === undefined ? '' : (c[h[k] as number] ?? '').trim())
  const row: ImportRow = { name: at('name'), phone: at('phone') }
  const used = new Set(Object.values(h))
  const extra = c.filter((v, i) => !used.has(i) && v.trim()).join(' · ')
  const note = [at('note'), extra].filter(Boolean).join(' · ')
  if (note) row.note = note.slice(0, 500)
  if (at('locality')) row.locality = at('locality').slice(0, 60)
  const bhk = parseFloat(at('bhk'))
  if (bhk >= 0.5 && bhk <= 10) row.bhk = bhk
  const budget = parseInr(at('budget'))
  if (budget) row.budget_max_inr = budget
  return row
}

function byShape(c: string[]): ImportRow {
  let p = c.findIndex((v) => PHONE.test(v) && digits(v) >= 10)
  // no good number: the cell that is mostly digits is still the number, so the preview can say it is too short
  if (p < 0) p = c.findIndex((v) => digits(v) >= 3 && digits(v) * 2 > v.replace(/\s/g, '').length)
  const rest = c.filter((_, i) => i !== p)
  const name = rest.find((v) => v && digits(v) === 0) ?? rest[0] ?? ''
  const note = rest.filter((v) => v && v !== name).join(' · ')
  const row: ImportRow = { name, phone: p >= 0 ? c[p] : '' }
  if (note) row.note = note.slice(0, 500)
  return row
}

export const STATUS_LABEL: Record<'add' | 'exists' | 'repeat' | 'invalid', string> = {
  add: 'Will be added',
  exists: 'Already in your leads',
  repeat: 'Repeated',
  invalid: 'Can’t add',
}

/** "12 will be added · 3 already in your leads · 1 repeated · 2 can’t be added" (zeros left out). */
export function countsLine(c: { add: number; exists: number; repeat: number; invalid: number }): string {
  return [
    `${c.add} will be added`,
    c.exists ? `${c.exists} already in your leads` : '',
    c.repeat ? `${c.repeat} repeated` : '',
    c.invalid ? `${c.invalid} can’t be added` : '',
  ].filter(Boolean).join(' · ')
}
