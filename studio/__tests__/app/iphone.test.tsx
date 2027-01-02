/** Older iPhones (Safari before 16.4) cannot read a regular expression's lookbehind, and one in the bundle blanks the whole screen. */
import { render } from '@testing-library/react'
import fs from 'fs'
import path from 'path'
import React from 'react'
import { textProblem } from '@/lib/app/about'
import { WhatsappText } from '@/components/app/ChatBubble'

const sources = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
  d.isDirectory() ? sources(path.join(dir, d.name)) : /\.tsx?$/.test(d.name) ? [path.join(dir, d.name)] : [])

it('no file Studio sends to a phone uses lookbehind', () => {
  const root = path.join(__dirname, '../..')
  const found = ['app', 'components', 'lib', '../shared'].flatMap((d) => sources(path.join(root, d)))
    .filter((f) => /\(\?<[=!]/.test(fs.readFileSync(f, 'utf8').replace(/\/\/[^\n]*/g, '')))
  expect(found.map((f) => path.relative(root, f))).toEqual([])
})

it('still marks bold, italic and struck words and leaves sums and file names alone', () => {
  const { container } = render(<p><WhatsappText text={'*Price* for 2*3*4 is _fixed_ ~now~ see https://avasetu.in/a_b_c.'} /></p>)
  expect(container.querySelector('strong')?.textContent).toBe('Price')
  expect(container.querySelector('em')?.textContent).toBe('fixed')
  expect(container.querySelector('s')?.textContent).toBe('now')
  expect(container.querySelector('a')?.getAttribute('href')).toBe('https://avasetu.in/a_b_c')
  expect(container.textContent).toBe('Price for 2*3*4 is fixed now see https://avasetu.in/a_b_c.')
})

it('still refuses phone numbers and links in the words about a property', () => {
  expect(textProblem('call 98765 43210')).toMatch(/phone numbers/)
  expect(textProblem('see avasetu.in')).toMatch(/links/)
  expect(textProblem('1.5 km from the station, 24x7 water')).toBeNull()
})
