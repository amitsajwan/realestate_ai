"""Who writes the project register (`projects`), field by field (docs/plan/register-ownership.md).

The register is one document per MahaRERA registration written from about thirty files. This test reads backend/app with `ast`
and lists every (file, field) it writes: `Store.set_project` / `set_projects` keywords (a `**fields` traced back to the dict it
was built from in the same function), `add_date_move` (completion_history), `link_news` (news), `record_projects`, and every
direct update_one / update_many / insert_one / replace_one / find_one_and_update on `projects`. The list below is a baseline
that can only shrink: a new writer of a field fails here, so it is a decision (add it to the doc and the baseline) rather than
an accident. A writer that no longer exists fails too, so the list stays true. Calls whose fields the scan cannot read are
listed by file:function in DYNAMIC, with what they write in words, checked by hand on 2026-12-18.
"""
import ast
from collections import defaultdict
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
STORE = "app/modules/newsroom/store.py"
WRITE_METHODS = {"update_one", "update_many", "insert_one", "replace_one", "find_one_and_update"}
STORE_HELPERS = {"add_date_move": ["completion_history"], "link_news": ["news"]}
# the store's own set_project / set_projects pass their caller's fields through: the callers are what is counted
CHANNELS = {f"{STORE}:set_project", f"{STORE}:set_projects"}

BASELINE = {
    "app/modules/areastats/clusters.py": "cluster_doubt cluster_id cluster_primary group_name shown_changed_at",
    "app/modules/areastats/enrich.py": "completion_history enrich_error enrich_fails enrich_gathered enrich_parked_until enriched_at "
                                       "enrich_notes enrichment fact_sheet home_sizes page_facts_key page_read page_sections page_summary page_text page_text_at "
                                       "page_text_by page_text_version read_at read_failed_at reading_due search_state shown_changed_at "
                                       "text_refused_at web_read_as",
    "app/modules/areastats/entry.py": "search_state",
    "app/modules/areastats/esripast.py": "esri_past",
    "app/modules/areastats/fromabove.py": "from_above",
    "app/modules/areastats/hot.py": "hot_at hot_score hot_signals",
    "app/modules/areastats/landsheet.py": "land_sheet_at village",
    "app/modules/areastats/launches.py": "launch_clock",
    "app/modules/areastats/listingshown.py": "listing_shown_at listing_shown_key",
    "app/modules/areastats/locmap.py": "location_map",
    "app/modules/areastats/logos.py": "builder_logo",
    "app/modules/areastats/mappins.py": "map_pin",
    "app/modules/areastats/materials.py": "brochure_wanted_at",
    "app/modules/areastats/names.py": "identity_skipped_at identity_skipped_by marketed_name_override name_override_at "
                                      "name_override_by shown_changed_at",
    "app/modules/areastats/pages.py": "address_at address_from address_name_seen address_name_used old_slugs page_slug",
    "app/modules/areastats/placecheck.py": "enrichment.steps.places geo locality locality_from place_check place_doubt position "
                                           "pune_place pune_place_name",
    "app/modules/areastats/placement.py": "also_areas locality locality_from position pune_place pune_place_name",
    "app/modules/areastats/planlibrary.py": "approved_plan_sources rejected_plan_sources updated_at",
    "app/modules/areastats/pricing.py": "prices_checked prices_read_as prices_rule prices_tried_at",
    "app/modules/areastats/refresh.py": "<record_projects> completion_history details_checked_at details_error details_ok locality "
                                        "locality_from maharera_abeyance maharera_certificate_at maharera_deregistered "
                                        "maharera_status maharera_status_at page_text_version promoter",
    "app/modules/areastats/sheets.py": "prices shown_changed_at",
    "app/modules/areastats/searchconsole.py": "gsc_clicks gsc_history gsc_impressions gsc_impressions_prev gsc_position gsc_read_at "
                                              "gsc_week gsc_week_before",
    "app/modules/areastats/watch.py": "<record_projects> watched_by",
    "app/modules/areastats/websearch.py": "web_advertisers web_marketers web_read_at",
    "app/modules/newsroom/pipeline.py": "<record_projects> news",
    "app/modules/newsroom/store.py": "completion_history news",
    "app/modules/projectphotos/service.py": "photos_changed_at",
    "app/modules/seo/actions.py": "page_fix page_fix_at search_name_at",
    "app/modules/seo/doctor.py": "seo_description seo_faq seo_faq_at seo_link_slot_until",
    "app/modules/seo/marketname.py": "market_name market_place market_read",
    "app/modules/seo/splits.py": "owner_group split_apart",
    "app/modules/seo/targets.py": "search_name search_name_at seo_target",
}

