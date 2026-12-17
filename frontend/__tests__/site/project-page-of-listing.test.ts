import { getCatalog } from '@/lib/site/api'
import { projectPageOfListing } from '@/lib/site/register'

jest.mock('@/lib/site/api', () => ({ ...jest.requireActual('@/lib/site/api'), getCatalog: jest.fn() }))

const PAGE = '/pune/kharadi/kharadi-new-project-tower-1'
const page = (over: object) => ({ slug: 'kharadi-new-project-tower-1', path: PAGE, regno: 'PR1260002501386', indexable: true, towers: [], ...over })

function register(p: object) {
  global.fetch = jest.fn(async (url: string) => {
    const body = String(url).includes('/by-regno/') ? { slug: 'kharadi-new-project-tower-1' } : p
    return { ok: true, status: 200, json: async () => body, text: async () => JSON.stringify(body) }
  }) as never
}

// one project, one address (docs/plan/one-project-one-page.md 1e): a listing names the register page's final address, which is
// where the old catalog address answers 308 too; never a slug or a /projects/ address that redirects
test('a listing names its project page at its final address, also when an agent lists it in the catalog', async () => {
  register(page({}))
  jest.mocked(getCatalog).mockResolvedValue([{ slug: 'lodha-camelot', rera_no: 'PR1260002501386', agents: [{ slug: 'house-deal' }] }] as never)
  expect(await projectPageOfListing('PR1260002501386')).toBe(PAGE)
})

test('a thin page out of search is still named when an agent lists any tower of the project', async () => {
  register(page({ indexable: false, towers: [{ regno: 'P52100000002' }] }))
  jest.mocked(getCatalog).mockResolvedValue([{ slug: 'lodha-camelot', rera_no: 'P52100000002', agents: [{ slug: 'house-deal' }] }] as never)
  expect(await projectPageOfListing('PR1260002501386')).toBe(PAGE)
})

test('a project nobody lists keeps its own page when in search, and one out of search names none', async () => {
  register(page({}))
  jest.mocked(getCatalog).mockResolvedValue([])
  expect(await projectPageOfListing('PR1260002501386')).toBe(PAGE)
  register(page({ indexable: false }))
  expect(await projectPageOfListing('PR1260002501386')).toBeNull()
})
