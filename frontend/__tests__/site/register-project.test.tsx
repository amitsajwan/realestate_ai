import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { longDay, offerPrice, projectFaq } from '@/lib/site/register'
import { registerDescription, registerTitle } from '@/lib/site/projectSeo'
import type { RegisterProject } from '@/lib/site/register'

// the stand-in renders the section the real form does (id, heading, note, button), so the page's one-section rule can be checked
type Choice = { anchor: string; label: string; title: string; topic: string; submitLabel: string }
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: (p: { id?: string; topic?: string; title?: string; note?: string; submitLabel?: string; agentName: string; choices?: Choice[] }) => {
  // with choices the real form opens on the first and shows the others' anchors and topics only when picked
  const first = p.choices?.[0]
  return (
    <section id={p.id ?? 'enquire'} data-testid={p.id ? 'enquiry-' + p.id : 'enquiry'} data-agent={p.agentName}>
      {p.choices?.slice(1).map((c) => <span key={c.anchor} id={c.anchor} data-testid={'choice-' + c.anchor} data-title={c.title} data-topic={c.topic} data-submit={c.submitLabel} />)}
      <h2>{first?.title ?? p.title}</h2><p>{p.note}</p><button>{first?.submitLabel ?? p.submitLabel}</button>{first?.topic ?? p.topic}
    </section>
  )
} }))

// one floor plan, so the page's asks may name plans (lib/site/strings projectAsks; without one they ask for prices)
const PLAN = { url: '/uploads/plan.webp', alt: '2 BHK floor plan', photo_kind: 'floor_plan', plan_type: 'unit', unit_type: '2 BHK', bhk: 2, source: 'manual' }
const PLANS = { read_at: null, highlights: [], photos: [], plans: [PLAN] }

const P: RegisterProject = {
  profile: PLANS as never,
  slug: 'rohan-abhilasha-4-wagholi', name: 'Rohan Abhilasha 4', regno: 'P52100080076', promoter: 'Rohan Builders', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2029-10-30', completion_at_registration: '2028-12-31',
  units_total: 416, units_booked: 244, details_read_at: '2026-10-03', listed_or_updated: '2026-09-28',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/80076',
  paragraph: 'Rohan Abhilasha 4 is a project by Rohan Builders in Wagholi, Pune, registered with MahaRERA as P52100080076.',
  indexable: true, same_area: [{ name: 'Kesnand Greens', slug: 'kesnand-greens-wagholi', completion_now: '2029-03-31' }], source: 'MahaRERA public records',
}

