'use client'
import { useEffect, useState } from 'react'
import { isFixtureMode } from '@/lib/app/client'
import { conciergeApi } from '@/lib/app/concierge'
import { isRole, managesLeads, roleCan, teamApi, type Permission, type Role } from '@/lib/app/team'

let known: Role | null = null
// shared/session.ts clears this key at sign-out; it holds the role now ('1' / '0' from before roles still read as admin / agent)
const KEY = 'app_is_owner'

/** Demo mode is the owner, unless localStorage app_fixture_role (admin | presales | sales | agent) or app_fixture_agent=1 says
 *  to see Studio as someone else sees it. */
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
function remembered(): Role | null {
  try {
    const v = typeof window === 'undefined' ? null : window.sessionStorage.getItem(KEY)
    return isRole(v) ? v : v === '1' ? 'admin' : v === '0' ? 'agent' : null
  } catch {
    return null
  }
}

function remember(v: Role) {
  try {
    window.sessionStorage.setItem(KEY, v)
  } catch {
    /* storage blocked: asked again on the next page load */
  }
}

/** The server's answer (/team/me); a server from before roles answers the owner's concierge list and nobody else's. */
async function ask(): Promise<Role> {
  try {
    const me = await teamApi.me()
    if (isRole(me?.role)) return me.role
  } catch {
    /* fall through to the older question */
  }
  return conciergeApi.list().then(() => 'admin' as Role, () => 'agent' as Role)
}

/**
 * The signed-in user's Studio role once known; null while the first answer of this page load is still on its way and nothing is
 * remembered. Asked once per page load; the last answer in this browser session is used meanwhile, so screens draw right the
 * first time.
 */
export function useRole(): Role | null {
  const [state, setState] = useState<Role | null>(known)
  useEffect(() => {
    if (isFixtureMode()) return setState(fixtureRole())
    if (known !== null) return setState(known)
    const before = remembered()
    if (before !== null) setState(before)
    let alive = true
    ask().then((r) => {
      known = r
      remember(r)
      if (alive) setState(r)
    })
    return () => {
      alive = false
    }
  }, [])
  return state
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

// ---- STUB (Team C, 22 Dec 2026): Team D's useChair replaces everything below at merge (docs/plan/agent-teams.md) ----------------
export interface Chair {
  team: string
  role: Role
  sales_chair: boolean
  runs_team: boolean
  chairs: { team: string; name: string; role: Role }[]
}

/** The chair the signed-in person sits in. Until Team D's version reads /team/me it is known in demo mode only, where an agent runs
 *  a team; null everywhere else, so nothing about teams shows. */
export function useChair(): Chair | null {
  const role = useRole()
  if (role === null || !isFixtureMode()) return null
  return { team: 'own', role, sales_chair: false, runs_team: role === 'agent', chairs: [] }
}
