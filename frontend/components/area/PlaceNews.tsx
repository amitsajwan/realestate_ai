import React from 'react'
import AreaLatest from '@/components/localities/AreaLatest'
import { getAreaNews, getAreaPosts, type AreaNews, type AreaPost } from '@/components/localities/areaFeed'
import { AreaTrackers } from '@/components/news/Trackers'
import { fetchTrackers, type Tracker } from '@/lib/news/trackers'
import { KEEP_S } from '@/lib/site/api'

export interface PlaceNewsData { trackers: Tracker[]; posts: AreaPost[]; news: AreaNews[] }

/** A place's news, trackers and our posts (docs/plan/newsroom-pune-wide.md step 6). The newsroom places a story anywhere in Pune,
 *  and `/public/news?area=` takes any place's key, so every place page asks; an outage gives empty lists and the page stays. The
 *  trackers count only when one of them names this place, as one of our areas or among its places: the city-wide ones alone are
 *  not this place's news. */
export async function getPlaceNews(place: { key: string; slug: string }): Promise<PlaceNewsData> {
  const ref = { key: place.key, slug: place.slug }
  const [trackers, posts, news] = await Promise.all([
    fetchTrackers(place.key, KEEP_S).catch(() => [] as Tracker[]),
    getAreaPosts(ref, 4).catch(() => [] as AreaPost[]),
    getAreaNews(ref, 5).catch(() => [] as AreaNews[]),
  ])
  const own = trackers.some((t) => (t.areas ?? []).some((a) => a.slug === place.slug) || (t.places ?? []).some((p) => p.slug === place.slug))
  return { trackers: own ? trackers : [], posts, news }
}

/** "<place> news": left out when the place has nothing of its own. */
export default function PlaceNews({ name, data }: { name: string; data: PlaceNewsData }) {
  const { trackers, posts, news } = data
  if (!trackers.length && !posts.length && !news.length) return null
  return (
    <section aria-labelledby="place-news-title" className="mt-10" data-testid="place-news">
      <h2 id="place-news-title" className="text-2xl font-bold text-slate-900">{name} news</h2>
      <AreaTrackers name={name} items={trackers} />
      <AreaLatest name={name} posts={posts} news={news} />
    </section>
  )
}
