/**
 * @jest-environment node
 *
 * A swipe row only clips what is positioned inside it if it is positioned itself. Without that, a screen-reader-only label
 * (`sr-only` is position: absolute) in a card off to the right widens the whole page, and on a phone the page slides away to
 * an empty dark area (project pages with a video, 2026-12-25).
 */
import { readdirSync, readFileSync } from 'fs'
import path from 'path'
import postcss from 'postcss'
import tailwindcss from 'tailwindcss'

const css = readFileSync(path.join(__dirname, '../../app/globals.css'), 'utf8')

test('every sideways-scrolling row contains its own absolutely positioned labels', async () => {
  const built = await postcss([tailwindcss({ content: [{ raw: '<ul class="overflow-x-auto sticky absolute"></ul>' }] })])
    .process(css, { from: undefined })
  const rules: { selector: string; position: string }[] = []
  built.root.walkDecls('position', (d) => {
    rules.push({ selector: (d.parent as postcss.Rule).selector, position: d.value })
  })
  const row = rules.findIndex((r) => r.selector === '.overflow-x-auto' && r.position === 'relative')
  expect(row).toBeGreaterThanOrEqual(0)
  // a row that asks for its own position (sticky, absolute) still gets it: those utilities come later
  expect(rules.findIndex((r) => r.selector === '.sticky')).toBeGreaterThan(row)
  expect(rules.findIndex((r) => r.selector === '.absolute')).toBeGreaterThan(row)
})

test('no table is hidden with sr-only itself: a table ignores the 1px width and widens the page, so its wrapper is hidden', () => {
  const root = path.join(__dirname, '../..')
  const tsx = ['app', 'components'].flatMap((d) =>
    (readdirSync(path.join(root, d), { recursive: true }) as string[]).filter((f) => f.endsWith('.tsx')).map((f) => path.join(d, f)))
  expect(tsx.length).toBeGreaterThan(50)
  expect(tsx.filter((f) => /<table[^>]*\bsr-only\b/.test(readFileSync(path.join(root, f), 'utf8')))).toEqual([])
})
