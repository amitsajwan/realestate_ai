"""The public site's addresses for places and projects, in one place (owner 2026-12-04: "area/project").

From 2026-12-04 a Pune place's pages live under `/pune/<place>` and a project's under its place, `/pune/<place>/<project slug>`,
so every page about an area sits in one folder and links between neighbours read as a tree. The old addresses
(`/projects/area/<place>/...`, `/projects/<slug>`) answer 308 to the new ones (frontend proxy.ts), and Google reports both for a
few weeks, so everything that reads an address back (Search Console counts, visit logs, the page audit) accepts either form.

A project's place is its Pune place (`pune_place`, the key its area lists filter on), else the area it was filed in (`locality`).
A project with neither keeps `/projects/<slug>`. The slug stays whole ("tranquil-wagholi" under /pune/wagholi): it is the page's
one id, renamed only by areastats.pages.rename_addresses, and cutting the place word off would make two projects' addresses
collide.

What follows `/pune/<place>/` is a list (a facet: "top", "2-bhk", "possession-2027", "by-<builder>", "under-50-lakh"), a research
page ("schools", "commute", "rent") or a project slug. A project slug always ends in a name or place word, never matches LIST_SEGMENT.
"""
import re
from typing import Any, Mapping, Optional, Tuple

ROOT = "/pune"
OLD_PLACE_ROOT = "/projects/area"
OLD_PROJECT_ROOT = "/projects"

BUDGET_SLUGS = ("under-50-lakh", "50-lakh-to-1-crore", "1-to-2-crore", "above-2-crore")
RESEARCH_KINDS = ("schools", "commute", "rent")
# the first segment of a list or research page under a place; anything else there is a project
LIST_SEGMENT = re.compile(r"^(?:new-launches|top|ready-to-move|all|[1-9]-bhk|possession-\d{4}|by-[a-z0-9-]+|"
                          + "|".join(map(re.escape, BUDGET_SLUGS + RESEARCH_KINDS)) + r")$")
# pages under /projects that are not a project (/projects/upcoming/<slug>, /projects/from-space, /projects/details-coming)
NOT_PROJECTS = ("area", "upcoming", "from-space", "details-coming")
_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def place_slug(key: Optional[str]) -> str:
    """A Pune place key ("upper_kharadi") as it is written in an address ("upper-kharadi")."""
    return (key or "").strip().lower().replace("_", "-")


def place_path(place: str, *segments: str) -> str:
    """`/pune/<place>[/<segment>...]`; `place` is a key or a slug."""
    return "/".join([ROOT, place_slug(place), *[s for s in segments if s]])


def project_place(doc: dict) -> Optional[str]:
    """The place slug a project's page sits under, None when it has none."""
    key = doc.get("pune_place") or doc.get("locality")
    return place_slug(key) if key else None


def project_path_for(slug: str, place: Optional[str]) -> str:
    """A project's address from its slug and place (key or slug); `/projects/<slug>` without a place."""
    return place_path(place, slug) if place else f"{OLD_PROJECT_ROOT}/{slug}"


def project_path(doc: dict, slug: Optional[str] = None) -> str:
    """A register record's page address. `slug` overrides the record's own (an old address of the same page)."""
    return project_path_for(slug or doc.get("page_slug") or "", project_place(doc))


def project_slug(path: str) -> Optional[str]:
    """The project slug an address names, in either form, with any query, anchor or sub-page (/video, /from-space) dropped; None
    for anything that is not a project page."""
    p = (path or "").split("?")[0].split("#")[0]
    m = re.match(rf"^/pune/{_SLUG}/({_SLUG})(?:/|$)", p)
    if m:
        return None if LIST_SEGMENT.match(m.group(1)) else m.group(1)
    m = re.match(rf"^/projects/({_SLUG})(?:/|$)", p)
    if m and m.group(1) not in NOT_PROJECTS:
        return m.group(1)
    return None


def place_of_path(path: str) -> Optional[Tuple[str, Tuple[str, ...]]]:
    """(place slug, the list's segments) for a place page or one of its lists or research pages, in either form; None for
    anything else (a project under a place is not a place page)."""
    p = (path or "").split("?")[0].split("#")[0].rstrip("/")
    for root in (OLD_PLACE_ROOT, ROOT):
        m = re.match(rf"^{re.escape(root)}/({_SLUG})((?:/{_SLUG})*)$", p)
        if m:
            segs = tuple(s for s in m.group(2).split("/") if s)
            if root == ROOT and segs and not LIST_SEGMENT.match(segs[0]):
                return None
            return m.group(1), segs
    return None


def is_place_page(path: str) -> bool:
    return place_of_path(path) is not None


def is_project_page(path: str) -> bool:
    return project_slug(path) is not None


def fill_project_paths(data: Any, path_of: Mapping[str, str]) -> Any:
    """Every project named in a page's data by its slug alone (a dict with "slug" and no "path") gets its address, `path_of[slug]`.

    The site links a project by the "path" it is sent, else by its place, else by /projects/<slug>, which only forwards (308) to the
    page. Lists that sent the slug alone (a place's price table, "Other projects in", "Being built around it") so linked the old
    addresses from every project and area page (Karve Nagar's price table, 2026-12-18). Filled here, once, for whole answers, so a
    list added later is covered too. A dict that already has "path" (even None: a list page left unlinked) is kept as it is, and a
    slug that is not a project page's (a builder's, a place's) is not in `path_of`. The answer's own top-level "slug" is the page's
    own id (an area's, a builder's) and is left alone. Changes `data` in place and returns it."""
    stack = list(data.values()) if isinstance(data, dict) else [data]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            slug = x.get("slug")
            if isinstance(slug, str) and "path" not in x and slug in path_of:
                x["path"] = path_of[slug]
            stack.extend(v for v in x.values() if isinstance(v, (dict, list)))
        elif isinstance(x, list):
            stack.extend(v for v in x if isinstance(v, (dict, list)))
    return data
