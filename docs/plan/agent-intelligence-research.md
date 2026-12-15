# Avasetu real-estate intelligence: research and proposal

**Status:** Direction for discussion; not an approved product specification
**Prepared:** 26 November 2026
**Scope:** Pune-first buyer-to-agent intelligence. No implementation is included in this branch.

## Executive recommendation

Avasetu should not position itself as another property portal with an AI badge, or claim that AI autonomously selects agents. The stronger direction is to connect three kinds of context:

1. **Project and market facts** a buyer can inspect, including MahaRERA records and their sources.
2. **The buyer's stated needs** such as budget, configuration, localities, timing and questions still unanswered.
3. **An agent's demonstrated fit** for the relevant area, project, inventory, language and follow-up.

The product opportunity is to turn that context into a small, explainable shortlist and a consented introduction to a capable human. Start with owner-reviewed, deterministic recommendations. Keep the final choice with the buyer or the responsible Avasetu operator, measure the outcomes, and only consider learned ranking after the data is adequate and its effects can be audited.

**Core positioning:** *Avasetu helps people move from property research to the right human conversation—with the facts, fit and next step made clearer.*

This is a product thesis to validate, not a claim that agent matching is live or unique in the market.

## What exists today

| Area | Evidence in the current product | What it does not mean |
|---|---|---|
| Project intelligence | Public project pages and project facts include MahaRERA-related project records, sources and whole-project figures where applicable. See [architecture](../ARCHITECTURE.md). | The records do not guarantee a project's future delivery or make Avasetu the regulator. |
| Buyer requirements | Qualification captures structured needs; the buyer/listing matching contract describes deterministic matching and reasons. See [qualification](../contracts/qualification.md) and [marketing matching](../contracts/marketing.md). | Buyer-to-listing fit is not a score for agent quality. |
| Buyer intelligence | The buyer-mind module creates a checked Lead Brief for agents, with a deterministic fallback and a human-edited message. Its roadmap/progress is in [buyer-mind](./buyer-mind.md). | It is not an autonomous agent selector. Some planned capabilities remain behind switches or incomplete. |
| Agent profiles | Onboarding supports service areas, languages, years of experience and an optional MahaRERA agent number; agents can also publish their brand profile. See [onboarding profile validation](../../backend/app/modules/onboarding/branding.py). | These fields are not all independently verified, nor are they a complete record of availability or outcomes. |
| Lead assignment | An owner can pass a lead to an active agent, apply area/project routing rules, and share a handover card. See [lead routing](../../backend/app/modules/inbox/service.py). | The current picker does not algorithmically rank agents for buyer fit. The owner remains responsible for a pass. |

Keep the current flow and proposed future flow distinct in product copy:

- **Live:** structured buyer/listing matching, buyer briefs, and owner-controlled agent routing.
- **Proposed:** a buyer-aware, evidence-backed agent shortlist with transparent reasons and explicit consent before personal details are shared.
- **Not proposed:** an AI making an unreviewable assignment, agents buying a higher rank, or claims that a match guarantees a successful transaction.

## Research: evidence, limits and hypotheses

### Public product scan

- Magicbricks describes itself as a property platform with listings and additional research-oriented services, including price trends, forecasts and locality reviews. This is the company's own description, not an independent evaluation: [Magicbricks](https://www.magicbricks.com/advertise-with-us).
- That is a reminder that “we have AI” or “we have property insights” is not a defensible differentiator by itself. Avasetu should demonstrate how the information changes the next decision and how the buyer controls the introduction.
- The accessible public scan was not sufficient to compare lead quality, agent selection, conversion, pricing or customer satisfaction across Indian portals. Avoid competitor-superiority claims until primary research is done.

### Product evidence from this repository

- Avasetu already has project facts, buyer qualification, transparent buyer/listing matching, agent profile fields and manual/rule-based routing.
- Existing routing is owner-controlled. The system can pass a buyer to a selected active agent or use an owner-defined area/project rule; it does not calculate the best agent for that buyer.
- Existing agent data gives a useful starting point, but matching needs verified and current availability, capability, inventory relevance and service quality. Missing data should reduce confidence, not be invented by a model.

### Hypotheses to validate with people

These are research questions, not established market facts:

