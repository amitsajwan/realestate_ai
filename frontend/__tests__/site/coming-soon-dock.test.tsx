import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import ComingSoonDock, { FOLD_MS, SHOW_AFTER_MS, STILL_TURN_MS, TURN_MS } from '@/components/site/ComingSoonDock'
import type { UpcomingBrief } from '@/lib/site/hubs'

const u = (slug: string): UpcomingBrief => ({ slug, name: slug, builder: 'A builder', logo: '', area: 'wagholi', area_name: 'Wagholi', area_slug: 'wagholi', note: '2 & 3 BHK · coming soon' })
const ITEMS = [u('one'), u('two'), u('three')]
const NOW = new Date('2026-11-02T10:00:00Z').getTime()

const pass = (ms: number) => act(() => { jest.advanceTimersByTime(ms) })
const scrollTo = (y: number) => act(() => { Object.defineProperty(window, 'scrollY', { configurable: true, value: y }); window.dispatchEvent(new Event('scroll')) })
/** past the first screen and the moment: where the card shows */
const arrive = () => { scrollTo(window.innerHeight); pass(SHOW_AFTER_MS) }
const link = () => screen.getByTestId('coming-soon-link').getAttribute('href')

describe('coming-soon corner card', () => {
  beforeEach(() => { jest.useFakeTimers({ now: NOW }); window.localStorage.clear() })
  // the test setup may define matchMedia as a property that cannot be deleted: put the original back
  const original = window.matchMedia
  afterEach(() => { jest.useRealTimers(); window.matchMedia = original; Object.defineProperty(window, 'scrollY', { configurable: true, value: 0 }) })

  it('slides in after a moment, says not registered, and takes its turns', () => {
    render(<ComingSoonDock items={ITEMS} />)
    expect(screen.queryByTestId('coming-soon-dock')).toBeNull()
    arrive()
    expect(screen.getByTestId('coming-soon-dock')).toHaveTextContent('Not yet MahaRERA registered')
    expect(link()).toBe('/projects/upcoming/one#enquire')
    pass(TURN_MS)
    expect(link()).toBe('/projects/upcoming/two#enquire')
    pass(TURN_MS * 2)
    expect(link()).toBe('/projects/upcoming/one#enquire')
  })

  it('stops turning while the pointer is on it', () => {
    render(<ComingSoonDock items={ITEMS} />)
    arrive()
    fireEvent.mouseEnter(screen.getByTestId('coming-soon-dock'))
    pass(TURN_MS * 3)
    expect(link()).toBe('/projects/upcoming/one#enquire')
  })

  it('still turns, more slowly, when animations are turned off', () => {
    window.matchMedia = jest.fn(() => ({ matches: true })) as unknown as typeof window.matchMedia
    render(<ComingSoonDock items={ITEMS} />)
    arrive()
    pass(TURN_MS)
    expect(link()).toBe('/projects/upcoming/one#enquire')
    pass(STILL_TURN_MS - TURN_MS)
    expect(link()).toBe('/projects/upcoming/two#enquire')
  })

  it('keeps turning after a tap on a phone', () => {
    render(<ComingSoonDock items={ITEMS} />)
    arrive()
    const dock = screen.getByTestId('coming-soon-dock')
    fireEvent.touchStart(dock)
    fireEvent.mouseEnter(dock)
    pass(TURN_MS)
    expect(link()).toBe('/projects/upcoming/two#enquire')
  })

  it('leaves while someone types in a form, and comes back after', () => {
    render(<><input aria-label="Name" /><ComingSoonDock items={ITEMS} /></>)
    arrive()
    fireEvent.focusIn(screen.getByLabelText('Name'))
    expect(screen.queryByTestId('coming-soon-dock')).toBeNull()
    fireEvent.focusOut(screen.getByLabelText('Name'))
    expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
  })

  it('steps aside while the satellite pictures are on screen, and comes back after', () => {
    let seen: (entries: Array<{ isIntersecting: boolean; target: Element }>) => void = () => {}
    const before = (window as unknown as { IntersectionObserver?: unknown }).IntersectionObserver
    ;(window as unknown as { IntersectionObserver: unknown }).IntersectionObserver = class {
      constructor(cb: typeof seen) { seen = cb }
      observe() {}
      unobserve() {}   // Next's <Link> keeps the observer it was first given
      disconnect() {}
      takeRecords() { return [] }
    }
    try {
      render(<><div data-dock-clear="" data-testid="viewer" /><ComingSoonDock items={ITEMS} /></>)
      arrive()
      expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
      act(() => seen([{ isIntersecting: true, target: screen.getByTestId('viewer') }]))
      expect(screen.queryByTestId('coming-soon-dock')).toBeNull()
      act(() => seen([{ isIntersecting: false, target: screen.getByTestId('viewer') }]))
      expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
    } finally {
      ;(window as unknown as { IntersectionObserver?: unknown }).IntersectionObserver = before
    }
  })

  it('folds to a tab that stays for a day, and the tab opens it again', () => {
    const first = render(<ComingSoonDock items={ITEMS} />)
    arrive()
    fireEvent.click(screen.getByTestId('coming-soon-fold'))
    expect(screen.getByTestId('coming-soon-tab')).toHaveTextContent('3 launching soon')
    first.unmount()

    const later = render(<ComingSoonDock items={ITEMS} />)
    arrive()
    expect(screen.getByTestId('coming-soon-tab')).toBeInTheDocument()
    later.unmount()

    jest.setSystemTime(NOW + FOLD_MS + SHOW_AFTER_MS * 2)
    const nextDay = render(<ComingSoonDock items={ITEMS} />)
    arrive()
    expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('coming-soon-fold'))
    fireEvent.click(screen.getByTestId('coming-soon-tab'))
    expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
    nextDay.unmount()
  })

  it('waits for a scroll past the first screen on every screen, so it never covers the page a visitor lands on', () => {
    render(<ComingSoonDock items={ITEMS} />)
    pass(SHOW_AFTER_MS * 4)
    expect(screen.queryByTestId('coming-soon-dock')).toBeNull()
    scrollTo(100)
    expect(screen.queryByTestId('coming-soon-dock')).toBeNull()
    scrollTo(window.innerHeight)
    expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
  })

  it('shows after the moment on a page opened already scrolled down', () => {
    Object.defineProperty(window, 'scrollY', { configurable: true, value: window.innerHeight * 2 })
    render(<ComingSoonDock items={ITEMS} />)
    pass(SHOW_AFTER_MS)
    expect(screen.getByTestId('coming-soon-dock')).toBeInTheDocument()
  })

  it('shows nothing when no project is coming', () => {
    const { container } = render(<ComingSoonDock items={[]} />)
    pass(SHOW_AFTER_MS)
    expect(container).toBeEmptyDOMElement()
  })
})
