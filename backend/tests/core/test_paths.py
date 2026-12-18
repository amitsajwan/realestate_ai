"""The site's addresses for places and projects (app/core/paths.py), the address list the site's proxy reads, and Search Console
counts summed over a moved page's old and new addresses."""
from app.core import paths
from app.modules.areastats import pages, searchconsole


def test_a_project_page_sits_under_its_pune_place_with_its_whole_slug():
    doc = {"page_slug": "tranquil-wagholi", "pune_place": "wagholi", "locality": "wagholi"}
    assert paths.project_path(doc) == "/pune/wagholi/tranquil-wagholi"


def test_the_pune_place_wins_over_the_area_it_was_filed_in_and_keys_become_slugs():
    doc = {"page_slug": "x-kharadi", "pune_place": "upper_kharadi", "locality": "kharadi"}
    assert paths.project_path(doc) == "/pune/upper-kharadi/x-kharadi"
    assert paths.project_path({"page_slug": "y", "locality": "keshav_nagar"}) == "/pune/keshav-nagar/y"


def test_a_project_with_no_place_keeps_its_old_address():
    assert paths.project_path({"page_slug": "gulmohar-city-pune"}) == "/projects/gulmohar-city-pune"


def test_place_pages_and_lists_live_under_pune():
    assert paths.place_path("upper_kharadi") == "/pune/upper-kharadi"
    assert paths.place_path("wagholi", "top") == "/pune/wagholi/top"
    assert paths.place_path("kharadi", "") == "/pune/kharadi"


def test_a_project_slug_is_read_from_either_address_and_from_its_sub_pages():
    for p in ("/pune/wagholi/tranquil-wagholi", "/projects/tranquil-wagholi", "/pune/wagholi/tranquil-wagholi/video?x=1",
              "/projects/tranquil-wagholi#enquire", "/pune/wagholi/tranquil-wagholi/from-space"):
        assert paths.project_slug(p) == "tranquil-wagholi", p


def test_lists_research_pages_and_other_project_pages_are_not_projects():
    for p in ("/pune/wagholi", "/pune/wagholi/top", "/pune/wagholi/2-bhk", "/pune/wagholi/possession-2027", "/pune/wagholi/by-vtp",
              "/pune/wagholi/under-50-lakh", "/pune/wagholi/schools", "/projects/area/wagholi", "/projects/upcoming/x",
              "/projects/from-space", "/projects", "/builders/vtp"):
        assert paths.project_slug(p) is None, p


def test_a_place_page_is_read_from_either_address_with_its_list_segments():
    assert paths.place_of_path("/pune/wagholi") == ("wagholi", ())
    assert paths.place_of_path("/projects/area/wagholi/top/2-bhk") == ("wagholi", ("top", "2-bhk"))
    assert paths.place_of_path("/pune/wagholi/ready-to-move/2-bhk?src=x") == ("wagholi", ("ready-to-move", "2-bhk"))
    assert paths.place_of_path("/pune/wagholi/commute") == ("wagholi", ("commute",))
    assert paths.place_of_path("/pune/wagholi/tranquil-wagholi") is None
    assert paths.place_of_path("/localities/wagholi") is None


def test_the_address_list_sends_each_slug_and_old_slug_to_the_page_under_its_place():
    docs = [
        {"_id": "P1", "page_slug": "lodha-camelot-upper-kharadi", "old_slugs": ["kharadi-new-project-tower-1-wagholi"],
         "pune_place": "upper_kharadi", "locality": "upper_kharadi"},
        {"_id": "P2", "page_slug": "gulmohar-city-pune", "watched_by": ["agent_projects"]},   # no place: keeps /projects/<slug>
        {"_id": "P3", "pune_place": "wagholi"},                                                # no page
    ]
    assert pages.addresses(docs) == {
        "lodha-camelot-upper-kharadi": "/pune/upper-kharadi/lodha-camelot-upper-kharadi",
        "kharadi-new-project-tower-1-wagholi": "/pune/upper-kharadi/lodha-camelot-upper-kharadi",
    }


def test_search_console_counts_a_moved_page_at_its_new_and_old_addresses():
    # Google reports a page under its old address for weeks after the move, so both are the same page's counts
    doc = {"page_slug": "tranquil-wagholi", "old_slugs": ["tranquil-1-wagholi"], "pune_place": "wagholi"}
    got = searchconsole.page_paths(doc)
    assert got == ["/pune/wagholi/tranquil-wagholi", "/pune/wagholi/tranquil-1-wagholi", "/projects/tranquil-wagholi",
                   "/projects/tranquil-1-wagholi"]
    counts = {"/pune/wagholi/tranquil-wagholi": {"impressions": 30, "clicks": 1, "position": 6.0},
              "/projects/tranquil-wagholi": {"impressions": 70, "clicks": 3, "position": 9.0}}
    assert searchconsole.summed(counts, got) == {"impressions": 100, "clicks": 4, "position": 8.1}


def test_the_index_check_and_the_ai_visit_log_tell_project_pages_from_lists_at_the_new_addresses():
    from app.modules.seo import aivisits, coverage, pageaudit
    for url in ("https://avasetu.in/pune/wagholi/tranquil-wagholi", "https://avasetu.in/projects/tranquil-wagholi"):
        assert coverage.PROJECT_PAGE.match(url), url
    for url in ("https://avasetu.in/pune/wagholi/top", "https://avasetu.in/pune/wagholi", "https://avasetu.in/projects/upcoming",
                "https://avasetu.in/projects/area/wagholi", "https://avasetu.in/pune/wagholi/schools"):
        assert not coverage.PROJECT_PAGE.match(url), url
    assert aivisits.page_kind("/pune/wagholi/tranquil-wagholi") == "project"
    assert aivisits.page_kind("/pune/wagholi/top") == "area list"
    assert pageaudit.kind_of("/pune/wagholi") == "area" and pageaudit.kind_of("/pune/wagholi/tranquil-wagholi") == "project"


def test_projects_named_by_slug_alone_get_their_address_and_the_rest_is_left():
    path_of = {"asya-karve-nagar": "/pune/karve-nagar/asya-karve-nagar", "old-asya": "/pune/karve-nagar/asya-karve-nagar"}
    data = {"slug": "asya-karve-nagar",                                    # the page's own id stays as it is
            "same_area": [{"slug": "old-asya", "name": "Asya"}, {"slug": "unknown", "name": "Gone"}],
            "rows": [{"bhk": 2, "cheapest": {"slug": "asya-karve-nagar"}}],
            "kept": {"slug": "asya-karve-nagar", "path": None}}              # a row that says it has no page keeps that
    paths.fill_project_paths(data, path_of)
    assert "path" not in data
    assert data["same_area"][0]["path"] == "/pune/karve-nagar/asya-karve-nagar" and "path" not in data["same_area"][1]
    assert data["rows"][0]["cheapest"]["path"] == "/pune/karve-nagar/asya-karve-nagar"
    assert data["kept"]["path"] is None
    assert paths.fill_project_paths([{"slug": "asya-karve-nagar"}], path_of) == [{"slug": "asya-karve-nagar", "path": "/pune/karve-nagar/asya-karve-nagar"}]