1. Buyers struggle to compare a project's verified record, actual fit and next action across fragmented sources.
2. Buyers are more willing to share contact details when they can understand who will receive them and why.
3. Agents value fewer, better-contextualized enquiries more than a larger count of weak leads.
4. Avasetu can collect enough reliable agent capability and response/outcome data to make a shortlist useful without unfairly favoring a small number of agents.

### Research gaps and next validation

Before building ranking, interview **10 recent Pune homebuyers and 10 active Pune agents**. Recruit across first-time and repeat buyers, budget bands, and localities; do not recruit only existing Avasetu users.

Ask buyers to describe their last search from first research to contacting an agent; where they lost trust; what they would need to see before sharing details; and whether they want one recommendation, several options, or to choose themselves. Do not lead with “AI.”

Ask agents how they assess enquiry readiness, which local/project knowledge matters, how many new enquiries they can handle, what makes a lead unusable, and what outcome they would report after receiving one. Ask for examples, not just opinions.

Record anonymized themes and contrary evidence. A useful go/no-go signal is not “people like the idea”; it is whether buyers understand and accept the proposed consent/choice, and whether agents can reliably keep the capability and availability data current. Define pilot thresholds after the interviews, before seeing pilot results.

## Product direction

### Recommended buyer experience

1. A buyer records or confirms requirements and may correct what Avasetu inferred.
2. Avasetu explains which verified project facts and buyer-stated constraints were used. Unknown or stale facts are labelled.
3. The buyer sees a short list of eligible agent profiles with plain-language reasons, such as “covers your selected locality,” “has active inventory matching your budget,” or “speaks your selected language.”
4. The buyer can inspect profiles, choose an agent, request another option, or decline. No personal contact details or private chat history go to a candidate before the buyer explicitly agrees to that introduction.
5. After consent, the selected agent receives only the minimum useful handover. The buyer can see who received it and how to ask for a different contact.

Start with one recommended agent plus alternatives only if user research supports that choice. Never imply that an agent is “best” when the evidence only shows a few matching attributes.

### How agents should compete

Compete on **fit, readiness and service**, not on the ability to pay for placement:

- A candidate must be active, opted in to receive enquiries, within the relevant service area, and under any agreed capacity limit.
- Among eligible agents, explainable fit can use current locality/project coverage, relevant active listings, buyer-requested language, and verified experience or relevant completed outcomes.
- Availability and outcomes should be captured explicitly and recency-marked. Do not infer them from an agent's demographics, name, or unrelated personal data.
- Optional commercial offers or fees must never increase a recommendation score. They are a separate business decision and must not silently affect buyer-facing order.
- Retain the current owner-controlled pass/routing path as a fallback and audit path. A buyer's choice should override a recommendation.

This is intentionally not a contest for the lead. The goal is a better buyer-agent fit, not a bidding marketplace.

## Staged implementation proposal

### Stage 0 — Validate the service and data

- Complete the buyer and agent interviews above.
- Map which profile, listing and outcome fields are actually populated and current; distinguish agent-entered, platform-observed and independently verified facts.
- Ask agents to opt in and confirm their service areas, languages, project knowledge, active inventory, current capacity and contact preferences.
- Agree in advance what makes an introduction successful and what data can be retained for evaluation.

**Exit:** evidence that buyers accept the proposed choice/consent flow and a usable subset of agents can maintain accurate capability data.

### Stage 1 — Human-reviewed shortlist

- Use simple eligibility rules and show the candidates/reasons to the owner or trained operator; keep assignment manual.
- Log the inputs, rule version, candidates, reason codes, owner decision, buyer consent and eventual outcome.
- Use this stage to discover bad data and unsuitable rules, not to advertise “AI matching.”

**Exit:** a reviewed sample shows that proposed candidates are relevant and that overrides have understandable reasons.

### Stage 2 — Buyer-visible deterministic recommendations

- Reuse existing domain APIs and module boundaries; do not add a separate service or let a model write to another module's collection. See [architecture](../ARCHITECTURE.md).
- Add a versioned, deterministic score only if Stage 1 shows a need to order more than one eligible candidate. Keep hard eligibility separate from ranking.
- Return reason codes and freshness/confidence with every candidate. If the evidence is weak or stale, show fewer candidates or no recommendation.
- Keep human assignment and buyer choice available. Test privacy, opt-out, stale profiles, inactive agents, missing localities and no-fit cases.

