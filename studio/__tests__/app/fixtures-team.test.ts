import { chooseTeam } from '@/lib/app/chair'
import { api } from '@/lib/app/client'
import { teamApi, type LeadTeam } from '@/lib/app/team'

const seat = (v: string) => window.localStorage.setItem('app_fixture_seat', v)
beforeEach(() => {
  window.localStorage.clear()
  window.sessionStorage.clear()
  window.localStorage.setItem('app_fixtures', '1')
  window.localStorage.setItem('app_token', 'fixture-token')
  global.fetch = jest.fn(() => { throw new Error('demo mode must not call the server') }) as unknown as typeof fetch
})

it('app_fixture_role still says the role; app_fixture_seat adds the teams', async () => {
  expect((await teamApi.me()).role).toBe('admin')
  window.localStorage.setItem('app_fixture_role', 'presales')
  expect(await teamApi.me()).toMatchObject({ role: 'presales', sales_chair: false, runs_team: false })
  seat('team_agent')
  expect(await teamApi.me()).toMatchObject({ role: 'agent', team: 'own', runs_team: true })
  seat('team_sales')
  const sales = await teamApi.me()
  expect(sales).toMatchObject({ role: 'sales', sales_chair: true, runs_team: false })
  expect(sales.chairs).toHaveLength(1)
})

it('two chairs: the picked one is the one in use', async () => {
  seat('two_chairs')
  const me = await teamApi.me()
  expect(me).toMatchObject({ role: 'presales', team: 'own' })
  chooseTeam(me.chairs![1].team)
  expect(await teamApi.me()).toMatchObject({ role: 'sales', sales_chair: true, team: me.chairs![1].team })
})

it("an agent's demo team: a lead given out stays given, and comes back when the person is switched off", async () => {
  seat('team_agent')
  const [rahul] = await teamApi.mine()
  const { id } = (await api.listLeads())[0]
  expect(((await teamApi.assign(id, rahul.user_id)) as LeadTeam).assigned?.name).toBe('Rahul Patil')
  expect(((await teamApi.showNumber(id, true)) as LeadTeam).number_shown_to_assigned).toBe(true)
  expect(((await api.getLead(id)) as LeadTeam).assigned?.id).toBe(rahul.user_id)
  expect((await teamApi.mine())[0].open_leads).toBe(rahul.open_leads + 1)
  await teamApi.setMineActive(rahul.user_id, false)
  expect(((await api.getLead(id)) as LeadTeam).assigned).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})
