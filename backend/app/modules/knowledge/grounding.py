"""Grounding: the ONLY things a reply may say. `facts_for(ref, db)` turns a listing, a showcase sample home, a calendar item or an area into a
Grounding of plain sentences. Nothing is invented: every sentence comes from a stored field, the agent's `about` block, the sample dataset,
the item's own caption / library text, or the curated area facts. Agent-written text with a phone number, a link or hype is dropped.

Layout of a Grounding (all sentences are English; the reply layer handles language):
  facts       statements about THIS home / post (or, for an area grounding, about the area)
  area_facts  statements about the area the home is in (only used for area-type questions such as commute and metro)
  general     process statements that are true for any home (site visits, loans, how to check RERA)
  advice      'what to check' lines (never presented as facts)
  faq         agent-written or curated {q, a} pairs
Collections read: listings, content_calendar (the calendar's table, named here to stay loosely coupled).
"""
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

from app.platform.text import HYPE, PHONE, money, sqft

from .areas import AreaFacts, area_facts

CALENDAR_COLLECTION = "content_calendar"
URL = re.compile(r"https?://|www\.|\b\w+\.(?:com|in|org|gov\.in|net)\b", re.I)
INTEREST = "{interest_url}"
# A post's own asks ("Comment INFO and we will send you the price sheet", "Swipe: ...", "WhatsApp: +91 ...") are not facts: the WhatsApp
# bot answered "price list please" from them by sending the buyer back to comment (2026-10-20)
CALL_TO_ACTION = re.compile(r"\bcomment\b|\bswipe\b|whatsapp|\bsend this\b|\btap\b|\bfollow (?:us|the page|this)|कमेंट|स्वाइप", re.I)

VISIT = "You can request a site visit and the agent will confirm a day and time."
LOAN = "Most buyers use a home loan; a bank will tell you your eligibility, so keep income proofs and ID ready."
RERA_GENERAL = "Every project above the RERA limits must be registered, and its RERA number, promised possession date and complaints can be looked up on the MahaRERA website."
GENERAL = [VISIT, LOAN, RERA_GENERAL]
SAMPLE_1 = "This is a sample home shown for illustration, not available for sale."
SAMPLE_2 = "Because it is a sample, it cannot be visited or booked; tell us your budget and preferred area and we will look for a real match."


@dataclass
class Ref:
    kind: str   # 'listing' | 'sample' | 'calendar' | 'area' | 'text'
    id: str     # listing id | sample slug | calendar item id | area key or name | the post text

    @staticmethod
    def listing(id: str) -> "Ref":
        return Ref("listing", id)

    @staticmethod
    def sample(slug: str) -> "Ref":
        return Ref("sample", slug)

    @staticmethod
    def calendar(id: str) -> "Ref":
        return Ref("calendar", id)

    @staticmethod
    def area(name: str) -> "Ref":
        return Ref("area", name)

    @staticmethod
    def text(message: str) -> "Ref":
        return Ref("text", message)


@dataclass
class Grounding:
    subject: str
    facts: List[str] = field(default_factory=list)
    faq: List[Dict[str, str]] = field(default_factory=list)       # agent-written (listing) or curated (area) question/answer pairs
    area_faq: List[Dict[str, str]] = field(default_factory=list)  # the area's curated pairs, for a listing or sample in that area
    links: Dict[str, str] = field(default_factory=lambda: {"interest": INTEREST, "page": ""})  # the caller fills the real URLs
    kind: str = "listing"          # listing | sample | post | area
    sample: bool = False
    area_facts: List[str] = field(default_factory=list)
    general: List[str] = field(default_factory=lambda: list(GENERAL))
    advice: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)   # audit only: where the statements come from
    locality: Optional[str] = None
    prices: Optional[dict] = None  # a project page's prices as the page shows them (areastats.prices.for_chat): {lines, said}
    use: str = ""                  # a project page: homes, commercial (shops and offices), mixed, unknown (areastats.pages.use)
    guide: bool = False            # our own educational post (a scheme, a how-to): what it does not cover is promised as a later post, not sent to an agent

    @property
    def noun(self) -> str:
        return {"area": "area", "post": "post"}.get(self.kind, "home")

    def corpus(self) -> str:
        """Everything a reply may quote (used to validate numbers and names)."""
        return " ".join(self.facts + self.area_facts + self.general + self.advice + [f"{x['q']} {x['a']}" for x in self.faq + self.area_faq] + [self.subject])


