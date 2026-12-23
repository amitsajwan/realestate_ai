"""The weekly SEO audit fails on what keeps a sitemap page out of Google and only warns on the rest."""
import asyncio

import httpx

from app.modules.seo import audit

SITE = "https://avasetu.in"
DESC = "Wagholi flats: MahaRERA registration, completion dates and homes booked, from the public register."


def page(path, title="Wagholi projects", canonical=None, robots="", ld='{"@type": "Place"}', h1=1, desc=DESC, img='<img src="a" alt="">'):
    canon = f'<link rel="canonical" href="{canonical or SITE + path}">' if canonical != "" else ""
    return (f"<html><head><title>{title}</title><meta name=\"description\" content=\"{desc}\">{canon}"
            + (f'<meta name="robots" content="{robots}">' if robots else "")
            + f'<script type="application/ld+json">{ld}</script></head><body>' + "<h1>x</h1>" * h1
            + f"<svg><title>icon</title></svg>{img}</body></html>")


def site(pages, robots="User-agent: *\nAllow: /\nDisallow: /studio\nSitemap: https://avasetu.in/sitemap.xml\n"):
    urls = "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in pages)
    xml = f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        if req.url.path == "/sitemap.xml":
            return httpx.Response(200, text=xml)
        body = pages.get(req.url.path)
        if body is None:
            return httpx.Response(404, text="nope")
        if isinstance(body, int):
            return httpx.Response(body, headers={"location": SITE + "/"})
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    return httpx.MockTransport(handler)


async def test_a_clean_site_has_no_errors_or_warnings():
    rep = await audit.audit(SITE, transport=site({"/": page("/", title="Avasetu"), "/localities/wagholi": page("/localities/wagholi")}))
    assert (rep.errors, rep.warnings, rep.checked, rep.listed) == ([], [], 2, 2)


async def test_what_keeps_a_page_out_of_google_is_an_error():
    rep = await audit.audit(SITE, transport=site({
        "/a": page("/a", title="A", robots="noindex, follow"),
        "/b": page("/b", title="B", canonical=SITE + "/elsewhere"),
        "/c": page("/c", title="", ld="{not json"),
        "/d": 301,
        "/studio/x": page("/studio/x", title="S"),
    }))
    joined = "\n".join(rep.errors)
    for bit in ("`/a` is in the sitemap but says noindex", "`/b` is in the sitemap but names", "`/c` has no <title>",
                "`/c` structured data block 1 is not valid JSON", "`/d` answers 301", "`/studio/x` is in the sitemap but robots.txt blocks it"):
        assert bit in joined


async def test_softer_problems_are_warnings():
    rep = await audit.audit(SITE, transport=site({
        "/a": page("/a", title="T" * 80, h1=0, desc="short", img='<img src="a">'),
        "/b": page("/b", title="Same", canonical=""),
        "/c": page("/c", title="Same", h1=2),
    }))
    assert rep.errors == []
    joined = "\n".join(rep.warnings)
    for bit in ("`/a` title is 80 characters", "`/a` description is 5 characters", "`/a` has 0 <h1>", "`/a` has 1 image(s) without alt",
                "`/b` has no canonical link", "`/c` has 2 <h1>", '2 pages share the title "Same"'):
        assert bit in joined


async def test_robots_txt_must_name_the_sitemap():
    rep = await audit.audit(SITE, transport=site({"/": page("/")}, robots="User-agent: *\nAllow: /\n"))
    assert rep.errors == ["robots.txt does not name the sitemap"]


def test_a_large_sitemap_is_sampled_evenly():
    urls = [f"u{i}" for i in range(1000)]
    picked = audit.spread(urls, 10)
    assert len(picked) == 10 and picked[0] == "u0" and picked[-1] == "u900"
    assert audit.spread(urls[:5], 10) == urls[:5]


def test_the_report_counts_errors_and_warnings():
    text = audit.markdown(SITE, audit.Report(errors=["e1"], warnings=["w1", "w2"], checked=3, listed=9))
    assert "Checked 3 of 9 sitemap pages: **1 errors**, 2 warnings." in text and "- e1" in text and "- w2" in text


def ai_site(pages, robots="User-agent: *\nAllow: /\nSitemap: https://avasetu.in/sitemap.xml\n", for_bots=None):
    """Like site(), but a request whose user agent names an AI fetcher gets for_bots(path, ua) when that gives a response."""
    plain = site(pages, robots)

    def handler(req):
        ua = req.headers.get("user-agent", "")
        if for_bots and "compatible;" in ua:
            got = for_bots(req.url.path, ua)
            if got is not None:
                return got
        return plain.handler(req)
    return httpx.MockTransport(handler)


