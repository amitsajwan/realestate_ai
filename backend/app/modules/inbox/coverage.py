"""Coverage: which agents get the leads of which place (docs/plan/studio-coverage.md).

Two levels, set by an admin in Studio > More > Coverage:
  area   one of the places in app/core/pune_places.py (the fixed list: a lead's place comes from its project, the page it came from or
         what the buyer said, so an admin cannot type a new one). An area goes into a zone, never into another area (owner, 24 Dec 2026)
  zone   East, West, Central and South Pune, Pimpri-Chinchwad, Others, and any the admin adds. An area starts in its region (pune_places.region)

Who gets a lead is a rule on an area or a zone: {mode, agents, cursor}.
  inherit   (the default) no rule here: the zone's rule decides
  partner   the first of the agents who can take it (one partner for the area)
  turns     the agents in turn, the next one after the last that was given a lead
  presales  nobody by themselves: presales decide, and no zone or old rule is looked at

An area's rule wins over its zone's, and both win over the owner's old per-area rules (`lead_routes`, kept as the last resort so
nothing changes until an admin sets a rule here). Leads are passed by a rule only through the existing automatic pass
(followups.auto_passes), so an area with no rule here never moves a lead.

Collections (owned here, the only writer): `coverage_zones`, `coverage_areas` (only the areas an admin moved or gave a rule), `coverage_log` (append only: who changed what, with
the document before and after, because routing decides who earns from a lead).
The four regions are always there; `coverage_zones` holds only the ones an admin renamed, gave a rule or added.
"""
import logging
import re
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from app.core import areas as core_areas
from app.core import pune_places

log = logging.getLogger(__name__)

ZONES, AREAS, LOG = "coverage_zones", "coverage_areas", "coverage_log"
MODES = ("inherit", "partner", "turns", "presales")
AGENT_MODES = ("partner", "turns")
MAX_ZONES, MAX_AGENTS, MAX_NAME = 40, 20, 60


class CoverageError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:40]


OTHERS = slug(pune_places.R_OTHERS)
# the finer zones Coverage once had ("North Pune and Chakan", "Pune district"), {id: name}: Others holds their places now. One
# that an admin had given a rule stays, with its places, until the rule is cleared: folding it would change who gets those leads
FOLDED = {slug(p.zone): p.zone for p in pune_places.PLACES if p.zone not in pune_places.REGIONS}


FOUR = ("East Pune", "West Pune", "Central Pune")   # with Others, the zones there were on 24 Dec 2026 before the six


def builtin_zones() -> List[Tuple[str, str]]:
    """(id, name) of the zones that are always there (pune_places.REGIONS)."""
    return [(slug(r), r) for r in pune_places.REGIONS]


def zone_of(place: pune_places.Place, zones: Dict[str, dict]) -> str:
    """The id of the zone a place nobody moved is in. `zones`: Coverage.zones() by id."""
    old = slug(place.zone)
    return old if old in FOLDED and old in zones and not zones[old]["retired"] else slug(place.region)


def _moved_to(doc: dict, place: pune_places.Place) -> Optional[str]:
    """The zone an admin put this area in, or None when nobody did. Until 24 Dec 2026 giving an area an agent also stored the zone it was
    in by default (Others for all of South Pune and Pimpri-Chinchwad): that was no choice, so it follows the new list."""
    by_default = {place.zone, pune_places.R_OTHERS} if place.zone not in FOUR else {place.zone}
    zid = doc.get("zone_id")
    return zid if doc.get("moved") or zid not in {slug(z) for z in by_default} else None


def decides(rule: dict) -> bool:
    return rule["mode"] == "presales" or bool(rule["mode"] in AGENT_MODES and rule["agents"])


def place_key(text: str) -> Optional[str]:
    """The place a free-text area names ("Wagholi, Pune", "upper kharadi", "Lohgaon"), or None when it names none we know."""
    hit = pune_places.in_search(text or "")
    return hit[0].key if hit else None


def blank_rule() -> dict:
    return {"mode": "inherit", "agents": [], "cursor": 0}


def _rule(doc: Optional[dict]) -> dict:
    r = (doc or {}).get("rule") or {}
    mode = r.get("mode") if r.get("mode") in MODES else "inherit"
    return {"mode": mode, "agents": [str(a) for a in r.get("agents") or []], "cursor": int(r.get("cursor") or 0)}


