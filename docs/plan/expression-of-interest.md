# Expression of interest

Owner, 30 Dec 2026: "We need expression on internet and bot" / "Expression of interest". A buyer says they want a home in one
project. It is free and not a booking: no money is taken or asked, and no call time or deadline is promised.

## Which projects

Only one MahaRERA has registered, with no warning on the registration (lapsed, abeyance, deregistered) and not long finished
(`areastats.pages.takes_interest`). RERA bars collecting interest in an unregistered project, so `/upcoming` pages and the
UK2 information page have no such ask. The website also leaves it off a sold-out page.

## Where a buyer finds it

| Where | What |
|---|---|
| Project page | an "Express interest" button with the top buttons, and the third choice in the form (`RegisterProjectPage`, `EnquiryForm`) |
| Launch page | its "Express interest" choice, once the project is registered (`LaunchPage`) |
| Website chat | an "Express interest" quick reply on a project page; it asks the number, then keeps it (`chat/agent.py`, `chat/service.py`) |
| WhatsApp, DMs | "reply INTEREST" under the project card; rules read it ahead of the AI writer (`whatsapp/interest_flow.py`) |

The words that count are in `chat/interest.py`. "Hi, I am interested in ..." (our own buttons fill it in) and a bare
"interested" (it answers our offers) do not, and a question about it is answered like any other.

## Where the team sees it

On the lead as `eoi` (`tracking/eoi.py`): an "Interest" tag on the lead card, list and lead page, and the "Expressed interest"
filter under Leads > Filters > Needs. A buyer we already had raises an `expression_of_interest` alert; a new lead's own alert
already covers it.
