import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import StampDutyCalculator from '@/components/site/StampDutyCalculator'
import { allInCost } from '@/lib/site/allin'
import { areaCostRow, rupees, stampCost, stampFaq } from '@/lib/site/stampDuty'

const usual = [{ bhk: '1 BHK', low: 2_500_000, high: 4_500_000, projects: 14 }, { bhk: '2 BHK', low: 5_000_000, high: 7_500_000, projects: 49 }]

describe('stamp duty in Pune (lib/site/stampDuty.ts)', () => {
  it('charges 7% stamp duty, registration capped at ₹30,000 and 5% GST on a flat being built', () => {
    expect(stampCost(8_000_000)).toEqual({ price: 8_000_000, stampRate: 0.07, stamp: 560_000, registration: 30_000, gst: 400_000, total: 8_990_000 })
  })

  it('gives the same total as the project pages’ all-in cost, so the guide and a project never disagree', () => {
    expect(stampCost(9_600_000).total).toBe(allInCost(9_600_000, 'building', 1200).total)
  })

  it('takes 1% off when the flat is bought in a woman’s name and leaves GST out once the builder has the OC', () => {
    const c = stampCost(8_000_000, { woman: true, gst: 0 })
    expect(c.stamp).toBe(480_000)
    expect(c.gst).toBe(0)
    expect(c.total).toBe(8_510_000)
  })

  it('charges registration at 1% under ₹30 L', () => {
    expect(stampCost(2_000_000).registration).toBe(20_000)
  })

  it('finds the stamp duty inside an area’s all-inclusive 2 BHK band, never adding it on top (2026-12-11)', () => {
    const r = areaCostRow({ key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, usual)
    expect(r.body).toBe('PMC')
    // ₹50 L all in = agreement value A, A x 1.12 + ₹30,000: A = ₹44.38 L, stamp duty 7% of it
    expect(r.low?.price).toBe(Math.round((5_000_000 - 30_000) / 1.12))
    expect(r.low?.stamp).toBe(Math.round(r.low!.price * 0.07))
    expect(Math.abs(r.low!.total - 5_000_000)).toBeLessThanOrEqual(2)
    expect(Math.abs(r.high!.total - 7_500_000)).toBeLessThanOrEqual(2)
  })

  it('gives no figure for an area outside PMC and PCMC, whose rate is not known here', () => {
    const r = areaCostRow({ key: 'hinjawadi', slug: 'hinjawadi', name: 'Hinjawadi' }, usual)
    expect(r.band).not.toBeNull()
    expect(r.low).toBeNull()
  })

  it('gives no figure for an area with no 2 BHK band', () => {
    expect(areaCostRow({ key: 'baner', slug: 'baner', name: 'Baner' }, usual.slice(0, 1)).low).toBeNull()
    expect(areaCostRow({ key: 'baner', slug: 'baner', name: 'Baner' }, undefined).low).toBeNull()
  })

  it('writes amounts the way buyers read them', () => {
    expect(rupees(560_000)).toBe('₹5.6 L')
    expect(rupees(12_000_000)).toBe('₹1.2 Cr')
    expect(rupees(30_000)).toBe('₹30,000')
  })

  it('answers the worked example with the page’s own figures', () => {
    const a = stampFaq(stampCost(8_000_000)).find((f) => f.q.includes('₹80 L'))?.a ?? ''
    expect(a).toContain('₹5.6 L at 7%')
    expect(a).toContain('₹4.8 L if a woman buys')
    expect(a).toContain('₹89.9 L in all')
  })
})

describe('the stamp duty calculator', () => {
  it('shows the example’s total before anyone types, and follows the price and the buyer', () => {
    render(<StampDutyCalculator initialLakh={80} />)
    expect(screen.getByTestId('stamp-total')).toHaveTextContent('₹89.9 L')
    fireEvent.change(screen.getByLabelText(/Flat price in lakh/), { target: { value: '100' } })
    expect(screen.getByTestId('stamp-total')).toHaveTextContent('₹1.12 Cr')
    fireEvent.click(screen.getByLabelText(/woman/))
    expect(screen.getByText('Stamp duty (6%)')).toBeInTheDocument()
  })

  it('asks for a price instead of showing a figure for nothing', () => {
    render(<StampDutyCalculator initialLakh={80} />)
    fireEvent.change(screen.getByLabelText(/Flat price in lakh/), { target: { value: '' } })
    expect(screen.queryByTestId('stamp-total')).toBeNull()
  })
})