describe('Avasetu project page from the MahaRERA register', () => {
  it('shows our facts with source and date, then the official record last', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Rohan Abhilasha 4')
    // the code's answer says it once; the model's old summary (paragraph) is not shown any more
    expect(screen.getByTestId('project-answer')).toHaveTextContent(/registered with MahaRERA as P52100080076/)
    expect(screen.queryByText(P.paragraph)).toBeNull()
    expect(screen.getAllByText('30 Oct 2029').length).toBeGreaterThan(0)
    expect(screen.getByText(/At registration: 31 Dec 2028./)).toBeInTheDocument()
    // the hero's chip and the record's row
    expect(screen.getAllByText('244 of 416')).toHaveLength(2)
    expect(screen.getByRole('link', { name: /Kesnand Greens/ })).toHaveAttribute('href', '/projects/kesnand-greens-wagholi')
    // the trail leads to the place page the address sits under; the area guide is linked beside it
    expect(screen.getAllByRole('link', { name: /Wagholi/ })[0]).toHaveAttribute('href', '/pune/wagholi')
    expect(screen.getByRole('link', { name: 'Wagholi area guide' })).toHaveAttribute('href', '/localities/wagholi')
    expect(screen.getByTestId('enquiry')).toHaveTextContent('Rohan Abhilasha 4 (MahaRERA P52100080076)')
    const official = screen.getByRole('link', { name: /official MahaRERA record/ })
    expect(official).toHaveAttribute('href', P.maharera_url)
    expect(within(official.closest('footer')!).getByText(/Source: MahaRERA public records/)).toBeInTheDocument()
  })

  it('the hero links the MahaRERA number to the record, says an example EMI, and neighbours say their price gap', () => {
    const prices = { read_at: '2026-11-07', rows: [{ bhk: '2 BHK', from_inr: 12000000, to_inr: null, official: true, sources: [] }] }
    const same_area = [{ name: 'Kesnand Greens', slug: 'kesnand-greens-wagholi', completion_now: '2029-03-31', price_from: 9800000 }]
    render(<RegisterProjectPage p={{ ...P, prices, same_area } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('verify-rera')).toHaveAttribute('href', P.maharera_url)
    // ₹1.2 Cr: an 80% loan at 8.5% for 20 years
    expect(screen.getByTestId('hero-emi')).toHaveTextContent('EMI about ₹83,311 a month')
    // both before taxes, compared all in (x1.12 + registration): ₹1.347 Cr against ₹1.1006 Cr
    expect(screen.getByTestId('price-gap')).toHaveTextContent('Starts ₹25 L lower than Rohan Abhilasha 4')
  })

  it('says by the prices when they were last checked and how to get today\'s', () => {
    const prices = { read_at: '2026-11-07', rows: [{ bhk: '2 BHK', from_inr: 12000000, to_inr: null, official: true, sources: [] }] }
    render(<RegisterProjectPage p={{ ...P, prices } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)
    const line = screen.getByTestId('price-checked')
    expect(line).toHaveTextContent(`Prices change. Last checked ${longDay('2026-11-07')}.`)
    expect(within(line).getByRole('link', { name: "Get today's price" })).toHaveAttribute('href', '#enquire')
  })

  it('the hero says no EMI without a price, and no Verify link without the record', () => {
    render(<RegisterProjectPage p={{ ...P, maharera_url: null }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('verify-rera')).toBeNull()
    expect(screen.queryByTestId('hero-emi')).toBeNull()
    expect(screen.queryByTestId('price-gap')).toBeNull()
  })

  it("the line under the name opens the builder's page and the place's project list", () => {
    render(<RegisterProjectPage p={{ ...P, builder_slug: 'rohan-builders', pune_place: { key: 'wagholi', name: 'Wagholi' } } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)
    const line = screen.getByTestId('hero-line')
    expect(line).toHaveTextContent('by Rohan Builders · Wagholi, Pune · 412207')
    expect(within(line).getByRole('link', { name: 'Rohan Builders' })).toHaveAttribute('href', '/builders/rohan-builders')
    expect(within(line).getByRole('link', { name: 'All projects in Wagholi' })).toHaveAttribute('href', '/pune/wagholi')
  })

  it('the line under the name stays text without a builder page or a place', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    const line = screen.getByTestId('hero-line')
    expect(line).toHaveTextContent('by Rohan Builders · Wagholi, Pune · 412207')
    expect(within(line).queryByRole('link')).toBeNull()
  })

  it('a thin page says it is still filling in and shows no empty facts', () => {
    render(<RegisterProjectPage p={{ ...P, completion_now: null, completion_at_registration: null, units_total: null, units_booked: null, indexable: false, same_area: [] }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByText(/still reading this project/)).toBeInTheDocument()
    expect(screen.queryByText(/Homes booked/)).toBeNull()
  })

  it('shows the agent offer the posts quote, labelled with its source', () => {
    const facts = { offer: { property_type: 'plot', price_inr: 3230000, plot_sqft: 1000, source: "the agent's listing", read_at: '2026-10-06' } } as never
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={facts} />)
    expect(screen.getByTestId('offer')).toHaveTextContent(/plot · plot 1,000 sq ft/)
    expect(screen.getByTestId('offer')).toHaveTextContent(/From the agent's listing, 6 Oct 2026/)
  })

  it('leads with the marketed name, keeps the MahaRERA name and aliases, and its JSON-LD matches', () => {
    const g: RegisterProject = { ...P, name: 'Geras World of Joy M', marketed_name: 'Gera World of Joy', aliases: ['Gera World of Joy', 'World of Joy Kharadi'],
      same_promoter: [{ name: 'GERAS SONG OF JOY', marketed_name: 'Gera Song of Joy', slug: 'gera-song-of-joy', completion_now: '2027-06-30' }] }
    const { container } = render(<RegisterProjectPage p={g} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Gera World of Joy, Wagholi')
    expect(screen.getByTestId('legal-name')).toHaveTextContent('Filed on MahaRERA as Geras World of Joy M')
    // the enquiry form asks about the name buyers know, not the filing name (Lodha Camelot read "Kharadi New Project - Tower 1")
    expect(screen.getAllByRole('heading', { name: /floor plans for Gera World of Joy$/ }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('heading', { name: /Geras World of Joy M/ })).toBeNull()
    expect(screen.getByTestId('aka')).toHaveTextContent('Also known as: World of Joy Kharadi')
    expect(within(screen.getByTestId('same-promoter')).getByRole('link', { name: /Gera Song of Joy/ })).toHaveAttribute('href', '/projects/gera-song-of-joy')
    const lds = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    const complex = lds.find((x) => x['@type'] === 'ApartmentComplex')
    expect(complex.name).toBe('Gera World of Joy')
    expect(complex.alternateName).toEqual(['World of Joy Kharadi', 'Geras World of Joy M'])
    expect(complex.builder).toEqual({ '@type': 'Organization', name: 'Rohan Builders' })
    expect(lds.find((x) => x['@type'] === 'BreadcrumbList').itemListElement.map((i: { name: string }) => i.name)).toEqual(['Home', 'Projects', 'Wagholi', 'Gera World of Joy'])
    const faq = lds.find((x) => x['@type'] === 'FAQPage').mainEntity[0]
    expect(faq.name).toBe('What is the price of Gera World of Joy?')
    expect(screen.getByText(faq.acceptedAnswer.text)).toBeInTheDocument()   // the same words on the page
    expect(registerTitle(g)).toBe('Gera World of Joy Wagholi, Pune: possession Oct 2029, 58% booked')
    // with the legal name it runs past the ~160 characters Google shows, so the description leaves it to the page
    expect(registerDescription(g)).toBe('Gera World of Joy by Rohan Builders, Wagholi, Pune. Possession Oct 2029, 244 of 416 homes booked. MahaRERA P52100080076, checked by Avasetu.')
  })

  it('formats days', () => {
    expect(longDay('2029-10-30')).toBe('30 Oct 2029')
    expect(longDay(null)).toBe('')
  })
})

describe('asking about a project without scrolling to the end', () => {
  it('keeps the price sheet and site visit asks in the side card and phone bar', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    const ask = screen.getByTestId('ask-prompt-side')
    expect(within(ask).queryByRole('link', { name: 'Price sheet + plans on WhatsApp' })).toBeNull()
    expect(within(ask).getByRole('link', { name: 'Book a site visit' })).toHaveAttribute('href', '#visit')
    expect(screen.queryByTestId('ask-prompt')).toBeNull()
    const bar = screen.getByTestId('sticky-join')
    expect(within(bar).getByRole('link', { name: 'Get price & plans', hidden: true })).toHaveAttribute('href', '#enquire')
    // the number's promise is the form's own (under its number, components.test), not repeated in the ask cards
    expect(screen.queryByText(/never share your number without your OK/)).toBeNull()
  })

  it('keeps the ask in the desktop side column and gives phones a bottom bar to the form', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('ask-prompt-side').closest('aside')).not.toBeNull()
    const bar = screen.getByTestId('sticky-join')
    expect(within(bar).getByText('Get price & plans')).toHaveAttribute('href', '#enquire')
    expect(document.getElementById('project-hero')?.tagName).toBe('HEADER')
  })

  it('has one enquiry section with one heading, and every way in uses the same words', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(document.querySelectorAll('[id="enquire"]')).toHaveLength(1)
    const form = document.getElementById('enquire')!
    expect(within(form).getAllByRole('heading')).toHaveLength(1)
    expect(within(form).getByRole('heading').textContent).toBe(`Get the price sheet and floor plans for ${P.name}`)
    expect(within(form).getByRole('button', { name: "Get today's price sheet & floor plans" })).toBeInTheDocument()
    expect(within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Book a site visit' })).toHaveAttribute('href', '#visit')
    expect(screen.queryByTestId('hero-form')).toBeNull()
    expect(form).toHaveAttribute('data-agent', 'Avasetu')  // which the form words as "the Avasetu team" (components.test)
    expect(screen.queryByText(/local agent calls/)).toBeNull()
  })

  it('offers WhatsApp only when the site has a number for it', () => {
    const { unmount } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('ask-prompt-side')).queryByText(/WhatsApp/)).toBeNull()
    unmount()
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl="https://wa.me/919800000000" />)
    // the message names the project and its page, never its MahaRERA number (that starts the bot's status check)
    const ask = within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Price sheet + plans on WhatsApp' }).getAttribute('href')!
    expect(ask.startsWith('https://wa.me/919800000000?text=')).toBe(true)
    const text = decodeURIComponent(ask.split('text=')[1])
    expect(text).toContain(`(page ${P.slug})`)
    expect(text).toContain(`please send the price sheet and floor plans for ${P.name}`)
    expect(text).toContain('https://avasetu.in/pune/wagholi/rohan-abhilasha-4-wagholi')
    expect(text).not.toContain(P.regno)
    expect(screen.getByTestId('sticky-whatsapp-price-sheet')).toHaveAttribute('href', ask)
  })

  it('makes WhatsApp the first action, with the form after it', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl="https://wa.me/919800000000" />)
    expect(screen.getByTestId('hero-whatsapp')).toHaveAttribute('href', expect.stringContaining('wa.me'))
    expect(screen.queryByTestId('hero-form')).toBeNull()
    expect(within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Price sheet + plans on WhatsApp' })).toBeInTheDocument()
    // The phone bar has the same actions from the first screen: WhatsApp and Visit, with Call only once a number is set.
    const bar = screen.getByTestId('sticky-join')
    expect(bar).toHaveClass('translate-y-0')
    expect(within(bar).getAllByRole('link', { hidden: true })).toHaveLength(2)
    expect(within(bar).getByTestId('sticky-whatsapp-price-sheet')).toHaveAttribute('href', expect.stringContaining('wa.me'))
    expect(within(bar).getByRole('link', { name: 'Visit' })).toHaveAttribute('href', '#visit')
  })

  it("keeps an agent's form first on their listing page", () => {
    const seller = { slug: 'house-deal', name: 'House Deal' } as unknown as Parameters<typeof RegisterProjectPage>[0]['seller']
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl="https://wa.me/919800000000" seller={seller} />)
    expect(screen.queryByTestId('hero-whatsapp')).toBeNull()
    expect(screen.queryByTestId('sticky-whatsapp')).toBeNull()
  })
})

