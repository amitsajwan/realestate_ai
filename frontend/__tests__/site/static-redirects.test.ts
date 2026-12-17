// One redirect to a final address (docs/plan/one-project-one-page.md 1d): a fixed redirect never lands on an address that
// answers 308 again, so an old project link costs Google one hop, not two.
import { RETIRED } from '@/lib/site/retired'
// eslint-disable-next-line @typescript-eslint/no-require-imports
const nextConfig = require('../../next.config.js')

type Redirect = { source: string; destination: string }

test('no fixed redirect in next.config sends a project to a /projects/ address, which would answer 308 again', async () => {
  const redirects: Redirect[] = await nextConfig.redirects()
  const projects = redirects.filter((r) => r.destination.startsWith('/projects/') && !r.destination.startsWith('/projects/upcoming/'))
  expect(projects).toEqual([])
})

test('every retired catalog slug goes to a /pune/ address', () => {
  for (const [slug, to] of Object.entries(RETIRED)) {
    expect([slug, to.startsWith('/pune/')]).toEqual([slug, true])
  }
})
