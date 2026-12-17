// A sitemap lists only final addresses, each once (Google: the canonical URLs you want in results). lib/site/sitemap.finalOnly
import { finalOnly } from '@/lib/site/sitemap'

const g = (url: string) => ({ group: 'core', entry: { url } }) as never

test('drops old place addresses, addresses the site moves, and a page listed twice', () => {
  const out = finalOnly([
    g('https://avasetu.in/pune/kharadi/lodha-camelot-upper-kharadi'),
    g('https://avasetu.in/projects/area/kharadi/2-bhk'),
    g('https://avasetu.in/projects/lodha-camelot'),
    g('https://avasetu.in/pune/kharadi/lodha-camelot-upper-kharadi'),
    g('https://avasetu.in/projects/upcoming/esbee-wagholi'),
  ], new Set(['/projects/lodha-camelot']))
  expect(out.map((x: { entry: { url: string } }) => x.entry.url)).toEqual([
    'https://avasetu.in/pune/kharadi/lodha-camelot-upper-kharadi',
    'https://avasetu.in/projects/upcoming/esbee-wagholi',
  ])
})
