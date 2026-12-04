"""The owner's assistant (docs/plan/studio-assistant.md): Claude Desktop on the owner's PC, through tools/studio-mcp, reads what
Studio shows and does the routine owner work inside hard limits, every call logged as the assistant's.

Public API: `AssistantGate` (the ASGI middleware the app adds), `router` (/api/v1/assistant) and `summary` (for Health)."""
from .gate import AssistantGate
from .log import summary
from .router import router

__all__ = ["AssistantGate", "router", "summary"]