def _clean(s: Any) -> Optional[str]:
    """One tidy sentence, or None when it is empty or unsafe to repeat in public (phone, link, hype)."""
    t = " ".join(str(s or "").split()).strip()
    if not t or PHONE.search(t) or URL.search(t) or HYPE.search(t):
        return None
    return t if t[-1] in ".!?" else t + "."


def _add(out: List[str], *sentences: Any) -> None:
    for s in sentences:
        c = _clean(s)
        if c and c not in out:
            out.append(c)


def _join(items: List[str]) -> str:
    return ", ".join(i for i in (str(x).strip() for x in items) if i)


def _faq(items: Any, limit: int = 8) -> List[Dict[str, str]]:
    out = []
    for it in (items or [])[:limit]:
        q, a = _clean((it or {}).get("q")), _clean((it or {}).get("a"))
        if q and a:
            out.append({"q": q, "a": a})
    return out


def _area_part(g: Grounding, af: Optional[AreaFacts]) -> None:
    if not af:
        return
    g.locality = af.name
    for f in af.facts:
        (g.advice if f.startswith("Check:") else g.area_facts).append(f)
    pairs = [{"q": q, "a": a} for q, a in af.faq]
    if g.kind == "area":
        g.faq += pairs
    else:
        g.area_faq += pairs
    g.sources += list(af.sources)


# ---- listing --------------------------------------------------------------------------------------------------------
POSSESSION = {"ready": "It is ready to move.", "under_construction": "It is under construction."}
NEAR_LABEL = {"school": "school", "hospital": "hospital", "transit": "transit stop", "office": "office park", "market": "market", "park": "park", "other": "place"}


def listing_grounding(doc: dict) -> Grounding:
    about = doc.get("about") if isinstance(doc.get("about"), dict) else {}
    rent = (doc.get("transaction") or "sale") == "rent"
    loc = ", ".join(p for p in (doc.get("locality"), doc.get("city")) if p)
    bhk = doc.get("bhk")
    bhk_t = (f"{int(bhk)} BHK" if float(bhk).is_integer() else f"{bhk:g} BHK") if bhk else ""
    subject = (doc.get("title") or " ".join(x for x in (bhk_t, doc.get("property_type") or "home", ("in " + loc) if loc else "") if x)).strip()
    g = Grounding(subject=subject, kind="listing", sample=(doc.get("title") or "").strip().lower().startswith("sample"))
    f = g.facts
    if g.sample:  # a stored sample listing is still only an illustration: the first two sentences are what availability and visit questions get
        _add(f, SAMPLE_1, SAMPLE_2)
        g.general = [LOAN]
    _add(f, f"It is a {bhk_t} {doc.get('property_type') or 'home'} {'for rent' if rent else 'for sale'}{' in ' + loc if loc else ''}." if bhk_t or loc else None)
    if loc:
        _add(f, f"It is located in {loc}.")
    if doc.get("price_inr"):
        amount = money(int(doc["price_inr"]), rent)
        _add(f, f"The sample price figure is {amount}, a labelled sample figure and not a real offer." if g.sample else f"The {'rent' if rent else 'price'} is {amount}.")
    if doc.get("carpet_sqft"):
        _add(f, f"The carpet area is {sqft(int(doc['carpet_sqft']))}.")
    if doc.get("super_built_up_sqft"):
        _add(f, f"The super built-up area is {sqft(int(doc['super_built_up_sqft']))}.")
    if doc.get("floor") is not None:
        _add(f, f"It is on floor {doc['floor']}{' of ' + str(doc['total_floors']) if doc.get('total_floors') else ''}.")
    if doc.get("furnishing"):
        _add(f, "It is " + {"semi": "semi-furnished", "unfurnished": "unfurnished", "furnished": "furnished"}.get(doc["furnishing"], str(doc["furnishing"])) + ".")
    p = doc.get("possession")
    if p:
        _add(f, POSSESSION.get(p, f"Possession is listed as {p}."))
    if doc.get("rera_no"):
        _add(f, f"The RERA number is {doc['rera_no']}.")
    if doc.get("project_name") or about.get("project_name"):
        _add(f, f"The project is {about.get('project_name') or doc.get('project_name')}.")
    amen = list(dict.fromkeys([str(a).strip() for a in (doc.get("amenities") or []) + (about.get("amenities") or []) if str(a).strip()]))
    if amen:
        _add(f, f"Amenities: {_join(amen)}.")
    status = None if g.sample else doc.get("status")
    if status == "live":
        _add(f, "It is currently listed as available on our site.")
    elif status == "under_offer":
        _add(f, "It is currently under offer, so it may no longer be available.")
    # agent-supplied project and area knowledge (the `about` block); every key is optional
    if about.get("builder_known_as"):
        _add(f, f"The builder is known as {about['builder_known_as']}.")
    if about.get("highlights"):
        _add(f, f"Highlights: {_join(list(about['highlights'])[:6])}.")
    for n in (about.get("nearby") or [])[:12]:
        if isinstance(n, dict) and n.get("name"):
            mins = n.get("minutes")
            _add(f, f"Nearby {NEAR_LABEL.get(n.get('type'), 'place')}: {n['name']}{f', about {int(mins)} minutes away' if isinstance(mins, (int, float)) and mins > 0 else ''}.")
    for line in (about.get("connectivity") or [])[:6]:
        _add(f, f"Connectivity: {line}")
    for key, label in (("water", "Water supply"), ("power_backup", "Power backup"), ("maintenance", "Maintenance"), ("society", "Society"),
                       ("parking", "Parking"), ("possession_note", "Possession"), ("rera_note", "RERA")):
        if about.get(key):
            _add(f, f"{label}: {about[key]}")
    g.faq = _faq(about.get("faq"))
    g.sources.append("the agent's listing")
    # the agent's project files read by propertyfacts.files: the BUILDER's claims, said as such, never as checked facts
    fc = doc.get("file_claims") if isinstance(doc.get("file_claims"), dict) else {}
    for c in (fc.get("brochure") or [])[:12]:
        _add(f, f"The builder's brochure says: {c}")
    for c in (fc.get("video") or [])[:12]:
        _add(f, f"In the builder's site video: {c}")
    if fc.get("brochure") and not fc.get("rera_on_brochure") and not doc.get("rera_no"):
        _add(f, "The brochure shows no MahaRERA registration number; ask the agent for it before booking.")
    if fc.get("brochure") or fc.get("video"):
        g.sources.append("the builder's brochure and video (the builder's claims, not checked by us)")
    _area_part(g, area_facts(doc.get("locality")))
    return g


