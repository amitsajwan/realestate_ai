/** What Leads shows, decided in one place (lib/app/leadsView.ts), and the steps across a lead. */
import { stepsOf } from '@/lib/app/leadSteps'
import { ALL_OPEN, filterLeads, leadsHref, leadsIn, NEED_GROUPS, needGroup, readView, savedNow, TABS, viewFrom, type LeadsView } from '@/lib/app/leadsView'
import type { Lead } from '@/lib/app/types'

const NOW = new Date(2026, 11, 24, 12, 0)
const ago = (h: number) => new Date(NOW.getTime() - h * 3_600_000).toISOString()
const lead = (id: string, over: Partial<Lead> = {}): Lead => ({
  id, name: id, phone: '', stage: 'contacted', score: 10, temperature: 'warm', created_at: ago(24 * 10), last_activity_at: ago(20), ...over,
})
const fresh = { state: 'not_contacted' as const, at: ago(2), by: null, channel: null }
const wrote = { state: 'waiting_you' as const, at: ago(1), by: 'them' as const, channel: 'whatsapp' }
const closed = (result: 'won' | 'lost' | 'not_interested', days: number) =>
  ({ stage: result, outcome: { result, deal_price_inr: null, listing_id: null, lost_reason: null, closed_at: ago(24 * days) } }) as Partial<Lead>
const ids = (leads: Lead[], v: Partial<LeadsView> = {}) => leadsIn(leads, { ...ALL_OPEN, ...v }, {}, NOW).map((l) => l.id)

describe('the four groups of Home', () => {
  it('puts a lead in the one its card says first, and in none when nothing is due', () => {
    expect(needGroup(lead('a', { stage: 'new', contact: fresh }), NOW)).toBe('new')
    expect(needGroup(lead('a', { contact: wrote, follow_up: { due_at: ago(5), overdue: true } }), NOW)).toBe('attention')
    expect(needGroup(lead('a', { stage: 'site_visit', visit_at: ago(4) }), NOW)).toBe('attention')   // nobody said how the visit went
    expect(needGroup(lead('a', { follow_up: { due_at: ago(5), overdue: true } }), NOW)).toBe('overdue')
    expect(needGroup(lead('a', { visit_at: ago(-3) }), NOW)).toBe('today')
    expect(needGroup(lead('a', { follow_up: { due_at: ago(-50), overdue: false } }), NOW)).toBeNull()
    expect(needGroup(lead('a', { ...closed('lost', 1), contact: wrote }), NOW)).toBeNull()
    expect(NEED_GROUPS.map((g) => g.label)).toEqual(['New lead', 'Need attention', 'Overdue', 'Scheduled today'])
  })
})

// 27 Dec 2026: the bot answers almost everyone, so the group held none of the 38 leads in the New column
it('New lead on Home is the New column: every lead no person has contacted, also when the bot answered or they wrote', () => {
  const bot = { state: 'in_touch' as const, at: ago(3), by: 'bot' as const, channel: 'whatsapp', person: false }
  const all = [lead('bot', { stage: 'new', contact: bot }), lead('nothing', { stage: 'new', contact: fresh }), lead('wrote', { stage: 'new', contact: wrote }),
    lead('late', { stage: 'new', contact: bot, follow_up: { due_at: ago(5), overdue: true } }), lead('agents', { contact: bot }), lead('spoken', { contact: { ...bot, by: 'you', person: true } })]
  expect(ids(all, { need: 'new' }).sort()).toEqual(ids(all, { stage: ['new'] }).sort())
  expect(ids(all, { need: 'new' })).toHaveLength(4)
  expect(ids(all, { need: 'attention' })).toEqual([])
})

describe('filters', () => {
  it('a list shows open leads; a closed state is asked for by name, for its last 30 days, and Lost never brings Not interested', () => {
    const all = [lead('open'), lead('lost', closed('lost', 3)), lead('no', closed('not_interested', 3)), lead('old', closed('lost', 40))]
    expect(ids(all)).toEqual(['open'])
    expect(ids(all, { stage: ['lost'] })).toEqual(['lost'])
    expect(ids(all, { stage: ['not_interested'] })).toEqual(['no'])
    expect(ids(all, { q: 'old' })).toEqual(['old'])   // a search finds everyone
  })

  it('reads BHK, budget, source, heat and project off the lead; one list is any of, two lists are both', () => {
    const all = [lead('a', { requirement_line: '2 BHK · Baner', budget_inr: 7_500_000, temperature: 'hot', project: { name: 'Baner Heights', url: '' } as Lead['project'] }),
      lead('b', { requirement_line: '3 BHK · Baner', budget_inr: 7_500_001 }), lead('c')]
    expect(ids(all, { bhk: ['2'] }).length + ids(all, { bhk: ['2 BHK'] }).length).toBe(1)
    expect(ids(all, { budget: ['50-75'] })).toEqual(['a'])   // a budget on the line is in the band under it, once
    expect(ids(all, { budget: ['75-100'] })).toEqual(['b'])
    expect(ids(all, { budget: ['50-75', '75-100'], heat: ['hot'] })).toEqual(['a'])
    expect(ids(all, { project: ['Baner Heights'] })).toEqual(['a'])
  })

  it('needs: new this week, late or due today, forgotten, and interested with no visit', () => {
    const all = [lead('week', { created_at: ago(24 * 6) }), lead('due', { reminder_at: ago(-2) }), lead('quiet', { last_activity_at: ago(24 * 5) }), lead('hot', { no_visit: true })]
    expect(ids(all, { need: 'recent' })).toEqual(['week'])
    expect(ids(all, { need: 'due' })).toEqual(['due'])
    expect(ids(all, { need: 'idle' })).toEqual(['quiet'])
    expect(ids(all, { need: 'no_visit' })).toEqual(['hot'])
    expect(filterLeads(all, ALL_OPEN, {}, NOW)).toHaveLength(4)
  })
})

