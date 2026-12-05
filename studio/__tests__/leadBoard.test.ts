import { activityLine, areaCounts, bhkOptions, boardTitle, byWaiting, filterCards, inRange, isLate, needLine, onTab, reachedLine, shareText, waitedText, type BoardCard } from '@/lib/app/leadBoard'
import { nextAfterLogin } from '@/lib/app/session'

test('after signing in, only a Studio path in ?next= is followed', () => {
  expect(nextAfterLogin('?next=%2Fstudio%2Flead-board')).toBe('/studio/lead-board')
  expect(nextAfterLogin('?next=https%3A%2F%2Fevil.example')).toBe('/studio')
  expect(nextAfterLogin('?next=%2F%2Fevil.example')).toBe('/studio')
  expect(nextAfterLogin('')).toBe('/studio')
})

test('a card is titled by its project, else by what and where', () => {
  expect(boardTitle({ project: 'Mansha Phase-II', bhk: '2 BHK', areas: ['Wagholi'] })).toBe('Mansha Phase-II')
  expect(boardTitle({ project: null, bhk: '2 BHK', areas: ['Wagholi', 'Kharadi'] })).toBe('2 BHK in Wagholi, Kharadi')
  expect(boardTitle({ project: null, bhk: null, areas: [] })).toBe('A home in Pune')
})

test('the share text counts the buyers and names the areas', () => {
  const c = { areas: ['Wagholi'], genuine: 'replied' } as BoardCard
  const text = shareText([c, { ...c, areas: ['Kharadi'], genuine: 'number' }], 'https://avasetu.in/studio/lead-board')
  expect(text).toContain('2 buyer leads on Avasetu (Wagholi, Kharadi), 1 already replied to us.')
  expect(text).toContain('https://avasetu.in/studio/lead-board')
})

test('the activity line reads visits, days, reading, device and city, leaving out what is unknown', () => {
  const a = { pages: [], more_pages: 0, page_count: 0, projects_seen: 0, visits: 2, days: 2, read_min: 9, device: 'Phone' as const,
    city: 'Wagholi', taps: [], enquiries: 1 }
  expect(activityLine(a)).toBe('2 visits on 2 days · 9 min reading · Phone · Wagholi')
  expect(activityLine({ ...a, visits: 1, days: 1, read_min: 0, city: null })).toBe('1 visit · Phone')
})

test('area chips count leads per area, busiest first', () => {
  expect(areaCounts([{ areas: ['Kharadi'] }, { areas: ['Wagholi', 'Kharadi'] }, { areas: ['Wagholi'] }, { areas: ['Baner'] }, { areas: [] }]))
    .toEqual([{ area: 'Kharadi', count: 2 }, { area: 'Wagholi', count: 2 }, { area: 'Baner', count: 1 }])
})


test('the message to one agent greets them by name', () => {
  const text = shareText([{ areas: ['Moshi'], genuine: 'replied' } as BoardCard], 'https://avasetu.in/studio/lead-board', 'Stavan')
  expect(text.startsWith('Namaste Stavan ji, Avasetu team here.')).toBe(true)
  expect(text).toContain('1 buyer lead on Avasetu (Moshi), 1 already replied to us.')
})

test('Fits you keeps the cards with a reason they fit; All Pune keeps every card; area and BHK narrow either', () => {
  const cards = [
    { ref: 'a', fit: ['You cover Wagholi'], areas: ['Wagholi'], bhk: '2 BHK' },
    { ref: 'b', fit: [], areas: ['Baner'], bhk: '3 BHK' },
    { ref: 'c', fit: ['You have a listing in this project'], areas: ['Kharadi'], bhk: '3 BHK' },
  ]
  expect(filterCards(cards, 'fits', null, null).map((c) => c.ref)).toEqual(['a', 'c'])
  expect(filterCards(cards, 'all', null, null).map((c) => c.ref)).toEqual(['a', 'b', 'c'])
  expect(filterCards(cards, 'all', 'Baner', null).map((c) => c.ref)).toEqual(['b'])
  expect(filterCards(cards, 'fits', null, '3 BHK').map((c) => c.ref)).toEqual(['c'])
  expect(bhkOptions([{ bhk: '3 BHK' }, { bhk: null }, { bhk: '1 BHK' }, { bhk: '3 BHK' }])).toEqual(['1 BHK', '3 BHK'])
})

// ---- the owner's board: who is waiting on us, and what we promised -------------------------------------------------------
const NOW = Date.parse('2026-12-05T07:00:00Z')
const at = (hoursAgo: number) => new Date(NOW - hoursAgo * 3600_000).toISOString().replace('Z', '')   // the server's naive UTC

test('a wait reads in minutes, hours, then days and hours, and turns late past 12 hours', () => {
  expect(waitedText(at(0.5), NOW)).toBe('30 min')
  expect(waitedText(at(23), NOW)).toBe('23 h')
  expect(waitedText(at(4 * 24 + 20), NOW)).toBe('4 d 20 h')
  expect(isLate(at(11), NOW)).toBe(false)
  expect(isLate(at(13), NOW)).toBe(true)
})

test('the list puts whoever has waited longest first, then the leads waiting on nothing, newest first', () => {
  const req = (h: number) => ({ kind: 'callback', label: 'Call back', what: '', at: at(h), action: 'Call', broken: false }) as const
  const rows = [
    { id: 'new', request: null, created_at: at(1) },
    { id: 'short', request: req(3), created_at: at(3) },
    { id: 'old', request: null, created_at: at(50) },
    { id: 'long', request: req(116), created_at: at(120) },
  ]
  expect(byWaiting(rows).map((r) => r.id)).toEqual(['long', 'short', 'new', 'old'])
})

test('tabs: with an agent means an agent has it and it is not closed; the date range keeps to when it came in', () => {
  const c = { stage: 'act', holder: 'House Deal', new_today: false, created_at: at(40) } as BoardCard
  expect(onTab(c, 'act') && onTab(c, 'agent') && onTab(c, 'all')).toBe(true)
  expect(onTab({ ...c, stage: 'closed' }, 'agent')).toBe(false)
  expect(onTab(c, 'today') || onTab(c, 'contact')).toBe(false)
  expect(inRange(c, 1, NOW)).toBe(false)
  expect(inRange(c, 7, NOW)).toBe(true)
})

test('only a call or a person message counts as reaching the buyer', () => {
  expect(reachedLine({ by: 'auto', at: at(18) }, NOW)).toEqual({ text: 'Only automatic messages so far, no person yet', tone: 'bad' })
  expect(reachedLine({ by: null, at: null }, NOW)?.text).toBe('Nobody has reached them yet')
  expect(reachedLine({ by: 'call', at: at(2) }, NOW)).toEqual({ text: 'A person called 2 h ago', tone: 'ok' })
  expect(reachedLine({ by: 'tried', at: at(23) }, NOW)).toEqual({ text: 'Tried calling 23 h ago, nobody picked up', tone: 'bad' })
})

test('the need line is the area or project with the BHK', () => {
  expect(needLine({ project: null, areas: ['Ravet'], bhk: '2 BHK' })).toBe('Ravet · 2 BHK')
  expect(needLine({ project: 'Hill View', areas: ['Bavdhan'], bhk: null })).toBe('Hill View, Bavdhan')
  expect(needLine({ project: null, areas: [], bhk: null })).toBe('Need not known yet')
})
