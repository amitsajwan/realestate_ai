import type { Metadata } from 'next'
import { WatchPage, watchMetadata } from './watch'

export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)
export const dynamicParams = true

/** Each page is made on its first visit and then kept, remade in the background at most once per `revalidate`. Without this
 *  (an empty list) a page with a [segment] is rendered on every visit and sent `no-store` (Next 16, generateStaticParams). */
export async function generateStaticParams() {
  return []
}


type Props = { params: Promise<{ slug: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return watchMetadata((await params).slug, null)
}

/** The project's first video on a page of its own (./watch.tsx). */
export default async function ProjectVideoPage({ params }: Props) {
  return WatchPage({ slug: (await params).slug, key: null })
}