const PORTAL = { read_at: '2026-10-20', rows: [{ bhk: '2 BHK', from_inr: 12_900_000, to_inr: null, official: false,
  sources: [{ site: 'a.example', url: null }, { site: 'b.example', url: null }] }] }
const OFFER = { property_type: 'apartment', price_inr: 12_000_000, source: "the agent's listing",
  homes: [{ bhk: 2, label: '2 BHK', carpet_sqft: 760, price_inr: 12_000_000 }, { bhk: 3, label: '3 BHK', carpet_sqft: 1050, price_inr: 16_500_000 },
    { bhk: 4, label: '4 BHK', carpet_sqft: 1400, price_inr: 22_000_000 }] }
const SHEET = { offer: OFFER } as never

describe('one price on the page', () => {
  it("quotes the agent's price sheet in the hero and leaves the portals' prices out", () => {
    const { container } = render(<RegisterProjectPage p={{ ...P, prices: PORTAL }} siteUrl="https://avasetu.in" facts={SHEET} />)
    const hero = document.getElementById('project-hero')!
    expect(hero).toHaveTextContent('from ₹1.2 Cr')
    expect(hero).toHaveTextContent('2, 3 & 4 BHK')
    expect(container).not.toHaveTextContent('₹1.29 Cr')
    expect(screen.queryByTestId('prices')).toBeNull()
    const faq = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
      .find((x) => x['@type'] === 'FAQPage').mainEntity[0]
    expect(faq.acceptedAnswer.text).toMatch(/quotes from ₹1.2 Cr/)
    expect(registerTitle({ ...P, prices: PORTAL }, offerPrice(OFFER))).toBe('Rohan Abhilasha 4 Wagholi: from ₹1.2 Cr, possession Oct 2029')
    expect(registerDescription({ ...P, prices: PORTAL }, offerPrice(OFFER))).toMatch(/2, 3 & 4 BHK from ₹1.2 Cr/)
  })

  it('says under the hero price whose it is and from when', () => {
    const listed = { offer: { ...OFFER, read_at: '2026-12-26', agent: { slug: 'house-deal', name: 'House Deal', listing_id: 'x' } } } as never
    const { unmount } = render(<RegisterProjectPage p={{ ...P, prices: PORTAL }} siteUrl="https://avasetu.in" facts={listed} />)
    expect(screen.getByTestId('hero-price-by')).toHaveTextContent(`Price from House Deal's listing, dated ${longDay('2026-12-26')}`)
    unmount()
    const next = render(<RegisterProjectPage p={{ ...P, prices: PORTAL }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('hero-price-by')).toHaveTextContent(`Published price, checked ${longDay('2026-10-20')}`)
    next.unmount()
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('hero-price-by')).toBeNull()
  })

  it("keeps the portals' prices when no agent has a sheet, or the offer is a rent", () => {
    const { unmount } = render(<RegisterProjectPage p={{ ...P, prices: PORTAL }} siteUrl="https://avasetu.in" facts={null} />)
    expect(document.getElementById('project-hero')).toHaveTextContent('from ₹1.29 Cr')
    expect(screen.getByTestId('prices')).toBeInTheDocument()
    unmount()
    expect(offerPrice({ transaction: 'rent', price_inr: 30_000 })).toBeNull()
  })

  it('puts the price sheet first in the main column, as the Homes block, before the location and About', () => {
    render(<RegisterProjectPage p={{ ...P, sections: [{ heading: 'The project', text: 'Two towers on the main road.' }] }} siteUrl="https://avasetu.in" facts={SHEET} />)
    const offer = screen.getByTestId('offer')
    expect(offer.closest('aside')).toBeNull()
    expect(within(screen.getByTestId('prices-section')).getByRole('heading', { level: 2 })).toHaveTextContent(/^Homes and prices$/)
    expect(screen.getByTestId('prices-section')).toContainElement(offer)
    const location = screen.getByRole('heading', { name: 'Location' })
    const about = screen.getByRole('heading', { name: 'About the project' })
    expect(offer.compareDocumentPosition(location) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(location.compareDocumentPosition(about) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})

const PHOTO = (url: string, source?: 'builder' | 'ai') => ({ url, alt: url, width: 1600, height: 900, site: 'rohan.example', page_url: null, source })

describe('the hero', () => {
  it("opens with the builder's first picture, and the gallery starts from the next one", () => {
    const profile = { highlights: [], plans: [], read_at: null, photos: [PHOTO('/m/a.webp', 'builder'), PHOTO('/m/b.webp', 'builder'), PHOTO('/m/c.webp', 'builder')] } as never
    render(<RegisterProjectPage p={{ ...P, profile }} siteUrl="https://avasetu.in" facts={null} />)
    const img = within(screen.getByTestId('hero-photo')).getByRole('img')
    expect(img).toHaveAttribute('src', '/m/a.webp')
    expect(img).toHaveAttribute('loading', 'eager')
    const gallery = within(screen.getByTestId('photos')).getAllByRole('img').map((x) => x.getAttribute('src'))
    expect(gallery).toEqual(['/m/b.webp', '/m/c.webp'])
  })

  it('never shows an AI illustration, in the hero or the gallery (owner 2026-12-01: "no AI illustration")', () => {
    const profile = { highlights: [], plans: [], read_at: null, photos: [PHOTO('/m/ai.webp', 'ai')] } as never
    const { container } = render(<RegisterProjectPage p={{ ...P, profile }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('hero-photo')).toBeNull()
    expect(screen.queryByTestId('photos')).toBeNull()
    expect(container.querySelector('img[src="/m/ai.webp"]')).toBeNull()
    expect(container.textContent).not.toMatch(/AI illustration|made by AI/)
  })

  it("puts the builder's logo where the picture would be when the project has none, and only then", () => {
    const logo = { url: '/uploads/builder_logos/godrej-properties.png', width: 480, height: 99, tone: 'dark' as const, site: 'godrejproperties.com' }
    const builder = { name: 'Godrej Properties', count: 3, with_dates: 0, moved_later: 0, avg_months_later: null, projects: [], logo }
    const { unmount } = render(<RegisterProjectPage p={{ ...P, builder }} siteUrl="https://avasetu.in" facts={null} />)
    const shown = screen.getByTestId('hero-logo')
    expect(within(shown).getByRole('img')).toHaveAttribute('src', logo.url)
    expect(within(shown).getByRole('img')).toHaveAttribute('alt', 'Godrej Properties logo')
    expect(shown).toHaveTextContent("The builder's logo, from godrejproperties.com")
    expect(shown).toHaveClass('bg-white')
    unmount()
    const profile = { highlights: [], plans: [], read_at: null, photos: [PHOTO('/m/a.webp', 'builder')] } as never
    render(<RegisterProjectPage p={{ ...P, builder, profile }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('hero-photo')).toBeInTheDocument()
    expect(screen.queryByTestId('hero-logo')).toBeNull()
    expect(screen.queryByTestId('hero-photo-logo')).toBeNull()
  })

  it("shows where the project is when it has no picture, with the builder's logo over the map", () => {
    const logo = { url: '/uploads/builder_logos/kohinoor-group.png', width: 257, height: 70, tone: 'light' as const, site: 'kohinoorpune.com' }
    const builder = { name: 'Kohinoor Group', count: 2, with_dates: 0, moved_later: 0, avg_months_later: null, projects: [], logo }
    const location_picture = { url: '/uploads/project_maps/p52100012345.webp', width: 960, height: 540 }
    const { unmount } = render(<RegisterProjectPage p={{ ...P, builder, location_picture }} siteUrl="https://avasetu.in" facts={null} />)
    const map = screen.getByTestId('hero-map')
    expect(within(map).getByRole('img', { name: /^Map: where/ })).toHaveAttribute('src', location_picture.url)
    expect(within(screen.getByTestId('hero-map-logo')).getByRole('img')).toHaveAttribute('alt', 'Kohinoor Group logo')
    expect(screen.queryByTestId('hero-logo')).toBeNull()
    unmount()
    const profile = { highlights: [], plans: [], read_at: null, photos: [PHOTO('/m/a.webp', 'builder')] } as never
    render(<RegisterProjectPage p={{ ...P, builder, location_picture, profile }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('hero-photo')).toBeInTheDocument()
    expect(screen.queryByTestId('hero-map')).toBeNull()
  })

  it('shows the registration once, the brand without the SPV, no Registered tile and a plain stage', () => {
    const p: RegisterProject = { ...P, promoter: 'Manjari Housing Projects LLP', stage: 'early',
      builder: { name: 'Godrej Properties', count: 1, with_dates: 0, moved_later: 0, avg_months_later: null, projects: [] },
      details: { towers: 4, max_floors: 30, units_total: 416, units_residential: 400, units_other: 16, booked_pct: 59, registered_on: '2025-01-10', completion_moved_months: 10 } }
    render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />)
    const hero = document.getElementById('project-hero')!
    expect(hero.textContent!.split('P52100080076')).toHaveLength(2)
    expect(hero).toHaveTextContent('by Godrej Properties')
    expect(hero).not.toHaveTextContent('Manjari Housing')
    expect(within(hero).queryByText('Registered')).toBeNull()
    expect(screen.getByTestId('stage')).toHaveTextContent(/^Early stage$/)
    expect(screen.getByTestId('stage')).toHaveAttribute('title', expect.stringMatching(/Stage by dates/))
    // the details sit in the one record now
    expect(screen.queryByRole('heading', { name: 'Project details' })).toBeNull()
    expect(screen.getByText('Registered on')).toBeInTheDocument()
    expect(screen.getByText('400 homes, 16 shops or offices.')).toBeInTheDocument()
  })
})

describe('a shorter page', () => {
  it('folds the tower and building tables into "Tower by tower"', () => {
    const tower = (regno: string) => ({ regno, name: regno, completion_now: null, completion_at_registration: null, units_total: 10, units_booked: 2, registered_on: null, maharera_url: null })
    const p: RegisterProject = { ...P, buildings: [{ name: 'A', wing: null, floors: 20, units_residential: 80, units_other: 0, units_total: 80 }],
      towers: [tower('P1'), tower('P2')] }
    render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />)
    const fold = screen.getByTestId('tower-by-tower')
    expect(fold.tagName).toBe('DETAILS')
    expect(fold).not.toHaveAttribute('open')
    expect(within(fold).getByTestId('towers')).toBeInTheDocument()
    expect(within(fold).getByRole('heading', { name: 'Buildings' })).toBeInTheDocument()
  })
})

describe('a plotted register project', () => {
  it('says plots and hides home price and size cards', () => {
    render(<RegisterProjectPage p={{ ...P, plotted: true, homes: false,
      prices: { read_at: '2026-12-01', rows: [{ bhk: '4 BHK', from_inr: 12_900_000, to_inr: null, official: true, sources: [] }] },
      home_sizes: [{ bhk: '4 BHK', low: 1200, high: 1200, kind: 'carpet area' }] } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('prices-section')).toBeNull()
    expect(screen.queryByText(/4 BHK size/)).toBeNull()
    expect(screen.queryByTestId('chip-price')).toBeNull()
    expect(screen.queryByTestId('chip-bhk')).toBeNull()
  })
})

describe('the project page leads its text with a dated answer', () => {
  it('opens the page with the answer and our last change, and says the same day in WebPage dateModified', () => {
    const { container } = render(<RegisterProjectPage p={{ ...P, page_updated: '2026-10-21' }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('project-answer')).toHaveTextContent(/^As of 3 Oct 2026, Rohan Abhilasha 4 by Rohan Builders in Wagholi, Pune is registered with MahaRERA as P52100080076\./)
    expect(screen.getByTestId('updated')).toHaveTextContent('Updated 21 Oct 2026')
    const lds = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    expect(lds.find((x) => x['@type'] === 'WebPage')).toMatchObject({ url: 'https://avasetu.in/pune/wagholi/rohan-abhilasha-4-wagholi', dateModified: '2026-10-21' })
  })

  it('a page with no dates or homes read yet has no answer and no made-up update day', () => {
    const { container } = render(<RegisterProjectPage p={{ ...P, completion_now: null, completion_at_registration: null, units_total: null, units_booked: null }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('project-answer')).toBeNull()
    expect(screen.queryByTestId('updated')).toBeNull()
    expect(container.innerHTML).not.toContain('"WebPage"')
  })
})

// Park Eden Phase I, Kharadi (owner 2026-10-25: "why we have duplicate"): the page v2 of docs/plan/project-page-v2.md
const SRC = [{ site: 'parkeden.example', url: 'https://parkeden.example/eden' }]
const EDEN: RegisterProject = {
  ...P, slug: 'park-eden-phase-i-kharadi', name: 'PARK EDEN PHASE I', marketed_name: 'Park Eden', regno: 'P52100055555',
  area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, completion_at_registration: '2030-10-31', completion_now: '2031-02-28',
  units_total: 249, units_booked: 27, extension_only: true,
  paragraph: 'Park Eden Phase I has 249 homes are available in Kharadi.',
  details: { towers: 2, max_floors: 32, units_total: 249, units_residential: 249, units_other: 0, booked_pct: 11, registered_on: '2024-11-02',
    completion_moved_months: 4, extension_months: 4 },
  prices: { read_at: '2026-10-20', rows: [
    { bhk: '3 BHK', from_inr: 19_900_000, to_inr: 23_000_000, official: true, sqft: 1_150, per_sqft: 17_304, sources: SRC },
    { bhk: '4 BHK', from_inr: 29_000_000, to_inr: null, official: true, sqft: 1_600, per_sqft: 18_125, sources: SRC }] },
  area_rate: { place: 'Kharadi', per_sqft: 12_400, projects: 14 },
  sales: { booked: 11, days: 60, since: '2026-08-21' },
  commute: [{ name: 'EON IT Park', km: 3.2 }, { name: 'World Trade Center', km: 4 }],
  map: { lat: 18.55, lon: 73.94 },
  web_facts: { read_at: '2026-10-19', facts: [
    { key: 'towers', label: 'Towers', text: '5', official: true, sources: [{ ...SRC[0], quote: '5 towers' }], scope: 'project' },
    { key: 'land_acres', label: 'Land', text: '7 acres', official: true, sources: [{ ...SRC[0], quote: '7 acres' }] }] },
  cautions: [{ key: 'early', text: 'Early stage: ask for the construction schedule.', source: 'rera' }],
  buildings: [{ name: 'A', wing: null, floors: 32, units_residential: 125, units_other: 0, units_total: 125 },
    { name: 'B', wing: null, floors: 30, units_residential: 124, units_other: 0, units_total: 124 }],
  builder: { name: 'Eden Developers', count: 6, record_ok: true, with_dates: 5, moved_later: 1, avg_months_later: 6, projects: [] },
  same_area: [
    { name: 'Gera World of Joy', slug: 'gera-world-of-joy', completion_now: '2029-06-30', price_from: 9_500_000, bhk: '2, 3 BHK' },
    { name: 'Kharadi Heights', slug: 'kharadi-heights', completion_now: null }],
  profile: { read_at: '2026-10-19', photos: [], plans: [], highlights: [
    { topic: 'homes', text: '3 and 4 BHK homes', official: true, sources: SRC },
    { topic: 'clubhouse', text: 'A 30,000 sq ft clubhouse', official: true, sources: SRC }] },
}

describe('project page v2: each fact once, in the order a buyer asks', () => {
  it('heads the page with the marketed name and phase, the area and the MahaRERA number, and the four chips', () => {
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Park Eden Phase I, Kharadi')
    expect(screen.getByTestId('regno')).toHaveTextContent('P52100055555')
    expect(screen.queryByTestId('chip-bhk')).toBeNull()   // the sizes are in the line under the name now, not a tile
    expect(screen.getByTestId('hero-key-facts')).toHaveTextContent('3, 4 BHK')
    expect(screen.getByTestId('chip-price')).toHaveTextContent('from ₹1.99 Cr')
    expect(screen.getByTestId('chip-possession')).toHaveTextContent('Feb 2031')
    expect(screen.getByTestId('chip-booked')).toHaveTextContent('Booked27 of 249')
    expect(screen.getByTestId('chip-booked')).toHaveTextContent('11 booked in the last 60 days')
    expect(within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Book a site visit' })).toHaveAttribute('href', '#visit')
  })

  it('books a site visit as a choice in the one enquiry form, with the visit as its topic', () => {
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    expect(document.querySelectorAll('section[id="enquire"], section[id="visit"]')).toHaveLength(1)
    const visit = document.getElementById('visit')!
    expect(document.getElementById('enquire')).toContainElement(visit)
    // the buyer reads the page's name; the team's topic keeps the MahaRERA filing name and number
    expect(visit).toHaveAttribute('data-title', 'Book a site visit to Park Eden')
    expect(visit).toHaveAttribute('data-topic', 'Site visit: PARK EDEN PHASE I (MahaRERA P52100055555)')
    expect(visit).toHaveAttribute('data-submit', 'Book a site visit')
  })

  it('never says the date moved when MahaRERA\'s extension is the only change, and never "homes are available"', () => {
    const { container } = render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    const ext = "The completion date filed with MahaRERA is 28 Feb 2031; MahaRERA's August 2026 order added 4 months to it (the builder has not moved it)."
    expect(screen.getByTestId('project-answer')).toHaveTextContent(ext)
    expect(screen.getByTestId('project-answer')).toHaveTextContent('MahaRERA shows 27 of 249 homes booked.')
    expect(screen.getByTestId('possession')).toHaveTextContent('Builder has not moved it (MahaRERA added 4 months)')
    expect(screen.getByTestId('chip-possession')).toHaveTextContent('Builder has not moved it (MahaRERA added 4 months)')
    expect(within(screen.getByTestId('possession')).getByRole('heading', { level: 3 })).toHaveTextContent(/^Possession date$/)
    // what the reader sees (the structured data is the SEO work's, and keeps the old summary as its description for now)
    const seen = container.cloneNode(true) as HTMLElement
    seen.querySelectorAll('script').forEach((s) => s.remove())
    expect(seen).not.toHaveTextContent(/moved from|Moved \d+ months? later|homes are available/)
    // the FAQ (on the page and in FAQPage) says it the same way; the date neither moved nor passed, so no "ask in writing" line
    const said = screen.getAllByText(/^The completion date filed with MahaRERA is 28 Feb 2031; /)
    expect(said.length).toBeGreaterThan(0)
    said.forEach((x) => expect(x).not.toHaveTextContent('Ask the builder'))
  })

  it('shows prices and sizes with ₹ per sq ft, the source and day, the area rate and the ask for the offer', () => {
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    const rows = screen.getAllByTestId('price-row')
    expect(rows[0]).toHaveTextContent('3 BHK')
    expect(rows[0]).toHaveTextContent('₹1.99 Cr – ₹2.3 Cr')
    expect(rows[0]).toHaveTextContent('1,150 sq ft₹17,304/sq ft')
    // the kind of source, never a site's name (owner 2026-10-30: no portals or builder domains printed on our pages)
    expect(screen.getByTestId('price-notes')).not.toHaveTextContent("builder's site")   // said once, in Sources
    expect(screen.getByTestId('prices')).not.toHaveTextContent('parkeden.example')
    expect(screen.getByTestId('area-rate')).toHaveTextContent('Kharadi middle rate ₹12,400/sq ft, all inclusive, across 14 projects')
    // one ask in the prices, a link to the form right under them: the "Get the exact price" panel is gone (owner 2026-12-27)
    expect(screen.queryByTestId('price-help')).toBeNull()
    expect(screen.getByRole('link', { name: "Get today's price" })).toHaveAttribute('href', '#enquire')
  })

  it('shows an "All homes" price as "Homes", with no BHK chip and no "All homes BHK"', () => {
    const p: RegisterProject = { ...EDEN, prices: { read_at: null, rows: [{ bhk: 'All homes', from_inr: 19_900_000, to_inr: null, official: true, sources: SRC }] } }
    const { container } = render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />)
    expect(container).not.toHaveTextContent('All homes BHK')
    expect(screen.queryByTestId('chip-bhk')).toBeNull()
    expect(screen.getByTestId('chip-price')).toHaveTextContent('from ₹1.99 Cr')
    expect(screen.getByTestId('price-row')).toHaveTextContent(/^Homes/)
    expect(screen.getByTestId('project-answer')).toHaveTextContent('Homes from ₹1.99 Cr')
  })

  // spec Part 3 (2026-12-18): the straight-line work hubs disagreed with Commute's road times, so Location keeps only what is nearby
  it('gives the location what is nearby, with no straight-line work hubs list', () => {
    const facts = { nearby: [{ label: 'Hospital', name: 'Columbia Asia', km: 1.4 }], nearby_sources: [{ name: 'OpenStreetMap', url: 'https://osm.org' }] } as never
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={facts} />)
    expect(screen.queryByTestId('commute')).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Work hubs' })).toBeNull()
    expect(screen.getByTestId('nearby')).toHaveTextContent('Columbia Asia')
    expect(screen.getByTestId('distance-note')).toHaveTextContent(/Straight-line distances/)
  })

  it('keeps the nearby places inside a phone screen, long names wrapping rather than widening the page', () => {
    // a grid item is as wide as its longest unbroken line unless min-w-0; a one-line (truncate) name widened the whole page
    // on a phone, pushed the distances off screen and stretched the fixed WhatsApp bar past the edge
    const facts = { nearby: [{ label: 'College', name: 'G.H. Raisoni College of Engineering & Management', km: 1.4 }] } as never
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={facts} />)
    expect(screen.getByTestId('nearby-col')).toHaveClass('min-w-0')
    const name = screen.getByText('G.H. Raisoni College of Engineering & Management')
    expect(name).not.toHaveClass('truncate')
    expect(name).not.toHaveClass('whitespace-nowrap')
    expect(screen.getByTestId('nearby')).toHaveTextContent('1.4 km')
  })

  it('lists the amenities without a bullet repeating the BHK chip', () => {
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    const h = screen.getByTestId('highlights')
    expect(within(h).getByRole('heading', { level: 2 })).toHaveTextContent(/^Amenities$/)
    expect(h).toHaveTextContent('A 30,000 sq ft clubhouse')
    expect(h).not.toHaveTextContent('3 and 4 BHK homes')
  })

  it('shows the model\'s sections under About and never the old summary; with no sections there is no About', () => {
    const { unmount } = render(<RegisterProjectPage p={{ ...EDEN, sections: [{ heading: 'Location', text: 'On the road to the IT parks.' }] }} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('about')).getByRole('heading', { level: 2 })).toHaveTextContent(/^About the project$/)
    expect(screen.getByTestId('about')).toHaveTextContent('On the road to the IT parks.')
    expect(screen.queryByText(EDEN.paragraph)).toBeNull()
    unmount()
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('about')).toBeNull()
    expect(screen.queryByRole('heading', { name: /^About / })).toBeNull()
  })

  it('checks everything in one "RERA details" section, the whole project\'s count labelled beside the registration\'s', () => {
    const facts = { maharera: { rera_no: 'P52100055555', url: 'https://x', project_type: 'Residential' } } as never
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={facts} />)
    const record = screen.getByTestId('record')
    expect(within(record).getByRole('heading', { level: 2 })).toHaveTextContent(/^MahaRERA record/)
    for (const id of ['possession', 'tower-by-tower', 'web-facts']) expect(record).toContainElement(screen.getByTestId(id))
    // "Check before you book" is never folded: it sits open beside the record, not in it
    expect(record).not.toContainElement(screen.getByTestId('cautions'))
    expect(screen.getByTestId('cautions').closest('details')).toBeNull()
    expect(within(record).getByText('2 in this registration')).toBeInTheDocument()
    expect(record).toHaveTextContent('5 in the whole project')
    expect(record).not.toHaveTextContent("builder's site")
    expect(within(screen.getByTestId('web-facts')).queryByText('Towers')).toBeNull()   // said once, beside MahaRERA's count
    expect(screen.getByTestId('web-facts')).toHaveTextContent('7 acres')
    expect(record).toHaveTextContent('Eden Developers: track record')
    expect(within(record).getByText('Residential')).toBeInTheDocument()
    // the old side-column blocks are gone: no second "checked" panel and no separate web-facts or builder section
    expect(screen.queryByRole('heading', { name: 'Checked for you' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'About the builder' })).toBeNull()
  })

  it('compares the area\'s other projects by price from, BHK and possession', () => {
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null} />)
    const compare = screen.getByTestId('compare')
    expect(within(compare).getByRole('heading', { level: 2 })).toHaveTextContent('Other projects in Kharadi')
    expect(within(compare).getByRole('link', { name: /Gera World of Joy/ })).toHaveTextContent('from ₹95 L 2, 3 BHK · possession Jun 2029')
    expect(within(compare).getByRole('link', { name: /Kharadi Heights/ })).toHaveTextContent(/^Kharadi Heights$/)
  })

  it('keeps the sections in the v3 order: prices, the form and plans before the photos (spec Part 3 and the contact redesign, 2026-12-18)', () => {
    // a plans section shows only when there are plans (2026-12-17: no empty "not found yet" section)
    const profile = { ...EDEN.profile!, photos: [PHOTO('/m/a.webp', 'builder'), PHOTO('/m/b.webp', 'builder')], plans: [PHOTO('/m/plan.webp', 'builder')] }
    render(<RegisterProjectPage p={{ ...EDEN, profile, sections: [{ heading: 'The project', text: 'x' }] }} siteUrl="https://avasetu.in" facts={null} />)
    const order = [document.getElementById('project-hero')!, screen.getByTestId('project-answer'),
      screen.getByTestId('prices-section'), document.getElementById('enquire')!, screen.getByTestId('plans'), screen.getByTestId('photos'),
      screen.getByRole('heading', { name: 'Location' }), screen.getByTestId('highlights'), screen.getByTestId('about'), screen.getByTestId('record'),
      screen.getByTestId('compare'), screen.getByRole('heading', { name: 'FAQ' })]
    order.slice(1).forEach((el, i) => expect(order[i].compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy())
    expect(screen.getByTestId('plans')).toHaveTextContent('Floor plans')
  })

  it('shows nothing for the new fields when the backend has not sent them', () => {
    const p: RegisterProject = { ...P, prices: { read_at: null, rows: [{ bhk: '2 BHK', from_inr: 6_900_000, to_inr: null, official: false,
      sources: [{ site: 'a.example', url: null }] }] } }
    const { container } = render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('area-rate')).toBeNull()
    expect(screen.queryByTestId('commute')).toBeNull()
    expect(screen.queryByTestId('area-compare')).toBeNull()
    expect(screen.getByTestId('chip-booked')).toHaveTextContent(/^Booked244 of 416$/)
    expect(screen.getByTestId('price-row')).not.toHaveTextContent('/sq ft')
    expect(within(screen.getByTestId('compare')).getByRole('link', { name: /Kesnand Greens/ })).toHaveTextContent('possession Mar 2029')
    expect(container).not.toHaveTextContent(/undefined|null|NaN/)
  })
})

describe('what changed, as we read it (seo-system.md 8b, H1)', () => {
  const moves = [{ seen_on: '2025-09-15', from: '2028-12-31', to: '2029-06-30', blanket: false },
    { seen_on: '2026-08-01', from: '2029-06-30', to: '2029-10-30', blanket: true }]
  const readings = [{ on: '2026-07-03', booked: 212 }, { on: '2026-09-02', booked: 230 }, { on: '2026-10-03', booked: 244 }]

  it('shows the dated booking readings with a chart and every date change, naming MahaRERA\'s order as not the builder', () => {
    render(<RegisterProjectPage p={{ ...P, booked_readings: readings, completion_moves: moves }} siteUrl="https://avasetu.in" facts={null} />)
    const h = screen.getByTestId('history')
    expect(within(h).getByTestId('booked-history')).toHaveTextContent('32 more homes booked between 3 Jul 2026 and 3 Oct 2026: 212 to 244, of 416 homes.')
    expect(within(h).getByTestId('booked-chart')).toHaveAttribute('aria-label', 'Homes booked: 212 on 3 Jul 2026, 244 on 3 Oct 2026')
    expect(within(h).getByText('3 Oct 2026: 244 booked')).toBeInTheDocument()
    const dates = within(h).getByTestId('date-history')
    expect(dates).toHaveTextContent('31 Dec 2028 → 30 Jun 2029, filed by the builder; we saw it on 15 Sep 2025')
    expect(dates).toHaveTextContent("30 Jun 2029 → 30 Oct 2029, by MahaRERA's August 2026 order for most projects (not the builder)")
    expect(within(h).getByTestId('history-source')).toHaveTextContent('Read by Avasetu from MahaRERA on each date shown.')
  })

  it('shows no history block without two readings or a date change', () => {
    render(<RegisterProjectPage p={{ ...P, booked_readings: readings.slice(0, 1), completion_moves: [] }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('history')).toBeNull()
  })
})

describe("the listing agent's videos", () => {
  it('plays the sample-flat videos from the agent site under the pictures, and nothing that is not an https mp4', () => {
    const facts = { offer: { ...OFFER, agent: { slug: 'house-deal', name: 'House Deal', listing_id: 'l1' }, videos: [
      { url: 'https://house-deal.com/wp-content/uploads/3bhk-sample-flat.mp4', label: '3 BHK sample flat' },
      { url: 'javascript:alert(1)', label: 'bad' }] } } as never
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={facts} />)
    const box = screen.getByTestId('videos')
    expect(box).toHaveTextContent('Sample flat video')
    expect(box).toHaveTextContent('3 BHK sample flat · from House Deal')
    const v = box.querySelectorAll('video')
    expect(v).toHaveLength(1)
    expect(v[0]).toHaveAttribute('src', 'https://house-deal.com/wp-content/uploads/3bhk-sample-flat.mp4#t=0.1')
  })

  it('shows no video section without videos', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
    expect(screen.queryByTestId('videos')).toBeNull()
  })
})

