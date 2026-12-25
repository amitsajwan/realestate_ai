"""The owner's assistant (docs/plan/studio-assistant.md): Claude Desktop on the owner's PC, through tools/studio-mcp, reads what
Studio shows and does the routine owner work inside hard limits, every call logged as the assistant's.

Public API: `AssistantGate` (the ASGI middleware the app adds), `router` (/api/v1/assistant), `remote_router` (/mcp, its OAuth
sign-in and /.well-known metadata, at the site's root: remote.py) and `summary` (for Health)."""
from . import desk, messages, reads
from .remote import router as remote_router
from .gate import AssistantGate
from .log import summary
from .router import router

router.include_router(reads.router)   # the reads the assistant needs in a safe form (reads.py), under the same /assistant
router.include_router(desk.router)    # the lead desk: overdue, agent times, WhatsApp, the morning summary, owner-confirmed acts
router.include_router(messages.router)   # WhatsApp to buyers, agents and partner prospects: preview, then send what was shown
from .photos import router as project_photos_router
from .brochures import router as brochures_router
router.include_router(project_photos_router)
router.include_router(brochures_router)   # the brochure reader's trial: find, test read, result, eye-check verdict
from .brochure_checks import router as brochure_checks_router
router.include_router(brochure_checks_router)   # the owner's tick on what a brochure puts on a page, undoable

__all__ = ["AssistantGate", "remote_router", "router", "summary"]
