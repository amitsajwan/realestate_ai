/**
 * The seven states of a lead: the one list every screen reads (backend tracking/stages.py holds the same rules and decides).
 *
 *   Active   New             no person has called or written, even if the bot answered
 *            Contacted       a person called, picked up or not, or wrote
 *            Site visit, Negotiating
 *   Closed   Won             the deal is done
 *            Lost            we worked on it (a site visit, price talk) and it fell through
 *            Not interested  we called and they said no
 *
 * Lost and Not interested are never counted together: Not interested says how good the leads are, Lost how our sales work goes
 * (owner's team, 24 Dec 2026).
 */
export type Stage = 'new' | 'contacted' | 'site_visit' | 'negotiating' | 'won' | 'lost' | 'not_interested'
export type OpenStage = 'new' | 'contacted' | 'site_visit' | 'negotiating'
export type ClosedStage = 'won' | 'lost' | 'not_interested'

export interface StageInfo { key: Stage; label: string; /** Said under its column, and beside it when choosing. */ meaning: string }

export const STAGES: StageInfo[] = [
  { key: 'new', label: 'New', meaning: 'nobody has called or written yet' },
  { key: 'contacted', label: 'Contacted', meaning: 'one of us called or wrote' },
  { key: 'site_visit', label: 'Site visit', meaning: 'a visit is booked or done' },
  { key: 'negotiating', label: 'Negotiating', meaning: 'talking about price' },
  { key: 'won', label: 'Won', meaning: 'the deal is done' },
  { key: 'lost', label: 'Lost', meaning: 'we worked on it, a visit or price talk, and it fell through' },
  { key: 'not_interested', label: 'Not interested', meaning: 'we called and they said no' },
]
export const ALL_STAGES: Stage[] = STAGES.map((s) => s.key)
export const OPEN_STAGES: OpenStage[] = ['new', 'contacted', 'site_visit', 'negotiating']
export const CLOSED_STAGES: ClosedStage[] = ['won', 'lost', 'not_interested']

export const isClosed = (s: Stage): s is ClosedStage => (CLOSED_STAGES as Stage[]).includes(s)
export const stageMeaning = (s: Stage): string => STAGES.find((x) => x.key === s)?.meaning ?? ''
export const stageLabel = (s: Stage): string => STAGES.find((x) => x.key === s)?.label ?? s

/** One count (or anything else) per stage. */
export const perStage = <T,>(make: (s: Stage) => T): Record<Stage, T> => Object.fromEntries(ALL_STAGES.map((s) => [s, make(s)])) as Record<Stage, T>
