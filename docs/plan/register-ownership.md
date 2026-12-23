# Who writes the project register

The `projects` collection (one document per MahaRERA registration, `newsroom/store.py`) is the record every project page, area
page, chat answer and SEO step reads. On paper it belongs to the inventory domain (ARCHITECTURE §4: one writer per collection),
but it is written from about thirty files in four modules, none of them in inventory. `set_project` is field-atomic, so no write
is lost; what was missing is any statement of who owns which field. Two writers on one field is how the earlier SEO clashes
happened (docs/plan/seo-review.md D2, D6). This page is that statement as it stands on 2026-12-18, and
`backend/tests/test_register_writers.py` keeps it true.

## How the table was made

The test reads `backend/app` with Python's `ast` and lists every field written: `Store.set_project` / `set_projects` keywords
(a `**fields` traced back to the dict built in the same function), `add_date_move` (`completion_history`), `link_news` (`news`),
`record_projects`, and every direct `update_one` / `update_many` / `insert_one` / `replace_one` / `find_one_and_update` on
`projects` under any operator (`$set`, `$unset`, `$push`, `$addToSet`). Its baseline can only shrink: a new (file, field) pair
fails the test, and so does a listed pair that is gone.

Twelve calls write fields the scan cannot read (they come back from another function, or the key is a variable). They are listed
by file:function at the end, with what they write read by hand. The "other files that name it" column counts the other files in
`backend/app` with the field's name in quotes, so for a common name (`locality`) it is an upper bound. `backend/scripts/` is not
scanned.

## Headline numbers

- **106 fields** the scan can read, written from **31 files**: areastats 23, seo 5, newsroom 2 (counting the store's own
  `add_date_move` and `link_news`), projectphotos 1. The twelve unreadable calls add the MahaRERA card fields, prices, plans,
  site visits and the enrichment steps' fields on top.
- **95 of the 106 have one writer file.** 7 have two and 4 have three (`completion_history`, `locality`, `locality_from`,
  `shown_changed_at`).
- With the hand-read calls, the overlaps that matter are these five:
  1. **Three ways in for the MahaRERA card:** the refresh sweep (`refresh.details`), the newsroom pipeline and the watch list
     (both through `record_projects`).
  2. **Two readers of MahaRERA's project API:** `refresh.details` and enrich's round both read it and write the same card fields
     (`completion_history` is the one the scan sees).
  3. **Placement:** the refresh relabel pass, `placement`, `placecheck` (and its `readdress`) and the watch list all write where
     a project is (`locality`, `locality_from`, `pune_place`, `pune_place_name`, `position`).
  4. **One step clearing another's fields:** `placecheck.readdress` unsets what the old place built, `refresh.relabel` resets
     `page_text_version`, and `seo/actions.undo` puts back the title, description or market name.
  5. **`market_name`, `seo_description` and `prices`** each have more than one writer: the SEO steps and the undo for the first
     two, the price step and the builder's price sheet (`sheets.apply`) for prices.

## Open questions

1. Should `refresh.details` and enrich's round both read MahaRERA's project API, or one of them hand the card to the other?
2. Which single step owns where a project is? Today the last of five writers wins, and `locality_from` says which.
3. Should `readdress` and `relabel` clear fields that another step built, or ask that step to rebuild them?
4. `market_name` and `seo_description`: is the SEO step the owner, with areastats only reading?
5. `prices`: one owner (the price step) that the builder's sheet feeds, or two writers with a merge rule?

`cluster_skip` is read by the code but nothing in `backend/app` writes it; it looks set by hand.

## Fields and their writers

### Register and MahaRERA card

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `completion_history` | areastats/enrich.py:_round, areastats/refresh.py:details, newsroom/store.py:add_date_move | 4 |
| `details_checked_at` | areastats/refresh.py:details | 10 |
| `details_error` | areastats/refresh.py:details | 0 |
| `details_ok` | areastats/refresh.py:details | 5 |
| `maharera_abeyance` | areastats/refresh.py:details | 2 |
| `maharera_certificate_at` | areastats/refresh.py:details | 1 |
| `maharera_deregistered` | areastats/refresh.py:details | 2 |
| `maharera_status` | areastats/refresh.py:details | 2 |
| `maharera_status_at` | areastats/refresh.py:details | 1 |
| `news` | newsroom/pipeline.py:_link_projects, newsroom/store.py:link_news | 15 |
| `page_text_version` | areastats/enrich.py:_round, areastats/refresh.py:relabel | 2 |
| `promoter` | areastats/refresh.py:fill_promoters | 39 |
| `watched_by` | areastats/watch.py:sync, areastats/watch.py:watch | 7 |

