# The chat assistant: wait, check, evaluate (23 Dec 2026)

Owner, 23 Dec 2026: "It answers very quick, buyer may write more chats in secs ... wait 30 secs and then start working on it. When
replied, have we checked facts, also evaluated them? Is this process well thought of: prompts, chain?"

## What fifteen days of real chats showed

WhatsApp: 92 buyer messages, 90 replies, 12 of them "a person will answer" (13.3%), 29 chats handed to a person.

| Seen | Cause | Now |
|---|---|---|
| Half a sentence answered, then the other half answered apart | each message was handled the moment it came | they wait and are read together (`whatsapp/turns.py`) |
| "passion kdhi bhetnar ahe" (when is possession) became a site visit nobody asked for | misspelling; no rule for possession; "Ho" then booked | `project_asks.possession`, and the prompt names the spellings |
| "Please send all details" got "a person will answer" while we held all of it | no rule and no fact with that word | `project_asks.details`: the project card |
| "Bhosale galaxy", or its name a letter out, got a person | only projects our agents sell were matched by name | `project_asks.named` (`areastats.pages.named`) |
| "When?" got the same "a person will answer" again | nothing read it | `project_asks.when_answered`: by when |
| A reply sent as `['...']` | the model gave a list, `str()` of it was sent | `platform.text.model_text` |
| "." got a full reply | nothing read it | no reply in the middle of a chat |
| Nobody knew how often a written reply was wrong | the only count was the fallback line | every written reply keeps its check, counted in `bot_quality` |

## The chain, one turn

1. **Wait.** The reply is worked on after 30 quiet seconds (`WHATSAPP_REPLY_WAIT_S`, `MESSENGER_REPLY_WAIT_S`), 90 seconds from the
   first message at most. STOP is obeyed at once. The wait is kept in Mongo (`conversation_turns`), so a deploy loses nothing.
2. **Join.** Neighbouring messages are one text, a line each, without a lone "." or "Hi". A photo, the project page's own text, a tap on
   a template, TRIAL, ALERT, START and CANCEL stay turns of their own. The buyer sees "typing..." from here (WhatsApp only).
3. **Rules** first (`whatsapp/brain.py`): possession, visit, call back, materials, size and budget, place, details, a project's name.
   Their figures come straight from the page. Lines asking the place or the possession date are answered each.
4. **Understand and plan**, then **write** from the facts (`facts_reply`, `chat/agent.py`).
5. **Check by code**: every number and name is in the facts (`reply.valid_text`), and a price said of a size is that size's
   (`review.wrong_size_price`).
6. **Evaluate** (`knowledge/review.py`): a second call sees only the question, the facts and the draft. Is every claim supported, about
   the same project and size? Does it answer what was asked, all of it?
7. A reply that fails is **written once more** with the reason and checked again. Failing twice it is **held**: a person answers.

The website chat goes through steps 4 to 7. It waits too (owner, 23 Dec 2026: "add 5 sec
wait on website chat too"): 5 quiet seconds, 15 from the first message at most, and a key typed counts as not quiet
(`frontend/lib/site/chatWait.ts`, `QUIET_MS`). The wait is in the visitor's page, so there is no server setting. The Send button stays open while
a reply is written; what is sent then is answered next. A tapped button waits too but is sent on its own, because the server knows it
by its exact words. Leaving the page, or the phone's screen, sends what is waiting at once. The chat's own opening "hi" does not wait.

## Reading the result

`bot_quality` (Claude Desktop, or `GET /assistant/bot-quality`) has `checks`: `ok`, `rewritten` (the first draft was wrong and put right),
`held`, `unchecked` (the reviewer could not be asked; the code checks stood alone), `no_claim` (a "No problem."), and
`put_right_or_held`, the latest twenty reasons. After a week, read those reasons:

- many `held` whose reason is wrong: the reviewer is too strict, change `review.REVIEW`;
- many `unchecked`: the model is slow or out of quota (`llm_calls`, task `reply_review`);
- the same true reason again and again: a fact is missing or a rule is, fix that and not the prompt.

## What this does not do

- The reviewer is a model of the same kind as the writer, and can share its mistake. It lowers wrong replies; it does not end them.
- It checks a reply against our facts, not our facts against the world. A wrong price on the page is still said (`areastats/prices.py`
  guards those).
- The prompts were tested with scripted models only. Their first real test is the week after they go live.
- A message that comes while a reply is being written gets a turn of its own, 30 seconds later.
- One to three more model calls for each written reply, and a few seconds more.
