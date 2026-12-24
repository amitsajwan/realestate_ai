"""The pipeline's columns (tracking/columns.py): set by the admin, each standing for one stage."""
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.modules.onboarding.seats import Seat
from app.modules.tracking import columns
from app.modules.tracking.columns import ColumnsIn
from app.modules.tracking.router import save_pipeline_columns
from app.modules.tracking.schemas import StageUpdate
from app.modules.tracking.service import TrackingError

from ..reverse_helpers import add_lead
from .helpers import make

pytestmark = pytest.mark.asyncio


def with_loan():
    return ColumnsIn(columns=[*columns.DEFAULT, {"name": " Loan  in process ", "stage": "negotiating"}])


async def test_the_seven_stages_until_the_admin_changes_them_then_theirs_with_ids_that_stay():
    _, db, clock = await make()
    assert [c["stage"] for c in await columns.load(db)] == ["new", "contacted", "site_visit", "negotiating", "won", "lost", "not_interested"]
    saved = await columns.save(db, with_loan(), "OWNER", clock())
    assert saved[-1] == {"id": "loan_in_process", "name": "Loan in process", "stage": "negotiating", "hidden": False}
    renamed = [{**c, "name": "Bank loan"} if c["id"] == "loan_in_process" else c for c in saved]
    assert (await columns.save(db, ColumnsIn(columns=renamed), "OWNER", clock()))[-1]["id"] == "loan_in_process"
    assert (await columns.load(db))[-1]["name"] == "Bank loan"


def test_every_stage_keeps_a_column_and_names_differ():
    with pytest.raises(ValidationError, match="Keep at least one column for Lost"):
        ColumnsIn(columns=[c for c in columns.DEFAULT if c["stage"] != "lost"])
    with pytest.raises(ValidationError, match="same name"):
        ColumnsIn(columns=[*columns.DEFAULT, {"name": "new", "stage": "contacted"}])


async def test_a_lead_moves_between_columns_of_one_stage_without_a_note_and_loses_the_column_with_the_stage():
    svc, db, clock = await make()
    await columns.save(db, with_loan(), "OWNER", clock())
    await add_lead(db, clock, "B1", stage="negotiating")
    assert (await svc.update_stage("A1", "B1", StageUpdate(column="loan_in_process")))["column"] == "loan_in_process"
    assert (await svc.update_stage("A1", "B1", StageUpdate(stage="contacted", note="Loan refused")))["column"] is None
    out = await svc.update_stage("A1", "B1", StageUpdate(stage="negotiating", column="loan_in_process", note="Another bank"))
    assert (out["stage"], out["column"]) == ("negotiating", "loan_in_process")
    with pytest.raises(TrackingError):   # the column stands for another stage
        await svc.update_stage("A1", "B1", StageUpdate(column="contacted"))


async def test_only_the_admin_sets_them():
    with pytest.raises(HTTPException) as e:
        await save_pipeline_columns(with_loan(), Seat(person="P", account="A1", role="presales"))
    assert e.value.status_code == 403
