# Newsroom for all of Pune

Owner's ask (2026-12-18): "now we are full Pune, fix all the old stories, news and future stories, and the newsroom. It needs proper
architecture and thinking." The trigger: `/news/colosseum-959-homes-in-talegaon-registered-with-maharera-9860b4`, a Talegaon story,
asked "Looking in Kharadi?" at its foot.

## What we found

The site has covered every place in Pune since 2026-10-04 (`core/pune_places.py`: 99 places in 7 zones, each with a page once
it has projects). The newsroom grew up on three east Pune areas and never got one answer to **"where is this story?"**. Each part kept
its own list:

| Where | List it used | Effect |
|---|---|---|
| `presentation.py` `AREA_NAMES`, `AREA_TAGS` | Kharadi, Upper Kharadi, Wagholi | cards, captions and hashtags dropped every other place, even Hinjawadi |
| `stages/draft.py`, `stages/article.py` | the same three | the writer was told "Area: Pune" for a Wakad story |
| `public.py` `_area_keys` | the 8 areas of `core/areas.py` | the site got no place for Talegaon, Chakan, Hadapsar, ... |
| `original.area_keys` | the record's `locality` (8 areas) | our own launch and date-move stories outside those 8 stored no place, though the record knew it (`pune_place`) |
| `stages/filter.py` | kept a story about any Pune place as a "Pune story", **with no place** | a Talegaon story looked like a story about nowhere |
| `frontend/components/news/InterestStrip.tsx` | an empty place list became Kharadi | "Looking in Kharadi?" under a Talegaon story |
| `digest.py`, `cards.py`, `captions.py` | "Kharadi and Wagholi this week", `#Kharadi #Wagholi` on every digest | the weekly roundup named two areas whatever was inside |
| `sources/google_news.py`, `policy.AREA_KEYWORDS` | searches for Kharadi, Wagholi, Upper Kharadi and some corridors | still true: we look for news in the east and find the rest of Pune only by chance (open, step 3) |
| `topics.OTHER_LOCALITIES`, `register.py`, `roundup.py`, `trackers.py` | "other localities" = not ours | still true: the language of "our areas" vs the rest (open, steps 3 to 5) |

The cause wasn't one bug. "Our areas" (the 8 we write guides for) and "Pune" (everything we cover) are two different ideas, and
the newsroom only had a word for the first.

## The decision

1. **A story's place is a Pune place** (`pune_places` key: `talegaon`, `hinjawadi`, `upper_kharadi`). Our 8 areas are places too
   (same keys), so nothing stored is invalid. `relevance.areas` keeps its name and now holds pune_places keys.
2. **One answer, one file**: `newsroom/places.py`. `keys(doc)` is the story's places; every reader uses it: the public API,
   cards, captions, hashtags, the writer's prompt and the project links. No other file keeps a list of area names.
3. **Decided on each read**, like `public.grounded`: stored places, else the `Place:` fact of a story from our records, else the
   places its headline names (longest name first: "Upper Kharadi" is not also "Kharadi"). Old stories are fixed without touching
   Mongo, and a better rule later fixes them all again.
4. **No place is better than a borrowed one.** A story about Pune as a whole (Ring Road, home-loan rates, the weekly digest) has
   no place and says "Pune". Nothing ever falls back to Kharadi.
5. **A link only to a page that exists**: the site links one of our areas to its page, another place to its project list
   when it has projects, else names it in plain text (`frontend/lib/news/placeLinks.ts`).
6. Our 8 areas stay special where they are special: written guides, interest buttons to their own pages, area maps. That is
   *depth*, not *coverage*: the newsroom covers all of Pune at the same standard.

## How the pipeline reads now

```
sources ─► filter: is it a Pune buyer's story? (unchanged gates) ─► places: where is it? (places.py, stored as relevance.areas)
       ─► research ─► write (told the place) ─► check ─► review ─► publish (place hashtag) ─► site (place link, interest strip)
                                       stories from our records (desk/original.py) store the record's pune_place
```

## Steps

