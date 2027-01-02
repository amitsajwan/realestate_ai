"""Cluster detection for MahaRERA project pages: towers and phases of the same project share one primary page.

A cluster key = promoter_key + base_name + pincode.  base_name strips tower/wing/building/phase labels and their
identifiers (numbers, roman numerals, single letters) from the project name so "Lodha Camelot Tower 1" and
"Lodha Camelot Tower 2" map to the same key.

Two safety rules:
  - No promoter → no merge (Gulmohar Villas: 10 registrations, different promoters or none).
  - Different promoter_key values for the same base_name+pincode → never merged (140 such pairs on production). One promoter
    spelled with and without spaces is one promoter (`builder_id`): "SHANTI MOHAN DEVELOPERS LLP" and "SHANTIMOHANDEVELOPERS LLP"
    filed Goel Ganga Asmi's two registrations in Wakad, which stayed two cards in every list of the area page (2026-12-18).

A record with `cluster_skip: true` is never merged by the name rule (how a wrong merge is undone), and registrations the owner
said are apart (`split_apart`, Studio's To do) are never put on one page by any rule but the owner's own "same".

Merges are automatic; the owner is asked only when there is doubt (owner, 2026-12-11: "manual only if we have doubts, location
mismatch etc."). `doubts` says why: the pins measured on the projects too far apart, or, where not every registration has a
measured pin, different pincodes or places. A doubtful merge that would change pages waits for the owner (`cluster_doubt` on
its records, `held`), and the pages stay as they were; one already on one page stays merged and is listed for a check, so no
address 301s back and forth. Every change of a project's registrations is written to `project_merges` with its rule and
reasons (docs/plan/project-merging.md).
Members' pages answer 301 to the primary (pages.project_page serves the primary's page under a member's slug and the
frontend redirects); the sitemap lists primaries only (docs/plan/rank-loop.md R0).

Confirmed groups in agentprojects.groups override the name rule: a group document with a `registrations` list
(e.g. Lodha Camelot) is always kept together regardless of name.

Dry-run entry point:
    python -m app.modules.areastats.clusters --report
"""
from datetime import datetime, timedelta, timezone
from itertools import combinations
from typing import Dict, List, Optional, Set, Tuple

from app.core.areas import BY_KEY

from . import brands, samegroup
from .samegroup import split_candidates  # noqa: F401  (its home until 2026-11-06; report and tests read it here)
from .websearch import RESULTS

from .text import ROMAN, base_name, builder_id, firm_id, group_name, promoter_key, squash

def cluster_key(doc: dict) -> Optional[str]:
    """The cluster key for `doc`: promoter_key + base_name + pincode, or None when there is no promoter."""
    pk = promoter_key(doc.get("promoter"))
    if not pk:
        return None
    bn = squash(base_name(doc.get("name") or ""))   # "PALM NEST" and "PALMNEST" are one project
    if not bn:
        return None
    pc = str(doc.get("pincode") or "").strip()
    return f"{pk}\t{bn}\t{pc}"


def match_key(doc: dict) -> Optional[str]:
    """What the name rule groups on: the cluster key with the promoter read by `builder_id`, so one promoter spelled with and
    without spaces is one promoter. A group keeps the id `cluster_key` gives it (the least of its members' keys), so the
    groups whose promoter was always spelled alike keep the ids they have."""
    ck = cluster_key(doc)
    if ck is None:
        return None
    _, rest = ck.split("\t", 1)
    return f"{builder_id(doc.get('promoter'))}\t{rest}"


# ---------------------------------------------------------------------------
# Confirmed groups from agentprojects
# ---------------------------------------------------------------------------

AGENTPROJECTS = "agent_projects"


async def confirmed_groups(db) -> Dict[str, List[str]]:
    """Return {cluster_id: [regno, ...]} for every agentprojects document that has a `registrations` list.

    The cluster_id for a confirmed group is "group:<rera_no>" so it never collides with a name-based key.
    Only registration numbers are returned (no candidates).
    """
    col = db.get_collection(AGENTPROJECTS)
    docs = await col.find({"registrations.0": {"$exists": True}}).to_list(1000)
    out: Dict[str, List[str]] = {}
    for d in docs:
        regnos = [r["regno"] for r in (d.get("registrations") or []) if r.get("regno")]
        if len(regnos) < 2:
            continue
        key = f"group:{d.get('rera_no') or d['_id']}"
        out[key] = regnos
    return out


