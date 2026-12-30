from datetime import datetime, timezone
from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from app.platform.text import normalize_phone

from . import outcomes, stages, visitresult
from .origin import clip
from .requirement import Financing, Timeline, UnitKind

EventType = Literal["page_view", "listing_view", "share", "call_click", "whatsapp_click", "chat_open",
                    "satellite_open", "streetview_open",   # a tap on Google's satellite or Street View (satellite-view.md)
                    # the project page's own buttons since 17 Dec 2026 (StickyJoinBar, AskPrompt); service.STORED_AS says how
                    # each is kept
                    "whatsapp_price_sheet", "site_visit"]
Stage = Literal["new", "contacted", "site_visit", "negotiating", "won", "lost", "not_interested"]   # stages.ALL, for the API's schema


class TrackedTouch(BaseModel):
    agent_slug: str = Field(..., min_length=2, max_length=60)
    anon_id: str = Field(..., min_length=8, max_length=64)  # random id kept in the visitor's browser
    listing_id: Optional[str] = None
    source: Optional[str] = Field(None, max_length=40)  # whatsapp, instagram, facebook, direct, ...
    utm: Dict[str, str] = Field(default_factory=dict)
    path: Optional[str] = None      # the page this happened on, e.g. /agent/avasetu
    landing: Optional[str] = None   # the first page of this visit
    referrer: Optional[str] = None  # the outside site that sent the visitor (document.referrer), first page of the visit

    @field_validator("path", "landing", "referrer")
    @classmethod
    def _clip(cls, v: Optional[str]) -> Optional[str]:
        return clip(v)


VIEW_ID = r"^[A-Za-z0-9]{8,40}$"
LINK_LEN = 80  # the words of a tapped link, as the visitor saw them


Via = Literal["link", "back", "new_tab", "reload"]


class EventIn(TrackedTouch):
    type: EventType
    view_id: Optional[str] = Field(None, pattern=VIEW_ID)  # one page view, made in the browser; its "still reading" pings name it
    staff: bool = False  # the browser is signed in to Studio: the agent's own visit, left out of the visitor counts
    # how a page view was reached inside the site, so Studio can tell the visit step by step: the page before it in this tab
    # (or the page that opened this tab), how they moved (tapped a link, went back, a new tab, a reload) and the tapped link's words
    prev: Optional[str] = None
    via: Optional[Via] = None
    link: Optional[str] = None

    @field_validator("prev")
    @classmethod
    def _clip_prev(cls, v: Optional[str]) -> Optional[str]:
        return clip(v)

    @field_validator("link")
    @classmethod
    def _clip_link(cls, v: Optional[str]) -> Optional[str]:
        v = " ".join((v or "").split())
        return v[:LINK_LEN] or None


class PingIn(BaseModel):
    """'Still reading': the seconds the visitor has had this page visible so far (docs/plan/site-live-presence.md D1)."""
    agent_slug: str = Field(..., min_length=2, max_length=60)
    anon_id: str = Field(..., min_length=8, max_length=64)
    view_id: str = Field(..., pattern=VIEW_ID)
    seconds: int = Field(..., ge=0, le=86400)


class InquiryIn(TrackedTouch):
    # a call-back request asks only the number (the site's "Call me back" button): its name may be empty; every other form needs one
    name: str = Field("", max_length=100)
    callback: bool = False
    phone: str
    message: Optional[str] = Field(None, max_length=1000)
    callback_time: Optional[str] = Field(None, max_length=100)
    # the register slug of the project they express interest in (tracking/eoi.py): the form's "Express interest" choice
    interest_in: Optional[str] = Field(None, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")
    website: Optional[str] = None  # honeypot: hidden input, real visitors leave it empty
    channel: Literal["form", "chat"] = "form"  # how they reached us: the website chat sets "chat"
    consent: bool = False  # DPDP: explicit consent to be contacted about this enquiry
    # optional buyer requirement (all-or-nothing is NOT required; parsed from `message` when left out)
    unit_kind: Optional[UnitKind] = None
    bhk: Optional[float] = Field(None, ge=0.5, le=10)
    budget_min_inr: Optional[int] = Field(None, ge=0)
    budget_max_inr: Optional[int] = Field(None, ge=0)
    timeline: Optional[Timeline] = None
    financing: Optional[Financing] = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)

    @model_validator(mode="after")
    def _name_unless_callback(self):
        self.name = self.name.strip()
        if not self.callback and len(self.name) < 2:
            raise ValueError("name must have at least 2 characters")
        return self

    @model_validator(mode="after")
    def _budget_order(self):
        lo, hi = self.budget_min_inr, self.budget_max_inr
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("budget_min_inr must be <= budget_max_inr")
        return self