### Where the project is

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `also_areas` | areastats/placement.py:refresh | 1 |
| `enrichment.steps.places` | areastats/placecheck.py:_keep_position | 0 |
| `esri_past` | areastats/esripast.py:look, areastats/esripast.py:refresh | 3 |
| `from_above` | areastats/fromabove.py:refresh | 4 |
| `geo` | areastats/placecheck.py:_keep_position | 9 |
| `land_sheet_at` | areastats/landsheet.py:save, areastats/landsheet.py:stamp_existing | 1 |
| `locality` | areastats/placecheck.py:refresh, areastats/placement.py:refresh, areastats/refresh.py:relabel | 102 |
| `locality_from` | areastats/placecheck.py:refresh, areastats/placement.py:refresh, areastats/refresh.py:relabel | 3 |
| `location_map` | areastats/locmap.py:refresh | 6 |
| `map_pin` | areastats/mappins.py:decide, areastats/mappins.py:refresh | 5 |
| `place_check` | areastats/placecheck.py:refresh | 0 |
| `place_doubt` | areastats/placecheck.py:refresh | 0 |
| `position` | areastats/placecheck.py:refresh, areastats/placement.py:refresh | 18 |
| `pune_place` | areastats/placecheck.py:refresh, areastats/placement.py:refresh | 27 |
| `pune_place_name` | areastats/placecheck.py:refresh, areastats/placement.py:refresh | 22 |
| `village` | areastats/landsheet.py:save | 6 |

### Names, groups and addresses

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `address_at` | areastats/pages.py:rename_addresses | 0 |
| `address_from` | areastats/pages.py:rename_addresses | 0 |
| `address_name_seen` | areastats/pages.py:rename_addresses | 0 |
| `address_name_used` | areastats/pages.py:rename_addresses | 0 |
| `cluster_doubt` | areastats/clusters.py:assign_clusters | 1 |
| `cluster_id` | areastats/clusters.py:assign_clusters | 10 |
| `cluster_primary` | areastats/clusters.py:assign_clusters | 32 |
| `group_name` | areastats/clusters.py:assign_clusters | 5 |
| `identity_skipped_at` | areastats/names.py:skip_name, areastats/names.py:undo_name | 0 |
| `identity_skipped_by` | areastats/names.py:skip_name | 0 |
| `market_name` | seo/marketname.py:run_once | 6 |
| `market_place` | seo/marketname.py:run_once | 2 |
| `market_read` | seo/marketname.py:run_once | 1 |
| `marketed_name_override` | areastats/names.py:accept_name, areastats/names.py:undo_name | 8 |
| `name_override_at` | areastats/names.py:accept_name, areastats/names.py:undo_name | 0 |
| `name_override_by` | areastats/names.py:accept_name, areastats/names.py:undo_name | 0 |
| `old_slugs` | areastats/pages.py:rename_addresses | 10 |
| `owner_group` | seo/splits.py:decide | 1 |
| `page_slug` | areastats/pages.py:assign_slug, areastats/pages.py:rename_addresses | 49 |
| `search_state` | areastats/enrich.py:_round, areastats/entry.py:admit | 1 |
| `shown_changed_at` | areastats/clusters.py:_date_changed_groups, areastats/enrich.py:enrich_one, areastats/names.py:accept_name, areastats/names.py:undo_name, areastats/sheets.py:mark_far_off (a price hidden or shown again) | 2 |
| `split_apart` | seo/splits.py:decide | 2 |

### Page text and enrichment

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `enrich_error` | areastats/enrich.py:_round, areastats/enrich.py:failed_round, areastats/enrich.py:read_step | 0 |
| `enrich_fails` | areastats/enrich.py:_round, areastats/enrich.py:failed_round | 0 |
| `enrich_gathered` | areastats/enrich.py:_round | 0 |
| `enrich_notes` | areastats/enrich.py:_round | 0 |
| `enrich_parked_until` | areastats/enrich.py:_round, areastats/enrich.py:failed_round | 0 |
| `enriched_at` | areastats/enrich.py:_round, areastats/enrich.py:failed_round | 7 |
| `enrichment` | areastats/enrich.py:_round | 6 |
| `fact_sheet` | areastats/enrich.py:_round | 0 |
| `home_sizes` | areastats/enrich.py:_round | 4 |
| `page_facts_key` | areastats/enrich.py:_round | 0 |
| `page_read` | areastats/enrich.py:buyer_read | 1 |
| `page_sections` | areastats/enrich.py:_round | 4 |
| `page_summary` | areastats/enrich.py:_round | 2 |
| `page_text` | areastats/enrich.py:_round | 7 |
| `page_text_at` | areastats/enrich.py:_round | 2 |
| `page_text_by` | areastats/enrich.py:_round | 0 |
| `read_at` | areastats/enrich.py:_round | 18 |
| `read_failed_at` | areastats/enrich.py:read_step | 0 |
| `reading_due` | areastats/enrich.py:_round | 0 |
| `text_refused_at` | areastats/enrich.py:_round | 0 |
| `web_read_as` | areastats/enrich.py:_round | 0 |

