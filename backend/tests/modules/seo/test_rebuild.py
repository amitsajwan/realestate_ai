"""The page_rebuild loop remakes a kept page when its sitemap date moves, it enters or leaves the sitemap, a new site container
starts, or it was not remade for a day (at night); a page counts as remade only when the site made it just then; IndexNow sends
a changed page only once it was remade."""
import json
from datetime import datetime, timedelta, timezone

import httpx

from app.modules.newsroom.store import Store
from app.modules.seo import indexnow, rebuild

from ..fakes import FakeDb

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)          # 14:30 IST: not night
NIGHT = datetime(2026, 12, 3, 21, 0, tzinfo=timezone.utc)       # 02:30 IST
SITE = "https://avasetu.in"
IP = "172.18.0.5"


def sitemap(*entries):
    rows = "".join(f"<url><loc>{SITE}{p}</loc>" + (f"<lastmod>{d.isoformat()}</lastmod>" if d else "") + "</url>" for p, d in entries)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


class Site:
    """The public sitemap plus one site container's /internal/rebuild and pages."""

    def __init__(self, xml, started="2026-12-01T00:00:00Z", cache="MISS", page_status=200):
        """`cache` is what each read of a page answers, or a list of answers in turn."""
        self.xml, self.started, self.page_status = xml, started, page_status
        self.cache = list(cache) if isinstance(cache, list) else None
        self.always = cache if isinstance(cache, str) else None
        self.remade, self.read, self.tokens = [], [], []

    def __call__(self, req):
        if req.url.host == "avasetu.in":
            assert req.url.path == "/sitemap.xml"
            return httpx.Response(200, text=self.xml)
        assert req.url.host == IP
        if req.url.path == "/internal/rebuild":
            self.tokens.append(req.headers.get("x-internal-token"))
            if req.method == "GET":
                return httpx.Response(200, json={"started": self.started})
            paths = json.loads(req.content)["paths"]
            self.remade += paths
            return httpx.Response(200, json={"remade": paths, "started": self.started})
        assert req.headers["user-agent"] == rebuild.USER_AGENT
        self.read.append(req.url.path)
        cache = self.always or (self.cache.pop(0) if self.cache else "MISS")
        return httpx.Response(self.page_status, text="<h1>page</h1>", headers={"x-nextjs-cache": cache})


def configured(monkeypatch, **env):
    monkeypatch.setenv("PUBLIC_SITE_URL", SITE)
    monkeypatch.delenv("INDEXNOW_SITEMAP_URL", raising=False)
    monkeypatch.delenv("PAGE_REBUILD", raising=False)
    monkeypatch.setenv("SITE_INTERNAL_TOKEN", "tok")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return Store(FakeDb())


async def round_(store, site, now=NOW, busy=False):
    slept = []

    async def sleep(s):
        slept.append(s)
    return await rebuild.run_once(store, now, transport=httpx.MockTransport(site), ips=[IP], sleep=sleep,
                                  is_busy=lambda: busy)


async def seed(store, pages, started="2026-12-01T00:00:00Z"):
    """A record as a previous round left it: every page remade at its date at `at`."""
    await rebuild.write_snapshot(store, {SITE + p: {"m": d.isoformat() if d else None, "at": at, "c": at} for p, d, at in pages},
                                 {IP: started})


OLD = NOW - timedelta(days=3)
EARLIER = NOW - timedelta(hours=2)


async def test_off_outside_a_deployment_and_when_switched_off(monkeypatch):
    store = configured(monkeypatch, PUBLIC_SITE_URL="http://localhost:3000")
    assert await round_(store, Site(sitemap())) is None
    store = configured(monkeypatch, PAGE_REBUILD="off")
    assert await round_(store, Site(sitemap())) is None


async def test_the_first_round_warms_every_page_and_keeps_their_own_dates_for_indexnow(monkeypatch):
    store = configured(monkeypatch)
    site = Site(sitemap(("/", OLD), ("/pune/kharadi", OLD)))
    out = await round_(store, site)
    assert out["cold"] == 2 and out["changed"] == 0
    assert site.remade == ["/", "/pune/kharadi"] and site.read == ["/", "/pune/kharadi"]
    assert set(site.tokens) == {"tok"}
    pages, _ = await rebuild.read_snapshot(store)
    assert pages[SITE + "/pune/kharadi"]["c"] == OLD and pages[SITE + "/pune/kharadi"]["at"] == NOW