# ---- data passed in at startup (app/wiring.py): showcase's sample homes and the calendar's verified evergreen posts ----
def _no_sample(slug: str):
    raise KeyError(slug)


_sources: Dict[str, Any] = {"sample_home": _no_sample, "icon_labels": {}, "evergreen_post": lambda slug: None}


def configure(sample_home: Callable[[str], Any], icon_labels: Dict[str, str], evergreen_post: Callable[[str], Any]) -> None:
    """sample_home(slug) -> a home with bhk, locality, carpet_text, ... (KeyError when unknown); evergreen_post(slug) -> a
    post with body, title and review, or None."""
    _sources.update(sample_home=sample_home, icon_labels=icon_labels, evergreen_post=evergreen_post)


# ---- sample home ----------------------------------------------------------------------------------------------------
def sample_grounding(slug: str) -> Grounding:
    h = _sources["sample_home"](slug)
    g = Grounding(subject=f"Sample home: {h.title}", kind="sample", sample=True, general=[LOAN, "A sample home has no RERA number; real listings show theirs, and every project can be looked up on the MahaRERA website."])
    f = g.facts
    _add(f, SAMPLE_1, SAMPLE_2,
         f"It is a {h.bhk} BHK in {h.locality}.", f"This sample home is located in {h.locality}, Pune.",f"The carpet area is {h.carpet_text}.", f"It is on floor {h.floor} of {h.total_floors}.",
         f"The sample price figure is {h.price_text}, a labelled sample figure and not a real offer.",
         f"It is {h.furnishing.lower()}.")
    _add(f, ("In this sample the home is ready to move." if h.ready else f"In this sample the home is {h.possession[0].lower() + h.possession[1:]}."))
    if h.facing:
        _add(f, f"It faces {h.facing.lower()}.")
    icons = _sources["icon_labels"]
    labels = [icons[a] for a in h.amenities if a in icons]
    if labels:
        _add(f, f"The sample society shows these amenities: {_join(labels)}.")
    _add(f, f"Highlights: {_join(list(h.highlights))}.")
    g.sources.append("showcase sample dataset (illustrative figures)")
    _area_part(g, area_facts(h.locality))
    return g


