import { act, renderHook, waitFor } from '@testing-library/react'
import type { Me } from '@/lib/app/team'

const TEAM = '6650aa11bb22cc33dd44ee55'
const CHAIRS = [{ team: 'own', name: 'Avasetu', role: 'presales' as const }, { team: TEAM, name: 'House Deal', role: 'sales' as const }]
const HOUSE: Me = { role: 'presales', can: {}, owner: false, team: 'own', sales_chair: false, runs_team: false, chairs: CHAIRS }
const DEAL: Me = { ...HOUSE, role: 'sales', team: TEAM, sales_chair: true }

const mockMe = jest.fn()
const mockConcierge = jest.fn()
jest.mock('@/lib/app/client', () => ({ isFixtureMode: () => false, errorMessage: (e: Error) => e.message }))
jest.mock('@/lib/app/concierge', () => ({ conciergeApi: { list: () => mockConcierge() } }))
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: { me: () => mockMe() } }))

/** A page load: the modules forget what they knew, the browser's storage stays. */
function load() {
  jest.resetModules()
  const api = require('@/lib/app/api') as typeof import('@/lib/app/api')
  const chair = require('@/lib/app/chair') as typeof import('@/lib/app/chair')
  const hooks = require('@/components/app/agents/useIsOwner') as typeof import('@/components/app/agents/useIsOwner')
  const open = jest.spyOn(chair.page, 'open').mockImplementation(() => undefined)
  return { api, chair, hooks, open }
}
// the hooks must run on the React the testing library renders with, also after resetModules
jest.mock('react', () => { const g = globalThis as { __react?: unknown }; return (g.__react ??= jest.requireActual('react')) })

beforeEach(() => {
  window.localStorage.clear()
  window.sessionStorage.clear()
  window.localStorage.setItem('app_token', 'token-riya')
  mockMe.mockReset()
  mockConcierge.mockReset().mockRejectedValue(new Error('403'))
})

it('gives the chair in use and the others; the role follows it', async () => {
  const { hooks } = load()
  mockMe.mockResolvedValue(DEAL)
  const { result } = renderHook(() => ({ chair: hooks.useChair(), role: hooks.useRole(), manages: hooks.useManagesLeads() }))
  expect(result.current.chair).toBeNull()
  await waitFor(() => expect(result.current.chair).toEqual({ team: TEAM, role: 'sales', sales_chair: true, runs_team: false, chairs: CHAIRS }))
  expect(result.current.role).toBe('sales')
  expect(result.current.manages).toBe(false)
  expect(mockMe).toHaveBeenCalledTimes(1)   // however many parts of the screen ask
})

it('a server from before teams: one chair, no switch, no team', async () => {
  const { hooks } = load()
  mockMe.mockResolvedValue({ role: 'agent', can: {}, owner: false })
  const { result } = renderHook(() => hooks.useChair())
  await waitFor(() => expect(result.current).toEqual({ team: 'own', role: 'agent', sales_chair: false, runs_team: false, chairs: [] }))
})

it('the remembered role is used for the same chair and account only', async () => {
  let s = load()
  mockMe.mockResolvedValue(HOUSE)
  const first = renderHook(() => s.hooks.useRole())
  await waitFor(() => expect(first.result.current).toBe('presales'))
  first.unmount()

  mockMe.mockReturnValue(new Promise(() => undefined))   // the server has not answered yet
  s = load()
  expect(renderHook(() => s.hooks.useRole()).result.current).toBe('presales')

  s = load()
  s.chair.chooseTeam(TEAM)
  expect(renderHook(() => s.hooks.useRole()).result.current).toBeNull()

  s = load()
  s.chair.forgetTeam()
  window.localStorage.setItem('app_token', 'token-amit')
  expect(renderHook(() => s.hooks.useRole()).result.current).toBeNull()
})

