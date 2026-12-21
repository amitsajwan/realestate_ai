import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { PageNote } from '@/components/app/PageNote'

const CHECK = { shown: 'Tower B faces the hills.', dropped: [{ text: 'Call 9834256406.', why: 'a phone number or email' }] }

describe('PageNote', () => {
  it('shows the agent what buyers read of the saved note and each sentence left out with why', () => {
    render(<PageNote note="Tower B faces the hills. Call 9834256406." check={CHECK} live busy={false} onSave={jest.fn()} />)
    expect(screen.getByTestId('page-note-check')).toHaveTextContent('Buyers read')
    expect(screen.getByTestId('page-note-check')).toHaveTextContent('Tower B faces the hills.')
    expect(screen.getByTestId('page-note-dropped')).toHaveTextContent('“Call 9834256406.”: a phone number or email')
  })

  it('saves an edited note, trimmed, and hides the old check while it is being edited', () => {
    const onSave = jest.fn()
    render(<PageNote note="Old." check={CHECK} live={false} busy={false} onSave={onSave} />)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '  The road was widened.  ' } })
    expect(screen.queryByTestId('page-note-check')).toBeNull()
    fireEvent.click(screen.getByText('Save note'))
    expect(onSave).toHaveBeenCalledWith('The road was widened.')
  })
})
