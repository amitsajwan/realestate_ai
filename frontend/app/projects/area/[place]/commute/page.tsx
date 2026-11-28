import type { Metadata } from 'next'
import { ResearchPage, researchMetadata, type ResearchProps } from '@/components/site/research/PlaceResearchPage'

// /projects/area/<place>/commute: the place's commute research (components/site/research/PlaceResearchPage). A static segment, so it is
// served before the area lists' catch-all ([...facet]). Rendered on first visit, then kept for an hour like the research.
export const revalidate = 600   // a research page turns found within minutes of its research (lib/site/research.ts PAGE_REVALIDATE)
export const dynamicParams = true
export async function generateStaticParams(): Promise<{ place: string }[]> {
  return []
}

export async function generateMetadata({ params }: ResearchProps): Promise<Metadata> {
  return researchMetadata('commute', params)
}

export default function Page({ params }: ResearchProps) {
  return <ResearchPage kind="commute" params={params} />
}
