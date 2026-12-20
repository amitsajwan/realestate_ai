import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => null }))

const pic = (n: number, small = true) => ({
  url: `/uploads/project_media/x/${String(n).repeat(16)}.webp`, ...(small ? { small_url: `/uploads/project_media/x/${String(n).repeat(16)}-small.webp` } : {}),
  width: 1600, height: 1000, alt: `Tower ${n}`, site: 'b.example', page_url: 'https://b.example/p', source: 'builder' as const,
})
const P = {
  slug: 'pristine-o2-world-kharadi', name: 'Pristine O2 World', regno: 'P52100099999', promoter: 'Pristine', pincode: '411014',
  area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, completion_now: '2029-10-30', completion_at_registration: '2028-12-31',
  units_total: 416, units_booked: 244, details_read_at: '2026-10-03', listed_or_updated: '2026-09-28',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/99999', paragraph: 'Pristine O2 World, Kharadi.',
  indexable: true, same_area: [], source: 'MahaRERA public records',
  profile: { read_at: null, highlights: [], plans: [], photos: [pic(1), pic(2), pic(3)] },
} as unknown as RegisterProject

describe('project page photos in two sizes', () => {
  it('sends a phone the small hero, still first in line, with its size', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    const hero = screen.getByTestId('hero-photo').querySelector('img')!
    expect(hero).toHaveAttribute('src', '/uploads/project_media/x/' + '1'.repeat(16) + '-small.webp')
    expect(hero.getAttribute('srcset')).toBe(`/uploads/project_media/x/${'1'.repeat(16)}-small.webp 640w, /uploads/project_media/x/${'1'.repeat(16)}.webp 1600w`)
    expect(hero).toHaveAttribute('width', '1600')
    expect(hero).toHaveAttribute('height', '1000')
    expect(hero).toHaveAttribute('fetchpriority', 'high')
    expect(hero).toHaveAttribute('loading', 'eager')
  })

  it('makes the other photos lazy and small, each with width and height', () => {
    const { container } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    const gallery = Array.from(container.querySelectorAll('#project-photos img'))
    expect(gallery.length).toBeGreaterThan(0)
    for (const img of gallery) {
      expect(img.getAttribute('srcset')).toMatch(/-small\.webp 640w, .+\.webp 1600w/)
      expect(img).toHaveAttribute('width')
      expect(img).toHaveAttribute('height')
    }
    expect(gallery.every((img, i) => i === 0 || img.getAttribute('loading') === 'lazy')).toBe(true)
  })

  it('serves the full file as it did when a picture has no small copy yet', () => {
    const old = { ...P, profile: { ...P.profile!, photos: [pic(1, false), pic(2, false)] } } as RegisterProject
    render(<RegisterProjectPage p={old} siteUrl="https://avasetu.in" facts={null} />)
    const hero = screen.getByTestId('hero-photo').querySelector('img')!
    expect(hero.getAttribute('src')).toMatch(/1{16}\.webp$/)
    expect(hero).not.toHaveAttribute('srcset')
  })
})