1. **DONE 2026-12-18: one place model.** `places.py`; presentation, draft, article, samples, public API (each place with `zone`),
   cards, captions, digest ("Pune this week", no east hashtags), `original.area_keys` (the record's `pune_place`), the filter
   tagging a kept story with the places its headline names (tagging only: the gates and the audit reason are unchanged), and
   `store.projects_in` matching `pune_place` too. Site: no Kharadi fallback, place links only to real pages. Tests:
   `tests/modules/newsroom/test_places.py`, `frontend/__tests__/news/news-site.test.tsx`.
2. **Old stories: check after deploy.** Nothing to migrate (step 1 reads them afresh). After the deploy, count the public stories
   with no place and read 20 of them: each should be about Pune as a whole. A story placed wrongly by its headline is corrected
   with the newsroom's correction tool (`news_correct`), which leaves a public note, never silently.
3. **DONE 2026-12-18: sources for every zone.** `google_news.build_queries(now)`: the trackers' searches first, then 15 zone hubs every
   round (Kharadi, Wagholi, Hadapsar, Kondhwa; Hinjawadi, Wakad, Baner; Pimpri Chinchwad, Moshi; Talegaon, Chakan; Sinhagad Road,
   Kothrud; Shivajinagar; Baramati), the city-wide buyer searches, then every other place by turns, zone after zone, filling the
   round to 83 searches, its length before (13 a round today, so each place about every 18 hours). A place is searched as
   `"<name>" Pune` (`search_term`, news spellings like Hinjewadi; Camp, Deccan, Sus and Airport Road are too common to search
   alone). The east-only searches went: EON IT Park, WTC, Nagar Road, Kharadi bypass, "Pune metro Kharadi", Kharadi traffic,
   Lohegaon and Wagholi water supply. The filter is unchanged (a Pune place in the headline with a buyer pillar is kept).
   Tests: `tests/modules/newsroom/test_zone_searches.py`.
4. **Retire "other localities".** `topics.OTHER_LOCALITIES` and `policy.AREA_KEYWORDS` decide whether a story is "ours"
   by east Pune names. With every place ours, the subject rule becomes "the place in the headline is the story's place" (places.py
   already reads it that way). Pin today's keep and drop decisions on the filter's test set first, then move. Behaviour must not
   change in the move commit (CLAUDE.md rule 8).
5. **Trackers, roundup and register by place.** DONE 2026-12-18 for trackers: `/public/trackers?area=` takes any Pune place's
   key or slug and keeps the trackers whose `places` name it (Purandar airport on Saswad's page, the Sinhagad Road flyover on Karve
   Nagar's), as well as those naming one of our areas, plus the city-wide rates; the place page shows them (`PlaceNews.tsx`).
   Tests: `test_trackers.py`, `frontend/__tests__/site/place-news.test.tsx`. Decided 2026-12-18 (owner: "Keep our 8 areas"): `roundup.py`
   (the monthly MahaRERA post) stays with our 8 areas and lists every project in them. Pune-wide it could list hundreds of
   projects in a month, so widening it would first need a limit on how many the post names.
6. **DONE 2026-12-18: news on place pages.** Every `/pune/<place>` page, not only a hub, shows "<place> news": the place's
   stories (`/public/news?area=<key>`), its trackers when one names it, and our posts (`components/area/PlaceNews.tsx`), left out
   when it has none. Test: `frontend/__tests__/site/place-news.test.tsx`.
7. **DONE 2026-12-18: balance.** The newsroom posts one story a day (`policy.DAILY_CAP`), so a per-zone daily cap would never
   bite: instead the next post is the waiting story from the zone posted least in the last 7 days, ties in the order collected
   (`places.fair_order`, `pipeline._publish`, `FAIR_DAYS`); a story about Pune as a whole counts as a zone of its own. It is an
   order, not a quota: a zone with no story is not waited for. "Pune this week" takes at most `digest.PER_ZONE` (2) stories
   from one zone; stories with no place have no limit. Test: `test_zone_balance.py`.
8. **Measure** (weekly, in the newsroom status). BUILT 2026-12-18 in part: `GET /newsroom/status` has `zones_7d`, the stories
   the filter kept in the last 7 days by zone and how many went public, every zone listed at zero too, and `no_place`
   (`places.by_zone`). DONE 2026-12-18 too: each zone's `clicks`, the clicks on the links of those stories (our posts' links and
   the hub's, `interest.service.clicks_by_ref` under `presentation.hub_ref`); a visit that comes from Google to a story's page is
   not a link click and is not counted here. The plan: stories kept, published and clicked per zone, and stories with no place. The
   target is no zone at zero for two weeks running while it had reports.

## Risks

- A headline names two places when the story is about one ("20 minutes from Kharadi"). The filter's subject rule still decides
  whether the story is kept; places.py lists both and a correction can drop one. Step 4 tightens it.
- Some place names are also other words or places: "Nanded" (Nanded City, Pune, and the city of Nanded), "Deccan". The filter
  keeps only Pune stories before places are read, and names shorter than 5 letters are never read.
- Hashtags for small places reach few people: at most two place tags, after `#Pune` and the brand.
