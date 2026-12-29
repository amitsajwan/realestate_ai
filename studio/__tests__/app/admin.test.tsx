import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import AdminPage from '@/app/studio/admin/page'
import { MapPinsReview } from '@/components/app/admin/MapPinsReview'
import { ApiError } from '@/lib/app/api'
import { createAdminApi, createFixtureAdminApi, fixtureOverview, setupHints } from '@/lib/app/admin'
import type { AdminOverview, MapPinWaiting } from '@/lib/app/admin'
import { fixtureAgents } from '@/lib/app/concierge'

const mockAdmin: Record<string, jest.Mock> = {}
;['overview', 'setControls', 'inviteRequests', 'invite', 'dismiss', 'mapPins', 'decideMapPin'].forEach((n) => (mockAdmin[n] = jest.fn()))
const mockCreate = jest.fn()

jest.mock('next/navigation', () => ({ usePathname: () => '/studio/admin' }))
jest.mock('@/lib/app/session', () => ({ getToken: () => 'tok', useSession: () => ({ ready: true, token: 't' }) }))
jest.mock('@/lib/app/client', () => ({ errorMessage: (e: Error) => e.message, isFixtureMode: () => false }))
jest.mock('@/lib/app/admin', () => ({
  ...jest.requireActual('@/lib/app/admin'),
  adminApi: new Proxy({}, { get: (_t, k: string) => (...a: unknown[]) => mockAdmin[k](...a) }),
}))
jest.mock('@/lib/app/concierge', () => ({
  ...jest.requireActual('@/lib/app/concierge'),
  conciergeApi: { create: (...a: unknown[]) => mockCreate(...a) },
}))
jest.mock('@/lib/app/share', () => ({ copyText: jest.fn(async () => true) }))
jest.mock('@/lib/app/whatsapp', () => ({
  getNotifications: jest.fn(async () => ({ unread: 2, items: [{ id: 'n1', kind: 'invite_request' }, { id: 'n2', kind: 'new_chat_lead' }] })),
  markNotificationRead: jest.fn(async () => undefined),
}))

const AGENTS = fixtureAgents().map(({ listings: _l, consent: _c, ...s }) => s)
const overview = (over: Partial<AdminOverview> = {}): AdminOverview => ({ ...fixtureOverview(), agents: AGENTS, ...over })

beforeEach(() => {
  Object.values(mockAdmin).forEach((m) => m.mockReset())
  mockCreate.mockReset()
  mockAdmin.overview.mockResolvedValue(overview())
})