# ---- calendar item / evergreen post ---------------------------------------------------------------------------------
HASHTAG = re.compile(r"#\w+")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿️]")


def sentences(body: str) -> List[str]:
    text = EMOJI.sub("", HASHTAG.sub("", body or ""))
    text = re.sub(r"https?://\S+", "", text)
    out: List[str] = []
    for chunk in re.split(r"\n+", text):
        for s in re.split(r"(?<=[.!?])\s+", chunk.strip()):
            s = s.strip()
            if len(s) > 12 and not s.endswith("?") and "link in our bio" not in s.lower() and "link in bio" not in s.lower():
                out.append(s)
    return out


def post_grounding(subject: str, body: str, review: str = "") -> Grounding:
    g = Grounding(subject=subject or "this post", kind="post")
    for s in sentences(body):
        if not CALL_TO_ACTION.search(s):
            _add(g.facts, s)
    if review:
        g.sources.append(review)
    return g


def _inr(n) -> str:
    n = int(n or 0)
    return (f"{n / 1e7:.2f}".rstrip("0").rstrip(".") + " crore") if n >= 10_000_000 else (f"{n / 1e5:.2f}".rstrip("0").rstrip(".") + " lakh")


def _day(iso) -> str:
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    s = str(iso or "")
    return f"{int(s[8:10])} {months[int(s[5:7]) - 1]} {s[:4]}" if len(s) >= 10 else (f"{months[int(s[5:7]) - 1]} {s[:4]}" if len(s) == 7 else "")


def project_grounding(p: dict, agent_name: str = "the agent", page_url: str = "") -> Grounding:
    """A builder project (agentprojects public view): every sentence from the project record, MahaRERA facts with their read date."""
    g = Grounding(subject=p["name"], kind="listing", locality=p.get("locality"))
    where = f"{p['name']} is in {p['locality']}, Pune"
    _add(g.facts, where + (f", at {p['address']}." if p.get("address") else "."))
    r = p.get("rera") or {}
    _add(g.facts, f"Builder: {p['builder']}." + (f" Promoter on MahaRERA: {r['promoter']}." if r.get("promoter") else ""))
    regs = p.get("registrations") or []
    if len(regs) > 1:  # a marketed project sold under several registrations (agentprojects.groups); never its candidates
        _add(g.facts, f"{p['name']} is registered on MahaRERA as {len(regs)} separate registrations: "
                      + "; ".join(f"{r.get('tower') or 'one part'} {r['regno']}" + (f" ({r['holds']})" if r.get("holds") else "")
                                  for r in regs) + ".")
    else:
        _add(g.facts, f"MahaRERA registration number: {p['rera_no']}.")
    if p.get("scope_note"):
        _add(g.facts, p["scope_note"])
    for c in p.get("configurations") or []:
        _add(g.facts, f"{c['label']}: {c['carpet_sqft']} sq ft carpet, {_inr(c['price_inr'])} (price as quoted by {agent_name}; confirm before booking).")
    if r.get("completion_now"):
        _add(g.facts, f"The completion date filed with MahaRERA is {_day(r['completion_now'])}.")
    if p.get("possession_target"):
        _add(g.facts, f"The builder's own target for possession is {_day(p['possession_target'])}.")
    if r.get("units_total"):
        free = max(0, int(r["units_total"]) - int(r.get("units_booked") or 0))
        _add(g.facts, f"MahaRERA showed {r.get('units_booked') or 0} of {r['units_total']} homes booked, so about {free} not yet booked, "
                      f"as read on {_day(r.get('checked_at'))}. The project is under construction; {agent_name} confirms which homes and floors are open.")
    for n in p.get("nearby") or []:
        if n.get("km"):
            _add(g.facts, f"{n['name']} is about {n['km']} km away by road.")
        elif n.get("minutes"):
            _add(g.facts, f"{n['name']} is about {n['minutes']} minutes away" + (", as the builder says." if n.get("source") == "builder" else " (as quoted)."))
    if p.get("amenities"):
        _add(g.facts, "Amenities: " + ", ".join(p["amenities"][:12]) + ".")
    if page_url:
        g.links["page"] = page_url
    g.sources.append("agent_projects (owner-entered quotes) + MahaRERA public record")
    return g


