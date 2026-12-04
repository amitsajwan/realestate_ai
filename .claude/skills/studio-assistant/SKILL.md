---
name: studio-assistant
description: The owner's Studio assistant - Claude Desktop with the avasetu-studio MCP server (tools/studio-mcp) and its scoped key through backend/app/modules/assistant. Use when installing it on a PC, adding or revoking a device key, adding or changing a tool or an allowlisted route, when Claude Desktop says a tool was refused (401/403/429/409), or when the owner asks what the assistant did.
---

# Studio assistant

Plan and status: `docs/plan/studio-assistant.md` (the status table at the top says what is LIVE, BUILT and TARGET).
Two parts, and the server is the one that decides:

- **Server** `backend/app/modules/assistant/`: `gate.py` (ASGI middleware, outermost) lets a request with `X-Assistant-Key` in
  only when the key's SHA-256 is in `ASSISTANT_KEYS` (401), the route is in `allowlist.py` (403), the scope allows the tier
  (403) and it is inside 60 calls a minute and 200 acts a day (429). Let in, the route runs as the owner with a two-minute
  token. Everything goes to `assistant_actions`; restarts to `assistant_ops`; the hand indexing list to `assistant_index_asks`.
- **PC** `tools/studio-mcp/server.py`: plain Python (stdlib), MCP over stdio, one tool per allowed action. Ops tools use the
  owner's `gcloud` and `gh` on the PC.

## Install on a PC, or replace its key

```powershell
.\tools\studio-mcp\install.ps1 -SetOnVm            # device "pc", scope act; -Name / -Scope read for others
```
It writes `mcpServers."avasetu-studio"` into Claude Desktop's config (the Store app keeps it at
`%LOCALAPPDATA%\Claude-Data\claude_*\claude_desktop_config.json`; a `.bak` is left beside it), puts `<name>:<scope>:<sha256>`
in `ASSISTANT_KEYS` in the VM's `~/app/deploy/gcp/.env` (replacing that device's old entry) and swaps the backend. Then quit
Claude Desktop from the tray and open it again. Check: ask it "whoami" or "how is Health".

Revoke: delete the device's entry from `ASSISTANT_KEYS` on the VM and `cd ~/app/deploy/gcp && . ./rolling.sh && swap backend`.
The key is never in git, chat or the repo; only its hash is on the server.

## Add a tool

1. The route exists and is the owner's (`owner_only`). Add one `Rule` line to `allowlist.py`: method, path pattern after
   `/api/v1`, action name, tier `read`/`act`; `keep=` to cut a JSON answer to the fields the key may see; `query=` to require a
   parameter. Never allowlist publishing, sends, deletes, settings/controls/money, deploys or login (plan section 1).
2. Add the tool to `TOOLS` in `server.py` (name, description, JSON schema, `run`). Acts that need checking before they reach
   the server (like `tracker_set_status`'s figures-in-evidence check) do it in the tool and return `{"refused": why}`.
3. Tests: `backend/tests/modules/assistant/test_gate.py` (allowlist/scope/limits) and `tools/studio-mcp/test_server.py`
   (`python -m pytest tools/studio-mcp -q`). The backend suite does not collect `tools/`; run it by hand.
4. A new tool needs Claude Desktop restarted to show.

## When a tool is refused

- 401: the key is not in `ASSISTANT_KEYS` (revoked, or the backend was not swapped after the change).
- 403 "not on the assistant's allowlist": the tool calls a route `allowlist.py` lacks; 403 "may only read": a read key acting.
- 429: minute or day limit; 409 from `/assistant/ops`: the restart guard (one a service an hour, three a day).
- 503 "No owner account": set `ASSISTANT_OWNER_ID` (or `NEWSROOM_OWNER_IDS`) in the VM's `.env`.
- Read the log: the `assistant_log` tool, or `GET /api/v1/assistant/actions?acts_only=true` with the owner's login.
- Claude Desktop's own log of the server: `%LOCALAPPDATA%\Claude\logs\mcp-server-avasetu-studio.log`.