it('no internet for a moment does not turn a sales person into an agent', async () => {
  const s = load()
  mockMe.mockResolvedValue(DEAL)
  const first = renderHook(() => s.hooks.useRole())
  await waitFor(() => expect(first.result.current).toBe('sales'))
  first.unmount()
  const again = load()
  mockMe.mockRejectedValue(new again.api.ApiError(0, 'Cannot reach the server.'))
  const { result } = renderHook(() => again.hooks.useRole())
  await act(async () => { await Promise.resolve() })
  expect(result.current).toBe('sales')
})

describe('a chair taken away', () => {
  it('while Studio is open: the choice is dropped, the person is told and Studio opens in their usual chair, once', async () => {
    const s = load()
    s.chair.chooseTeam(TEAM)
    mockMe.mockResolvedValue(DEAL)
    const { result, unmount } = renderHook(() => s.hooks.useChair())
    await waitFor(() => expect(result.current?.team).toBe(TEAM))
    s.api.whenRefused(() => void s.hooks.checkChair())

    const gone = new s.api.ApiError(403, 'You are not in this team any more. Switch team in Studio.')
    mockMe.mockImplementation(async () => { if (s.chair.chosenTeam()) throw gone; return HOUSE })
    await act(async () => {
      s.api.parseErrorBody({ detail: 'refused' }, 403)
      s.api.parseErrorBody({ detail: 'refused' }, 403)   // every request on the page fails at once
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(s.open).toHaveBeenCalledTimes(1)
    expect(s.open).toHaveBeenCalledWith('/studio')
    expect(s.chair.chosenTeam()).toBeNull()
    unmount()

    const next = load()
    next.api.whenRefused(() => void next.hooks.checkChair())
    const after = renderHook(() => next.hooks.useChair())
    await waitFor(() => expect(after.result.current?.team).toBe('own'))
    expect(next.chair.takeNotice()).toBe("You are no longer in House Deal's team, so its leads are not shown any more.")
    expect(next.chair.takeNotice()).toBeNull()
    expect(next.open).not.toHaveBeenCalled()
  })

  it('and no other chair left: says so and stays put, without reloading again and again', async () => {
    const s = load()
    s.chair.chooseTeam(TEAM)
    const refused = () => { throw s.api.parseErrorBody({ detail: 'You are not in a team any more. Ask the agent you work with to add you.' }, 403) }
    mockMe.mockImplementation(async () => refused())
    s.api.whenRefused(() => void s.hooks.checkChair())
    const first = renderHook(() => s.hooks.useNoChair())
    await waitFor(() => expect(s.open).toHaveBeenCalledTimes(1))
    first.unmount()

    const next = load()
    mockMe.mockImplementation(async () => { throw next.api.parseErrorBody({ detail: 'You are not in a team any more. Ask the agent you work with to add you.' }, 403) })
    next.api.whenRefused(() => void next.hooks.checkChair())
    const { result } = renderHook(() => ({ shut: next.hooks.useNoChair(), role: next.hooks.useRole() }))
    await waitFor(() => expect(result.current.shut).toContain('Ask the agent you work with'))
    await act(async () => { await new Promise((r) => setTimeout(r, 0)) })
    expect(result.current.role).toBeNull()   // not an agent with an empty desk
    expect(mockConcierge).not.toHaveBeenCalled()
    expect(next.open).not.toHaveBeenCalled()
  })

  it('a plain "not your role" 403 changes nothing', async () => {
    const s = load()
    s.chair.chooseTeam(TEAM)
    mockMe.mockResolvedValue(DEAL)
    const { result } = renderHook(() => s.hooks.useChair())
    await waitFor(() => expect(result.current?.team).toBe(TEAM))
    s.api.whenRefused(() => void s.hooks.checkChair())
    await act(async () => { s.api.parseErrorBody({ detail: 'Your role works the leads given to you.' }, 403); await new Promise((r) => setTimeout(r, 0)) })
    expect(s.open).not.toHaveBeenCalled()
    expect(s.chair.chosenTeam()).toBe(TEAM)
  })
})