# file:function -> what it writes (read by hand: the fields come from another function's return value or a variable key)
DYNAMIC = {
    "app/modules/areastats/enrich.py:_round": "place_fill's address fields; MahaRERA general details (the card fields, "
                                              "units, dates) and booked/details_changed marks; buildings; each step's fields",
    "app/modules/areastats/enrich.py:model_step": "what each model step gathered: identity (names, builder), web facts, "
                                                  "profile",
    "app/modules/areastats/placecheck.py:readdress": "a corrected address: locality, pune_place and their sources, or $unset of them",
    "app/modules/areastats/planfind.py:refresh": "plan_sources (where the floor and site plans were found)",
    "app/modules/areastats/pricing.py:step": "prices and price_history, besides prices_tried_at / checked / read_as",
    "app/modules/areastats/refresh.py:details": "MahaRERA project API details (the same card fields enrich's round writes)",
    "app/modules/areastats/refresh.py:relabel": "locality, locality_from and the place fields (**place, **extra)",
    "app/modules/areastats/sheets.py:apply": "price_history (prices.history), beside prices",
    "app/modules/areastats/sheets.py:apply_checked": "the owner-checked builder prices into prices, and price_history (prices.history) beside them",
    "app/modules/areastats/sitevisits.py:add": "site_visits (through the module's FIELD constant)",
    "app/modules/areastats/sitevisits.py:withdraw": "site_visits (through the module's FIELD constant)",
    "app/modules/seo/actions.py:undo": "the undone fix's own field (search_name, seo_description or market_name) and its "
                                       "<field>_no list of refused values",
    "app/modules/newsroom/store.py:record_projects": "a whole MahaRERA register record (insert or $set of what the register said)",
}


def _is_projects(node, aliases) -> bool:
    if isinstance(node, ast.Attribute) and node.attr == "projects":
        return True
    if isinstance(node, ast.Name) and node.id in aliases:
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get_collection" and node.args:
        a = node.args[0]
        return (isinstance(a, ast.Constant) and a.value == "projects") or (isinstance(a, ast.Name) and a.id == "PROJECTS") \
            or (isinstance(a, ast.Attribute) and a.attr == "PROJECTS")
    if isinstance(node, ast.Subscript):
        return isinstance(node.slice, ast.Constant) and node.slice.value == "projects"
    return False


def _keys(node, dicts=None):
    """The string keys of a dict literal or dict(...) call; a `**name` inside counts the keys already traced for `name`."""
    if isinstance(node, ast.Dict):
        out = []
        for k, v in zip(node.keys, node.values):
            if k is None:
                if isinstance(v, ast.Name) and dicts and dicts.get(v.id):
                    out += dicts[v.id]
                elif not (isinstance(v, ast.Name) and dicts is not None and v.id in dicts):
                    return None
            elif isinstance(k, ast.Constant) and isinstance(k.value, str):
                out.append(k.value)
            else:
                return None
        return out
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict" and not node.args \
            and all(k.arg for k in node.keywords):
        return [k.arg for k in node.keywords]
    return None


def _traced(fn):
    """{name: keys} for the dicts a function builds (literal, d[key] = ..., d.update(...)), and names bound to `projects`."""
    dicts, aliases, partial = defaultdict(list), set(), set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            t = n.targets[0]
            if isinstance(t, ast.Name):
                ks = _keys(n.value, dicts)
                if ks is not None:
                    dicts[t.id].extend(ks)
                elif isinstance(n.value, ast.Dict):   # a key held in a variable: only part of what it writes can be read
                    partial.add(t.id)
                    dicts[t.id].extend(k.value for k in n.value.keys if isinstance(k, ast.Constant))
                if _is_projects(n.value, set()):
                    aliases.add(t.id)
            elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and isinstance(t.slice, ast.Constant) \
                    and isinstance(t.slice.value, str):
                dicts[t.value.id].append(t.slice.value)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
            dicts[n.target.id].extend(_keys(n.value, dicts) or [])
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "update" \
                and isinstance(n.func.value, ast.Name):
            dicts[n.func.value.id].extend(k.arg for k in n.keywords if k.arg)
            for a in n.args:
                dicts[n.func.value.id].extend(_keys(a) or [])
    return dicts, aliases, partial