describe('the listing agent at the top', () => {
  it("names a partner agent under the hero and opens their page for the listing; Avasetu's own listing gets no line", () => {
    const hd = { offer: { ...OFFER, agent: { slug: 'house-deal', name: 'House Deal', listing_id: 'l1' } } } as never
    const { unmount } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={hd} />)
    const line = screen.getByTestId('listed-by')
    expect(line).toHaveTextContent('Listed by House Deal')
    expect(within(line).getByRole('link', { name: /See it on House Deal's page/ })).toHaveAttribute('href', '/agent/house-deal/listings/l1')
    expect(within(line).getByRole('link', { name: 'House Deal' })).toHaveAttribute('href', '/agent/house-deal')   // Google's way to the agent's site
    // our partner, with its MahaRERA agent number and the way to its people (owner 2026-12-29)
    expect(line).toHaveTextContent('Our partner · MahaRERA agent A031262502865')
    expect(within(line).getByRole('link', { name: 'Meet their team' })).toHaveAttribute('href', '/agent/house-deal#team')
    unmount()
    const own = { offer: { ...OFFER, agent: { slug: 'avasetu', name: 'Avasetu', listing_id: 'l2' } } } as never
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={own} />)
    expect(screen.queryByTestId('listed-by')).toBeNull()
  })
})

describe("on the agent's own listing page", () => {
  const listing = (id: string, title: string) => ({ id, title, price_inr: 12_000_000, transaction: 'sale', locality: 'Kharadi', city: 'Pune',
    bhk: 2, property_type: 'apartment', carpet_sqft: 800, media: [], amenities: [], status: 'live' }) as never
  it("sells the agent's own homes and links to no other project, builder or area page", () => {
    const { container } = render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={SHEET}
      seller={{ slug: 'house-deal', name: 'House Deal', home: '/agent/house-deal', listingId: 'l1',
        others: [listing('l2', 'Venkatesh Vanaya'), listing('l3', 'Shubh Tristar')] }} />)
    const more = screen.getByTestId('more-from-agent')
    expect(more).toHaveTextContent('More from House Deal')
    expect(more.querySelector('a[href="/agent/house-deal/listings/l2"]')).not.toBeNull()
    const hrefs = [...container.querySelectorAll('a[href]')].map((a) => a.getAttribute('href') || '')
    expect(hrefs.filter((h) => h.startsWith('/') && !h.startsWith('/agent/house-deal'))).toEqual([])
    expect(screen.queryByTestId('compare')).toBeNull()
    expect(screen.queryByTestId('same-promoter')).toBeNull()
  })

  it("shows the listing's own pictures when the kept facts carry none for it (no record, or a record with no offer)", () => {
    const { container } = render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={null}
      seller={{ slug: 'house-deal', name: 'House Deal', home: '/agent/house-deal', listingId: 'l1',
        photos: ['/uploads/images/hd-vtp-aurelia-01.jpg', '/uploads/images/hd-vtp-aurelia-02.jpg'] }} />)
    expect(container.querySelector('img[src="/uploads/images/hd-vtp-aurelia-01.jpg"]')).not.toBeNull()
    expect(container.querySelector('img[src="/uploads/images/hd-vtp-aurelia-02.jpg"]')).not.toBeNull()
  })
})

