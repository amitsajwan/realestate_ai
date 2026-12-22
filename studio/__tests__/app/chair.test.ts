import { authHeaders, chairKey, chooseTeam, chosenTeam, forgetTeam, tidyAddress, validTeam } from '@/lib/app/chair'
import { clearSession } from '@/lib/app/session'
import { teamApi } from '@/lib/app/team'
import { inboxApi } from '@/lib/app/inbox'
import { deskApi } from '@/lib/app/leadDesk'
import { boardApi } from '@/lib/app/leadBoard'
import { api } from '@/lib/app/client'
import { getPushStatus } from '@/lib/app/phone'
import { getNotifications } from '@/lib/app/whatsapp'
import fs from 'fs'
import path from 'path'

const TEAM = '6650aa11bb22cc33dd44ee55'
const token = (sub: string, n = 1) => `h.${btoa(JSON.stringify({ sub, n }))}.s`
const signIn = (t: string) => window.localStorage.setItem('app_token', t)
const newTab = () => window.sessionStorage.clear()

beforeEach(() => {
  window.localStorage.clear()
  window.sessionStorage.clear()
  window.history.replaceState(null, '', '/studio')
  signIn(token('riya'))
})

it('sends no chair until one is picked, then the picked one with the login', () => {
  expect(authHeaders()).toEqual({ Authorization: `Bearer ${token('riya')}` })
  chooseTeam(TEAM)
  expect(authHeaders()).toEqual({ Authorization: `Bearer ${token('riya')}`, 'X-Studio-Team': TEAM })
  chooseTeam('own')
  expect(authHeaders()['X-Studio-Team']).toBe('own')
  expect(authHeaders(null)).toEqual({})
})

it('a new tab opens in the last chair picked, and another tab switching does not move this one', () => {
  chooseTeam(TEAM)
  newTab()
  expect(chosenTeam()).toBe(TEAM)
  // another tab picks the own desk
  window.localStorage.setItem('app_chair_last', 'riya|own')
  expect(chosenTeam()).toBe(TEAM)
  // a tab that opened with nothing picked stays with the server's choice
  window.localStorage.removeItem('app_chair_last')
  newTab()
  expect(chosenTeam()).toBeNull()
  window.localStorage.setItem('app_chair_last', `riya|${TEAM}`)
  expect(chosenTeam()).toBeNull()
})

it("keeps the choice when the same person signs in again, and never gives it to the next person on the phone", () => {
  chooseTeam(TEAM)
  signIn(token('riya', 2))
  expect(chosenTeam()).toBe(TEAM)
  const before = chairKey()
  signIn(token('amit'))
  expect(chosenTeam()).toBeNull()
  expect(chairKey()).not.toBe(before)
})

it('signing out forgets the chair and who the person was in it', () => {
  chooseTeam(TEAM)
  window.sessionStorage.setItem('app_chair_me', '{}')
  window.sessionStorage.setItem('app_is_owner', 'sales')
  clearSession()
  expect(Object.keys(window.localStorage).concat(Object.keys(window.sessionStorage)).filter((k) => k !== 'app_phone')).toEqual([])
})

describe('?team= in an address (an alert names its chair)', () => {
  it('counts from the very first request, then leaves the address', () => {
    chooseTeam('own')
    window.history.replaceState(null, '', `/studio/leads/L1?view=chat&team=${TEAM}#note`)
    expect(authHeaders()['X-Studio-Team']).toBe(TEAM)
    tidyAddress()
    expect(window.location.pathname + window.location.search + window.location.hash).toBe('/studio/leads/L1?view=chat#note')
    expect(chosenTeam()).toBe(TEAM)
    newTab()
    expect(chosenTeam()).toBe('own')   // it moved that tab only
  })

  it('opened while signed out, it holds for whoever signs in to read it', () => {
    window.localStorage.removeItem('app_token')
    window.history.replaceState(null, '', `/studio/leads/L1?team=${TEAM}`)
    tidyAddress()
    signIn(token('riya'))
    expect(chosenTeam()).toBe(TEAM)
  })

  it.each(['x', 'a b c d e f', '../../admin', 'a%0d%0aX-Evil:1', '<script>alert(1)</script>', 'a'.repeat(65)])('ignores a made-up value (%s)', (bad) => {
    window.history.replaceState(null, '', `/studio?team=${bad.includes('%') ? bad : encodeURIComponent(bad)}`)
    expect(chosenTeam()).toBeNull()
    tidyAddress()
    expect(window.location.search).toBe('')
    chooseTeam(bad)
    expect(chosenTeam()).toBeNull()
    expect(validTeam(bad)).toBe(false)
  })
})

describe('every Studio API client', () => {
  it('sends the chair', async () => {
    chooseTeam(TEAM)
    const calls: string[] = []
    global.fetch = jest.fn(async (url: string, init: { headers: Record<string, string> }) => {
      calls.push(`${String(url).split('/api/v1')[1]} ${init.headers['X-Studio-Team']}`)
      const body = { items: [], agents: [], unread: 0 }
      return { ok: true, status: 200, text: async () => JSON.stringify(body), json: async () => body }
    }) as unknown as typeof fetch
    await Promise.all([teamApi.me(), inboxApi.threads(), deskApi.queue(), boardApi.get(), api.listLeads(), getPushStatus(), getNotifications()])
    expect(calls).toHaveLength(7)
    for (const c of calls) expect(c).toMatch(new RegExp(` ${TEAM}$`))
  })

  it('takes its login from authHeaders, so a new client cannot forget the chair', () => {
    const files = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true })
      .flatMap((f) => (f.isDirectory() ? files(path.join(dir, f.name)) : /\.tsx?$/.test(f.name) ? [path.join(dir, f.name)] : []))
    const root = path.join(__dirname, '../..')
    const own = ['lib', 'components', 'app'].flatMap((d) => files(path.join(root, d))).filter((f) => fs.readFileSync(f, 'utf8').includes('Bearer $'))
    expect(own.map((f) => path.relative(root, f))).toEqual([path.join('lib', 'app', 'chair.ts')])
  })
})

it('forgetting the chair goes back to the server\'s choice in new tabs too', () => {
  chooseTeam(TEAM)
  forgetTeam()
  expect(chosenTeam()).toBeNull()
  newTab()
  expect(chosenTeam()).toBeNull()
})