def pick(rule: dict, usable: Iterable[str]) -> Optional[Tuple[str, int]]:
    """(agent, cursor to store once the lead is given to them) from the rule's agents, or None when none of them can take it now.
    partner: the first who can; turns: starting after the cursor, the next who can."""
    ok = set(usable)
    agents = rule.get("agents") or []
    if not agents or rule.get("mode") not in AGENT_MODES:
        return None
    if rule["mode"] == "partner":
        return next(((a, 0) for a in agents if a in ok), None)
    start = int(rule.get("cursor") or 0) % len(agents)
    for i in range(len(agents)):
        j = (start + i) % len(agents)
        if agents[j] in ok:
            return agents[j], (j + 1) % len(agents)
    return None


class Coverage:
    def __init__(self, db, now: Optional[Callable[[], datetime]] = None):
        self.db = db
        self.now = now or datetime.utcnow

    def c(self, name: str):
        return self.db.get_collection(name)

    # ---- reads ---------------------------------------------------------------------------------------------------------------
    async def zones(self) -> List[dict]:
        """Every zone, active ones first: the regions (with an admin's rename or rule laid over them) then the admin's."""
        stored = {d["_id"]: d for d in await self.c(ZONES).find({}).to_list(MAX_ZONES * 2)}
        out = []
        for i, (zid, name) in enumerate(builtin_zones()):
            d = stored.pop(zid, None) or {}
            out.append({"id": zid, "name": d.get("name") or name, "builtin": True, "retired": False, "order": i, "rule": _rule(d)})
        stored = {k: d for k, d in stored.items() if k not in FOLDED or decides(_rule(d))}
        for d in sorted(stored.values(), key=lambda x: (x.get("created_at") or datetime.min, x["_id"])):
            out.append({"id": d["_id"], "name": d.get("name") or FOLDED.get(d["_id"]) or d["_id"], "builtin": False, "retired": bool(d.get("retired")),
                        "order": len(out), "rule": _rule(d)})
        return out

    async def _stored(self) -> Dict[str, dict]:
        """{place key: the document that speaks for it}. Until 24 Dec 2026 an admin could put a place inside another area (Wagholi in
        Kharadi): such a place is an area of its own again, with the zone and the rule of the area that held it, so that nobody's
        leads change hands. Its own document wins once it has one (_split)."""
        docs = [d for d in await self.c(AREAS).find({}).to_list(500) if not d.get("retired")]
        held = {p: d for d in docs for p in d.get("places") or [] if p in pune_places.BY_KEY}
        return {**held, **{d["_id"]: d for d in docs if d["_id"] in (d.get("places") or []) and d["_id"] in pune_places.BY_KEY}}

    async def areas(self) -> List[dict]:
        """Every area, by name, with its zone and its rule."""
        stored, live = await self._stored(), await self._zone_ids()
        out = []
        for p in pune_places.PLACES:
            d = stored.get(p.key) or {}
            zid = _moved_to(d, p)
            out.append({"id": p.key, "name": p.name, "zone_id": zid if zid in live else zone_of(p, live), "rule": _rule(d)})
        return sorted(out, key=lambda a: a["name"].lower())

    async def has_rules(self) -> bool:
        """Any area or zone with agents to give leads to (the automatic pass runs only when something can pass them)."""
        for a in await self.areas():
            if a["rule"]["mode"] in AGENT_MODES and a["rule"]["agents"]:
                return True
        return any(z["rule"]["mode"] in AGENT_MODES and z["rule"]["agents"] for z in await self.zones() if not z["retired"])

    async def regions(self) -> Dict[str, str]:
        """{area: its zone's name}, as the admin has them now, for the screens of agents, who do not read Coverage."""
        zones = await self._zone_ids()
        return {a["id"]: zones[a["zone_id"]]["name"] for a in await self.areas()}

    async def resolve(self, texts: Iterable[str]) -> Optional[dict]:
        """The rule that decides a lead named by these places, most specific first, or None when no rule here speaks:
        {level: area|zone, id, name, mode, agents, cursor, place}. mode presales is returned too: it means stop, nobody by rule."""
        areas, zones = {a["id"]: a for a in await self.areas()}, await self._zone_ids()
        for text in texts:
            pk = place_key(text)
            if not pk:
                continue
            found = self._decides(pk, areas, zones)
            if found:
                return found
        return None

    @staticmethod
    def _decides(pk: str, areas: Dict[str, dict], zones: Dict[str, dict]) -> Optional[dict]:
        """The rule that decides this place: its own, else its zone's, else None."""
        area = areas.get(pk)
        for level, row in (("area", area), ("zone", zones.get(area["zone_id"]) if area else None)):
            if not row:
                continue
            r = row["rule"]
            if decides(r):
                return {"level": level, "id": row["id"], "name": row["name"], "mode": r["mode"], "agents": r["agents"],
                        "cursor": r["cursor"], "place": pk}
        return None

    async def places_of(self, agent_id: str) -> List[str]:
        """The places whose leads this agent is sent, alone or in turns: by the rules here, else by an old per-area rule."""
        areas, zones = {a["id"]: a for a in await self.areas()}, await self._zone_ids()
        old = await self.c("lead_routes").find({"kind": "area", "agent_id": agent_id}).to_list(500)
        routed = {place_key(r.get("label") or r.get("key") or "") for r in old}
        out = []
        for p in pune_places.PLACES:
            rule = self._decides(p.key, areas, zones)
            if agent_id in rule["agents"] if rule else p.key in routed:
                out.append(p.key)
        return out

    async def used(self, level: str, rid: str, cursor: int) -> None:
        """A lead was given by this rule: the next 'turns' pick starts after them. Not logged (it is not a change of the rules)."""
        col = ZONES if level == "zone" else AREAS
        if level == "area":
            await self._split()
        if level == "zone" and not await self.c(ZONES).find_one({"_id": rid}):
            return   # a built-in zone nobody stored a rule on cannot have given a lead
        await self.c(col).update_one({"_id": rid}, {"$set": {"rule.cursor": cursor}})

    async def log(self, by: str, action: str, target: str, before, after) -> None:
        await self.c(LOG).insert_one({"at": self.now(), "by": by, "action": action, "target": target, "before": before, "after": after})

    async def history(self, limit: int = 50) -> List[dict]:
        rows = await self.c(LOG).find({}).sort("at", -1).limit(limit).to_list(limit)
        return [{"at": r["at"], "by": r.get("by"), "action": r["action"], "target": r["target"]} for r in rows]

    # ---- seeding -------------------------------------------------------------------------------------------------------------
    async def ensure_seed(self, by: str = "system") -> bool:
        """The first time anyone opens Coverage: our eight covered areas (app/core/areas.py) are stored, and
        each owner rule that sends an area's leads to one agent becomes that area's partner rule. Returns whether it seeded."""
        if await self.c(AREAS).find_one({}) or await self.c(ZONES).find_one({}):
            return False
        now = self.now()
        by_place: Dict[str, str] = {}
        for a in core_areas.AREAS:
            p = pune_places.BY_KEY.get(a.key)
            if not p:
                continue
            by_place[p.key] = a.key
            await self.c(AREAS).insert_one({"_id": a.key, "name": a.name, "zone_id": slug(p.region), "places": [p.key], "retired": False,
                                            "rule": blank_rule(), "created_at": now, "updated_at": now, "seeded": True})
        for r in await self.c("lead_routes").find({"kind": "area"}).to_list(500):
            pk = place_key(r.get("label") or r.get("key") or "")
            aid = by_place.get(pk or "")
            if not aid:
                continue
            doc = await self.c(AREAS).find_one({"_id": aid})
            if doc and _rule(doc)["mode"] == "inherit":
                await self.c(AREAS).update_one({"_id": aid}, {"$set": {"rule": {"mode": "partner", "agents": [str(r["agent_id"])], "cursor": 0}}})
        await self.log(by, "seed", "coverage", None, {"areas": sorted(by_place.values())})
        return True

    # ---- writes (admin) ------------------------------------------------------------------------------------------------------
    @staticmethod
    def _name(text: str) -> str:
        name = re.sub(r"\s+", " ", text or "").strip()
        if not name or len(name) > MAX_NAME:
            raise CoverageError(f"Give it a name of up to {MAX_NAME} letters", 422)
        return name

    async def _zone_ids(self) -> Dict[str, dict]:
        return {z["id"]: z for z in await self.zones() if not z["retired"]}

    async def _unique(self, name: str, rows: List[dict], skip: str = "") -> None:
        if any(r["name"].lower() == name.lower() and r["id"] != skip and not r.get("retired") for r in rows):
            raise CoverageError(f"There is already one called {name}", 409)

    async def _free_id(self, col: str, base: str) -> str:
        base = base or "zone"
        rid, n = base, 2
        while await self.c(col).find_one({"_id": rid}):
            rid, n = f"{base}-{n}", n + 1
        return rid

    async def create_zone(self, name: str, by: str) -> dict:
        name = self._name(name)
        zones = await self.zones()
        if len([z for z in zones if not z["retired"]]) >= MAX_ZONES:
            raise CoverageError("That is enough zones", 409)
        await self._unique(name, zones)
        zid = await self._free_id(ZONES, slug(name))
        if zid in FOLDED or zid in dict(builtin_zones()):
            zid = await self._free_id(ZONES, zid + "-2")
        await self.c(ZONES).insert_one({"_id": zid, "name": name, "rule": blank_rule(), "retired": False, "created_at": self.now()})
        await self.log(by, "zone_created", zid, None, {"name": name})
        return {"id": zid}

    async def rename_zone(self, zid: str, name: str, by: str) -> dict:
        name = self._name(name)
        zones = await self.zones()
        z = next((x for x in zones if x["id"] == zid), None)
        if not z:
            raise CoverageError("No such zone", 404)
        await self._unique(name, zones, skip=zid)
        await self.c(ZONES).update_one({"_id": zid}, {"$set": {"name": name}}, upsert=True)
        await self.log(by, "zone_renamed", zid, {"name": z["name"]}, {"name": name})
        return {"id": zid}

    async def retire_zone(self, zid: str, by: str) -> dict:
        z = next((x for x in await self.zones() if x["id"] == zid), None)
        if not z or z["builtin"]:
            raise CoverageError("Only a zone you added can be retired", 409)
        if any(a["zone_id"] == zid for a in await self.areas()):
            raise CoverageError("Move its areas to another zone first", 409)
        await self.c(ZONES).update_one({"_id": zid}, {"$set": {"retired": True}})
        await self.log(by, "zone_retired", zid, {"name": z["name"]}, None)
        return {"id": zid}

    async def _split(self) -> None:
        """Give every place its own document, before a change is written to one: see _stored."""
        docs = [d for d in await self.c(AREAS).find({}).to_list(500) if not d.get("retired") and (d.get("places") or []) not in ([], [d["_id"]])]
        if not docs:
            return
        now, held = self.now(), await self._stored()
        for key, d in held.items():
            await self.c(AREAS).update_one({"_id": key}, {"$set": {"name": pune_places.BY_KEY[key].name, "zone_id": d.get("zone_id"), "moved": bool(d.get("moved")), "places": [key],
                                                                   "rule": _rule(d), "retired": False, "updated_at": now}}, upsert=True)
        for d in docs:
            if d["_id"] not in held:
                await self.c(AREAS).update_one({"_id": d["_id"]}, {"$set": {"places": [], "retired": True, "updated_at": now}})
            await self.log("system", "area_split", d["_id"], {"places": d["places"]}, None)

    async def _change_area(self, aid: str, change: dict) -> dict:
        """Write a zone or a rule on one area; returns the area as it was."""
        await self._split()
        a = next((x for x in await self.areas() if x["id"] == aid), None)
        if not a:
            raise CoverageError("No such area", 404)
        await self.c(AREAS).update_one({"_id": aid}, {"$set": {"name": a["name"], "places": [aid], "rule": a["rule"], "retired": False,
                                                               "updated_at": self.now(), **change}}, upsert=True)
        return a

    async def move_area(self, aid: str, zone_id: str, by: str) -> dict:
        if zone_id not in await self._zone_ids():
            raise CoverageError("Pick a zone for it", 422)
        a = await self._change_area(aid, {"zone_id": zone_id, "moved": True})
        await self.log(by, "area_moved", aid, {"zone_id": a["zone_id"]}, {"zone_id": zone_id})
        return {"id": aid}

    async def set_rule(self, level: str, rid: str, mode: str, agents: Iterable[str], by: str, allowed: Optional[Iterable[str]] = None) -> dict:
        """Who gets the leads of this area or zone. `allowed` is the agents who can take a lead now (live accounts)."""
        if level not in ("area", "zone") or mode not in MODES:
            raise CoverageError("Pick an area or zone and a rule", 422)
        ids = list(dict.fromkeys(str(a) for a in agents))
        if mode in AGENT_MODES and not ids:
            raise CoverageError("Pick at least one agent for that rule", 422)
        if len(ids) > MAX_AGENTS:
            raise CoverageError(f"Up to {MAX_AGENTS} agents in a pool", 422)
        if mode == "partner" and len(ids) > 1:
            raise CoverageError("One partner means one agent. Use Take turns for several", 422)
        if allowed is not None:
            bad = [a for a in ids if a not in set(allowed)]
            if bad:
                raise CoverageError("An agent in that list is retired or has no WhatsApp number", 422)
        if mode not in AGENT_MODES:
            ids = []
        if level == "area":
            before = (await self._change_area(rid, {"rule": {"mode": mode, "agents": ids, "cursor": 0}}))["rule"]
        else:
            z = next((x for x in await self.zones() if x["id"] == rid and not x["retired"]), None)
            if not z:
                raise CoverageError("No such zone", 404)
            before = z["rule"]
            await self.c(ZONES).update_one({"_id": rid}, {"$set": {"rule": {"mode": mode, "agents": ids, "cursor": 0}}}, upsert=True)
        await self.log(by, "rule_set", f"{level}:{rid}", {"mode": before["mode"], "agents": before["agents"]}, {"mode": mode, "agents": ids})
        return {"id": rid}