describe('Admin home', () => {
  it('no longer clears the "new request to join" alerts (the requests live under Agents now)', async () => {
    const { getNotifications } = jest.requireMock('@/lib/app/whatsapp') as { getNotifications: jest.Mock }
    getNotifications.mockClear()
    render(<AdminPage />)
    await screen.findByTestId('admin-screen')
    expect(getNotifications).not.toHaveBeenCalled()
  })
  it('shows the sections in order: Add agent, Today, Agents, Site, Health, Controls', async () => {
    render(<AdminPage />)
    await screen.findByTestId('admin-screen')
    const ids = Array.from(document.querySelectorAll('[data-testid^=admin-]')).map((e) => e.getAttribute('data-testid'))
    expect(ids.filter((x) => ['admin-add-agent', 'admin-today', 'admin-needs', 'admin-agents', 'admin-site', 'admin-health', 'admin-controls'].includes(x as string)))
      .toEqual(['admin-add-agent', 'admin-today', 'admin-agents', 'admin-site', 'admin-health', 'admin-controls'])
  })

  it('count tiles show today and the week, and link to the right screens', async () => {
    render(<AdminPage />)
    const leads = await screen.findByTestId('tile-leads')
    expect(leads).toHaveAttribute('href', '/studio/leads')
    expect(within(leads).getByText('3')).toBeInTheDocument()
    expect(within(leads).getByText(/15 in 7 days/)).toBeInTheDocument()
    expect(screen.getByTestId('tile-interest')).toHaveAttribute('href', '/studio/results')
    expect(screen.getByTestId('tile-posts')).toHaveAttribute('href', '/studio/content')
    expect(within(screen.getByTestId('tile-posts')).getByText('2')).toBeInTheDocument()
    expect(screen.getByTestId('tile-news')).toHaveAttribute('href', '/studio/newsroom')
  })

  it('leaves what waits to Home and the Newsroom, and says the agents and the site in a line each', async () => {
    render(<AdminPage />)
    const agents = await screen.findByTestId('admin-agents-link')
    expect(agents).toHaveAttribute('href', '/studio/agents')
    expect(agents).toHaveTextContent('3 agents · 3 still setting up · 2 asked to join')
    expect(screen.getByTestId('admin-site-link')).toHaveAttribute('href', '/studio/site')
    expect(screen.queryByTestId('needs-posts')).toBeNull()
    expect(screen.queryByTestId('admin-agent-row')).toBeNull()
    expect(screen.queryByText(/Hot projects banner$/)).toBeNull()
  })

  it('says when there are no agents yet', async () => {
    mockAdmin.overview.mockResolvedValue(overview({ agents: [], invite_requests: [] }))
    render(<AdminPage />)
    expect(await screen.findByTestId('admin-agents-link')).toHaveTextContent(/^No agents yet›$/)
  })

  it('health rows are green, amber or red with the fix text', async () => {
    render(<AdminPage />)
    const rows = await screen.findAllByTestId('health-row')
    // problems first, red before amber; the fine ones folded by group (owner review, 18 Dec 2026)
    expect(rows.map((r) => r.textContent?.split(' ')[0])).toEqual(['Instagram', 'WhatsApp', 'News', 'Facebook', 'AI', 'Comments', 'Posting'])
    const ig = rows[0]
    expect(ig).toHaveAttribute('data-status', 'bad')
    expect(ig).toHaveTextContent('Fix: Run deploy/gcp/meta_connect.ps1')
    expect(rows[3]).toHaveAttribute('data-status', 'ok')
    expect(rows[3]).not.toHaveTextContent('Fix:')
    expect(screen.getByTestId('health-group-services')).toHaveTextContent('Outside services: 2 of 3 fine')
    expect(screen.getByTestId('health-group-buyers')).toHaveTextContent('Buyers: 1 of 2 fine')
    expect(screen.getByTestId('health-verdict')).toHaveTextContent('Nothing is down for buyersStopped behind it: Instagram')
  })

  it('says first whether anything is down for buyers', async () => {
    const health = fixtureOverview().health.map((h) => (h.key === 'whatsapp' ? { ...h, status: 'bad' as const, text: '3 buyer message(s) not answered' } : h))
    mockAdmin.overview.mockResolvedValue(overview({ health }))
    render(<AdminPage />)
    expect(await screen.findByTestId('health-verdict')).toHaveTextContent('Down: WhatsApp')
    expect(screen.getAllByTestId('health-row')[0]).toHaveTextContent('3 buyer message(s) not answered')
  })

  it('shows a cause with what it stops, and what waits for it after, without a fix of its own', async () => {
    mockAdmin.overview.mockResolvedValue(overview({ health: [
      { key: 'from_above', label: 'Site from above', status: 'bad', text: 'No words', fix: 'Do this', group: 'facts', level: 'degraded', waits_for: ['Gemini'] },
      { key: 'gemini', label: 'Gemini', status: 'bad', text: 'Not answering', fix: 'Check the cap', group: 'services', level: 'degraded', stops: ['Site from above'], fine_30d: 82 },
      { key: 'radar', label: 'Radar', status: 'ok', text: 'Switched off on the server', fix: '', group: 'content', level: 'degraded', off: true },
    ] }))
    render(<AdminPage />)
    const rows = await screen.findAllByTestId('health-row')
    expect(rows[0]).toHaveTextContent('Also stopped by it: Site from above')
    expect(rows[0]).toHaveTextContent('Fine in 82% of the last 30 days')
    expect(rows[1]).toHaveTextContent('Waiting for Gemini: fix that first')
    expect(rows[1]).not.toHaveTextContent('Do this')
    expect(screen.getByTestId('health-verdict')).toHaveTextContent('Stopped behind it: Gemini')
    expect(screen.getByTestId('health-verdict')).not.toHaveTextContent('Site from above')
    expect(screen.getByTestId('health-group-content')).toHaveTextContent('0 of 0 fine, 1 off')
  })

  it('says nothing is down when everything is fine', async () => {
    mockAdmin.overview.mockResolvedValue(overview({ health: fixtureOverview().health.map((h) => ({ ...h, status: 'ok' as const })) }))
    render(<AdminPage />)
    expect(await screen.findByTestId('health-verdict')).toHaveTextContent('Nothing is downThe site')
  })

  it('pause switches ask for confirmation before changing anything', async () => {
    mockAdmin.setControls.mockResolvedValue({ ...fixtureOverview().controls, posting_paused: true, updated_at: '2026-10-02T06:00:00Z' })
    render(<AdminPage />)
    const sw = await screen.findByRole('switch', { name: 'Pause posting' })
    expect(sw).toHaveAttribute('aria-checked', 'false')
    fireEvent.click(sw)
    expect(screen.getByTestId('control-confirm')).toHaveTextContent('Scheduled Facebook and Instagram posts stop')
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(mockAdmin.setControls).not.toHaveBeenCalled()
    fireEvent.click(sw)
    mockAdmin.overview.mockResolvedValue(overview({ controls: { ...fixtureOverview().controls, posting_paused: true } }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, pause posting' }))
    await waitFor(() => expect(mockAdmin.setControls).toHaveBeenCalledWith({ posting_paused: true }))
    await waitFor(() => expect(screen.getByRole('switch', { name: 'Pause posting' })).toHaveAttribute('aria-checked', 'true'))
  })

  it('a paused switch offers to resume', async () => {
    mockAdmin.overview.mockResolvedValue(overview({ controls: { ...fixtureOverview().controls, news_paused: true } }))
    render(<AdminPage />)
    fireEvent.click(await screen.findByRole('switch', { name: 'Pause news' }))
    expect(screen.getByRole('button', { name: 'Yes, resume news' })).toBeInTheDocument()
  })

  it('the AI replies switch is off until turned on', async () => {
    mockAdmin.setControls.mockResolvedValue({ ...fixtureOverview().controls, whatsapp_ai_on: true })
    render(<AdminPage />)
    const sw = await screen.findByRole('switch', { name: 'AI writes WhatsApp replies' })
    expect(sw).toHaveAttribute('aria-checked', 'false')
    fireEvent.click(sw)
    fireEvent.click(screen.getByRole('button', { name: 'Yes, turn it on' }))
    await waitFor(() => expect(mockAdmin.setControls).toHaveBeenCalledWith({ whatsapp_ai_on: true }))
  })

  it('Add agent opens the existing sheet', async () => {
    render(<AdminPage />)
    fireEvent.click(await screen.findByTestId('admin-add-agent'))
    expect(screen.getByRole('dialog', { name: 'Add agent' })).toBeInTheDocument()
    expect(screen.getByLabelText('His mobile number')).toBeInTheDocument()
  })

  it('shows the server message to anyone who is not the owner', async () => {
    mockAdmin.overview.mockRejectedValue(new Error('Only the Avasetu owner can open Admin'))
    render(<AdminPage />)
    expect(await screen.findByText('Only the Avasetu owner can open Admin')).toBeInTheDocument()
  })
})

describe('Map pins to check', () => {
  const PIN: MapPinWaiting = {
    regno: 'PR1', project: 'Majestique Tower East Phase-8', registered_name: 'Majestique Tower East Phase-8', promoter: 'Sharad Shree',
    area: 'Upper Kharadi', slug: 'majestique-tower-east-phase-8', sold_as: 'Majestique Towers East', google_name: 'Majestique Towers',
    address: 'Upper Kharadi Main Rd, Vitthal Nagar', lat: 18.55882, lon: 73.95986, why: 'shares majestique',
    maps_url: 'https://www.google.com/maps/search/?api=1&query=18.55882,73.95986',
  }

  it('shows the place Google gave with a link to check it, and Yes or No clears it from the list', async () => {
    mockAdmin.mapPins.mockResolvedValue([PIN, { ...PIN, regno: 'PR2', project: 'Pristine O2 World' }])
    mockAdmin.decideMapPin.mockResolvedValue([{ ...PIN, regno: 'PR2', project: 'Pristine O2 World' }])
    render(<MapPinsReview />)
    const first = (await screen.findAllByTestId('map-pin'))[0]
    expect(first.textContent).toContain('Majestique Towers')
    expect(first.textContent).toContain('Searched as “Majestique Towers East”')
    expect(within(first).getByRole('link', { name: 'See it on Google Maps' })).toHaveAttribute('href', PIN.maps_url)
    fireEvent.click(within(first).getByTestId('map-pin-yes'))
    await waitFor(() => expect(screen.getAllByTestId('map-pin')).toHaveLength(1))
    expect(mockAdmin.decideMapPin).toHaveBeenCalledWith('PR1', true)
  })

  it('says so when nothing waits', async () => {
    mockAdmin.mapPins.mockResolvedValue([])
    render(<MapPinsReview />)
    expect(await screen.findByTestId('map-pins-empty')).toHaveTextContent('Nothing to check.')
  })
})

describe('admin client and fixtures', () => {
  it('calls the /admin endpoints with the token', async () => {
    const calls: Array<[string, RequestInit]> = []
    const fetchImpl = jest.fn(async (url: string, init: RequestInit) => {
      calls.push([url, init])
      return { ok: true, status: 200, text: async () => (url.endsWith('/invite-requests') || url.includes('/map-pins') ? '{"items":[]}' : '{}') } as Response
    }) as unknown as typeof fetch
    const api = createAdminApi({ getToken: () => 'T', baseUrl: 'https://b', fetchImpl })
    await api.overview()
    await api.setControls({ comments_paused: true })
    await api.inviteRequests()
    await api.invite('r 1')
    await api.dismiss('r1')
    await api.mapPins()
    await api.decideMapPin('PR1', false)
    expect(calls.map(([u, i]) => `${i.method} ${u}`)).toEqual([
      'GET https://b/api/v1/admin/overview', 'POST https://b/api/v1/admin/controls', 'GET https://b/api/v1/admin/invite-requests',
      'POST https://b/api/v1/admin/invite-requests/r%201/invite', 'POST https://b/api/v1/admin/invite-requests/r1/dismiss',
      'GET https://b/api/v1/admin/map-pins', 'POST https://b/api/v1/admin/map-pins/PR1',
    ])
    expect(calls[6][1].body).toBe('{"approve":false}')
    expect(calls[1][1].body).toBe('{"comments_paused":true}')
    expect((calls[0][1].headers as Record<string, string>).Authorization).toBe('Bearer T')
  })

  it('unwraps server errors', async () => {
    const fetchImpl = (async () => ({ ok: false, status: 403, text: async () => '{"error":{"message":"Only the Avasetu owner can open Admin"}}' })) as unknown as typeof fetch
    await expect(createAdminApi({ getToken: () => null, baseUrl: 'https://b', fetchImpl }).overview()).rejects.toThrow(ApiError)
  })

  it('fixture invite removes the request and adds the agent; pausing marks health', async () => {
    const api = createFixtureAdminApi()
    const before = await api.overview()
    const r = await api.invite(before.invite_requests[0].id)
    expect(r.code).toHaveLength(6)
    const after = await api.overview()
    expect(after.invite_requests).toHaveLength(1)
    expect(after.agents[0].name).toBe('Vikram Joshi')
    await api.setControls({ posting_paused: true })
    const o = await api.overview()
    expect(o.controls.posting_paused).toBe(true)
    expect(o.health.find((h) => h.key === 'posting')?.text).toBe('Paused by you')
    await expect(api.dismiss('nope')).rejects.toThrow('Invite request not found')
  })

  it('setupHints turns the checklist into short plain hints', () => {
    expect(setupHints(fixtureAgents()[2], 2)).toEqual(['add logo', 'add banner'])
    expect(setupHints({ checklist: [] })).toEqual([])
  })
})
