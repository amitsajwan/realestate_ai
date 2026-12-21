import { render, screen } from '@testing-library/react'
import React from 'react'
import { AgentNote } from '@/components/site/RegisterProjectPage'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div /> }))

describe("the agent's note on the project page (owner, 2026-12-21)", () => {
  it("says whose words they are, keeps their paragraphs and keeps Google's snippet our own", () => {
    render(<AgentNote note={'Tower B faces the hills.\n\nThe road was widened in November.'} by="House Deal" />)
    const note = screen.getByTestId('agent-note')
    expect(note).toHaveTextContent("In House Deal's words")
    expect(note.querySelector('blockquote')?.textContent).toBe('Tower B faces the hills.\n\nThe road was widened in November.')
    expect(note).toHaveAttribute('data-nosnippet')
  })

  it("is the Avasetu team's note on our own listing", () => {
    render(<AgentNote note="Tower B faces the hills." by={null} />)
    expect(screen.getByTestId('agent-note')).toHaveTextContent('A note from the Avasetu team')
  })
})
