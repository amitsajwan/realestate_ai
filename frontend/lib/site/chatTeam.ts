/**
 * Messages our team writes into a website chat from Studio (backend chat/team.py, GET /api/v1/chat/team). The chat is request and
 * reply, so the visitor's page asks for them: once on load and every half minute while the page is in view, and only when this
 * browser has chatted with us before. The newest one's time is kept, so a message shows once.
 */
export const TEAM_SEEN_KEY = 'pp_chat_team_at'
export const TEAM_EVERY_SECONDS = 30

export interface TeamMessage { text: string; at: string }

/** Read defensively: an older server has no such route, and anything that is not a plain message is left out. */
export function parseTeam(data: unknown): TeamMessage[] {
  const list = data && typeof data === 'object' ? (data as { messages?: unknown }).messages : null
  if (!Array.isArray(list)) return []
  return list
    .filter((m): m is { text: string; at: string } => !!m && typeof m.text === 'string' && !!m.text.trim() && typeof m.at === 'string')
    .map((m) => ({ text: m.text.trim(), at: m.at }))
}

/** The newest message's time, to ask only for later ones next time. */
export function latestAt(list: TeamMessage[], before: string | null): string | null {
  return list.reduce<string | null>((acc, m) => (!acc || m.at > acc ? m.at : acc), before)
}

/** Ask only once this browser has a chat with us: a first-time visitor has nothing to hear. */
export function teamQuery(store: Pick<Storage, 'getItem'>, sidKey: string, logKey: string, agentSlug: string): string | null {
  const sid = store.getItem(sidKey)
  if (!sid || sid.length < 12 || !store.getItem(logKey)) return null
  const after = store.getItem(TEAM_SEEN_KEY)
  const q = new URLSearchParams({ session_id: sid, agent_slug: agentSlug })
  if (after) q.set('after', after)
  return q.toString()
}
