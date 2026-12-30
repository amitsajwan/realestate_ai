import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import EnquiryForm from '@/components/site/EnquiryForm'
import { PROJECT_CTA } from '@/lib/site/strings'
import { submitInquiry } from '@/lib/site/tracking'

jest.mock('@/lib/site/tracking', () => ({ submitInquiry: jest.fn().mockResolvedValue(true), trackEvent: jest.fn() }))

const choices = [
  { anchor: 'enquire', label: PROJECT_CTA.pricesChoice, title: 'Prices', topic: 'Sunrise (MahaRERA P52100000001)', waMessage: 'prices', submitLabel: PROJECT_CTA.today },
  { anchor: 'interest', label: PROJECT_CTA.interestChoice, title: PROJECT_CTA.interestTitle('Sunrise'), topic: 'Expression of interest: Sunrise',
    note: PROJECT_CTA.interestNote, interest: { slug: 'sunrise-wakad', name: 'Sunrise' }, waMessage: 'interest', submitLabel: PROJECT_CTA.interestSubmit },
]

function send(button: string) {
  fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha Rao' } })
  fireEvent.change(screen.getByLabelText('Mobile number'), { target: { value: '9822012345' } })
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: button }))
}

beforeEach(() => { (submitInquiry as jest.Mock).mockClear(); window.location.hash = '' })

test('the express interest choice sends the project and says it was registered', async () => {
  render(<EnquiryForm agentSlug="avasetu" agentName="Avasetu" waMessage="hi" choices={choices} />)
  fireEvent.click(screen.getByRole('button', { name: PROJECT_CTA.interestChoice }))
  expect(screen.getByText(PROJECT_CTA.interestNote)).toBeInTheDocument()
  send(PROJECT_CTA.interestSubmit)
  await waitFor(() => expect(screen.getByText('Your interest in Sunrise is registered.')).toBeInTheDocument())
  expect((submitInquiry as jest.Mock).mock.calls[0][2]).toMatchObject({ interest_in: 'sunrise-wakad' })
})

test('any other choice registers no interest', async () => {
  render(<EnquiryForm agentSlug="avasetu" agentName="Avasetu" waMessage="hi" choices={choices} />)
  send(PROJECT_CTA.today)
  await waitFor(() => expect(submitInquiry).toHaveBeenCalled())
  expect((submitInquiry as jest.Mock).mock.calls[0][2]).not.toHaveProperty('interest_in')
})

// a project page keeps the site's bar and its own tabs at the top (113px): with 80px left, they covered the form's heading
test('a link to the form stops below both bars at the top of a project page', () => {
  const { container } = render(<EnquiryForm agentSlug="avasetu" agentName="Avasetu" waMessage="hi" choices={choices} />)
  for (const id of ['enquire', 'interest']) expect(container.querySelector('#' + id)).toHaveClass('scroll-mt-32')
})
