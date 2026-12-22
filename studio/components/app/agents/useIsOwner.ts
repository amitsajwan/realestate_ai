'use client'
import { useEffect, useState } from 'react'
import { ApiError } from '@/lib/app/api'
import { CHAIR_CACHE, chairKey, chosenTeam, forgetTeam, leaveNotice, OWN, page } from '@/lib/app/chair'
import { isFixtureMode } from '@/lib/app/client'
import { conciergeApi } from '@/lib/app/concierge'
import { fixtureMe } from '@/lib/app/fixtures-team'
import { chairOf, isRole, managesLeads, roleCan, teamApi, type Chair, type Me, type Permission, type Role } from '@/lib/app/team'

/** Who the signed-in person is in the chair in use. `key` is the account and chair it was asked for: an answer is never used for
 *  another one. `shut` is the server's words when they have no chair at all (an agent took the only one away). */
interface Answer { key: string; chair: Chair | null; shut: string | null }

let known: Answer | null = null
let asking: { key: string; answer: Promise<Answer> } | null = null
// shared/session.ts clears this key at sign-out; it holds the role. The rest of the chair is beside it, with the key it belongs to
const KEY = 'app_is_owner'

/** Demo mode is the owner, unless localStorage app_fixture_role (admin | presales | sales | agent) or app_fixture_agent=1 says
 *  to see Studio as someone else sees it. app_fixture_seat adds the teams (lib/app/fixtures-team.ts). */
function fixtureRole(): Role {
  try {
    const r = window.localStorage.getItem('app_fixture_role')
    if (isRole(r)) return r
    return window.localStorage.getItem('app_fixture_agent') === '1' ? 'agent' : 'admin'
  } catch {
    return 'admin'
  }
}

/** The answer from earlier in this browser session: without it the owner's tab bar first drew as an agent's, then jumped. */
function remembered(key: string): Answer | null {
  try {
    const role = window.sessionStorage.getItem(KEY)
    const rest = JSON.parse(window.sessionStorage.getItem(CHAIR_CACHE) || 'null') as { key?: string; me?: Partial<Me> } | null
    if (!isRole(role) || rest?.key !== key) return null
    return { key, chair: chairOf({ can: {}, owner: false, ...rest.me, role }), shut: null }
  } catch {
    return null
  }
}

function remember({ key, chair }: Answer) {
  try {
    if (!chair) return
    window.sessionStorage.setItem(KEY, chair.role)
    window.sessionStorage.setItem(CHAIR_CACHE, JSON.stringify({ key, me: chair }))
  } catch {
    /* storage blocked: asked again on the next page load */
  }
}

/** The team the person was in, by name when Studio knew it. */
function leftText(team: string): string {
  const name = (known ?? remembered(chairKey()))?.chair?.chairs.find((c) => c.team === team)?.name
  return `You are no longer in ${name ? `${name}'s team` : 'that team'}, so its leads are not shown any more.`
}

/** The chair in use was taken away: forget it, say so and open Studio again in the person's usual one. Only a chosen chair can be
 *  dropped and dropping it leaves none chosen, so this cannot go round twice. */
function dropChair(team: string) {
  if (team !== OWN) leaveNotice(leftText(team))
  forgetTeam()
  known = null
  page.open('/studio')
}

/** The server's answer (/team/me); a server from before roles answers the owner's concierge list and nobody else's. */
async function ask(key: string): Promise<Answer> {
  let unsure = false
  try {
    const me = await teamApi.me()
    if (isRole(me?.role)) return keep({ key, chair: chairOf(me), shut: null })
  } catch (e) {
    if (e instanceof ApiError && e.status === 403) {
      const team = chosenTeam()
      if (team && chairKey() === key) {
        dropChair(team)
        return { key, chair: null, shut: null }   // the page is on its way to the other chair
      }
      return { key, chair: null, shut: e.detail }
    }
    unsure = e instanceof ApiError && (e.status === 0 || e.status >= 500)   // no answer is not an answer: ask again next time
    const before = unsure ? remembered(key) : null
    if (before) return before
  }
  const role = await conciergeApi.list().then(() => 'admin' as Role, () => 'agent' as Role)
  const answer: Answer = { key, chair: chairOf({ role, can: {}, owner: role === 'admin' }), shut: null }
  return unsure ? answer : keep(answer)
}

function keep(a: Answer): Answer {
  if (chairKey() === a.key) {
    known = a
    remember(a)
  }
  return a
}

/** One question at a time, however many parts of the screen want to know. */
function askOnce(key: string): Promise<Answer> {
  if (asking?.key === key) return asking.answer
  const mine = { key, answer: ask(key).finally(() => { if (asking === mine) asking = null }) }
  asking = mine
  return mine.answer
}

let checking = false
/**
 * Called after any 403 (lib/app/api.ts). A 403 is usually just "not your role", so the server is asked who we are: refused too
 * means the chair was taken away (`ask` then leaves it), and another team than before means the server moved us to another chair.
 */
export async function checkChair(): Promise<void> {
  if (checking || isFixtureMode() || known?.shut) return
  checking = true
  try {
    const before = known?.chair
    const now = await askOnce(chairKey())
    if (before && now.chair && now.chair.team !== before.team) {
      leaveNotice(leftText(before.team))
      page.open('/studio')
    } else if (now.shut && before && !chosenTeam()) {
      page.open('/studio')   // no chair left: the page load shows why
    }
  } finally {
    checking = false
  }
}

/** True once the chair changed under an open screen (a link inside Studio that names another chair). */
export function chairMoved(): boolean {
  return known !== null && known.key !== chairKey()
}

function useAnswer(): Answer | null {
  const [state, setState] = useState<Answer | null>(() => (known && known.key === chairKey() ? known : null))
  useEffect(() => {
    if (isFixtureMode()) return setState({ key: '', chair: chairOf(fixtureMe(fixtureRole())), shut: null })
    const key = chairKey()
    if (known?.key === key) return setState(known)
    setState(remembered(key))
    let alive = true
    void askOnce(key).then((a) => {
      if (alive) setState(a)
    })
    return () => {
      alive = false
    }
  }, [])
  return state
}

/**
 * The chair in use (docs/plan/agent-teams.md) once known; null while the first answer of this page load is still on its way and
 * nothing is remembered for this account and chair. Asked once per page load; the last answer in this browser session is used
 * meanwhile, so screens draw right the first time.
 */
export function useChair(): Chair | null {
  return useAnswer()?.chair ?? null
}

/** Why Studio is shut to someone with no chair left, in the server's words; null for everyone else. */
export function useNoChair(): string | null {
  return useAnswer()?.shut ?? null
}

/** The signed-in user's Studio role in the chair in use; null while not known yet. */
export function useRole(): Role | null {
  return useChair()?.role ?? null
}

/** 'owner' (admin) or 'agent' (everyone else) once known; null while not known yet. */
export function useOwnerState(): 'owner' | 'agent' | null {
  const role = useRole()
  return role === null ? null : role === 'admin' ? 'owner' : 'agent'
}

/** True when the signed-in user is an admin (false while not known yet). */
export function useIsOwner(): boolean {
  return useRole() === 'admin'
}

/** True for admin and presales: every lead of the house, and passing leads on (false while not known yet). */
export function useManagesLeads(): boolean {
  return managesLeads(useRole())
}

/** Whether the signed-in user's role has this permission (false while not known yet). The server checks the same rule. */
export function useCan(permission: Permission): boolean {
  return roleCan(useRole(), permission)
}