def owner_groups(docs: List[dict], taken: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """The groups the owner confirmed in Studio (SEO, To do: `owner_group` on each record, seo.splits), as confirmed groups. A
    registration already in a project record's group stays there."""
    held = {r for regnos in taken.values() for r in regnos}
    out: Dict[str, List[str]] = {}
    for d in docs:
        regno = d.get("regno") or d["_id"]
        if d.get("owner_group") and regno not in held:
            out.setdefault(f"group:owner:{d['owner_group']}", []).append(regno)
    return out


# ---------------------------------------------------------------------------
# Core clustering
# ---------------------------------------------------------------------------


def compute_clusters(docs: List[dict], confirmed: Dict[str, List[str]],
                     linked: Optional[List[List[str]]] = None) -> Dict[str, List[str]]:
    """Return {cluster_id: [regno, ...]} for docs, confirmed groups winning over name-based ones.

    Rules:
    - A doc already assigned by a confirmed group is not considered for name-based clustering.
    - No promoter → no name-based merge (key is None).
    - Different promoters for the same base_name+pincode → never merged.
    """
    by_id: Dict[str, dict] = {d.get("regno") or d["_id"]: d for d in docs}

    # ---- confirmed groups: assign members directly -------------------------
    assigned: Dict[str, str] = {}   # regno → cluster_id
    clusters: Dict[str, List[str]] = {}

    for cid, regnos in confirmed.items():
        members = [r for r in regnos if r in by_id]
        if len(members) < 2:
            # Single known member: still record it; may be useful later
            if members:
                assigned[members[0]] = cid
                clusters[cid] = members
            continue
        clusters[cid] = members
        for r in members:
            assigned[r] = cid

    # ---- name-based clustering for everything else -------------------------
    # The cluster key already includes the promoter_key, so two docs with different
    # promoters will never share a key: cross-promoter merges are structurally impossible.
    name_clusters: Dict[str, List[str]] = {}

    for regno, doc in by_id.items():
        if regno in assigned or doc.get("cluster_skip"):   # cluster_skip: the owner undid a wrong merge; the page stands alone
            continue
        mk = match_key(doc)
        if mk is None:
            continue
        name_clusters.setdefault(mk, []).append(regno)

    # Only keep name-based clusters with 2+ members
    for members in name_clusters.values():
        if len(members) >= 2:
            clusters[min(cluster_key(by_id[r]) for r in members)] = members

    # ---- groups the web proves (samegroup): joined with any name cluster they touch; a confirmed group is left as it is ----
    for link in linked or []:
        regs = {r for r in link if r in by_id and r not in assigned}
        if len(regs) < 2:
            continue
        for ck in [ck for ck, ms in clusters.items() if not ck.startswith("group:") and regs & set(ms)]:
            regs |= set(clusters.pop(ck))
        clusters[f"web:{min(regs)}"] = sorted(regs)

    return same_project(same_spot(clusters, by_id), by_id)


SAME_SPOT_KM = 0.15   # two pins measured on the projects this close are one site: towers of one project stand within a plot


def _names(doc: dict) -> Set[str]:
    """The names a registration is known by, without tower and phase words, a brand's leading word or spaces: "GANGA ASMI WING 2"
    and its selling name "Goel Ganga Asmi" both read "gangaasmi"; "Gera Joy On The Tree Tops" reads as "Joy on the Treetops"."""
    out = set()
    for raw in (doc.get("name"), doc.get("market_name"), doc.get("marketed_name_override")):
        base = base_name(str(raw or ""))
        first, _, rest = base.partition(" ")
        # the brand's word first (a pattern that matches at the start), or "goel": Goel Ganga sells under "Goel <name>" and its
        # brand has no name_start ("Ganga" starts other builders' names too)
        if rest and (first == "goel" or any(b.name_start and (m := b.name_start.search(base)) and m.start() == 0
                                            for b in brands.BRANDS)):
            base = rest
        key = squash(base)
        if len(key) >= samegroup.SPLIT_MIN_CHARS:
            out.add(key)
    return out


def same_spot(clusters: Dict[str, List[str]], by_id: Dict[str, dict]) -> Dict[str, List[str]]:
    """Joins registrations that share a name (any name they are known by, `_names`), a pincode or place, a pin measured within
    SAME_SPOT_KM of each other, and one builder (brands.one_builder: one promoter however spaced, one brand's companies, or no
    promoter on record). Owner, 2026-12-18: "manual finding this is not possible, so we need this thing to be automated". Kuber
    Antonia's A and C wings (Wakad, no promoter on record) and Ganga Altus's towers (Kharadi, two Goel Ganga companies) were a
    card each. Without measured pins nothing joins here: those stay in Studio's To do. Two confirmed groups are never joined,
    and a registration split by hand (`cluster_skip`) stays alone."""
    near: Dict[Tuple[str, str], List[str]] = {}
    for regno, doc in by_id.items():
        where = str(doc.get("pincode") or "").strip() or doc.get("pune_place") or doc.get("locality") or ""
        if doc.get("cluster_skip") or not where or not samegroup.has_pin(doc):
            continue
        for key in _names(doc):
            near.setdefault((key, where), []).append(regno)
    parent: Dict[str, str] = {}

    def root(r: str) -> str:
        while parent.get(r, r) != r:
            r = parent[r]
        return r

    for regnos in near.values():
        for a, b in combinations(sorted(set(regnos)), 2):
            km = samegroup.km_apart(by_id[a], by_id[b])
            if km is not None and km <= SAME_SPOT_KM and brands.one_builder([by_id[a], by_id[b]]):
                ra, rb = root(a), root(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    found: Dict[str, set] = {}
    for r in parent:
        found.setdefault(root(r), {root(r)}).add(r)
    of: Dict[str, str] = {r: cid for cid, ms in clusters.items() for r in ms}
    out = {cid: list(ms) for cid, ms in clusters.items()}
    for top in sorted(found):
        regnos = sorted(found[top])
        units = list(dict.fromkeys(of.get(r) or f"one:{r}" for r in regnos))
        if len(units) < 2:
            continue
        confirmed = [u for u in units if u.startswith("group:")]
        members = sorted({m for u in units for m in (out.get(u, []) if not u.startswith("one:") else [u[4:]])})
        if len(confirmed) > 1 or not brands.one_builder([by_id[m] for m in members]):
            continue   # a chain through a registration with no promoter must not join two builders
        keep = confirmed[0] if confirmed else min((u for u in units if not u.startswith("one:")), default=f"spot:{regnos[0]}")
        for u in units:
            out.pop(u, None)
        out[keep] = members
        for m in members:
            of[m] = keep
    return out


def identity_key(doc: dict) -> Optional[str]:
    """Which project a registration belongs to by its stable name: promoter + the name it is sold under (the owner's, else the
    one sites printing its MahaRERA number use) or its registered name without tower and phase words + its place. None without
    a promoter or a name. Never the search name, which the rank loop changes (docs/plan/one-project-one-page.md)."""
    pk = builder_id(doc.get("promoter"))
    name = " ".join(str(doc.get("marketed_name_override") or doc.get("market_name") or "").split()) or doc.get("name") or ""
    bn = squash(base_name(name))
    place = doc.get("locality") or doc.get("pune_place")
    return f"{pk}\t{bn}\t{place}" if pk and bn and place else None


def same_project(clusters: Dict[str, List[str]], by_id: Dict[str, dict]) -> Dict[str, List[str]]:
    """Joins the groups, and single registrations, that one identity_key names: Lodha Camelot's confirmed group listed towers 1-4
    and 11, and tower 5, registered later under the same promoter and sold as "Lodha Camelot" too, kept a page and a price of its
    own (2026-11-27). A confirmed group takes in what joins it and keeps its id; two confirmed groups are never joined (each is a
    decision); a registration the owner split off (`cluster_skip`) stays alone."""
    of: Dict[str, str] = {r: cid for cid, ms in clusters.items() for r in ms}
    by_key: Dict[str, List[str]] = {}
    for regno, doc in by_id.items():
        k = None if doc.get("cluster_skip") else identity_key(doc)
        if k:
            by_key.setdefault(k, []).append(regno)
    out = {cid: list(ms) for cid, ms in clusters.items()}
    for regnos in by_key.values():
        units = list(dict.fromkeys(of.get(r) or f"one:{r}" for r in regnos))   # the groups and single registrations it names
        if len(units) < 2:
            continue
        confirmed = [u for u in units if u.startswith("group:")]
        if len(confirmed) > 1:
            continue
        keep = confirmed[0] if confirmed else next((u for u in units if not u.startswith("one:")), f"same:{min(regnos)}")
        members = [m for u in units for m in (out.pop(u, None) or ([u[4:]] if u.startswith("one:") else []))]
        out[keep] = sorted(set(out.get(keep, [])) | set(members))
        for m in members:
            of[m] = keep
    return out


NEAR_MIN_CHARS = 8      # a shorter name is too little to call two spellings one
NEAR_WHY = "names differ only by a letter or by the builder's name"


def _spellings(doc: dict) -> Set[Tuple[str, ...]]:
    """The names a registration is known by, as words without tower and phase labels, each also without the builder's own first
    word in front ("Vishal Nivaan Meadows" by Vishal Chugera Properties is "Nivaan Meadows" too)."""
    builder = (promoter_key(doc.get("promoter")).split() or [""])[0]
    out = set()
    for raw in (doc.get("name"), doc.get("market_name"), doc.get("marketed_name_override")):
        words = tuple(base_name(str(raw or "")).split())
        for found in (words, words[1:] if len(words) >= 3 and words[0] == builder else words):
            if len("".join(found)) >= NEAR_MIN_CHARS:
                out.add(found)
    return out


def _slip(a: str, b: str) -> bool:
    """One word spelt two ways: a letter dropped or added ("medows", "meadows") or, in a long word, changed ("sanskriti",
    "sanskruti"). Never a number or a roman numeral, which tell two projects apart ("II", "III")."""
    if not (a.isalpha() and b.isalpha()) or ROMAN.match(a) or ROMAN.match(b):
        return False
    a, b = sorted((a, b), key=len)
    if len(a) == len(b):
        return len(a) >= 7 and sum(x != y for x, y in zip(a, b)) == 1
    return len(a) >= 5 and len(b) == len(a) + 1 and any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def _close(a: Tuple[str, ...], b: Tuple[str, ...]) -> bool:
    if squash("".join(a)) == squash("".join(b)):
        return True
    differ = [(x, y) for x, y in zip(a, b) if x != y]
    return len(a) == len(b) and len(differ) == 1 and _slip(*differ[0])


def near_asks(clusters: Dict[str, List[str]], by_id: Dict[str, dict], asked: Set[str]) -> Dict[str, dict]:
    """The registrations that look like one project under two spellings, for the owner to decide: one builder (`firm_id`), one
    area, and names that match once the builder's name and a one-letter slip are set aside. Vishal Nivaan Meadows was three
    cards in one list on Wagholi (2027-01-02), one of them filed as "Medows". Nothing is merged here: a merge 301s pages, so
    each waits for "Same project" in Studio's To do. Never a registration split by hand or said to be apart, one already asked
    about, or a group an agent confirmed."""
    unit = {r: cid for cid, ms in clusters.items() for r in ms}
    alike: Dict[Tuple[str, str], List[str]] = {}
    for regno, doc in by_id.items():
        firm, place = firm_id(doc.get("promoter")), doc.get("locality") or doc.get("pune_place")
        if firm and place and not doc.get("cluster_skip"):
            alike.setdefault((firm, place), []).append(regno)

    def apart(a: str, b: str) -> bool:
        mark = by_id[a].get("split_apart")
        return bool(mark) and mark == by_id[b].get("split_apart")

    parent: Dict[str, str] = {}

    def root(u: str) -> str:
        while parent.get(u, u) != u:
            u = parent[u]
        return u

    seen: Dict[str, str] = {}   # unit -> one of its registrations that matched
    for regnos in alike.values():
        spelt = {r: _spellings(by_id[r]) for r in regnos}
        for a, b in combinations(sorted(regnos), 2):
            ua, ub = unit.get(a, a), unit.get(b, b)
            if ua == ub or apart(a, b) or not any(_close(x, y) for x in spelt[a] for y in spelt[b]):
                continue
            seen[ua], seen[ub] = a, b
            ra, rb = root(ua), root(ub)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    joined: Dict[str, List[str]] = {}
    for u in seen:
        joined.setdefault(root(u), []).append(u)
    out: Dict[str, dict] = {}
    for units in joined.values():
        if any(u.startswith("group:") and not u.startswith("group:owner:") for u in units):
            continue
        members = sorted({m for u in units for m in clusters.get(u, [u])})
        if asked & set(members):
            continue
        out[f"near:{members[0]}"] = {"with": members, "why": [NEAR_WHY] + doubts([by_id[m] for m in members]), "held": True,
                                     "rule": "close name"}
    return out


def commercial(doc: dict) -> bool:
    """A registration of shops or offices only: MahaRERA's PC numbers, or buildings with no homes."""
    t = doc.get("building_totals") or {}
    return str(doc.get("regno") or doc.get("_id") or "").upper().startswith("PC") or (bool(t.get("units_other")) and not t.get("units_residential"))


def _primary_for(members: List[str], by_id: Dict[str, dict]) -> str:
    """The primary registration: one search may list (a served, indexable record) first, then one with a page we serve, then
    a homes registration before a commercial one, then the oldest `registered_on` date, then the alphabetically first regno.
    A primary that cannot host the group's pages leaves the whole cluster alone (assign_clusters), so no tower loses its page
    to a record that is not in the sitemap. 2026-10-22: Venkatesh Vanaya's 12 towers of homes were described from its shops'
    wing (PC1261012601213, 16 shops), the oldest registration."""
    from .pages import _served, can_host

    def sort_key(regno: str) -> Tuple[int, int, str, str]:
        doc = by_id.get(regno, {})
        rank = 0 if can_host(doc) else (1 if _served(doc) else 2)
        date = str(doc.get("registered_on") or "9999-99-99")[:10]
        return (rank, 1 if commercial(doc) else 0, date, regno)

    return min(members, key=sort_key)


# ---------------------------------------------------------------------------
# Projects the name rule leaves split: listed in samegroup (websearch searches their numbers; it cannot import this module)
# ---------------------------------------------------------------------------

async def web_links(db, docs: List[dict]) -> Tuple[List[List[str]], Dict[str, str]]:
    """The groups the web proves among the split candidates (samegroup.groups), and the name the web gives each (by member
    number). Reads the stored Google results for the members' MahaRERA numbers; makes no search."""
    cands = split_candidates(docs, include_merged=True)
    regnos = [m["regno"] for c in cands for m in c["members"]]
    if not regnos:
        return [], {}
    results: Dict[str, List[dict]] = {}
    for r in await db.get_collection(RESULTS).find({"_id": {"$in": regnos}}).to_list(None):
        results[r["_id"]] = r.get("results") or []
    links: List[List[str]] = []
    names: Dict[str, str] = {}
    for c in cands:
        for g in samegroup.groups(c["docs"], results):
            links.append(g)
            mine = [d for d in c["docs"] if str(d.get("regno") or d["_id"]) in g]
            places = {p for d in mine for p in (d.get("pune_place_name"), (BY_KEY.get(d.get("locality") or "") or None)
                                                 and BY_KEY[d["locality"]].name) if p}
            name = samegroup.web_name(mine, results, c["name"], places)
            if name:
                names.update({r: name for r in g})
    return links, names


# ---------------------------------------------------------------------------
# Cluster report
# ---------------------------------------------------------------------------

async def cluster_report(db) -> List[dict]:
    """Clusters in our areas (locality in BY_KEY), sorted by size desc.

    Each row: {cluster_id, primary, hosted, size, members: [{regno, name, slug, locality, promoter, pincode}]}
    `hosted` is False when the primary is not a page search may list: its members keep their own pages for now.
    """
    from app.modules.newsroom.store import Store
    from .pages import can_host
    store = Store(db)
    all_docs = await store.all_projects()

    conf = await confirmed_groups(db)
    conf.update(owner_groups(all_docs, conf))
    clusters = compute_clusters(all_docs, conf, (await web_links(db, all_docs))[0])

    by_id = {d.get("regno") or d["_id"]: d for d in all_docs}

    # Filter to clusters where at least one member is in our areas
    rows = []
    for cid, members in clusters.items():
        in_area = [m for m in members if by_id.get(m, {}).get("locality") in BY_KEY]
        if not in_area:
            continue
        primary = _primary_for(members, by_id)
        member_rows = []
        for regno in sorted(members, key=lambda r: (r != primary, r)):
            doc = by_id.get(regno, {})
            member_rows.append({
                "regno": regno,
                "name": doc.get("name") or "",
                "slug": doc.get("page_slug") or "",
                "locality": doc.get("locality") or "",
                "promoter": doc.get("promoter") or "",
                "pincode": str(doc.get("pincode") or ""),
            })
        rows.append({
            "cluster_id": cid,
            "primary": primary,
            "name": group_name([by_id.get(m, {}).get("name") or "" for m in sorted(members, key=lambda r: r != primary)]),
            "hosted": can_host(by_id.get(primary, {})),
            "size": len(members),
            "members": member_rows,
        })

    rows.sort(key=lambda r: (-r["size"], r["cluster_id"]))
    return rows


# ---------------------------------------------------------------------------
# Assign cluster_id and cluster_primary to store docs
# ---------------------------------------------------------------------------

MERGES = "project_merges"   # append-only: every change of which registrations share a page, its rule and its doubts


def rule_of(cid: str) -> str:
    """Which rule made a group, from its id (compute_clusters and same_project name them)."""
    if cid.startswith("group:owner:"):
        return "owner"
    if cid.startswith("group:"):
        return "confirmed group"
    if cid.startswith("web:"):
        return "web proof"
    if cid.startswith("same:"):
        return "same name and place"
    if cid.startswith("spot:"):
        return "same name, pin and builder"
    if cid.startswith("near:"):
        return "close name"
    return "name, promoter and pincode"


def doubts(members: List[dict]) -> List[str]:
    """Why registrations a rule put together may not be one project, plainly; [] when nothing says so. Pins measured on the
    projects settle where they are: further apart than samegroup.FAR_KM is a doubt, and close pins clear different pincodes
    (a project can straddle one). Where any registration lacks a measured pin, different pincodes or places are a doubt."""
    out = []
    far = max((km for a, b in combinations(members, 2) if (km := samegroup.km_apart(a, b)) is not None), default=None)
    if far is not None and far > samegroup.FAR_KM:
        out.append(f"pins {far:.1f} km apart")
    if not all(samegroup.has_pin(m) for m in members):
        codes = sorted({str(m.get("pincode") or "").strip() for m in members} - {""})
        if len(codes) > 1:
            out.append("different pincodes: " + ", ".join(codes))
        places = sorted({str(m.get("pune_place") or m.get("locality") or "").strip() for m in members} - {""})
        if len(places) > 1:
            out.append("different places: " + ", ".join(places))
    return out


def respect_apart(clusters: Dict[str, List[str]], by_id: Dict[str, dict]) -> Dict[str, List[str]]:
    """The owner's "apart" beats every rule but the owner's own "same": of registrations sharing one `split_apart` mark, a
    group keeps the first. Before 2026-12-11 only the web proof read the mark, so "apart" on towers the name rule joined did
    nothing."""
    out: Dict[str, List[str]] = {}
    for cid, members in clusters.items():
        if cid.startswith("group:owner:"):
            out[cid] = members
            continue
        seen, keep = set(), []
        for r in members:
            mark = by_id.get(r, {}).get("split_apart")
            if mark and mark in seen:
                continue
            if mark:
                seen.add(mark)
            keep.append(r)
        if len(keep) >= 2 or (keep and cid.startswith("group:")):   # a rule's group of one is no group
            out[cid] = keep
    return out


def hold_doubts(clusters: Dict[str, List[str]], by_id: Dict[str, dict]) -> Tuple[Dict[str, List[str]], Dict[str, dict]]:
    """(the groups to apply, {group id: {with, why, held}} the owner is asked about). A group a rule made, with doubts:
    - already one page (every member had this one group before): applied, and listed for a check (`held` False);
    - new, or taking in registrations: held (`held` True); what was already together stays together. The owner's "same" or
      "apart" in Studio decides it. Groups the owner or an agent confirmed are decisions and are never held."""
    out: Dict[str, List[str]] = {}
    asks: Dict[str, dict] = {}
    kept: Dict[str, List[str]] = {}
    for cid, members in clusters.items():
        if len(members) < 2 or cid.startswith("group:"):
            out[cid] = members
            continue
        why = doubts([by_id[m] for m in members])
        if not why:
            out[cid] = members
            continue
        before = {by_id[m].get("cluster_id") for m in members}
        if len(before) == 1 and None not in before:
            out[cid] = members
            asks[cid] = {"with": sorted(members), "why": why, "held": False, "rule": rule_of(cid)}
            continue
        asks[cid] = {"with": sorted(members), "why": why, "held": True, "rule": rule_of(cid)}
        for m in members:
            if by_id[m].get("cluster_id"):
                kept.setdefault(by_id[m]["cluster_id"], []).append(m)
    # what a held group's registrations already shared stays one page, unless its id now names another group
    taken = {m for ms in out.values() for m in ms}
    for old, ms in kept.items():
        ms = [m for m in ms if m not in taken]
        if len(ms) >= 2 and old not in out:
            out[old] = ms
    return out, asks


async def assign_clusters(store, docs: List[dict], now: Optional[datetime] = None) -> int:
    """Compute clusters for all docs and store cluster_id / cluster_primary on each record.

    Returns the number of records updated.  Call after assign_all slugs.
    cluster_primary is None for the primary record in a cluster (it IS the primary).
    cluster_id is None for records not in any cluster.
    `cluster_doubt` is set on the records of a group the owner is asked about (hold_doubts), None on the rest; each change of a
    group's registrations is logged to MERGES.
    """
    now = now or datetime.now(timezone.utc)
    conf = await confirmed_groups(store.db)
    conf.update(owner_groups(docs, conf))
    links, web_names = await web_links(store.db, docs)
    by_id = {d.get("regno") or d["_id"]: d for d in docs}
    clusters, asks = hold_doubts(respect_apart(compute_clusters(docs, conf, links), by_id), by_id)
    asks.update(near_asks(clusters, by_id, {m for ask in asks.values() for m in ask["with"]}))

    # Build assignment map: regno → (cluster_id, primary_regno). A group of towers whose completion dates are all still
    # unknown clusters too: nothing is indexable yet, and the page is ready when one of them becomes.
    assignment: Dict[str, Tuple[str, str]] = {}
    shared: Dict[str, str] = {}      # primary -> the name its registrations share (the merged page's name, pages.names)
    for cid, members in clusters.items():
        primary = _primary_for(members, by_id)
        for regno in members:
            assignment[regno] = (cid, primary)
        if len(members) >= 2:
            # a group the web proved takes the name two sites give it ("Sonigara The Unicorn"), else the name its towers share
            shared[primary] = (cid.startswith("web:") and next((web_names[m] for m in members if m in web_names), None)) or \
                group_name([by_id[m].get("name") or "" for m in sorted(members, key=lambda r: r != primary)])
    doubt_of = {m: {"cluster": cid, **ask} for cid, ask in asks.items() for m in ask["with"]}
    log = _changes(by_id, clusters, assignment, asks, now)

    n = 0
    for doc in docs:
        regno = doc.get("regno") or doc["_id"]
        info = assignment.get(regno)
        doubt = doubt_of.get(regno)
        fields: dict = {}
        if info:
            cid, primary = info
            cluster_primary = None if regno == primary else primary
            name = shared.get(regno) or None
            if doc.get("cluster_id") != cid or doc.get("cluster_primary") != cluster_primary or doc.get("group_name") != name:
                fields.update(cluster_id=cid, cluster_primary=cluster_primary, group_name=name)
        elif doc.get("cluster_id") is not None or doc.get("group_name"):
            fields.update(cluster_id=None, cluster_primary=None, group_name=None)   # clear stale cluster fields
        if (doc.get("cluster_doubt") or None) != doubt:
            fields["cluster_doubt"] = doubt
        if fields:
            await store.set_project(regno, **fields)
            n += 1
    for entry in log:
        await store.db.get_collection(MERGES).insert_one(entry)
    await _date_changed_groups(store, by_id, now)
    return n


CHANGE_SHOWN_FOR = timedelta(days=1)


async def _date_changed_groups(store, by_id: Dict[str, dict], now: datetime) -> None:
    """A group whose registrations changed in the last day moves its records' `shown_changed_at`, once, so the page's date
    moves (pages.page_updated) and the rebuild loop remakes it and the lists that show it as a card (seo.rebuild
    names_elsewhere) within minutes. Without it a merge changed no page's date, and the area page kept both cards until its
    copy aged out a day later (Goel Ganga Asmi on Wakad, 2026-12-18). Reading the last day's log, not only this run's, also dates
    a group joined by a run before this rule existed."""
    since = now - CHANGE_SHOWN_FOR
    changed = store.db.get_collection(MERGES).find({"at": {"$gte": since}, "action": {"$in": ["merged", "split", "changed"]}})
    stamp: Dict[str, datetime] = {}
    for entry in await changed.to_list(None):
        for regno in set(entry.get("before") or []) | set(entry.get("after") or []):
            at = _aware(entry["at"])
            stamp[regno] = max(stamp.get(regno, at), at)
    for regno, at in stamp.items():
        doc = by_id.get(regno)
        shown = doc.get("shown_changed_at") if doc else None
        if doc is None or (isinstance(shown, datetime) and _aware(shown) >= at):
            continue
        await store.set_project(regno, shown_changed_at=now)
        doc["shown_changed_at"] = now


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _changes(by_id: Dict[str, dict], clusters: Dict[str, List[str]], assignment: Dict[str, Tuple[str, str]],
             asks: Dict[str, dict], now: datetime) -> List[dict]:
    """The log entries for one run: each group whose registrations changed (merged, split or changed, before and after), and
    each doubt newly put to the owner (held or check)."""
    before: Dict[str, set] = {}
    for regno, d in by_id.items():
        if d.get("cluster_id"):
            before.setdefault(d["cluster_id"], set()).add(regno)
    after = {cid: set(ms) for cid, ms in clusters.items()}
    out = []
    for cid in sorted(set(before) | set(after)):
        b = before.get(cid, set()) if len(before.get(cid, ())) >= 2 else set()
        a = after.get(cid, set()) if len(after.get(cid, ())) >= 2 else set()
        if a == b:
            continue
        action = "merged" if not b else "split" if not a else "changed"
        primary = assignment[next(iter(a))][1] if a else None
        out.append({"at": now, "action": action, "cluster_id": cid, "rule": rule_of(cid), "before": sorted(b), "after": sorted(a),
                    "primary": primary, "doubts": (asks.get(cid) or {}).get("why") or []})
    for cid, ask in asks.items():
        known = [by_id[m].get("cluster_doubt") or {} for m in ask["with"]]
        if all(k.get("cluster") == cid and k.get("why") == ask["why"] and k.get("held") == ask["held"] for k in known):
            continue   # already put to the owner
        out.append({"at": now, "action": "held" if ask["held"] else "check", "cluster_id": cid, "rule": ask["rule"],
                    "before": [], "after": ask["with"], "primary": None, "doubts": ask["why"]})
    return out


# ---------------------------------------------------------------------------
# __main__: python -m app.modules.areastats.clusters --report
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import asyncio
    import os
    import sys

    from motor.motor_asyncio import AsyncIOMotorClient

    async def _run():
        mongo_url = os.environ.get("MONGODB_URL") or os.environ.get("MONGO_URL", "mongodb://localhost:27017")
        db_name = os.environ.get("DATABASE_NAME") or os.environ.get("DB_NAME", "propertyai")
        client = AsyncIOMotorClient(mongo_url)
        db = client[db_name]
        try:
            rows = await cluster_report(db)
        finally:
            client.close()

        merged = [r for r in rows if r["hosted"]]
        print(f"Cluster report — {len(merged)} clusters take their members' pages; {len(rows) - len(merged)} have no "
              f"primary a search may list yet, so their members keep their own pages; {len(rows)} clusters in our areas\n")
        for r in rows:
            promoter = r["members"][0]["promoter"] if r["members"] else ""
            pincode = r["members"][0]["pincode"] if r["members"] else ""
            pline = f" | {promoter}" if promoter else " | (no promoter)"
            alone = "" if r["hosted"] else "   → MEMBERS KEEP THEIR OWN PAGES"
            print(f"[{r['size']}] \"{r['name']}\"  {r['cluster_id']}  primary={r['primary']}{pline}  pin={pincode}{alone}")
            for m in r["members"]:
                flag = "*" if m["regno"] == r["primary"] else " "
                print(f"  {flag} {m['regno']:30s} {m['name']}")
            print()

    if "--report" not in sys.argv:
        print("Usage: python -m app.modules.areastats.clusters --report")
        sys.exit(1)

    asyncio.run(_run())
