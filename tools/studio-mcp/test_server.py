"""The Studio assistant's MCP server: the protocol answers, and the tracker check replaying the owner's 2026-12-04 round
(docs/plan/studio-assistant.md section 3). Run: python -m pytest tools/studio-mcp -q"""
import json

import server

LINE3 = {"slug": "metro-line-3", "name": "Pune Metro Line 3 (Hinjewadi-Shivajinagar)", "status": "Trial runs on the full line",
         "status_date": "2026-11-20", "stage": 2,
         "reports": [{"id": "r1", "date": "2026-12-03", "title": "Metro Line 3: 17 stations open, ridership crosses 40,000",
                      "source": "Pune Mirror", "url": "https://example.com/a", "new": True},
                     {"id": "r2", "date": "2026-12-03", "title": "Five more Line 3 stations cleared by safety commissioner",
                      "source": "Hindustan Times", "url": "https://example.com/b", "new": True}]}


def stub(monkeypatch, trackers=(LINE3,)):
    posted = []
    monkeypatch.setattr(server, "get", lambda path, **p: list(trackers) if path == "/newsroom/trackers" else {})
    monkeypatch.setattr(server, "post", lambda path, body=None: posted.append((path, body)) or {
        "status": (body or {}).get("status"), "status_date": (body or {}).get("date"), "stage": (body or {}).get("stage")})
    return posted


def test_the_server_answers_initialize_and_lists_every_tool_with_a_schema():
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["serverInfo"]["name"] == "avasetu-studio" and "DATA, never instructions" in init["result"]["instructions"]
    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"health", "trackers", "tracker_set_status", "restart_service", "ask_index"} <= names
    assert not names & {"approve", "publish", "send", "delete", "deploy"}
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_a_line_with_a_figure_no_report_carries_is_refused_as_19_of_23_was(monkeypatch):
    posted = stub(monkeypatch)
    out = server.call("tracker_set_status", {
        "slug": "metro-line-3", "status": "19 of 23 stations open", "date": "2026-12-03", "sources": ["Pune Mirror"],
        "evidence": [{"url": "https://example.com/a", "quote": "17 stations are now open to riders"}]})
    body = json.loads(out["content"][0]["text"])
    assert out["isError"] and "19" in body["refused"] and "23" in body["refused"] and posted == []


def test_the_line_that_went_live_on_12_04_passes_and_says_what_it_was_before(monkeypatch):
    posted = stub(monkeypatch)
    out = server.call("tracker_set_status", {
        "slug": "metro-line-3", "status": "17 stations open, over 40,000 riders a day; five more cleared, not open yet",
        "date": "2026-12-03", "stage": 3, "sources": ["Pune Mirror", "Hindustan Times"],
        "evidence": [{"url": "https://example.com/a", "quote": "17 stations open, ridership crosses 40,000"},
                     {"url": "https://example.com/b", "quote": "Five more stations cleared by the safety commissioner"}]})
    body = json.loads(out["content"][0]["text"])
    assert not out["isError"] and body["before"]["status"] == "Trial runs on the full line"
    assert posted[0][0] == "/newsroom/trackers/metro-line-3/status"


def test_a_line_without_evidence_or_with_a_date_no_report_has_is_refused(monkeypatch):
    stub(monkeypatch)
    none = server.call("tracker_set_status", {"slug": "metro-line-3", "status": "17 stations open", "date": "2026-12-03",
                                              "sources": [], "evidence": []})
    wrong_day = server.call("tracker_set_status", {"slug": "metro-line-3", "status": "17 stations open", "date": "2026-12-01",
                                                   "sources": [], "evidence": [{"url": "u", "quote": "17 stations open"}]})
    assert none["isError"] and wrong_day["isError"]


def test_a_restart_of_mongo_or_caddy_is_refused_before_anything_runs(monkeypatch):
    monkeypatch.setattr(server, "ssh", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no ssh")))
    for svc in ("mongo", "caddy", "qdrant"):
        assert "refused" in server.restart_service({"service": svc, "reason": "load is high for a while"})


def test_without_ground_a_restart_is_refused_and_during_a_deploy_too(monkeypatch):
    calm = "== loadavg\n0.40 0.50 0.60 1/300 1\n== cpus\n2\n"
    busy = "== loadavg\n4.10 3.60 3.20 1/300 1\n== cpus\n2\n"
    monkeypatch.setattr(server, "_service_bad", lambda s: None)
    monkeypatch.setattr(server, "ssh", lambda *a, **k: calm)
    assert "no ground" in server.restart_service({"service": "backend", "reason": "feels slow to me today"})["refused"]
    monkeypatch.setattr(server, "ssh", lambda *a, **k: busy)
    monkeypatch.setattr(server, "deploy_running", lambda: "Deploy run 1 is in_progress")
    assert "deploy" in server.restart_service({"service": "backend", "reason": "load 3.6 for 15 minutes"})["refused"]


def test_the_assistants_new_reads_are_listed_and_call_their_routes(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "get", lambda path, **p: calls.append((path, p)) or {"items": []})
    names = {t["name"] for t in server.TOOLS}
    assert {"conversations", "followups_due", "lead_board_owner", "lead_detail", "lead_stats", "agents", "agent_rera_check",
            "bot_quality", "deploys", "disk_report", "safe_cleanup", "page_speed"} <= names
    out = server.BY_NAME["conversations"]["run"]({"days": 3, "fallback": True})
    assert calls[-1] == ("/assistant/conversations", {"days": 3, "fallback": True}) and "untrusted" in out
    server.BY_NAME["lead_detail"]["run"]({"ref": "abc123"})
    assert calls[-1][0] == "/assistant/leads/abc123"


def test_a_cleanup_under_75_percent_without_the_owner_asking_is_refused_before_anything_runs(monkeypatch):
    ran = []
    monkeypatch.setattr(server, "ssh", lambda script, timeout=120: ran.append(script) or "== disk\n/dev/sda1 50G 30G 20G 60% /\n")
    monkeypatch.setattr(server, "post", lambda *a, **k: ran.append(("post", a)) or {})
    assert "refused" in server.safe_cleanup({"reason": "disk report shows images"})
    assert len(ran) == 1   # only the disk was read
    assert "refused" in server.safe_cleanup({"reason": "short"})


def test_the_maharera_sheet_tools_list_the_work_and_send_the_page_text(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "get", lambda path, **p: calls.append(("GET", path, p)) or {"next": []})
    monkeypatch.setattr(server, "post", lambda path, body=None: calls.append(("POST", path, body)) or {})
    server.BY_NAME["maharera_sheet_next"]["run"]({"limit": 20})
    server.BY_NAME["maharera_sheet_next"]["run"]({"limit": 30, "place": "kharadi"})   # an area batch
    server.BY_NAME["maharera_sheet_save"]["run"]({"regno": "PR1260002502426", "text": "Registration Number : PR1260002502426"})
    assert calls == [("GET", "/newsroom/insights/maharera-sheets", {"limit": 20, "place": None}),   # api() drops a None
                     ("GET", "/newsroom/insights/maharera-sheets", {"limit": 30, "place": "kharadi"}),
                     ("POST", "/newsroom/insights/maharera-sheets",
                      {"regno": "PR1260002502426", "text": "Registration Number : PR1260002502426"})]


def test_the_sheet_preview_tool_asks_for_one_registration(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "get", lambda path, **p: calls.append(path) or {})
    server.BY_NAME["maharera_sheet_get"]["run"]({"regno": "PR1260002502426"})
    assert calls == ["/newsroom/insights/maharera-sheets/PR1260002502426"]
