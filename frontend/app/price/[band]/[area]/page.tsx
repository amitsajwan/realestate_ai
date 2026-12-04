import type { Metadata } from 'next'
import FilterPage, { filterMetadata } from '@/components/marketing/FilterPage'
import { type AnyFilter, BANDS } from '@/lib/site/filters'

export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)

/** Each page is made on its first visit and then kept, remade in the background at most once per `revalidate`. Without this
 *  (an empty list) a page with a [segment] is rendered on every visit and sent `no-store` (Next 16, generateStaticParams). */
export async function generateStaticParams() {
  return []
}


type Props = { params: Promise<{ band: string; area: string }> }

function filter(slug: string): AnyFilter | null {
  const band = BANDS.find((b) => b.slug === slug)
  return band ? { kind: 'band', band } : null
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { band, area } = await params
  return filterMetadata(filter(band), area)
}

export default async function Page({ params }: Props) {
  const { band, area } = await params
  return <FilterPage filter={filter(band)} areaSlug={area} />
}
