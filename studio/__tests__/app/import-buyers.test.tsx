import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { ImportBuyers } from '@/components/app/ImportBuyers'
import { createFixtureApi } from '@/lib/app/fixtures'
import { cells, countsLine, parseList } from '@/lib/app/importBuyers'
import type { AppApi } from '@/lib/app/types'

let fx: AppApi
const importLeads = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: {
    importLeads: (...a: unknown[]) => { importLeads(...a); return (fx.importLeads as (...x: unknown[]) => unknown)(...a) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))

const mem = () => ({ getItem: () => null, setItem: () => undefined })

beforeEach(() => {
  fx = createFixtureApi(mem())
  importLeads.mockClear()
})

describe('parseList', () => {
  it('reads a CSV by its header, wherever the columns are, and keeps unknown columns as the note', () => {
    const rows = parseList('﻿Mobile,Client Name,Area,Budget,BHK,Remarks,Source\r\n98220 11223,Sunita Kulkarni,Baner,1.2 cr,3,"Wants a corner flat, east facing",Diwali expo\r\n\r\n')
    expect(rows).toEqual([{ name: 'Sunita Kulkarni', phone: '98220 11223', locality: 'Baner', budget_max_inr: 12_000_000, bhk: 3,
      note: 'Wants a corner flat, east facing · Diwali expo' }])
  })

  it('reads a list with no header by the shape of each line', () => {
    expect(parseList('Sunita Kulkarni, 98220 11223, wants 2BHK in Baner\n+91 98220 99887\tRavi Patil\nAsha - 9822012345 - call after 6')).toEqual([
      { name: 'Sunita Kulkarni', phone: '98220 11223', note: 'wants 2BHK in Baner' },
      { name: 'Ravi Patil', phone: '+91 98220 99887' },
      { name: 'Asha', phone: '9822012345', note: 'call after 6' },
    ])
  })

  it('keeps a row with no number so the preview can say why it cannot be added', () => {
    expect(parseList('Only a name')).toEqual([{ name: 'Only a name', phone: '' }])
    expect(cells('a,"b, c",d')).toEqual(['a', 'b, c', 'd'])
  })
})

it('says the counts with the zeros left out', () => {
  expect(countsLine({ add: 3, exists: 1, repeat: 0, invalid: 2 })).toBe('3 will be added · 1 already in your leads · 2 can’t be added')
})

it('checks the list first, then adds only the new buyers once the agent confirms their consent', async () => {
  await fx.addLead({ name: 'Amit Joshi', phone: '9876543210', source: 'walk_in', consent: true })
  const before = (await fx.listLeads()).length
  render(<ImportBuyers />)
  fireEvent.change(screen.getByLabelText('Your list'), { target: { value: 'Sunita Kulkarni, 9822011223\nAmit J, 98765 43210\nRavi, 123' } })
  fireEvent.click(screen.getByRole('button', { name: 'Check list' }))
  expect(await screen.findByTestId('import-counts')).toHaveTextContent('1 will be added · 1 already in your leads · 1 can’t be added')
  expect(importLeads).toHaveBeenLastCalledWith(expect.objectContaining({ save: false, source: 'old_client', stage: 'contacted' }))
  const list = screen.getByRole('list', { name: 'Your list, checked' })
  expect(within(list).getByText('Already a lead: Amit Joshi')).toBeInTheDocument()
  expect(within(list).getByText('Not a 10-digit Indian mobile')).toBeInTheDocument()
  expect((await fx.listLeads()).length).toBe(before)

  const add = screen.getByRole('button', { name: 'Add 1 buyer' })
  expect(add).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(add)
  expect(await screen.findByRole('status')).toHaveTextContent('1 buyer added to your leads. 1 already there were left as they were.')
  expect(importLeads).toHaveBeenLastCalledWith(expect.objectContaining({ save: true, consent: true }))
  await waitFor(async () => expect((await fx.listLeads()).length).toBe(before + 1))
})

it('asks for a smaller list over the limit instead of sending it', () => {
  render(<ImportBuyers />)
  const big = Array.from({ length: 501 }, (_, i) => `Buyer ${i}, 98220${String(10000 + i)}`).join('\n')
  fireEvent.change(screen.getByLabelText('Your list'), { target: { value: big } })
  fireEvent.click(screen.getByRole('button', { name: 'Check list' }))
  expect(screen.getByText(/Import up to 500 at a time/)).toBeInTheDocument()
  expect(importLeads).not.toHaveBeenCalled()
})