// a project beside the rest of its area (backend pages.area_compare): what no single MahaRERA or portal record says
describe('the project against its area', () => {
  const compare = { place: 'Wagholi', booked: { pct: 59, area_pct: 41, projects: 12 }, moved: { months: 14, area_moved: 9, area_with_dates: 31 } }

  it('shows the share booked and the date move beside the area, dated, and says the counts are the builders\' own', () => {
    render(<RegisterProjectPage p={{ ...P, area_compare: compare }} siteUrl="https://avasetu.in" facts={null} />)
    const box = screen.getByTestId('area-compare')
    expect(box).toHaveTextContent('Beside other Wagholi projects')
    expect(box).toHaveTextContent('59%The middle of 12 Wagholi projects registered within a year of it: 41%.')
    expect(box).toHaveTextContent('Moved 14 months later9 of 31 Wagholi projects being built moved theirs 3 months or more.')
    expect(screen.getByTestId('area-compare-note')).toHaveTextContent('From MahaRERA records read 3 Oct 2026.')
    expect(screen.getByTestId('area-compare-note')).toHaveTextContent("Homes booked are the builders' own quarterly counts.")
    expect(box).not.toHaveTextContent('/sq ft')
  })

  it('shows only the parts the backend could compare, and says a date the builder kept was not moved', () => {
    render(<RegisterProjectPage p={{ ...P, area_compare: { ...compare, booked: null, moved: { months: 0, area_moved: 9, area_with_dates: 31 } } }}
      siteUrl="https://avasetu.in" facts={null} />)
    const box = screen.getByTestId('area-compare')
    expect(box).toHaveTextContent('Not moved by the builder')
    expect(box).not.toHaveTextContent(/Homes booked/)
  })
})