describe('sorting', () => {
  const all = [lead('b', { score: 5, created_at: ago(3), deal_value_inr: 100 }), lead('c', { score: 90, created_at: ago(9) }), lead('a', { score: 50, created_at: ago(1), deal_value_inr: 900, contact: wrote })]
  it('each order, and backwards on a second tap', () => {
    expect(ids(all)).toEqual(['a', 'b', 'c'])   // the newest on top, unless another order is picked
    expect(ids(all, { sort: 'oldest' })).toEqual(['c', 'b', 'a'])
    expect(ids(all, { sort: 'needs' })[0]).toBe('a')   // waiting on us
    expect(ids(all, { sort: 'newest', back: true })).toEqual(['c', 'b', 'a'])
    expect(ids(all, { sort: 'hottest' })).toEqual(['c', 'a', 'b'])
    expect(ids(all, { sort: 'name' })).toEqual(['a', 'b', 'c'])
  })
  it('a buyer who just wrote is on top of the default order, however old the lead', () => {
    const wroteNow = [lead('new', { created_at: ago(1) }), lead('old', { created_at: ago(900), buyer_at: ago(0.1) })]
    expect(ids(wroteNow)).toEqual(['old', 'new'])
    expect(ids(wroteNow, { sort: 'newest' })).toEqual(['new', 'old'])
  })
  it('a lead with nothing to sort by is last both ways', () => {
    expect(ids(all, { sort: 'value' })).toEqual(['a', 'b', 'c'])
    expect(ids(all, { sort: 'value', back: true })).toEqual(['b', 'a', 'c'])
  })
})

describe('addresses', () => {
  it('a link opens exactly the view it was made from, commas in an area name and all', () => {
    const v: Partial<LeadsView> = { who: ['AG2', 'unassigned'], area: ['near DMart, Baner'], stage: ['won'], need: 'waiting', sort: 'needs' }
    const href = leadsHref('leads', v, 'dashboard')
    expect(viewFrom(href.split('?')[1])).toEqual({ ...ALL_OPEN, ...v })
    expect(new URLSearchParams(href.split('?')[1]).get('back')).toBe('dashboard')
  })
  it('a link to everything says so, or the last filters would stay on; an address that asks for nothing keeps them', () => {
    expect(viewFrom(leadsHref('leads', {}).split('?')[1])).toEqual(ALL_OPEN)
    expect(viewFrom('')).toBeNull()
    expect(viewFrom('do=call&back=inbox')).toBeNull()
  })
  it('older links and phone shortcuts still land right', () => {
    expect(viewFrom('tab=needs')).toMatchObject({ need: 'waiting' })
    expect(viewFrom('hot=1')).toMatchObject({ heat: ['hot'] })
    expect(viewFrom('filter=site_visit')).toMatchObject({ stage: ['site_visit'] })
  })
  it('a stored view this version cannot read is dropped; a saved filter is in use only while it is exactly on', () => {
    expect(readView({ who: 'x' })).toBeNull()
    expect(readView(JSON.parse(JSON.stringify(ALL_OPEN)))).toEqual(ALL_OPEN)
    expect(readView({ ...ALL_OPEN, area: ['a:wagholi', 'baner'] })?.area).toEqual(['wagholi', 'baner'])      // saved before areas had one name
    const saved = [{ name: 'Hot', view: { ...ALL_OPEN, heat: ['hot' as const] } }]
    expect(savedNow({ ...ALL_OPEN, heat: ['hot'] }, saved)?.name).toBe('Hot')
    expect(savedNow({ ...ALL_OPEN, heat: ['hot'], q: 'x' }, saved)).toBeNull()
  })
})

describe('the steps across a lead', () => {
  const states = (over: Partial<Lead>) => stepsOf(lead('a', over), NOW).map((s) => s.state)
  it('done up to its state, the one after is next; a booked visit is next until someone says how it went', () => {
    expect(states({ stage: 'new' })).toEqual(['done', 'next', 'ahead', 'ahead', 'ahead'])
    expect(states({ stage: 'site_visit', visit_at: ago(-5) })).toEqual(['done', 'done', 'next', 'ahead', 'ahead'])
    expect(states({ stage: 'site_visit', visit_at: ago(5), visit: { result: 'liked', at: ago(1), stopping: null } as Lead['visit'] })).toEqual(['done', 'done', 'done', 'next', 'ahead'])
    expect(states({ stage: 'site_visit', visit: { result: 'missed', at: ago(1), stopping: null } as Lead['visit'] })[2]).toBe('next')
    expect(states(closed('not_interested', 1))).toEqual(['done', 'done', 'ahead', 'ahead', 'done'])
    expect(stepsOf(lead('a', closed('not_interested', 1)), NOW)[4].detail).toBe('Not interested')
  })
})

describe('the NRI tab', () => {
  const tag = (sure: boolean) => ({ country: 'UAE', zones: [], why: '', sure })
  const all = [lead('number', { abroad: tag(true) }), lead('guess', { abroad: tag(false) }), lead('india')]

  it('lists the buyers known to live abroad, not the guesses from where they read', () => {
    expect(ids(all, { need: 'nri' })).toEqual(['number'])
  })

  it('is a tab and an address like the others', () => {
    expect(TABS.map((t) => t.label)).toContain('NRI')
    expect(viewFrom('?need=nri')?.need).toBe('nri')
  })
})
