import type { ProfilePicture } from './profile'
import type { RegisterProject } from './register'

/** Which pictures are plans, and which home each one draws (backend projectphotos/plans.py; owner 2026-12-24: "we should have floor
 *  plan section"). A plan shows in Floor plans only: never the hero, the gallery, a card, a shared link's picture or the structured
 *  data's image. The backend already keeps them apart; `isPlan` is the page's own last check. */
export const isPlan = (p: Pick<ProfilePicture, 'photo_kind'>) =>
  p.photo_kind === 'floor_plan' || p.photo_kind === 'master_plan' || p.photo_kind === 'site_plan'

export interface PlanGroup { key: string; label: string; order: number }

/** The chip a plan sits under. The owner's plans say their home type; a builder's or brochure's plan says it only in its caption
 *  ("3 BHK with study floor plan"). A plan that names no home goes under "Other plans", never under a guessed size. */
export function planGroup(p: { alt?: string | null; label?: string | null; photo_kind?: string | null; bhk?: number | null; plan_type?: string | null }): PlanGroup {
  const said = `${p.label ?? ''} ${p.alt ?? ''}`
  const site = p.photo_kind === 'site_plan' || (p.photo_kind !== 'floor_plan' && /\bsite[\s-]*(plan|layout)/i.test(said))
  if (site) return { key: 'site', label: 'Site plan', order: 99 }
  if (p.photo_kind === 'master_plan' || (p.photo_kind !== 'floor_plan' && /\bmaster[\s-]*(plan|layout)/i.test(said))) return { key: 'master', label: 'Master plan', order: 98 }
  const read = /\b(\d(?:\.5)?)\s*bhk\b/i.exec(said)
  const bhk = p.bhk ?? (read ? Number(read[1]) : /\bstudio\b/i.test(said) ? 0 : null)
  if (bhk === 0) return { key: 'studio', label: 'Studio', order: 0 }
  if (bhk) return { key: `${bhk}bhk`, label: `${bhk} BHK`, order: bhk }
  if (p.plan_type === 'typical_floor' || /\btypical\b/i.test(said)) return { key: 'floor', label: 'Typical floor', order: 50 }
  return { key: 'other', label: 'Other plans', order: 60 }
}

export const isSiteGroup = (g: PlanGroup) => g.key === 'master' || g.key === 'site'

/** Whether the page shows a floor plan: the only time its title and description may promise one. A finished project's page has no
 *  Floor plans section (RegisterProjectPage), and a master plan alone is no floor plan. */
export function showsPlans(p: Pick<RegisterProject, 'profile' | 'plans_3d' | 'finished'>): boolean {
  return !p.finished && (!!p.plans_3d?.items?.length || !!p.profile?.plans?.some((x) => !isSiteGroup(planGroup(x))))
}