### Search and SEO

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `gsc_clicks` | areastats/searchconsole.py:refresh | 4 |
| `gsc_history` | areastats/searchconsole.py:refresh | 2 |
| `gsc_impressions` | areastats/searchconsole.py:refresh | 16 |
| `gsc_impressions_prev` | areastats/searchconsole.py:refresh | 1 |
| `gsc_position` | areastats/searchconsole.py:refresh | 5 |
| `gsc_read_at` | areastats/searchconsole.py:refresh | 1 |
| `gsc_week` | areastats/searchconsole.py:refresh | 1 |
| `gsc_week_before` | areastats/searchconsole.py:refresh | 1 |
| `hot_at` | areastats/hot.py:refresh | 0 |
| `hot_score` | areastats/hot.py:refresh | 19 |
| `hot_signals` | areastats/hot.py:refresh | 0 |
| `page_fix` | seo/actions.py:stamp, seo/actions.py:undo | 2 |
| `page_fix_at` | seo/actions.py:stamp, seo/actions.py:undo | 3 |
| `search_name` | seo/targets.py:run_once | 10 |
| `search_name_at` | seo/actions.py:undo, seo/targets.py:run_once | 0 |
| `seo_description` | seo/doctor.py:treat | 3 |
| `seo_faq` | seo/doctor.py:treat | 4 |
| `seo_faq_at` | seo/doctor.py:treat | 0 |
| `seo_link_slot_until` | seo/doctor.py:treat | 1 |
| `seo_target` | seo/targets.py:run_once | 3 |
| `web_advertisers` | areastats/websearch.py:fn, areastats/websearch.py:signal | 0 |
| `web_marketers` | areastats/websearch.py:fn, areastats/websearch.py:signal | 1 |
| `web_read_at` | areastats/websearch.py:fn, areastats/websearch.py:signal | 0 |

### Prices, plans, photos and the rest

| Field | Writers (file:function) | Other files that name it |
|---|---|---|
| `approved_plan_sources` | areastats/planlibrary.py:decide | 1 |
| `brochure_wanted_at` | areastats/materials.py:want | 1 |
| `builder_logo` | areastats/logos.py:refresh | 1 |
| `launch_clock` | areastats/launches.py:refresh | 0 |
| `listing_shown_at` | areastats/listingshown.py:stamp | 1 |
| `listing_shown_key` | areastats/listingshown.py:stamp | 0 |
| `photos_changed_at` | projectphotos/service.py:_dated | 1 |
| `prices` | areastats/sheets.py:apply, areastats/sheets.py:mark_far_off (`prices.far_off` only) | 29 |
| `prices_checked` | areastats/pricing.py:step | 0 |
| `prices_read_as` | areastats/pricing.py:step | 0 |
| `prices_rule` | areastats/pricing.py:step | 0 |
| `prices_tried_at` | areastats/pricing.py:step | 0 |
| `rejected_plan_sources` | areastats/planlibrary.py:decide | 0 |
| `updated_at` | areastats/planlibrary.py:decide | 66 |

### Calls whose fields the scan cannot read

| Call | What it writes (read by hand, 2026-12-18) |
|---|---|
| `areastats/enrich.py:_round` | the address from `place_fill`; MahaRERA general details (the card fields, units, dates) with the booked and changed marks; buildings; each step's fields |
| `areastats/enrich.py:model_step` | what each model step gathered: identity (names, builder), web facts, profile |
| `areastats/placecheck.py:readdress` | a new `page_slug` (old one in `old_slugs`), and unsets what the old place built |
| `areastats/planfind.py:refresh` | `plan_sources` (where the floor and site plans were found) |
| `areastats/pricing.py:step` | `prices` and `price_history`, beside `prices_tried_at`, `prices_checked`, `prices_read_as`, `prices_rule` |
| `areastats/refresh.py:details` | MahaRERA project API details (the same card fields enrich's round writes) |
| `areastats/refresh.py:relabel` | `locality`, `locality_from` and the place fields |
| `areastats/sheets.py:apply` | `price_history`, beside `prices` |
| `areastats/sitevisits.py:add`, `withdraw` | `site_visits` |
| `seo/actions.py:undo` | the undone fix's own field (`search_name`, `seo_description` or `market_name`) and its `<field>_no` list |
| `newsroom/store.py:record_projects` | a whole MahaRERA register record (insert, or `$set` of what the register said) |
