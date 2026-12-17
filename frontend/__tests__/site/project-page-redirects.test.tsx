import React from 'react'

const mockCatalog = jest.fn()
const mockCatalogProject = jest.fn()
const mockRegister = jest.fn()
const mockOfListing = jest.fn()
jest.mock('@/lib/site/api', () => ({
  getCatalog: () => mockCatalog(),
  getCatalogProject: (s: string) => mockCatalogProject(s),
  getPropertyFacts: async () => null,
}))
jest.mock('@/lib/site/register', () => ({
  getRegisterProject: (s: string) => mockRegister(s), getRegisterPlaces: async () => [], longDay: () => '',
  registerOfListing: (p: unknown) => mockOfListing(p), listingOfRegister: async () => null,
}))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('@/components/site/RegisterProjectPage', () => ({ __esModule: true, default: () => <p>register page</p> }))
jest.mock('next/navigation', () => ({
  notFound: () => { throw new Error('NOT_FOUND') },
  permanentRedirect: (u: string) => { throw new Error('REDIRECT ' + u) },
}))

import SharedProjectPage from '@/app/projects/[slug]/page'

// the register answers a tower's or an old address with the project's page, whose own address differs
const CAMELOT = { slug: 'kharadi-new-project-tower-1-wagholi', path: '/pune/kharadi/kharadi-new-project-tower-1-wagholi', regno: 'PR1',
  name: 'Kharadi New Project - Tower 1', area: null, paragraph: 'x', indexable: true, towers: [{ regno: 'PR5' }] }
const page = (slug: string) => SharedProjectPage({ params: Promise.resolve({ slug }) })

beforeEach(() => {
  mockCatalog.mockResolvedValue([])
  mockCatalogProject.mockResolvedValue(null)
  mockOfListing.mockResolvedValue(null)
  mockRegister.mockResolvedValue(CAMELOT)
})

describe('a project reached by an old or a tower address (docs/plan/one-project-one-page.md 1d)', () => {
  it("goes straight to the project's one page in one redirect, whether or not an agent lists it", async () => {
    await expect(page('kharadi-new-project-tower-5-wagholi')).rejects.toThrow('REDIRECT /pune/kharadi/kharadi-new-project-tower-1-wagholi')
    mockCatalog.mockResolvedValue([{ slug: 'lodha-camelot', rera_no: 'PR5', agents: [{ slug: 'house-deal' }] }])
    await expect(page('kharadi-new-project-tower-5-wagholi')).rejects.toThrow('REDIRECT /pune/kharadi/kharadi-new-project-tower-1-wagholi')
  })

  it('draws the page at its own address, with no redirect', async () => {
    await expect(page('kharadi-new-project-tower-1-wagholi')).resolves.toBeTruthy()
  })
})

describe("an agent-listed project's catalog address (1e)", () => {
  it("answers 308 to the register page's final address, so the two addresses never name each other", async () => {
    mockCatalogProject.mockResolvedValue({ slug: 'lodha-camelot', rera_no: 'PR1', agents: [{ slug: 'house-deal' }] })
    mockOfListing.mockResolvedValue(CAMELOT)
    await expect(page('lodha-camelot')).rejects.toThrow('REDIRECT /pune/kharadi/kharadi-new-project-tower-1-wagholi')
  })
})

describe('a retired catalog slug', () => {
  it('goes to the one page that replaced it, never to another /projects/ address', async () => {
    await expect(page('goyal-my-home')).rejects.toThrow('REDIRECT /pune/upper-kharadi/my-home-upper-kharadi')
  })
})