// offices or shops only (backend pages.homes): Aastha Business Bay read "14 of 28 homes booked" with no home in it (2026-11-03)
describe('a page for offices or shops', () => {
  const office: RegisterProject = { ...P, name: 'Aastha Business Bay', units_total: 28, units_booked: 14, homes: false, indexable: false }

  it('says units, never homes, in the answer, the record and the FAQ', () => {
    render(<RegisterProjectPage p={office} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('project-answer')).toHaveTextContent('MahaRERA shows 14 of 28 units booked.')
    expect(screen.getByTestId('project-answer')).not.toHaveTextContent('homes booked')
    expect(screen.getByText('Units booked')).toBeInTheDocument()
    expect(projectFaq(office).map((f) => f.q)).toContain('How many units in Aastha Business Bay are booked?')
  })

  it('a home project still says homes', () => {
    expect(projectFaq(P).map((f) => f.q)).toContain('How many homes in Rohan Abhilasha 4 are booked?')
  })

  // Tech Tower, Kharadi: "Homes in Kharadi" in the search description of a page with no home (2026-12-29); its form is in
  // components.test.tsx, since this file replaces the form
  it('never calls them homes in the search description or the FAQ', () => {
    const shops: RegisterProject = { ...office, use: 'commercial', completion_now: null, completion_at_registration: null, units_booked: null }
    expect(registerDescription(shops)).not.toMatch(/\bHomes\b|BHK/)
    expect(projectFaq(shops).map((f) => f.q)).toContain('How many shops and offices are there in Aastha Business Bay?')
  })
})

