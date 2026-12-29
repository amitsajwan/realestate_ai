"""Every route the assistant's key may call, one line each, reviewed like code (docs/plan/studio-assistant.md section 3).

A route not on this list answers 403 to the key whatever its scope. Nothing here publishes, deletes, changes a setting or money,
or deploys (section 1 of the plan): approving a story, adding a tracker, the controls and the spotlight stay the owner's.
WhatsApp messages to a person go only through /assistant/messages (owner, 14 Dec 2026): a preview first, then a send of exactly
what was previewed, at most 40 a day (messages.py). Paths are after /api/v1.
"""
import re
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import parse_qs

SEG = r"[^/]+"


@dataclass(frozen=True)
class Rule:
    method: str
    pattern: str
    action: str     # the tool's name in the log
    tier: str       # read | act
    query: Tuple[Tuple[str, str], ...] = ()   # query parameters the call must carry, e.g. the lead board's agent view
    keep: Tuple[str, ...] = ()   # when set, only these top-level fields of the JSON answer reach the key (the rest is the owner's)

    def matches(self, method: str, path: str, query: str) -> bool:
        if method != self.method or not re.fullmatch(self.pattern, path):
            return False
        got = parse_qs(query or "")
        return all(got.get(k, [""])[0].lower() == v for k, v in self.query)


