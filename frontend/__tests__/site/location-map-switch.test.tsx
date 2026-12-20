import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import LocationMapSwitch from '@/components/site/LocationMapSwitch'

const PROPS = { lat: 18.5553, lon: 73.9375, shown: 'Lodha Giardino', osmSrc: 'https://www.openstreetmap.org/export/embed.html?bbox=73.9275,18.5453,73.9475,18.5653&layer=mapnik&marker=18.5553,73.9375', osmLink: 'https://www.openstreetmap.org/?mlat=18.5553&mlon=73.9375#map=15/18.5553/73.9375' }

/** The map is a picture until it is tapped (step 3 of the phone page): the tests below look at the map after the tap. */
const show = () => { render(<LocationMapSwitch {...PROPS} />); fireEvent.click(screen.getByTestId('map-tap')) }

describe('before the tap', () => {
  beforeEach(() => { process.env.NEXT_PUBLIC_MAPS_EMBED_KEY = 'test-key' })
  afterEach(() => { delete process.env.NEXT_PUBLIC_MAPS_EMBED_KEY })

  test('shows the picture and the words, with no frame and no tab switch', () => {
    const { container } = render(<LocationMapSwitch {...PROPS} picture={{ url: '/maps/pin.png', width: 640, height: 360 }} />)
    expect(screen.getByRole('button', { name: /Tap to open the map/ })).toBeInTheDocument()
    expect(container.querySelector('img')?.getAttribute('src')).toBe('/maps/pin.png')
    expect(container.querySelector('iframe')).toBeNull()
    expect(screen.queryByTestId('map-type-switch')).toBeNull()
  })

  test('works with no picture too', () => {
    const { container } = render(<LocationMapSwitch {...PROPS} />)
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByTestId('map-tap')).toBeInTheDocument()
  })

  test('a tap creates the frame', () => {
    const { container } = render(<LocationMapSwitch {...PROPS} />)
    fireEvent.click(screen.getByTestId('map-tap'))
    expect(container.querySelectorAll('iframe')).toHaveLength(1)
    expect(screen.queryByTestId('map-tap')).toBeNull()
  })
})

describe('no Maps Embed key', () => {
  beforeEach(() => { delete process.env.NEXT_PUBLIC_MAPS_EMBED_KEY })

  test('renders the OSM iframe with no tab switch', () => {
    show()
    expect(screen.queryByTestId('map-type-switch')).toBeNull()
    expect(screen.getByTitle('Map around Lodha Giardino')).toBeInTheDocument()
  })

  test('no satellite frame is in the DOM', () => {
    show()
    expect(screen.queryByTestId('satellite-frame')).toBeNull()
  })
})

describe('with Maps Embed key', () => {
  beforeEach(() => { process.env.NEXT_PUBLIC_MAPS_EMBED_KEY = 'test-key' })
  afterEach(() => { delete process.env.NEXT_PUBLIC_MAPS_EMBED_KEY })

  test('Map and Satellite tabs are shown', () => {
    show()
    expect(screen.getByRole('button', { name: 'Map' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Satellite' })).toBeInTheDocument()
  })

  test('Map tab is pressed by default; OSM iframe visible; no satellite frame yet', () => {
    show()
    expect(screen.getByRole('button', { name: 'Map' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Satellite' })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByTitle('Map around Lodha Giardino')).not.toHaveClass('hidden')
    expect(screen.queryByTestId('satellite-frame')).toBeNull()
  })

  test('tapping Satellite creates the satellite iframe with the right src', () => {
    show()
    fireEvent.click(screen.getByRole('button', { name: 'Satellite' }))
    const frame = screen.getByTestId('satellite-frame') as HTMLIFrameElement
    expect(frame.src).toContain('key=test-key')
    expect(frame.src).toContain(`center=${PROPS.lat},${PROPS.lon}`)
    expect(frame.src).toContain('maptype=satellite')
  })

  test('tapping Satellite hides the OSM iframe and shows the age note', () => {
    show()
    fireEvent.click(screen.getByRole('button', { name: 'Satellite' }))
    expect(screen.getByTitle('Map around Lodha Giardino')).toHaveClass('hidden')
    expect(screen.getByTestId('satellite-note')).toBeInTheDocument()
  })

  test('tapping Map again hides the satellite iframe and removes the note', () => {
    show()
    fireEvent.click(screen.getByRole('button', { name: 'Satellite' }))
    fireEvent.click(screen.getByRole('button', { name: 'Map' }))
    expect(screen.getByTestId('satellite-frame')).toHaveClass('hidden')
    expect(screen.queryByTestId('satellite-note')).toBeNull()
    expect(screen.getByTitle('Map around Lodha Giardino')).not.toHaveClass('hidden')
  })

  test('switching back to Map does not destroy and re-create the satellite iframe (lazy stays loaded)', () => {
    show()
    fireEvent.click(screen.getByRole('button', { name: 'Satellite' }))
    fireEvent.click(screen.getByRole('button', { name: 'Map' }))
    // satellite frame is still in the DOM (just hidden), so a second switch back does not re-fetch
    expect(screen.queryByTestId('satellite-frame')).toBeInTheDocument()
  })
})