describe('chatWhatsAppUrl', () => {
  const before = process.env.NEXT_PUBLIC_WHATSAPP_NUMBER
  afterEach(() => { process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = before })

  it("is the WhatsApp assistant's number, not the legal pages' contact", () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { chatWhatsAppUrl } = require('@/lib/site/links')
    process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = '919834256406'
    expect(chatWhatsAppUrl()).toBe('https://wa.me/919834256406')
    process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = ''
    expect(chatWhatsAppUrl()).toBeNull()
  })
})

// spec Part 3 (2026-12-18): a buyer reaches the price before the pictures, videos and long reads, on a phone and a desktop alike
describe('the order of a project page', () => {
  const pic = (n: number) => ({ url: `/uploads/eden-${n}.jpg`, width: 800, height: 600, alt: `Eden ${n}`, site: 'eden.example', page_url: null, source: 'builder' as const })
  const PICTURED: RegisterProject = { ...EDEN,
    read: { text: 'A quarter of the homes are booked.', on: '2026-11-03' },
    points: [{ label: 'One', text: 'First point.' }, { label: 'Two', text: 'Second point.' }, { label: 'Three', text: 'Third point.' },
      { label: 'Four', text: 'Fourth point.' }, { label: 'Five', text: 'Fifth point.' }],
    profile: { ...EDEN.profile!, photos: [1, 2, 3, 4, 5, 6].map(pic), plans: [{ ...pic(9), alt: 'Eden 3 BHK plan' }] } }
  const before = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)

  it('puts the summary, then prices, sizes and floor plans, before the photos', () => {
    const { container } = render(<RegisterProjectPage p={PICTURED} siteUrl="https://avasetu.in" facts={null} />)
    const at = (id: string) => container.querySelector(`#${id}`)!
    expect(before(at('project-insights'), at('project-prices'))).toBe(true)
    expect(before(at('project-prices'), at('project-floor-plans'))).toBe(true)
    expect(before(at('project-floor-plans'), at('project-photos'))).toBe(true)
    expect(before(at('project-photos'), at('project-location'))).toBe(true)
    expect(before(at('project-location'), at('project-record'))).toBe(true)
    expect(before(at('project-record'), at('project-faq'))).toBe(true)
  })

  it('opens with one summary block of at most three points, Avasetu\'s read leading it', () => {
    render(<RegisterProjectPage p={PICTURED} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getAllByTestId('project-points')).toHaveLength(1)
    const block = screen.getByTestId('project-points')
    expect(within(block).getByTestId('avasetu-read')).toHaveTextContent("Avasetu's read (from MahaRERA data, 3 Nov 2026): A quarter of the homes are booked.")
    expect(within(block).getAllByRole('listitem')).toHaveLength(3)
    expect(block).not.toHaveTextContent('Fourth point.')
    expect(screen.getAllByText(/Avasetu.s read/)).toHaveLength(1)
  })

  it('names the sections in the bar in the page\'s own order', () => {
    render(<RegisterProjectPage p={PICTURED} siteUrl="https://avasetu.in" facts={null} />)
    const nav = screen.getByRole('navigation', { name: 'Project sections' })
    const labels = within(nav).getAllByRole('link').map((a) => a.textContent)
    // five items at most, in the page's order; a section the page lacks is not listed (step 3 of the phone page)
    expect(labels.length).toBeLessThanOrEqual(5)
    expect(labels.slice(0, 3)).toEqual(['Prices', 'Floor plans', 'Photos'])
    expect(labels.indexOf('Prices')).toBeLessThan(labels.indexOf('Photos'))
    expect(labels.indexOf('Photos')).toBeLessThan(labels.indexOf('Location'))
    expect(labels.indexOf('Location')).toBeLessThan(labels.indexOf('MahaRERA'))
    // and the sections stand in the same order in the HTML: prices before the photos
    const at = (id: string) => document.getElementById(id)!
    expect(at('project-prices').compareDocumentPosition(at('project-photos')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('previews the photos in one row on a desktop, with no full-width first photo, and keeps every photo in the page', () => {
    const { container } = render(<RegisterProjectPage p={PICTURED} siteUrl="https://avasetu.in" facts={null} />)
    const grid = within(container.querySelector('#project-photos')!).getByTestId('photo-grid')
    expect(grid).toHaveClass('sm:grid-cols-4')
    // a phone swipes the same row with CSS scroll-snap, no slider script
    expect(grid).toHaveClass('snap-x', 'overflow-x-auto')
    expect(grid.firstElementChild).toHaveClass('snap-start')
    expect(grid.firstElementChild).not.toHaveClass('sm:col-span-3')
    // the rest wait in the page's own HTML behind "See all", so search engines still read them
    expect(container.querySelector('#project-photos')!.querySelectorAll('img').length).toBeGreaterThanOrEqual(5)
  })
})

describe('the way to the NRI buying page', () => {
  it('is on a home project page, and not on an agent\'s own page', () => {
    const { unmount } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('nri-link')).getByRole('link')).toHaveAttribute('href', '/nri')
    unmount()
    render(<RegisterProjectPage p={EDEN} siteUrl="https://avasetu.in" facts={SHEET} seller={{ slug: 'house-deal', name: 'House Deal', home: '/agent/house-deal', listingId: 'l1', others: [] }} />)
    expect(screen.queryByTestId('nri-link')).toBeNull()
  })
})
