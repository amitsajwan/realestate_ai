import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { FloorPlans, planLabels } from '@/components/app/FloorPlans'
import type { FloorPlan } from '@/lib/app/types'

const PLANS: FloorPlan[] = [
  { url: '/uploads/images/a.jpg', label: '2 BHK', order: 0 },
  { url: '/uploads/images/b.jpg', label: '', order: 1 },
]

describe('FloorPlans', () => {
  it('suggests the home types of the price table, then a master plan', () => {
    expect(planLabels([{ bhk: 2 }, { bhk: 3 }, { bhk: 3, price_inr: 1 }])).toEqual(['2 BHK', '3 BHK', 'Master plan'])
    expect(planLabels(null)).toEqual(['Master plan'])
  })

  it('names a plan and saves the names only when one changed', () => {
    const onSave = jest.fn()
    render(<FloorPlans plans={PLANS} busy={false} onAdd={jest.fn()} onSave={onSave} />)
    expect(screen.queryByText('Save plan names')).toBeNull()
    fireEvent.change(screen.getAllByPlaceholderText('2 BHK')[1], { target: { value: '3 BHK' } })
    fireEvent.click(screen.getByText('Save plan names'))
    expect(onSave).toHaveBeenCalledWith([PLANS[0], { ...PLANS[1], label: '3 BHK' }])
  })

  it('removes a plan and renumbers the rest', () => {
    const onSave = jest.fn()
    render(<FloorPlans plans={PLANS} busy={false} onAdd={jest.fn()} onSave={onSave} />)
    fireEvent.click(screen.getAllByText('Remove plan')[0])
    expect(onSave).toHaveBeenCalledWith([{ ...PLANS[1], order: 0 }])
  })

  it('hands the picked images to the upload, no more than the twelve a listing keeps', () => {
    const onAdd = jest.fn()
    const full = Array.from({ length: 11 }, (_, i) => ({ url: `/uploads/images/${i}.jpg`, label: '', order: i }))
    render(<FloorPlans plans={full} busy={false} onAdd={onAdd} onSave={jest.fn()} />)
    const files = [new File(['x'], 'a.png', { type: 'image/png' }), new File(['y'], 'b.png', { type: 'image/png' })]
    fireEvent.change(screen.getByTestId('floor-plan-input'), { target: { files } })
    expect(onAdd).toHaveBeenCalledWith([files[0]])
  })
})
