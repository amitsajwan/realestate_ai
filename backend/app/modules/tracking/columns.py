"""The columns of Studio's pipeline: the admin names, orders, hides and adds them, once for everyone (owner's team, 24 Dec 2026).

Each column counts as one of the seven stages (stages.ALL), and every report counts stages, never columns, so a "Loan in process"
column under Negotiating changes how the board looks and no number anywhere. A stage always keeps at least one column. A lead sits in
the column it was put in (`contacts.column`) while that column still stands for its stage, else in the first column of its stage.

`pipeline_columns` holds one document, `_id` "house": {columns: [{id, name, stage, hidden}], by, at}. Written only here.
"""
import re
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .schemas import Stage
from .stages import ALL

COLLECTION, HOUSE = "pipeline_columns", "house"
MAX = 16
NAMES = {"new": "New", "contacted": "Contacted", "site_visit": "Site visit", "negotiating": "Negotiating", "won": "Won", "lost": "Lost",
         "not_interested": "Not interested"}
DEFAULT = [{"id": s, "name": NAMES[s], "stage": s, "hidden": False} for s in ALL]


class Column(BaseModel):
    id: Optional[str] = Field(None, max_length=40, pattern=r"^[a-z0-9_]+$")   # none for a new column: it gets one from its name
    name: str = Field(..., max_length=24)
    stage: Stage
    hidden: bool = False

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Give every column a name")
        return v


class ColumnsIn(BaseModel):
    columns: List[Column] = Field(..., max_length=MAX)

    @model_validator(mode="after")
    def _whole(self):
        names = [c.name.lower() for c in self.columns]
        if len(set(names)) != len(names):
            raise ValueError("Two columns have the same name")
        if gone := [NAMES[s] for s in ALL if s not in {c.stage for c in self.columns}]:
            raise ValueError(f"Keep at least one column for {', '.join(gone)}. You can hide it instead.")
        return self


async def load(db) -> List[dict]:
    doc = await db.get_collection(COLLECTION).find_one({"_id": HOUSE})
    return (doc or {}).get("columns") or DEFAULT


async def save(db, body: ColumnsIn, by: str, now: datetime) -> List[dict]:
    taken = {c.id for c in body.columns if c.id}
    out = []
    for c in body.columns:
        cid = c.id
        if not cid or any(o["id"] == cid for o in out):
            base = re.sub(r"[^a-z0-9]+", "_", c.name.lower()).strip("_")[:30] or "column"
            cid, n = base, 2
            while cid in taken:
                cid, n = f"{base}_{n}", n + 1
            taken.add(cid)
        out.append({"id": cid, "name": c.name, "stage": c.stage, "hidden": c.hidden})
    await db.get_collection(COLLECTION).update_one({"_id": HOUSE}, {"$set": {"columns": out, "by": by, "at": now}}, upsert=True)
    return out


async def stage_of(db, column: str) -> Optional[str]:
    """The stage a column stands for; None when there is no such column (any more)."""
    return next((c["stage"] for c in await load(db) if c["id"] == column), None)
