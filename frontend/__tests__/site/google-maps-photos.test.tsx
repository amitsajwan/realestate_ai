import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

// Photos from Google Maps (backend mapphotos): offered only for a project the owner turned on, never to a robot, nothing asked of
// Google before a tap, and each photo credited to its authors with its Google Maps link.
import GoogleMapsPhotos, { looksLikeRobot } from '@/components/site/GoogleMapsPhotos'

const mockFetch = jest.fn()
const PHOTO = (i: number) => ({
  image: `https://lh3.googleusercontent.com/p${i}`, width: 1200, height: 900,
  authors: [{ name: `Person ${i}`, url: `https://maps.google.com/contrib/${i}` }], maps_url: `https://www.google.com/maps/photo/${i}`,
})
const CHROME = 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36'

function answers(...bodies: unknown[]) {
  for (const b of bodies) mockFetch.mockResolvedValueOnce({ ok: true, status: 200, json: async () => b })
}

beforeEach(() => {
  mockFetch.mockReset()
  global.fetch = mockFetch as unknown as typeof fetch
  Object.defineProperty(window.navigator, 'userAgent', { value: CHROME, configurable: true })
  window.sessionStorage.clear()
})

it('knows robots and automated browsers by their user agent', () => {
  expect(looksLikeRobot('Mozilla/5.0 (compatible; Googlebot/2.1)', false)).toBe(true)
  expect(looksLikeRobot('Mozilla/5.0 HeadlessChrome/120.0', false)).toBe(true)
  expect(looksLikeRobot(CHROME, true)).toBe(true)
  expect(looksLikeRobot('', false)).toBe(true)
  expect(looksLikeRobot(CHROME, false)).toBe(false)
})

it('shows nothing for a project the owner has not turned on', async () => {
  answers({ on: false })
  const { container } = render(<GoogleMapsPhotos regnos={['P521']} name="Ganga Avanta" />)
  await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(1))
  expect(container.innerHTML).toBe('')
})

it('asks nothing at all from a robot', async () => {
  Object.defineProperty(window.navigator, 'userAgent', { value: 'Mozilla/5.0 (compatible; Googlebot/2.1)', configurable: true })
  const { container } = render(<GoogleMapsPhotos regnos={['P521']} name="Ganga Avanta" />)
  await act(async () => { await Promise.resolve() })
  expect(mockFetch).not.toHaveBeenCalled()
  expect(container.innerHTML).toBe('')
})

it('loads photos only on a tap, credits each one, and offers more until the visit has seen its share', async () => {
  answers({ on: true }, { photos: [PHOTO(0), PHOTO(1), PHOTO(2)], next: 3, left: 7 }, { photos: [PHOTO(3)], next: null, left: 0 })
  render(<GoogleMapsPhotos regnos={['P521', 'P522']} name="Ganga Avanta" />)
  const button = await screen.findByRole('button', { name: 'See photos from Google Maps' })
  expect(mockFetch).toHaveBeenCalledTimes(1)
  expect(mockFetch.mock.calls[0][0]).toContain('/api/v1/public/map-photos/shown?regno=P521&regno=P522')

  fireEvent.click(button)
  expect(await screen.findByRole('link', { name: 'Person 0' })).toHaveAttribute('href', 'https://maps.google.com/contrib/0')
  expect(screen.getAllByRole('link', { name: 'View on Google Maps' })[0]).toHaveAttribute('href', 'https://www.google.com/maps/photo/0')
  expect(screen.getByRole('heading', { name: 'Photos from Google Maps' })).toBeInTheDocument()
  const asked = String(mockFetch.mock.calls[1][0])
  expect(asked).toMatch(/session=[A-Za-z0-9]{8,}/)
  expect(asked).toContain('start=0')

  fireEvent.click(screen.getByRole('button', { name: 'More photos' }))
  await screen.findByRole('link', { name: 'Person 3' })
  expect(String(mockFetch.mock.calls[2][0])).toContain('start=3')
  expect(screen.queryByRole('button', { name: /photos/ })).toBeNull()
  expect(screen.getByText('That is all the Google Maps photos for this visit.')).toBeInTheDocument()
})

it('leaves the section out when Google gives nothing on the first tap', async () => {
  answers({ on: true }, { photos: [], next: null, left: 10 })
  const { container } = render(<GoogleMapsPhotos regnos={['P521']} name="Ganga Avanta" />)
  fireEvent.click(await screen.findByRole('button', { name: 'See photos from Google Maps' }))
  await waitFor(() => expect(container.innerHTML).toBe(''))
})