async def test_ai_fetchers_get_the_same_pages():
    rep = await audit.audit(SITE, transport=ai_site({"/": page("/", title="Avasetu"), "/a": page("/a", title="A")}))
    assert rep.errors == [] and rep.ai_checked == 2 * len(audit.AI_AGENTS)
    assert "and 8 reads as AI search fetchers" in audit.markdown(SITE, rep)


async def test_a_page_ai_fetchers_cannot_read_is_an_error():
    def shield(path, ua):
        if "PerplexityBot" in ua:
            return httpx.Response(403, text="blocked")
        if "bingbot" in ua and path == "/a":
            return httpx.Response(200, text="<html><head><title>Just a moment...</title></head><body></body></html>")
        if "OAI-SearchBot" in ua and path == "/a":
            return httpx.Response(200, text='<html><head><title>A</title></head><body><h1></h1><div id="app"></div></body></html>')
        return None
    rep = await audit.audit(SITE, transport=ai_site({"/": page("/", title="Avasetu"), "/a": page("/a", title="A")}, for_bots=shield))
    joined = "\n".join(rep.errors)
    assert "`/a` answers 403 to perplexitybot (200 to us)" in joined
    assert '`/a` shows bingbot another page (title "Just a moment...")' in joined
    assert "`/a` has no <h1> text in the HTML oai-searchbot gets" in joined


async def test_robots_txt_blocking_an_ai_fetcher_is_an_error():
    robots = "User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nDisallow: /\nSitemap: https://avasetu.in/sitemap.xml\n"
    rep = await audit.audit(SITE, transport=ai_site({"/": page("/", title="Avasetu")}, robots=robots))
    assert rep.errors == ["`/`: robots.txt blocks oai-searchbot"]


def stalling(pages, slow=(), fail_first=()):
    """`site` with some pages answering late (`slow`) or 500 at the first read (`fail_first`), as a stalled server does."""
    inner, failed = site(pages), set()

    async def handler(req):
        if req.url.path in slow:
            await asyncio.sleep(0.05)
        if req.url.path in fail_first and req.url.path not in failed:
            failed.add(req.url.path)
            return httpx.Response(500, text="busy")
        return inner.handle_request(req)
    return httpx.MockTransport(handler)


async def test_a_server_that_stalls_under_a_crawl_fails_the_audit(monkeypatch):
    monkeypatch.setattr(audit, "SLOW_S", 0.02)
    monkeypatch.setattr(audit, "RETRY_S", 0.0)
    pages = {f"/p{i}": page(f"/p{i}", title=f"P{i}") for i in range(10)}
    rep = await audit.audit(SITE, transport=stalling(pages, slow={"/p1"}, fail_first={"/p2"}))
    assert rep.strained == 2
    assert any(e.startswith("2 of 10 pages were slow") for e in rep.errors)
    assert any(w.startswith("`/p1` took") for w in rep.warnings)
    assert "`/p2` answered 500, then 200 0 s later" in rep.warnings


async def test_one_slow_page_among_many_is_only_a_warning(monkeypatch):
    monkeypatch.setattr(audit, "SLOW_S", 0.02)
    pages = {f"/p{i}": page(f"/p{i}", title=f"P{i}") for i in range(60)}
    rep = await audit.audit(SITE, transport=stalling(pages, slow={"/p7"}))
    assert (rep.errors, rep.strained) == ([], 1)
    assert [w for w in rep.warnings if "took" in w] and rep.warnings[0].startswith("`/p7` took")


def _tagged(path, facts):
    tags = "".join(f'<span data-fact="{k}" data-value="{v}" data-asof="{d}">{v}</span>' for k, v, d in facts)
    return page(path, title=f"Title {path}").replace("<h1>x</h1>", f"<h1>x</h1>{tags}")


async def test_a_fact_two_pages_state_with_two_values_on_one_day_is_an_error():
    # the Wagholi page said 44 with 2 BHK flats and linked to a 2 BHK list of 42 (2026-12-12)
    pages = {"/pune/wagholi": _tagged("/pune/wagholi", [("wagholi.bhk2.projects", 44, "2026-12-12")]),
             "/pune/wagholi/2-bhk": _tagged("/pune/wagholi/2-bhk", [("wagholi.bhk2.projects", 42, "2026-12-12")])}
    rep = await audit.audit(SITE, transport=site(pages))
    assert rep.errors == ["`wagholi.bhk2.projects` (2026-12-12) has 2 values: 42 on `/pune/wagholi/2-bhk`; 44 on `/pune/wagholi`"]


