/** What a lead's card says and offers first (Leads list and Pipeline, UX review of 22 Dec 2026): the one thing that matters now, and
 *  the buttons for it. */
import { nextFollowUp, whenText } from './followUp'
import { contactLine, STAGES_CLOSED, utcMs } from './leads'
import type { Lead } from './types'

export type StepKind = 'not_delivered' | 'wrote' | 'overdue' | 'new' | 'today' | 'waiting' | 'later'
export type StepTone = 'bad' | 'action' | 'wait' | 'ok'
export interface NextStep { kind: StepKind; text: string; tone: StepTone; /** The other fact, when there are two. */ also: string | null; alsoLate: boolean }

const URGENT: StepKind[] = ['not_delivered', 'wrote', 'overdue', 'new', 'today']

/** The first that is true: our WhatsApp never arrived, they wrote, a follow-up is late, nobody reached them, one is due today, we wait
 *  on them, one is due later. Null for a won or lost lead and when nothing is known. */
export function nextStep(lead: Pick<Lead, 'stage' | 'contact' | 'follow_up' | 'reminder_at'>, now: Date = new Date()): NextStep | null {
  if (STAGES_CLOSED.includes(lead.stage)) return null
  const c = contactLine(lead.contact, now)
  const f = nextFollowUp(lead, now)
  const today = !!f && new Date(utcMs(f.iso)).toDateString() === now.toDateString()
  const due = f && { kind: (f.overdue ? 'overdue' : today ? 'today' : 'later') as StepKind, tone: (f.overdue ? 'bad' : today ? 'action' : 'ok') as StepTone,
    text: `${f.overdue ? 'Overdue: ' : f.alert ? '⏰ Follow up ' : 'Due '}${whenText(f.iso, now)}` }
  const state = lead.contact?.state
  const who = c && { kind: (state === 'not_delivered' ? 'not_delivered' : state === 'waiting_you' ? 'wrote' : state === 'not_contacted' ? 'new' : 'waiting') as StepKind, tone: c.tone,
    // the colour and the buttons say whose move it is
    text: c.text.replace(/( ·|,) (your|their) move$/, '') }
  const RANK: StepKind[] = [...URGENT, 'waiting', 'later']
  const [first, second] = [who, due].filter((x) => !!x).sort((a, b) => RANK.indexOf(a.kind) - RANK.indexOf(b.kind))
  if (!first) return null
  return { ...first, also: second?.text ?? null, alsoLate: second?.kind === 'overdue' }
}

export type LeadDo = 'reply' | 'whatsapp' | 'call' | 'number' | 'assign'
export interface CardAction { do: LeadDo; label: string }

/**
 * The buttons of a card, the most useful first. `filled` says the first is the thing to do now; while we wait on the buyer nothing is.
 * Someone who gives leads out sees Assign first, unless the buyer is waiting: then the buyer comes first. The desk also calls a new
 * buyer before giving them to an agent.
 */
export function cardActions(lead: Lead, { canAssign = false, desk = false, now = new Date() }: { canAssign?: boolean; desk?: boolean; now?: Date } = {}): { actions: CardAction[]; filled: boolean } {
  if (STAGES_CLOSED.includes(lead.stage)) return { actions: [], filled: false }
  const kind = nextStep(lead, now)?.kind
  const locked = !!lead.phone_locked
  const reach = !!lead.phone || !!lead.can_whatsapp
  const write: CardAction | null = kind === 'wrote' ? { do: 'reply', label: 'Reply' } : reach ? { do: 'whatsapp', label: locked ? 'Message' : 'WhatsApp' } : null
  const speak: CardAction | null = locked ? { do: 'number', label: 'Ask number' } : lead.phone ? { do: 'call', label: 'Call' } : null
  const actions = (kind === 'wrote' || locked ? [write, speak] : [speak, write]).filter((x): x is CardAction => !!x)
  const buyerFirst = kind === 'wrote' || kind === 'overdue' || kind === 'not_delivered' || (desk && kind === 'new')
  if (canAssign) actions.splice(buyerFirst ? 1 : 0, 0, { do: 'assign', label: 'Assign' })
  return { actions, filled: actions[0]?.do === 'assign' || (!!kind && URGENT.includes(kind)) }
}

/** The lead page, open on one thing. `back`: the screen its arrow returns to. */
export function leadHref(id: string, what?: LeadDo | null, back?: 'pipeline' | null): string {
  const q = new URLSearchParams({ ...(what ? { do: what } : {}), ...(back ? { back } : {}) }).toString()
  return `/studio/leads/${id}${q ? `?${q}` : ''}`
}

/** The order of an open column: waiting on us (longest first), late follow-ups (oldest first), due today, then the latest activity. */
export function byUrgency(now: Date) {
  const key = (l: Lead): [number, number] => {
    const k = nextStep(l, now)?.kind
    if (k === 'wrote' || k === 'new' || k === 'not_delivered') return [0, utcMs(l.contact?.at) || 0]
    if (k === 'overdue') return [1, utcMs(l.follow_up?.due_at) || 0]
    if (k === 'today') return [2, utcMs(nextFollowUp(l, now)?.iso) || 0]
    return [3, -(utcMs(l.last_activity_at) || 0)]
  }
  return (a: Lead, b: Lead) => { const [x, y] = [key(a), key(b)]; return x[0] - y[0] || x[1] - y[1] }
}
