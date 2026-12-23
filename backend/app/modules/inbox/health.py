"""The buyers' follow-up loops on Studio's Health. "Leads overdue" itself is read by admin/watch.py."""
from app.platform.components import Component

COMPONENTS = (
    Component("lead_clock", "Lead clock", "buyers", loops=("lead_clock",)),
    Component("lead_followups", "Lead follow-ups", "buyers", needs=("whatsapp",), loops=("lead_followups",)),
)