def _scan_function(rel: str, fn, found: set, dynamic: set) -> None:
    where = f"{rel}:{fn.name}"
    dicts, aliases, partial = _traced(fn)
    for n in ast.walk(fn):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
            continue
        attr = n.func.attr
        if attr in ("set_project", "set_projects"):
            for k in n.keywords:
                ks = [k.arg] if k.arg else (dicts.get(k.value.id) if isinstance(k.value, ast.Name) else _keys(k.value, dicts))
                if ks:
                    found.update((rel, f) for f in ks)
                if not ks or (not k.arg and isinstance(k.value, ast.Name) and k.value.id in partial):
                    dynamic.add(where)
        elif attr in STORE_HELPERS and rel != STORE:
            found.update((rel, f) for f in STORE_HELPERS[attr])
        elif attr == "record_projects" and rel != STORE:
            found.add((rel, "<record_projects>"))
        elif attr in WRITE_METHODS and where not in CHANNELS and _is_projects(n.func.value, aliases):
            update = n.args[1] if attr != "insert_one" and len(n.args) > 1 else (n.args[0] if n.args else None)
            if attr in ("insert_one", "replace_one"):
                keys = _keys(update, dicts)
            elif isinstance(update, ast.Dict):
                keys = []
                for value in update.values:   # $set, $unset, $push, $addToSet: the fields under every operator
                    vk = dicts.get(value.id) if isinstance(value, ast.Name) else _keys(value, dicts)
                    if isinstance(value, ast.Name) and value.id in partial:
                        dynamic.add(where)
                    if not vk:
                        keys = None
                        break
                    keys += vk
            else:
                keys = None
            if keys is None:
                dynamic.add(where)
            else:
                found.update((rel, f.split(".")[0]) for f in keys if f != "_id")   # a dotted path writes its top field


def scan(root: Path) -> tuple[set, set]:
    """({(file, field)} written, {file:function whose fields cannot be read}) for every .py under root."""
    found, dynamic = set(), set()
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        for fn in ast.walk(ast.parse(path.read_text())):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _scan_function(rel, fn, found, dynamic)
    return found, dynamic


def _baseline() -> set:
    return {(rel, f) for rel, fields in BASELINE.items() for f in fields.split()}


_SCANNED = None


def _scanned():
    global _SCANNED
    if _SCANNED is None:
        _SCANNED = scan(APP)
    return _SCANNED


def test_no_new_writer_of_a_register_field_slips_in():
    new = sorted(_scanned()[0] - _baseline())
    assert not new, ("new writers of the project register (decide who owns the field, then add them to "
                     f"docs/plan/register-ownership.md and BASELINE): {new}")


def test_every_listed_writer_still_exists_so_the_baseline_only_shrinks():
    gone = sorted(_baseline() - _scanned()[0])
    assert not gone, f"these writers are gone: take them out of BASELINE and docs/plan/register-ownership.md: {gone}"


def test_no_new_writer_the_scan_cannot_read():
    new = sorted(_scanned()[1] - set(DYNAMIC))
    assert not new, f"register writes whose fields the scan cannot read: list them in DYNAMIC with what they write: {new}"


def test_every_listed_unreadable_writer_still_exists():
    gone = sorted(set(DYNAMIC) - _scanned()[1])
    assert not gone, f"take these out of DYNAMIC: {gone}"


def test_the_scanner_finds_each_kind_of_write(tmp_path):
    mod = tmp_path / "app" / "modules" / "x"
    mod.mkdir(parents=True)
    (mod / "w.py").write_text('''
async def a(store, doc):
    await store.set_project(doc["_id"], hot_score=3)
    fields = {"page_text": "t"}
    fields["page_text_at"] = 1
    fields.update(read_at=2)
    await store.set_project(doc["_id"], **fields)

async def b(store, db, regno):
    await store.add_date_move(regno, {})
    await db.get_collection("projects").update_one({"_id": regno}, {"$set": {"geo": 1}, "$unset": {"place_doubt": ""}})
    coll = store.projects
    await coll.update_many({}, {"$push": {"news": 1}})

async def c(store, doc, more):
    await store.set_project(doc["_id"], **more)

async def d(store, doc, field):
    updates = {field: None, "page_fix": None}
    await store.set_project(doc["_id"], **updates)
''')
    found, dynamic = scan(tmp_path / "app")
    rel = "app/modules/x/w.py"
    assert {f for r, f in found if r == rel} == {"hot_score", "page_text", "page_text_at", "read_at", "completion_history",
                                                  "geo", "place_doubt", "news", "page_fix"}
    assert dynamic == {f"{rel}:c", f"{rel}:d"}