def project_slug_of(calendar_slug: str) -> str:
    """'hd-goyal-my-home-reel' / 'house-deal-goyal-my-home' -> 'goyal-my-home'."""
    s = calendar_slug or ""
    for pre in ("hd-", "house-deal-"):
        if s.startswith(pre):
            s = s[len(pre):]
    return s[:-5] if s.endswith("-reel") else s


async def calendar_project_grounding(doc: dict, db, site_url: str = "") -> Optional[Grounding]:
    """For a calendar post made from an agent's builder project: the project's facts, not just the caption."""
    if (doc.get("creative") or {}).get("source") != "agentprojects" or not doc.get("agent_id"):
        return None
    from app.modules.agentprojects.service import public_view
    proj = await db.get_collection("agent_projects").find_one({"agent_id": doc["agent_id"], "slug": project_slug_of(doc.get("slug", ""))})
    if not proj:
        return None
    prof = await db.get_collection("agent_public_profiles").find_one({"agent_id": doc["agent_id"]}) or {}
    name = (prof.get("branding_data") or {}).get("business_name") or prof.get("agent_name") or "the agent"
    page = f"{site_url}/agent/{prof['slug']}/projects/{proj['slug']}" if site_url and prof.get("slug") else ""
    return project_grounding(public_view(proj), name, page)


def calendar_grounding(doc: dict) -> Optional[Grounding]:
    if doc.get("kind") == "showcase":
        try:
            return sample_grounding(doc["slug"])
        except KeyError:
            return None
    body, subject, review = doc.get("caption") or "", doc.get("slug") or "", ""
    try:
        e = _sources["evergreen_post"](doc.get("slug") or "")
    except Exception:
        e = None
    if e:
        body, subject, review = e.body, e.title, e.review
    g = post_grounding(subject, body, review)
    # the row's own reply sheet (reply_facts, reply_faq) comes first: what the post covers and what it does not ('homes only in Pune, PCMC, PMRDA')
    g.facts = [f for f in (_clean(x) for x in doc.get("reply_facts") or []) if f] + [f for f in g.facts if f not in (doc.get("reply_facts") or [])]
    g.faq, g.guide = _faq(doc.get("reply_faq")), True
    if doc.get("reply_facts") or doc.get("reply_faq"):
        # a guide's sheet is the whole truth for it: the home-buying lines (visit, loan, RERA) once answered 'certificate pending, can I
        # apply?' on the MHADA reel with the RERA sentence, because a misread topic found them before the sheet's own answer
        g.general = []
    return g if g.facts or g.faq else None


# ---- entry point ----------------------------------------------------------------------------------------------------
def _ref(ref: Union[Ref, dict, tuple]) -> Ref:
    if isinstance(ref, Ref):
        return ref
    if isinstance(ref, tuple):
        return Ref(*ref)
    for k in ("listing", "sample", "calendar", "area", "text"):
        if ref.get(k) or ref.get(k + "_id"):
            return Ref(k, ref.get(k) or ref.get(k + "_id"))
    raise ValueError(f"unknown grounding reference {ref!r}")


async def facts_for(ref: Union[Ref, dict, tuple], db=None) -> Optional[Grounding]:
    """The Grounding for a listing id, a showcase sample slug, a calendar item id, an area, or a post's own text. None when it cannot be found."""
    r = _ref(ref)
    if r.kind == "area":
        af = area_facts(r.id)
        if not af:
            return None
        g = Grounding(subject=f"{af.name}, Pune", kind="area", locality=af.name)
        _area_part(g, af)
        g.facts, g.area_facts = [x for x in g.area_facts], []
        return g
    if r.kind == "sample":
        try:
            return sample_grounding(r.id)
        except KeyError:
            return None
    if r.kind == "text":
        g = post_grounding("this post", r.id)
        return g if g.facts else None
    if db is None:
        return None
    if r.kind == "listing":
        doc = await db.get_collection("listings").find_one({"_id": r.id})
        return listing_grounding(doc) if doc else None
    if r.kind == "calendar":
        doc = await db.get_collection(CALENDAR_COLLECTION).find_one({"_id": r.id})
        if not doc:
            return None
        import os
        site = (os.environ.get("PUBLIC_SITE_URL") or "").rstrip("/")
        return await calendar_project_grounding(doc, db, site) or calendar_grounding(doc)
    return None