LostReason = Literal["price", "bought_elsewhere", "not_responding", "changed_mind", "wrong_number", "not_interested", "other"]


class OutcomeIn(BaseModel):
    deal_price_inr: Optional[int] = Field(None, gt=0)   # won only
    listing_id: Optional[str] = Field(None, max_length=64)  # won only
    lost_reason: Optional[LostReason] = None             # why there is no deal: lost and not_interested (outcomes.REASONS)


class VisitIn(BaseModel):
    """How the site visit went (visitresult.py)."""
    result: Literal["liked", "thinking", "not_for_me", "missed"]
    stopping: Optional[Literal["price", "location", "size", "possession", "loan", "family", "comparing", "other"]] = None


class StageUpdate(BaseModel):
    stage: Optional[Stage] = None
    outcome: Optional[OutcomeIn] = None
    note: Optional[str] = Field(None, max_length=500)
    follow_up_at: Optional[datetime] = None
    # the person's own reminder: Studio alerts whoever works the lead at this time (inbox/reminders.py). Sent as null it is taken
    # off; left out it stays as it is, so readers ask `model_fields_set`. Past times are refused by the service, which has the clock
    reminder_at: Optional[datetime] = None
    call: Optional[Literal["answered", "no_answer"]] = None   # a person logged a call on the lead
    # what the deal is expected to be worth, typed by the agent on the pipeline board; 0 takes it off (pipeline.py)
    deal_value_inr: Optional[int] = Field(None, ge=0, le=10_000_000_000)
    column: Optional[str] = Field(None, max_length=40)   # the pipeline column it is put in (columns.py); alone, a move within its stage
    visit_at: Optional[datetime] = None                  # when the site visit is
    visit: Optional[VisitIn] = None                      # how it went
    bot: Optional[Literal["on"]] = None                  # let the bot answer this buyer again (botoff.py)

    @field_validator("follow_up_at", "reminder_at", "visit_at")
    @classmethod
    def _naive_utc(cls, v):
        try:
            return v.astimezone(timezone.utc).replace(tzinfo=None) if v and v.tzinfo else v
        except OverflowError:   # year 1 or 9999 at the edge of a time zone
            raise ValueError("Pick a real date and time")

    @model_validator(mode="after")
    def _outcome_matches_stage(self):
        o = self.outcome
        if o is None:
            return self
        if self.stage not in stages.CLOSED:
            raise ValueError("outcome is only accepted with stage won, lost or not_interested")
        if o.lost_reason is not None and o.lost_reason not in outcomes.REASONS.get(self.stage, ()):
            raise ValueError(f"lost_reason {o.lost_reason} is not for stage {self.stage}")
        if self.stage != "won" and (o.deal_price_inr is not None or o.listing_id is not None):
            raise ValueError("deal_price_inr and listing_id are only for stage won")
        return self

    @model_validator(mode="after")
    def _note_with_change(self):
        # a status change or a logged call says what happened, in a person's words (owner, 5 Dec 2026: a "No answer" tapped by
        # mistake read as "Person called" and "Contacted" on a buyer nobody had called). The closed stages are the exception: their
        # sheet is the deliberate step, and the note is written from the outcome when none is given (service.update_stage).
        if (self.call is not None or (self.stage is not None and self.stage not in stages.CLOSED)) and not (self.note or "").strip():
            raise ValueError("Write a short note saying what happened")
        return self

    @model_validator(mode="after")
    def _something(self):
        given = (self.stage, self.note or None, self.follow_up_at, self.call, self.deal_value_inr, self.column, self.visit_at, self.visit, self.bot)
        if all(v is None for v in given) and "reminder_at" not in self.model_fields_set:
            raise ValueError("Provide stage, column, note, follow_up_at, reminder_at, call, deal_value_inr, visit_at, visit or bot")
        return self


# Where a buyer an agent adds by hand came from (the website, chats and Meta bring their own source).
HandSource = Literal["walk_in", "phone_call", "referral", "old_client", "site_board", "other"]


