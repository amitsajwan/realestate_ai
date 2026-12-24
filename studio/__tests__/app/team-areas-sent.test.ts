import { teamApi } from '@/lib/app/team'

// What really goes to the server: the areas picked with a new person were once dropped between the screen and the request.
const sent: Array<[string, string, unknown]> = []
beforeEach(() => {
  sent.length = 0
  window.localStorage.clear()
  window.localStorage.setItem('app_token', 'tok')
  global.fetch = jest.fn(async (url: string, init: RequestInit) => {
    sent.push([init.method ?? 'GET', String(url).replace(/^.*\/api\/v1/, ''), init.body ? JSON.parse(String(init.body)) : null])
    return { ok: true, status: 200, text: async () => '{"items": []}' }
  }) as unknown as typeof fetch
})

it('sends the areas with a new person, and leaves them out when none was picked', async () => {
  await teamApi.addMine('9822011223', 'Rahul', ['wagholi'])
  await teamApi.addMine('9822011223', 'Rahul')
  expect(sent.map((s) => s[2])).toEqual([{ phone: '9822011223', name: 'Rahul', areas: ['wagholi'] }, { phone: '9822011223', name: 'Rahul' }])
})

it('sends changed areas to the person they are for', async () => {
  await teamApi.setAreas('r1', ['wagholi', 'baner'], true)
  expect(sent).toEqual([['PUT', '/team/mine/r1/areas', { areas: ['wagholi', 'baner'], open_too: true }]])
})
