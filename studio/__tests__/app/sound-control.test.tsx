/** The sound switch (owner's review, 18 Dec 2026: a sound rang with no way to stop it and no word of why). */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import {
  alertHref, lastRang, OFF_FOREVER, offText, pickSound, rangFor, setSoundsOff, soundsOffUntil,
} from '@/lib/app/alertSound'
import { SoundButton, SoundPanel, SoundToast } from '@/components/app/SoundControl'

jest.mock('next/link', () => ({ __esModule: true, default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }))

const NOON_IST = new Date('2026-12-18T06:30:00Z')

beforeEach(() => window.localStorage.clear())

describe('the rules', () => {
  it('turning sounds off silences escalations too, until the time is up', () => {
    const inAnHour = NOON_IST.getTime() + 3_600_000
    expect(pickSound(['lead_overdue'], [], NOON_IST, inAnHour)).toBeNull()
    expect(pickSound(['hot_lead'], [], NOON_IST, OFF_FOREVER)).toBeNull()
    expect(pickSound(['lead_overdue'], [], new Date(inAnHour + 1), inAnHour)).toBe('escalation')
    expect(pickSound(['lead_overdue'], [], NOON_IST, 0)).toBe('escalation')
  })

  it('says how long sounds stay off', () => {
    expect(offText(0, NOON_IST)).toBeNull()
    expect(offText(NOON_IST.getTime() + 42 * 60_000, NOON_IST)).toBe('Sounds off for 42 min')
    expect(offText(NOON_IST.getTime() + 90 * 60_000, NOON_IST)).toBe('Sounds off for 1 h 30 min')
    expect(offText(OFF_FOREVER, NOON_IST)).toBe('Sounds off')
  })

  it('names the alert that made the sound and where it leads', () => {
    const items = [
      { kind: 'whatsapp_reply', summary: 'Ravi wrote on WhatsApp', ref: { conversation_id: 'c1' } },
      { kind: 'lead_overdue', summary: 'Asha has waited 2 days for a call', ref: { lead_id: 'L 9' } },
    ]
    expect(rangFor(items, 'escalation')?.summary).toBe('Asha has waited 2 days for a call')
    expect(rangFor(items, 'hot')).toBeNull()
    expect(alertHref({ lead_id: 'L 9' })).toBe('/studio/leads/L%209')
    expect(alertHref({ conversation_id: 'c1' })).toBe('/studio/inbox')
    expect(alertHref({})).toBeNull()
  })

  it('keeps the off switch on this device', () => {
    setSoundsOff(OFF_FOREVER)
    expect(soundsOffUntil()).toBe(OFF_FOREVER)
    setSoundsOff(0)
    expect(soundsOffUntil()).toBe(0)
  })
})

describe('the controls', () => {
  const last = { at: new Date().toISOString(), sound: 'escalation' as const, summary: 'Asha has waited 2 days for a call', href: '/studio/leads/L9' }

  it('the toast says what rang, links to it, and turns sounds off for an hour', () => {
    const onClose = jest.fn()
    render(<SoundToast last={last} onClose={onClose} />)
    expect(screen.getByTestId('sound-toast')).toHaveTextContent('That sound was a reminder or an overdue lead.')
    expect(screen.getByRole('link', { name: 'Asha has waited 2 days for a call' })).toHaveAttribute('href', '/studio/leads/L9')
    const before = Date.now()
    fireEvent.click(screen.getByRole('button', { name: 'Sounds off for 1 hour' }))
    expect(soundsOffUntil()).toBeGreaterThanOrEqual(before + 3_600_000)
    expect(onClose).toHaveBeenCalled()
  })

  it('the button shows when sounds are off and opens the settings, which turn them back on', async () => {
    render(<SoundButton />)
    expect(screen.getByRole('button', { name: /Sounds on/ })).toBeInTheDocument()
    act(() => { setSoundsOff(OFF_FOREVER) })
    await waitFor(() => expect(screen.getByRole('button', { name: /Sounds off/ })).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: /Sounds off/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Turn sounds on' }))
    expect(soundsOffUntil()).toBe(0)
    await waitFor(() => expect(screen.getAllByText(/Sounds on/).length).toBeGreaterThan(0))
  })

  it('the settings show what rang last', () => {
    window.localStorage.setItem('studio_last_sound', JSON.stringify(last))
    expect(lastRang()?.summary).toBe(last.summary)
    render(<SoundPanel />)
    expect(screen.getByTestId('sound-last')).toHaveTextContent('a reminder or an overdue lead')
    fireEvent.click(screen.getByRole('button', { name: 'Off for 1 hour' }))
    expect(screen.getByText(/Sounds off for (59|60) min|Sounds off for 1 h 0 min/)).toBeInTheDocument()
  })
})
