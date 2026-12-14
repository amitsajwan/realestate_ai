"""Submit the two area partner templates (inbox/partners.py) to Meta for review, or show their status.

    python scripts/partner_templates.py <waba_id>            # submit (an existing name is reported, not changed)
    python scripts/partner_templates.py <waba_id> --status   # what Meta says about them now

Run where WHATSAPP_ACCESS_TOKEN is set (the backend container). The bodies come from partners.py, so the words Meta approves are
the words the code fills in. Both are MARKETING with three quick-reply buttons: Join as partner / Thinking about it / Not interested.
"""
import json
import os
import sys

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.modules.inbox import partners  # noqa: E402

GRAPH = "https://graph.facebook.com/v23.0"
EXAMPLES = {
    partners.INVITE_TEMPLATE: ["Sharad", "6 buyers", "Wagholi", "https://avasetu.in/pune/wagholi",
                               "Google search → our Mansha Phase II page · read 5 pages in 11 min · 2 BHK · up to ₹65 L · came in yesterday"],
    partners.BUYER_TEMPLATE: ["Wagholi", "9 buyers", "Google search → our Ivy Estate page · read 4 pages · 2 BHK · ₹55 L to ₹65 L · came in today",
                              "https://avasetu.in/pune/wagholi"],
}
BODIES = {partners.INVITE_TEMPLATE: partners.INVITE_BODY, partners.BUYER_TEMPLATE: partners.BUYER_BODY}


def meta_body(body: str) -> str:
    """'{}' placeholders in order -> Meta's {{1}}, {{2}}, ..."""
    out, n = "", 0
    for i, part in enumerate(body.split("{}")):
        out += part
        if i < body.count("{}"):
            n += 1
            out += "{{%d}}" % n
    return out


def payload(name: str) -> dict:
    return {"name": name, "language": "en", "category": "MARKETING", "components": [
        {"type": "BODY", "text": meta_body(BODIES[name]), "example": {"body_text": [EXAMPLES[name]]}},
        {"type": "FOOTER", "text": "Avasetu team"},
        {"type": "BUTTONS", "buttons": [{"type": "QUICK_REPLY", "text": t} for t in (partners.JOIN, partners.THINKING, partners.NOT_INTERESTED)]},
    ]}


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    waba, token = sys.argv[1], os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
    if not token:
        sys.exit("WHATSAPP_ACCESS_TOKEN is not set")
    headers = {"Authorization": f"Bearer {token}"}
    url = f"{GRAPH}/{waba}/message_templates"
    if "--status" in sys.argv:
        for name in BODIES:
            r = httpx.get(url, params={"name": name, "fields": "name,status,category,rejected_reason"}, headers=headers, timeout=30)
            print(name, json.dumps(r.json().get("data") or r.json()))
        return
    for name in BODIES:
        r = httpx.post(url, json=payload(name), headers=headers, timeout=30)
        print(name, r.status_code, json.dumps(r.json())[:300])


if __name__ == "__main__":
    main()