**Exit:** a limited Pune pilot meets pre-agreed relevance, consent and response thresholds without material fairness or concentration concerns.

### Stage 3 — Learn from outcomes only if justified

- First inspect whether outcome labels are complete, consistent and not just proxies for lead volume, agent tenure, price, or owner preference.
- Compare any learned ranker with the deterministic baseline offline and in a bounded pilot. Preserve explanations, monitoring, a rollback switch and manual override.
- Do not train on sensitive personal data or use protected traits. Have privacy and legal counsel review collection, retention, notice and consent against applicable Indian law before launch.
- Keep an audited deterministic fallback. If the learned model cannot show reliable incremental buyer value, do not ship it.

No dates are promised for these stages; each depends on research and data quality.

## Data and decision design

### Candidate inputs

| Input | Initial use | Source / requirement |
|---|---|---|
| Active account, routing eligibility, opt-in and current capacity | Eligibility gate | Platform state plus agent confirmation; refresh frequently. |
| Buyer-selected localities, budget, configuration and timing | Fit | Explicit buyer input; retain unknowns as unknown. |
| Agent service areas and languages | Fit | Existing optional onboarding data; confirm freshness and buyer preference. |
| Active agent listings and project coverage | Fit | Existing inventory/listing records; use only current, attributable data. |
| Relevant experience and outcomes | Later fit signal | Define and verify consistently before scoring; do not treat self-reported years as proof of performance. |
| Responsiveness | Later service signal | Measure only after a fair pilot; account for delivery failures, working hours and lead quality. |

### Do not use

- Paid offers, commissions or willingness to pay as a fit signal.
- Inferred sensitive/protected traits, or proxies such as name, religion, caste, gender, age, or personal network.
- Unverified claims presented as platform-verified facts.
- Clicks or raw lead counts as stand-ins for successful, buyer-approved service.
- An LLM's unsupported opinion as a score, eligibility decision or reason.

### Explainability and audit

Each recommendation should be reproducible from a versioned rule set and log:

- which inputs were used and their source/freshness;
- hard-gate decisions and human-readable reason codes;
- candidates considered, shown, selected, skipped or overridden;
- when buyer consent was granted and what was shared;
- agent response, buyer feedback and outcome when known.

Limit access and retention to the minimum needed. Do not place buyer phone numbers, private conversation transcripts or inferred profile details in prompts or recommendation explanations unless explicitly necessary, approved and protected.

## Pilot metrics and guardrails

Set numeric targets only after Stage 0 baseline collection. Track:

- **Buyer trust:** shortlist-to-consent rate, decline/opt-out rate, “why this agent?” comprehension, complaints and requests to change agent.
- **Fit:** owner/operator overrides and reasons, buyer-reported relevance, locality/project fit, stale-profile rate and no-fit rate.
- **Service:** time to first meaningful response, buyer satisfaction after introduction, duplicate/unwanted contacts and agreed follow-up completion.
- **Marketplace health:** distribution of introductions across eligible agents, concentration by locality, capacity pressure, and fairness checks for observable operational factors.
- **Business:** qualified introductions and downstream outcomes; report attribution limits and do not optimize solely for conversion or revenue.

Guardrails: no introduction without the required consent; no pay-to-rank; no silent model-only assignment; visible freshness; manual fallback; defined complaint handling; and a kill switch.

## Pitch

### One-line

**Avasetu turns Pune property research into a clearer next step—connecting a buyer's needs and verified project context with a suitable local agent, with the reasons and choice kept visible.**

### Short pitch

Property decisions are hard when project records, prices, timelines, inventory and agent advice sit in different places. Avasetu is building a Pune-first real-estate intelligence platform that brings project research and a buyer's requirements together. The next step is an explainable, consent-based introduction to an agent whose area, inventory and capabilities fit the buyer—not a paid ranking or an opaque AI handoff. Today, Avasetu already offers project research, structured enquiries, buyer briefs and owner-controlled routing; buyer-to-agent recommendations are a proposed next stage we are validating.

### Agent-facing pitch

**Better context before the first call.** Avasetu aims to give agents a buyer-approved brief—what the person is looking for, which projects or localities matter, and what questions remain—then introduce them when their coverage and active inventory fit. Agents should earn trust through relevant expertise and timely follow-up, not by bidding for visibility. The matching shortlist is a roadmap, not a live promise.

### Buyer-facing pitch