async def test_a_changed_or_new_page_is_remade_and_an_unchanged_one_is_not(monkeypatch):
    store = configured(monkeypatch)
    moved = NOW - timedelta(minutes=20)
    await seed(store, [("/", OLD, EARLIER), ("/pune/kharadi", OLD, EARLIER), ("/pune/wagholi", OLD, EARLIER)])
    site = Site(sitemap(("/", OLD), ("/pune/kharadi", moved), ("/pune/wagholi", OLD), ("/pune/kharadi/new-tower", moved)))
    out = await round_(store, site)
    assert out["changed"] == 2
    assert sorted(site.remade) == ["/", "/pune/kharadi", "/pune/kharadi/new-tower"]   # the home page lists them
    pages, _ = await rebuild.read_snapshot(store)
    assert pages[SITE + "/pune/kharadi"] == {"m": moved.isoformat(), "at": NOW, "c": NOW}
    assert pages[SITE + "/pune/wagholi"]["at"] == EARLIER


async def test_nothing_is_remade_while_its_date_is_inside_the_settle_window(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", NOW - timedelta(minutes=2))))
    out = await round_(store, site)
    assert site.remade == [] and out["changed"] == 0
    pages, _ = await rebuild.read_snapshot(store)
    assert pages[SITE + "/pune/kharadi"]["m"] == OLD.isoformat()   # still due next round


async def test_a_page_that_left_the_sitemap_is_remade_once_and_forgotten(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER), ("/pune/kharadi/sold-out", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", OLD)))
    out = await round_(store, site)
    assert out["left"] == 1 and site.remade == ["/pune/kharadi/sold-out"]
    pages, _ = await rebuild.read_snapshot(store)
    assert SITE + "/pune/kharadi/sold-out" not in pages


async def test_a_page_served_from_the_kept_copy_is_not_counted_as_remade(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", NOW - timedelta(minutes=20))), cache="HIT")
    out = await round_(store, site)
    assert out["failed"] == 1 and out["changed"] == 0
    pages, _ = await rebuild.read_snapshot(store)
    assert pages[SITE + "/pune/kharadi"]["m"] == OLD.isoformat()


async def test_a_render_already_under_way_is_waited_for_then_counts(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", NOW - timedelta(minutes=20))), cache=["STALE", "STALE", "HIT"])
    out = await round_(store, site)
    assert out["changed"] == 1 and out["failed"] == 0 and site.read == ["/pune/kharadi"] * 3 + ["/"]


async def test_a_render_that_never_finishes_is_not_counted(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", NOW - timedelta(minutes=20))), cache="STALE")
    out = await round_(store, site)
    assert out["failed"] == 1 and len(site.read) == 1 + rebuild.STALE_READS


async def test_a_server_error_stops_the_round(monkeypatch):
    store = configured(monkeypatch)
    moved = NOW - timedelta(minutes=20)
    await seed(store, [("/pune/kharadi", OLD, EARLIER), ("/pune/wagholi", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi", moved), ("/pune/wagholi", moved)), page_status=502)
    out = await round_(store, site)
    assert out["failed"] == 1 and len(site.read) == 1


async def test_a_new_site_container_has_every_page_made_again_but_not_while_the_machine_is_busy(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER), ("/pune/wagholi", OLD, EARLIER)])
    xml = sitemap(("/pune/kharadi", OLD), ("/pune/wagholi", OLD))
    busy_site = Site(xml, started="2026-12-04T08:55:00Z")
    out = await round_(store, busy_site, busy=True)
    assert out["cold"] == 0 and busy_site.remade == []
    site = Site(xml, started="2026-12-04T08:55:00Z")
    out = await round_(store, site)
    assert out["cold"] == 2 and sorted(site.remade) == ["/pune/kharadi", "/pune/wagholi"]
    again = Site(xml, started="2026-12-04T08:55:00Z")
    assert (await round_(store, again))["cold"] == 0 and again.remade == []


async def test_pages_not_remade_for_a_day_are_remade_at_night_only(monkeypatch):
    store = configured(monkeypatch)
    stale = NIGHT - timedelta(hours=30)
    await seed(store, [("/pune/kharadi", OLD, stale), ("/pune/wagholi", OLD, NIGHT - timedelta(hours=3))])
    xml = sitemap(("/pune/kharadi", OLD), ("/pune/wagholi", OLD))
    day = Site(xml)
    assert (await round_(store, day, now=NIGHT - timedelta(hours=12)))["daily"] == 0
    night = Site(xml)
    out = await round_(store, night, now=NIGHT)
    assert out["daily"] == 1 and night.remade == ["/pune/kharadi"]
    pages, _ = await rebuild.read_snapshot(store)
    assert pages[SITE + "/pune/kharadi"]["c"] == stale and pages[SITE + "/pune/kharadi"]["at"] == NIGHT   # same date: nothing for IndexNow


def project(n, **kw):
    return {"_id": f"P{n}", "page_slug": f"tower-{n}", "name": f"Tower {n}", "pune_place": "kharadi", "promoter": "Rohan Builders",
            "pincode": "411014", "completion_now": "2028-06-30", **kw}


async def renamed_round(monkeypatch, peers=3, name_changed=True):
    """Tower 1 was renamed after its page was made; its peers sit in the same place. Only its own date moved."""
    store = configured(monkeypatch)
    docs = [project(1, **({"shown_changed_at": NOW - timedelta(minutes=20)} if name_changed else {}))]
    docs += [project(n) for n in range(2, 2 + peers)]
    for d in docs:
        await store.projects.insert_one(d)
    moved = NOW - timedelta(minutes=20)
    rows = [("/pune/kharadi/tower-1", OLD, EARLIER)] + [(f"/pune/kharadi/tower-{n}", OLD, EARLIER) for n in range(2, 2 + peers)]
    await seed(store, rows)
    site = Site(sitemap(("/pune/kharadi/tower-1", moved), *[(f"/pune/kharadi/tower-{n}", OLD) for n in range(2, 2 + peers)]))
    out = await round_(store, site)
    return out, site


async def test_a_renamed_project_also_remakes_its_place_list_its_builder_page_and_its_neighbours(monkeypatch):
    out, site = await renamed_round(monkeypatch, peers=8)
    assert out["changed"] == 1 and out["names"] == 2 + rebuild.NEIGHBOURS
    assert site.remade[0] == "/pune/kharadi/tower-1"
    assert "/pune/kharadi" in site.remade and "/builders/rohan-builders" in site.remade
    neighbours = [p for p in site.remade if p.startswith("/pune/kharadi/tower-") and p != "/pune/kharadi/tower-1"]
    assert len(neighbours) == rebuild.NEIGHBOURS
    assert len(site.remade) == len(set(site.remade))


async def test_a_page_changed_for_another_reason_remakes_only_itself(monkeypatch):
    out, site = await renamed_round(monkeypatch, name_changed=False)
    assert out["changed"] == 1 and out["names"] == 0
    assert site.remade == ["/pune/kharadi/tower-1", "/"]


async def test_a_neighbour_that_changed_itself_this_round_is_not_remade_twice(monkeypatch):
    store = configured(monkeypatch)
    for d in [project(1, shown_changed_at=NOW - timedelta(minutes=20)), project(2)]:
        await store.projects.insert_one(d)
    moved = NOW - timedelta(minutes=20)
    await seed(store, [("/pune/kharadi/tower-1", OLD, EARLIER), ("/pune/kharadi/tower-2", OLD, EARLIER)])
    site = Site(sitemap(("/pune/kharadi/tower-1", moved), ("/pune/kharadi/tower-2", moved)))
    await round_(store, site)
    assert site.remade.count("/pune/kharadi/tower-2") == 1


async def test_pages_remade_for_names_are_capped_per_round(monkeypatch, ):
    monkeypatch.setattr(rebuild, "EXTRA_MAX", 3)
    out, site = await renamed_round(monkeypatch, peers=8)
    assert out["names"] == 3


def test_night_is_ist():
    assert rebuild.is_night(NIGHT) and not rebuild.is_night(NOW)


# ---- IndexNow sends what was remade -------------------------------------------------------------------------------------------
def entries(*rows):
    return [(SITE + p, d) for p, d in rows]


def test_indexnow_sends_a_changed_page_only_once_it_was_remade_at_its_new_date():
    since = NOW - timedelta(minutes=30)
    moved = NOW - timedelta(minutes=10)
    sm = entries(("/pune/kharadi", moved), ("/pune/wagholi", moved), ("/pune/hadapsar", OLD))
    remade = {SITE + "/pune/kharadi": {"m": moved.isoformat(), "c": NOW},
              SITE + "/pune/wagholi": {"m": OLD.isoformat(), "c": OLD},        # not yet remade at its new date
              SITE + "/pune/hadapsar": {"m": OLD.isoformat(), "c": OLD}}
    assert indexnow.due(sm, since, "avasetu.in", remade) == [SITE + "/pune/kharadi"]
    assert indexnow.due(sm, None, "avasetu.in", remade) == [u for u, _ in sm]   # the first send is still every page


async def test_indexnow_reads_the_rebuild_record_only_while_the_loop_is_on(monkeypatch):
    store = configured(monkeypatch)
    await seed(store, [("/pune/kharadi", OLD, EARLIER)])
    assert set(await indexnow.remade_pages(store)) == {SITE + "/pune/kharadi"}
    monkeypatch.setenv("PAGE_REBUILD", "off")
    assert await indexnow.remade_pages(store) is None
