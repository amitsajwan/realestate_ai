/**
 * The website chat answers a visitor once they have been quiet for five seconds, all they wrote in one reply (owner, 23 Dec 2026:
 * "buyer may write more chats in secs ... add 5 sec wait on website chat too"). WhatsApp waits 30 (backend whatsapp/turns.py); here they
 * are looking at the screen. The wait is in the page because one request is one message: the server hears the pieces as one, a line each.
 */
export const QUIET_MS = 5000
/** Somebody who keeps writing is still answered: this long after their first waiting message, as three waits are on WhatsApp. */
export const MAX_WAIT_MS = 3 * QUIET_MS
/** The server takes 500 characters a message (backend chat/service.py MAX_TEXT). */
export const MAX_CHARS = 500

/** How long still to wait, from the first waiting message and the last thing they did (a message or a key typed). */
export function waitLeft(firstAt: number, lastAt: number, now: number): number {
  return Math.max(0, Math.min(lastAt + QUIET_MS, firstAt + MAX_WAIT_MS) - now)
}

export interface Waiting { text: string; tap?: boolean }

/**
 * The next request: as many of the first waiting messages as it holds, joined a line each; what is left goes after its reply. A tapped
 * button goes alone, because the server knows a button by its exact words. `leaving`: no reply will be read, so nothing is kept apart
 * (two requests at once would write the same chat over each other).
 */
export function takeBatch(waiting: Waiting[], leaving = false): { message: string; rest: Waiting[] } {
  let message = waiting[0]?.text ?? ''
  let n = 1
  while (n < waiting.length && (leaving || (!waiting[0].tap && !waiting[n].tap)) && message.length + 1 + waiting[n].text.length <= MAX_CHARS)
    message += '\n' + waiting[n++].text
  return { message, rest: waiting.slice(n) }
}
