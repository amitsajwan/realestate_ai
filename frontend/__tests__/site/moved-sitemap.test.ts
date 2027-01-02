import { MOVED_UNTIL, movedEntries } from '@/lib/site/movedSitemap'

jest.mock('@/lib/site/register', () => ({
  ...jest.requireActual('@/lib/site/register'),
  getRegisterProjects: async () => [
    { slug: 'vj-indilife-wakad', area: { slug: 'wakad' } },
    { slug: 'no-place-yet', area: null },
  ],
}))

const NOW = new Date('2027-01-02T00:00:00Z')

it('lists only old addresses that now answer elsewhere, and stops after its last day', async () => {
  global.fetch = jest.fn(async () => ({
    ok: true,
    json: async () => ({ paths: ['/projects/vj-indilife-wakad', '/projects/vj-indilife-wakad/video', '/projects/no-place-yet',
      '/projects/area/moshi/commute', '/guides/upper-kharadi', '/guides/mhada-pune-lottery', 'https://elsewhere.example/x'] }),
  })) as unknown as typeof fetch
  const got = (await movedEntries(NOW)).map((e) => new URL(e.url).pathname)
  expect(got).toEqual(['/projects/vj-indilife-wakad', '/projects/vj-indilife-wakad/video', '/projects/area/moshi/commute', '/guides/upper-kharadi'])
  expect(await movedEntries(new Date(MOVED_UNTIL))).toEqual([])
})

it('is empty when the backend cannot be read', async () => {
  global.fetch = jest.fn(async () => { throw new Error('down') }) as unknown as typeof fetch
  expect(await movedEntries(NOW)).toEqual([])
})
