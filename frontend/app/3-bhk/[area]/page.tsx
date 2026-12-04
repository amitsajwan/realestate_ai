import type { Metadata } from 'next'
import FilterPage, { filterMetadata } from '@/components/marketing/FilterPage'
import type { AnyFilter } from '@/lib/site/filters'

export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)

/** Each page is made on its first visit and then kept, remade in the background at most once per `revalidate`. Without this
 *  (an empty list) a page with a [segment] is rendered on every visit and sent `no-store` (Next 16, generateStaticParams). */
export async function generateStaticParams() {
  return []
}


type Props = { params: Promise<{ area: string }> }
const FILTER: AnyFilter = { kind: 'bhk', bhk: 3 }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return filterMetadata(FILTER, (await params).area)
}

export default async function Page({ params }: Props) {
  return <FilterPage filter={FILTER} areaSlug={(await params).area} />
}