**Research first. Share details on your terms.** Explore project information and clarify what matters to you. If you ask for an introduction, Avasetu will explain why an agent may fit and let you choose before your contact details are shared. This is the intended experience; do not publish it as a live capability until it ships.

## Claims and wording guardrails

Prefer:

- “We are building…”, “the pilot will test…”, and “the shortlist explains…”
- “MahaRERA records and sources” when the specific page displays them.
- “A recommendation based on the information available,” not “the best agent.”

Avoid until independently demonstrated:

- “India's first/only,” “most accurate,” “guaranteed,” or “AI picks the perfect agent.”
- Calling every field or listing verified.
- Suggesting buyer-to-agent AI matching is already live.
- Promising a sale, response time, project delivery or investment outcome.

## Sources

### Internal product sources

- [Architecture and domain ownership](../ARCHITECTURE.md)
- [Product direction](../PRODUCT_PLAN.md)
- [Buyer qualification contract](../contracts/qualification.md)
- [Transparent buyer/listing matching contract](../contracts/marketing.md)
- [Buyer-mind design and progress](./buyer-mind.md)
- [Agent profile field validation](../../backend/app/modules/onboarding/branding.py)
- [Owner-controlled lead routing and pass](../../backend/app/modules/inbox/service.py)

### External sources

- [Magicbricks public product description](https://www.magicbricks.com/advertise-with-us) — company-authored positioning; used only as a public example of a portal combining listings and research services, not as independent market validation.
- [India's Digital Personal Data Protection Act, 2023 — MeitY](https://www.meity.gov.in/content/digital-personal-data-protection-act-2023) — primary source to review with counsel; this proposal is not legal advice and does not determine applicability or compliance.

**Research limitation:** this is a repository-grounded product proposal and a small public-source scan, not a market-size study, competitor audit, user-research report, legal opinion or proof of differentiation. Validate the hypotheses before making external claims.

## Implementation status and handoff (27 November 2026)

The first operator-only slice is implemented in the Avasetu application repository (`C:\Users\code\realestate_ai`). This does not make buyer-to-agent recommendations a public or buyer-facing capability.

### Delivered

- The owner-only lead handover preview shows up to five deterministic agent-fit suggestions. It uses agent-declared service areas and area listings that pass Avasetu's freshness rules; BHK and budget reasons are shown only when supported by active listing data.
- Retired agents are excluded. If the evidence is absent or stale, no candidate is suggested; the owner can still select an agent manually.
- The model does not score, select, or hand off an agent. The existing BuyerMind brief remains an operator aid, and the owner still controls the pass.
- A successful pass writes `agent_recommendation_events`: fit-rule version, eligible candidates considered, evidence/reasons, selected agent, decision source, and area/project route rule. The event stores no phone or message text. If the audit write fails, the completed handoff is not reported as failed.
- Listing freshness is a scoring boundary: listings that require confirmation, have no freshness timestamp, or are hidden by freshness rules are surfaced as unknown/excluded evidence rather than counted as fresh fit.

### Verification

- Backend: `backend/tests/modules/test_lead_handover.py` — 17 passed.
- Studio: `studio/__tests__/app/pass-box.test.tsx` — 4 passed.
- `git diff --check` passed.
- These checks use local fixtures. No production database or live agent records were inspected.

### Next team actions

1. Run the Stage 0 interviews in the sections below with 10 recent Pune buyers and 10 active Pune agents; capture contrary evidence and do not lead with AI.
2. Conduct a privacy-minimized audit of a small, authorized sample of profiles and listings. Report population/freshness counts, not copied personal records.
3. Decide how agents opt in, pause, report availability/capacity, and refresh their coverage; decide how the buyer states preferred language.
4. Set retention and outcome-linkage rules for `agent_recommendation_events` before broadening the pilot.
5. Review operator overrides and candidate fit in the owner-only pilot. Define numeric thresholds before evaluating pilot outcomes.
6. Design buyer-facing choice and explicit consent only after these gates pass. Do not market the proposed flow as live before then.

Implementation references in the application repository: `backend/app/modules/inbox/service.py`, `backend/app/modules/listings/freshness.py`, `backend/tests/modules/test_lead_handover.py`, `studio/components/app/PassBox.tsx`, `studio/__tests__/app/pass-box.test.tsx`, and `docs/plan/agent-intelligence-pilot.md`.