RULES: Tuple[Rule, ...] = (
    # health, visits, leads (counts and the agents' anonymised board only: no phone numbers or names)
    Rule("GET", "/admin/overview", "health", "read", keep=("generated_at", "counts", "health")),   # not agents or invite requests
    Rule("GET", "/admin/site-visits", "site_visits", "read"),   # the team's notes from project visits
    Rule("GET", "/inbox/origins", "leads_by_source", "read"),   # visitors, chats and leads counted by where they came from
    Rule("GET", "/assistant/visits", "site_traffic", "read"),   # who is on the site now, today's visits step by step; no names
    Rule("GET", "/inbox/today", "business_today", "read", keep=("counts", "results", "headline")),   # not the buyers' lists
    Rule("GET", "/interest/report", "post_link_results", "read"),   # each post or listing link: clicks, interest, leads (counts)
    Rule("GET", "/calendar/upcoming", "posts_upcoming", "read"),   # what the calendar will post next
    Rule("GET", "/calendar/recent", "posts_recent", "read"),       # what was posted (with its link), failed (why) or removed
    Rule("GET", "/calendar/status", "posts_status", "read"),       # the posting loop: on, dry run, last run, last error, next due
    Rule("GET", "/newsroom/status", "newsroom_status", "read"),    # the newsroom loop: on, counts, last run, last error
    Rule("GET", "/newsroom/insights/answers", "questions_to_answer", "read"),   # this week's buyer questions with drafts
    Rule("GET", "/newsroom/insights/found", "found_on_google", "read"),   # MahaRERA numbers seen on Google the register lacks
    Rule("GET", "/lead-board", "leads_board", "read", query=(("as_agent", "true"),)),
    Rule("GET", "/newsroom/robots", "crawlers_today", "read"),
    # Google search
    Rule("GET", "/newsroom/insights/rankings", "search_week", "read"),
    Rule("GET", "/newsroom/insights/audit", "search_pages", "read"),
    Rule("GET", "/newsroom/insights/pages", "area_pages", "read"),
    Rule("GET", "/newsroom/insights/demand", "search_queries", "read"),
    Rule("GET", "/newsroom/insights/gaps", "search_gaps", "read"),
    Rule("GET", "/newsroom/insights/index", "index_status", "read"),
    Rule("GET", "/newsroom/insights/hot", "hot_projects", "read"),
    Rule("POST", "/newsroom/insights/rankings/revert", "revert_fix", "act"),
    Rule("POST", f"/newsroom/insights/hot/{SEG}/refresh", "refresh_project", "act"),
    Rule("POST", "/newsroom/insights/pages/status", "page_status", "act"),
    Rule("POST", "/assistant/ask-index", "ask_index", "act"),
    Rule("GET", "/assistant/ask-index", "index_asks", "read"),
    # trackers and news
    Rule("GET", "/newsroom/trackers", "trackers", "read"),
    Rule("POST", f"/newsroom/trackers/{SEG}/status", "tracker_set_status", "act"),
    Rule("POST", f"/newsroom/trackers/{SEG}/checked", "tracker_checked", "act"),
    Rule("POST", f"/newsroom/trackers/{SEG}/reports/{SEG}/hide", "tracker_hide_report", "act"),
    Rule("GET", "/newsroom/queue", "news_queue", "read"),
    Rule("POST", f"/newsroom/items/{SEG}/corrections", "news_correct", "act"),
    Rule("GET", "/newsroom/project-enrichment", "enrichment_status", "read"),
    # MahaRERA land sheets: the worklist, and a page's text after its captcha was passed (by the owner, or by the assistant on the owner's allow) (docs/plan/maharera-sheets.md)
    Rule("GET", "/newsroom/insights/maharera-sheets", "maharera_sheet_next", "read"),
    Rule("POST", "/newsroom/insights/maharera-sheets", "maharera_sheet_save", "act"),
    Rule("GET", f"/newsroom/insights/maharera-sheets/{SEG}", "maharera_sheet_get", "read"),
    # a project page's name (Studio -> SEO -> Names): the owner's own accept and undo, each kept as an answer row and undoable
    # (owner, 2026-12-25: "Fix those too", of Codename Crown and Lodha Massimo carrying MahaRERA's old or tower names)
    Rule("POST", "/newsroom/insights/names/accept", "names_accept", "act"),
    Rule("POST", "/newsroom/insights/names/undo", "names_undo", "act"),
    # the assistant's own record: its log, and the server operations it did from the PC (restarts), so the guards hold
    # across devices
    # leads, chats, agents and the bot, in a safe form (reads.py: names and numbers masked, leads by ref)
    Rule("GET", "/assistant/conversations", "conversations", "read"),
    Rule("GET", "/assistant/followups", "followups_due", "read"),
    Rule("GET", "/assistant/board", "lead_board_owner", "read"),
    Rule("GET", f"/assistant/leads/{SEG}", "lead_detail", "read"),
    Rule("GET", "/assistant/lead-stats", "lead_stats", "read"),
    Rule("GET", "/assistant/agents", "agents", "read"),
    Rule("GET", "/assistant/rera-check", "agent_rera_check", "read"),
    Rule("GET", "/assistant/bot-quality", "bot_quality", "read"),
    # the lead desk (desk.py; spec of 6 Dec 2026): reads, and three acts the owner says yes to in the chat first. A move to an agent
    # is the ordinary pass, so the agent gets the usual card from our number: the one message the assistant can cause, and only
    # to an agent of ours, never to a buyer.
    Rule("GET", "/assistant/leads-overdue", "leads_overdue", "read"),
    Rule("GET", "/assistant/agent-stats", "agent_stats", "read"),
    Rule("GET", "/assistant/whatsapp", "whatsapp_status", "read"),
    Rule("GET", "/assistant/daily-brief", "daily_brief", "read"),
    Rule("POST", f"/assistant/leads/{SEG}/assign", "lead_assign", "act"),
    Rule("POST", f"/assistant/leads/{SEG}/note", "lead_note", "act"),
    Rule("POST", "/assistant/index-ask-done", "index_ask_done", "act"),
    # WhatsApp to buyers, agents and partner prospects (owner, 14 Dec 2026; messages.py): preview changes nothing; send needs the
    # preview's confirm code. The partner list and adding agents to it (inbox/partners.py); agents' numbers, never buyers'.
    Rule("POST", "/assistant/messages/preview", "message_preview", "read"),
    Rule("POST", "/assistant/messages/send", "message_send", "act"),
    Rule("GET", "/lead-board/partners", "partners_list", "read"),
    Rule("POST", "/lead-board/partners", "partners_add", "act"),
    Rule("GET", "/assistant/plans-missing", "plans_missing", "read"),
    Rule("GET", "/assistant/whoami", "whoami", "read"),
    Rule("GET", "/assistant/actions", "assistant_log", "read"),
    Rule("GET", "/assistant/ops", "ops_history", "read"),
    Rule("POST", "/assistant/ops", "ops_record", "act"),
    # project photo tools: owner-managed assets are reversible and logged separately from the enrichment snapshot
    Rule("GET", f"/assistant/project-photos/{SEG}", "photos_list", "read"),
    Rule("POST", f"/assistant/project-photos/{SEG}", "photo_upload", "act"),
    Rule("POST", f"/assistant/project-photos/{SEG}/order", "photo_order", "act"),
    Rule("POST", f"/assistant/project-photos/{SEG}/{SEG}/main", "photo_set_main", "act"),
    Rule("POST", f"/assistant/project-photos/{SEG}/{SEG}/label", "photo_label", "act"),
    Rule("POST", f"/assistant/project-photos/{SEG}/{SEG}/remove", "photo_remove", "act"),
    Rule("POST", f"/assistant/project-photos/{SEG}/{SEG}/replace", "photo_replace", "act"),
    Rule("POST", f"/assistant/project-photos/revert/{SEG}", "photo_revert", "act"),
    # the brochure reader's trial (FLOOR_PLANS.md 7c): a test read is stored, never adopted, so nothing reaches a page
    Rule("GET", f"/assistant/brochures/{SEG}", "brochure_find", "read"),
    Rule("POST", f"/assistant/brochures/{SEG}/read", "brochure_read", "act"),
    Rule("GET", f"/assistant/brochures/{SEG}/result", "brochure_result", "read"),
    Rule("POST", f"/assistant/brochures/{SEG}/verdict", "brochure_verdict", "act"),
    # a checked page of a trial read added as a floor plan, through projectphotos' change ledger (photo_revert undoes it)
    Rule("POST", f"/assistant/brochures/{SEG}/plan", "brochure_plan", "act"),
    # what an uploaded or builder-site brochure puts on a project page waits for a tick (owner, 2026-12-25: "you also take the
    # power"): the list, one tick a call after an eye check against the PDF, and its undo, all in the brochure check ledger
    Rule("GET", "/assistant/brochure-checks", "brochure_checks", "read"),
    # what the automatic check ticked and kept off (owner, 2026-12-29: "How can we automate it"), for a spot check and undo
    Rule("GET", "/assistant/brochure-checks/auto", "brochure_checks_auto", "read"),
    Rule("POST", f"/assistant/brochure-checks/{SEG}", "brochure_check", "act"),
    Rule("POST", f"/assistant/brochure-checks/undo/{SEG}", "brochure_check_undo", "act"),
)


def find(method: str, path: str, query: str = "") -> Optional[Rule]:
    for r in RULES:
        if r.matches(method.upper(), path, query):
            return r
    return None
