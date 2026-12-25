"""MongoDB indexes for the v2 collections. Created at startup (idempotent); a failure to create one index is logged and
never stops the app (e.g. legacy duplicate data blocking a unique index)."""
import logging
from typing import Iterable, Tuple

logger = logging.getLogger(__name__)

ASC, DESC = 1, -1
# (collection, keys, options)
INDEXES: Iterable[Tuple[str, list, dict]] = [
    # listings: my listings, public reads, duplicate detection
    ("listings", [("agent_id", ASC), ("created_at", DESC)], {}),
    ("listings", [("agent_id", ASC), ("status", ASC), ("visibility", ASC), ("published_at", DESC)], {}),
    ("listings", [("fingerprint", ASC)], {"sparse": True}),
    # agent projects: one per (agent, slug); public site reads live ones in order
    ("agent_projects", [("agent_id", ASC), ("slug", ASC)], {"unique": True}),
    ("agent_projects", [("agent_id", ASC), ("status", ASC), ("order", ASC)], {}),
    # area photos: an area's guide reads its live ones in order; Studio lists an area's; uploads are counted per person per day
    ("area_photos", [("area", ASC), ("status", ASC), ("order", ASC)], {}),
    ("area_photos", [("created_by", ASC), ("created_at", DESC)], {}),
    # owner-managed project images are independent of the enrichment profile and can be looked up without a register scan
    ("project_photos", [("regno", ASC), ("status", ASC), ("main", DESC), ("order", ASC)], {}),
    ("project_photos", [("regno", ASC), ("kind", ASC), ("status", ASC)], {}),
    ("project_photo_changes", [("regno", ASC), ("at", DESC)], {}),
    ("project_photo_changes", [("at", DESC)], {}),
    # public agent sites: looked up by slug on every visit
    ("agent_public_profiles", [("slug", ASC)], {"unique": True, "sparse": True}),
    ("agent_public_profiles", [("agent_id", ASC)], {}),
    # tracking: events per visitor / per lead / per listing, leads per agent
    ("events", [("agent_id", ASC), ("anon_id", ASC), ("ts", DESC)], {}),
    ("events", [("agent_id", ASC), ("contact_id", ASC), ("ts", ASC)], {}),
    # a lead card's "Buyer last active" reads its leads' newest views by lead, whichever site they read (tracking.seen)
    ("events", [("contact_id", ASC), ("ts", DESC)], {}),
    ("events", [("agent_id", ASC), ("type", ASC), ("listing_id", ASC)], {}),
    # the Live panel (who is here now, today's reading) and the origins report read an agent's views by time
    ("events", [("agent_id", ASC), ("type", ASC), ("ts", DESC)], {}),
    # "still reading" pings find their page view
    ("events", [("view_id", ASC)], {"sparse": True}),
    ("contacts", [("agent_id", ASC), ("phone", ASC)], {}),
    ("contacts", [("agent_id", ASC), ("last_activity_at", DESC)], {}),
    ("contacts", [("agent_id", ASC), ("anon_ids", ASC)], {}),
    # an agent's sales person reads only the leads assigned to them (onboarding/seats.py)
    ("contacts", [("agent_id", ASC), ("assigned_to", ASC)], {}),
    # an agent's sales people: a person's chairs on every request, and a team's people
    ("team_members", [("user_id", ASC)], {}),
    ("team_members", [("team_id", ASC)], {}),
    # follow-up reminders that are due, read every minute (tracking.due.due_reminders); few leads carry one
    ("contacts", [("reminder.at", ASC)], {"sparse": True}),
    # one-time codes: lookups by phone, and they clean themselves up after a day
    ("otp_codes", [("phone", ASC), ("created_at", DESC)], {}),
    ("otp_codes", [("created_at", ASC)], {"expireAfterSeconds": 86400}),
    # inquiry abuse limits: counted per (agent, phone) and per visitor over the last hour; rows expire after a day
    ("inquiry_log", [("agent_id", ASC), ("phone", ASC), ("ts", DESC)], {}),
    ("inquiry_log", [("anon_id", ASC), ("ts", DESC)], {}),
    ("inquiry_log", [("ts", ASC)], {"expireAfterSeconds": 86400}),
    # invite requests from the public page, and their rate-limit log (rows expire after a day)
    ("invite_requests", [("phone", ASC), ("created_at", DESC)], {}),
    ("invite_requests", [("status", ASC), ("created_at", ASC)], {}),
    ("invite_request_attempts", [("phone", ASC), ("at", DESC)], {}),
    ("invite_request_attempts", [("ip_hash", ASC), ("at", DESC)], {}),
    ("invite_request_attempts", [("at", ASC)], {"expireAfterSeconds": 86400}),
    # project register (newsroom): projects of an area, newest MahaRERA update first
    ("projects", [("locality", ASC), ("last_modified", DESC)], {}),
    # the projects a news story names, for its page's links (newsroom public)
    ("projects", [("news.item_id", ASC)], {}),
    # a project page by its address, and an old address that redirects to it (areastats.pages.project_page): every page view
    # and every crawl of /projects/<slug> asks one of these; without them each is a scan of the whole register
    ("projects", [("page_slug", ASC)], {}),
    ("projects", [("old_slugs", ASC)], {}),
    # trackers (newsroom/trackers.py): one tracker's reports, newest first
    ("newsroom_tracker_reports", [("slug", ASC), ("date", DESC)], {}),
    # marketing + social
    ("marketing_packs", [("agent_id", ASC)], {}),
    ("publications", [("listing_id", ASC), ("channel", ASC), ("pack_version", ASC)], {}),
    ("publications", [("agent_id", ASC), ("created_at", DESC)], {}),
    # post results (modules/insights): one snapshot per post and age; read grouped by what the post was
    ("content_metrics", [("post_id", ASC), ("age_label", ASC)], {"unique": True}),
    ("content_metrics", [("tags.format", ASC), ("age_label", ASC), ("at", DESC)], {}),
    # verified Meta webhook payloads: durable intake and oldest queued work
    ("conversation_webhook_jobs", [("status", ASC), ("created_at", ASC)], {}),
    # a buyer's messages waiting to be answered together (whatsapp/turns.py): the due one, and this chat's waiting one
    ("conversation_turns", [("status", ASC), ("due_at", ASC)], {}),
    ("conversation_turns", [("key", ASC), ("status", ASC)], {}),
    ("conversation_turns", [("finished_at", ASC)], {"expireAfterSeconds": 30 * 86400}),  # only the ones given up on have it
    # Studio's Health reads the newest of each: the last reply sent, the last post and story published
    ("whatsapp_messages", [("direction", ASC), ("ts", DESC)], {}),
    ("dm_messages", [("direction", ASC), ("ts", DESC)], {}),
    ("content_calendar", [("status", ASC), ("published_at", DESC)], {}),
    ("newsroom_items", [("status", ASC), ("published_at", DESC)], {}),
    ("conversation_webhook_jobs", [("finished_at", ASC)], {"expireAfterSeconds": 30 * 86400}),  # handled jobs go after 30 days
    # neighbourhood research (modules/neighbourhood): the loop reads one researcher's places (`tried`), a page one place's
    # results and the city's (`for_place`); the schools researcher reads one board's schools, or every listed one
    ("area_research", [("kind", ASC)], {}),
    ("area_research", [("place", ASC)], {}),
    ("schools", [("source", ASC), ("listed", ASC)], {}),
    ("schools", [("listed", ASC)], {}),
    # the decision log (platform/decisions.py): one kind's decisions on one subject, a decision's outcomes; both expire
    ("decisions", [("kind", ASC), ("subject", ASC), ("at", DESC)], {}),
    ("decisions", [("at", ASC)], {"expireAfterSeconds": 400 * 86400}),
    ("decision_outcomes", [("decision_id", ASC), ("at", ASC)], {}),
    ("decision_outcomes", [("at", ASC)], {"expireAfterSeconds": 400 * 86400}),
    # each component's rounds and fine rounds by day (admin/watch.py); a season is enough to judge one by
    ("component_days", [("at", ASC)], {"expireAfterSeconds": 100 * 86400}),
    # the AI call log (platform/llm_calls.py): read by task and time; rows go after 30 days
    ("llm_calls", [("task", ASC), ("at", DESC)], {}),
    ("llm_calls", [("at", ASC)], {"expireAfterSeconds": 30 * 86400}),
]


async def ensure_indexes(db) -> dict:
    """Create every index; returns {"created": n, "failed": [descriptions]}."""
    created, failed = 0, []
    for collection, keys, options in INDEXES:
        try:
            await db[collection].create_index(keys, **options)
            created += 1
        except Exception as exc:  # keep starting up; the app works without an index, just slower
            desc = f"{collection}{[k for k, _ in keys]}: {type(exc).__name__}"
            failed.append(desc)
            logger.warning("index not created (%s): %s", desc, str(exc)[:200])
    logger.info("indexes ensured: %d created/present, %d failed", created, len(failed))
    return {"created": created, "failed": failed}