async def test_pages_that_agree_or_were_worked_out_on_different_days_pass():
    pages = {"/pune/wagholi": _tagged("/pune/wagholi", [("wagholi.bhk2.projects", 42, "2026-12-12"), ("wagholi.bhk2.from", 2340000, "2026-12-12")]),
             "/pune/wagholi/2-bhk": _tagged("/pune/wagholi/2-bhk", [("wagholi.bhk2.projects", 42, "2026-12-12"), ("wagholi.bhk2.from", 2340000, "2026-12-12")]),
             "/pune/kharadi": _tagged("/pune/kharadi", [("kharadi.bhk2.projects", 30, "2026-12-11")]),
             "/pune/kharadi/2-bhk": _tagged("/pune/kharadi/2-bhk", [("kharadi.bhk2.projects", 31, "2026-12-12")])}
    rep = await audit.audit(SITE, transport=site(pages))
    assert rep.errors == []


def test_the_facts_check_reads_each_place_page_with_its_size_lists_only():
    urls = [SITE + p for p in ("/pune/wagholi", "/pune/wagholi/2-bhk", "/pune/wagholi/top", "/pune/wagholi/some-project-wagholi",
                               "/pune/kharadi/3-bhk", "/localities/wagholi")]
    assert audit.fact_pages(urls) == [SITE + "/pune/wagholi", SITE + "/pune/wagholi/2-bhk"]


def test_words_a_person_would_not_write_are_warnings():
    # live on every place page and several lists, 2026-12-12; a warning first, so a run shows them without failing
    html = ('<p><span>105</span> <span>projects</span> for in wagholi · Clear</p>'
            '<img src="a.webp" alt="DCYc3jWm"><img src="b.webp" alt="slide_6.jpg"><img src="c.webp" alt="Clubhouse at Equa">')
    warns = audit.page_words("/pune/wagholi", html)
    assert warns[0] == '`/pune/wagholi` has 2 picture(s) whose alt text is a code or a file name, e.g. "DCYc3jWm"'
    assert warns[1].startswith('`/pune/wagholi` has words left out:') and "projects for in wagholi" in warns[1]


def test_plain_words_and_real_alt_text_pass():
    html = '<p>105 projects in Wagholi, for 2 BHK flats.</p><img src="a.webp" alt="Kanchanpuram"><img src="b.webp" alt="Tower A at night">'
    assert audit.page_words("/pune/wagholi", html) == []


async def test_a_link_to_an_old_address_is_an_error_even_though_it_forwards():
    """The home page's videos and the projects in news stories linked /projects/<slug>, which only forwards (2026-12-23)."""
    links = '<a class="x" href="/projects/the-strand-kharadi/video">a</a><a href="/projects/details-coming">b</a><a href="/projects/no-place">c</a>'
    pages = {"/": page("/", title="Avasetu").replace("</body>", links + "</body>")}
    inner = site(pages)

    async def handler(req):
        if req.url.path == "/projects/the-strand-kharadi/video":
            return httpx.Response(308, headers={"location": "/pune/kharadi/the-strand-kharadi/video"})
        if req.url.path == "/projects/no-place":
            return httpx.Response(200, text=page("/projects/no-place"), headers={"content-type": "text/html"})
        return await inner.handle_async_request(req)
    rep = await audit.audit(SITE, transport=httpx.MockTransport(handler))
    assert rep.errors == ["`/` links the old address `/projects/the-strand-kharadi/video`, which redirects to `/pune/kharadi/the-strand-kharadi/video`"]


def test_old_links_reads_our_own_addresses_and_leaves_the_pages_that_still_live_there():
    html = (f'<a href="{SITE}/projects/x-wagholi?a=1">1</a><a href="/projects/area/kharadi">2</a><a href="/projects">3</a><a href="/projects/upcoming/y">4</a>'
            '<a href="/projects/from-space">5</a><a href="https://other.in/projects/z">6</a><a href="/pune/wagholi/x-wagholi">7</a>')
    assert audit.old_links(SITE, html) == ["/projects/x-wagholi", "/projects/area/kharadi"]


def test_a_label_with_nothing_after_it_is_an_error():
    assert audit.empty_labels("/agents", "<p>💬 WhatsApp: 🌐 Website: house-deal.com</p>")
    assert audit.empty_labels("/agents", "<p>💬 WhatsApp: 98765 43210 🌐 Website: house-deal.com</p>") == []
    assert audit.empty_labels("/agents", "<p>Ask on WhatsApp: we answer the same day.</p>") == []


def test_every_week_reads_the_one_of_a_kind_pages_and_other_ones_of_the_rest():
    urls = [f"{SITE}/", f"{SITE}/agents"] + [f"{SITE}/pune/a/p-{i}" for i in range(100)]
    one, two = audit.pick(urls, 22, 0), audit.pick(urls, 22, 1)
    assert len(one) == len(two) == 22
    assert set(one[:2]) == set(two[:2]) == {f"{SITE}/", f"{SITE}/agents"}
    assert not set(one[2:]) & set(two[2:])
    assert {u for t in range(5) for u in audit.pick(urls, 22, t)} == set(urls)