class HandLeadIn(BaseModel):
    """A buyer the agent met outside the website: a walk-in at the office or site, a call to their own phone, a referral. Studio's
    Add buyer form (docs/plan/studio-crm.md step 1). The agent confirms the buyer agreed to be contacted (DPDP), as the website
    form asks the buyer."""
    name: str = Field(..., max_length=100)
    phone: str
    source: HandSource = "walk_in"
    note: Optional[str] = Field(None, max_length=500)
    consent: bool = False
    unit_kind: Optional[UnitKind] = None
    bhk: Optional[float] = Field(None, ge=0.5, le=10)
    budget_min_inr: Optional[int] = Field(None, ge=0)
    budget_max_inr: Optional[int] = Field(None, ge=0)
    timeline: Optional[Timeline] = None
    financing: Optional[Financing] = None
    locality: Optional[str] = Field(None, max_length=60)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)

    @model_validator(mode="after")
    def _checks(self):
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise ValueError("name must have at least 2 characters")
        if not self.consent:
            raise ValueError("Tick that the buyer agreed to be contacted")
        lo, hi = self.budget_min_inr, self.budget_max_inr
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("budget_min_inr must be <= budget_max_inr")
        self.locality = (self.locality or "").strip() or None
        return self


class LeadEdit(BaseModel):
    """Studio's Edit buyer: what the agent corrects or learns. Only the fields sent change; a requirement field sent as null is
    cleared. What the agent types is stated, so it beats anything read from a message (requirement.merge)."""
    name: Optional[str] = Field(None, max_length=100)
    phone: Optional[str] = None
    other_phones: Optional[list[str]] = Field(None, max_length=5)
    unit_kind: Optional[UnitKind] = None
    bhk: Optional[float] = Field(None, ge=0.5, le=10)
    budget_min_inr: Optional[int] = Field(None, ge=0)
    budget_max_inr: Optional[int] = Field(None, ge=0)
    timeline: Optional[Timeline] = None
    financing: Optional[Financing] = None
    localities: Optional[list[str]] = Field(None, max_length=5)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        return normalize_phone(v) if v is not None else v

    @field_validator("other_phones")
    @classmethod
    def _phones(cls, v):
        return list(dict.fromkeys(normalize_phone(p) for p in v if (p or "").strip())) if v is not None else v

    @model_validator(mode="after")
    def _checks(self):
        if self.name is not None:
            self.name = " ".join(self.name.split())
            if len(self.name) < 2:
                raise ValueError("name must have at least 2 characters")
        if self.localities is not None:
            self.localities = [x.strip()[:60] for x in self.localities if x and x.strip()]
        lo, hi = self.budget_min_inr, self.budget_max_inr
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("budget_min_inr must be <= budget_max_inr")
        return self


class MergeIn(BaseModel):
    """The lead to fold into the one in the path (tracking.merging)."""
    other_id: str = Field(..., min_length=1, max_length=64)


class ImportRow(BaseModel):
    """One buyer from the list an agent pastes or uploads (Studio's Import buyers). Kept loose: a bad number or a missing name is
    reported on its row in the preview, not refused for the whole list."""
    name: str = Field("", max_length=200)
    phone: str = Field("", max_length=40)
    note: Optional[str] = Field(None, max_length=500)
    locality: Optional[str] = Field(None, max_length=60)
    bhk: Optional[float] = Field(None, ge=0.5, le=10)
    budget_max_inr: Optional[int] = Field(None, ge=0)


IMPORT_MAX = 500


class ImportIn(BaseModel):
    """An agent's existing buyers, all from one source and at one stage. `save` false is the preview: nothing is written. The agent
    confirms once that every buyer on the list agreed to hear from them (DPDP), as Add buyer asks for one."""
    rows: list[ImportRow] = Field(..., min_length=1, max_length=IMPORT_MAX)
    source: HandSource = "old_client"
    stage: Literal["new", "contacted"] = "contacted"
    consent: bool = False
    save: bool = False

    @model_validator(mode="after")
    def _consent(self):
        if self.save and not self.consent:
            raise ValueError("Tick that these buyers agreed to hear from you")
        return self


class DraftIn(BaseModel):
    language: Literal["en", "hi", "mr"] = "en"
