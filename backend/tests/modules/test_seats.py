"""Which chair a request sits in (onboarding/seats.py, docs/plan/agent-teams.md)."""
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.onboarding import roles, seats
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 22, 9, 0)


def person(uid, role=None):
    return SimpleNamespace(id=uid, studio_role=role, is_superuser=False)


async def add(db, team, uid, active=True):
    await db.get_collection(seats.MEMBERS).insert_one({"_id": seats.member_id(team, uid), "team_id": team, "user_id": uid,
                                                       "role": "sales", "active": active, "added_at": NOW})


@pytest.fixture(autouse=True)
def house():
    before = dict(roles._hooks)
    roles.configure(owner_ids=lambda: ("owner",), house_id=lambda: "owner")
    yield
    roles._hooks.update(before)


@pytest.mark.asyncio
async def test_an_agent_with_no_team_sits_at_their_own_desk():
    s = await seats.resolve(FakeDb(), person("a1"))
    assert (s.account, s.role, s.only, s.runs_team) == ("a1", "agent", None, True)


@pytest.mark.asyncio
async def test_a_sales_person_sits_in_the_agents_team_and_sees_only_their_own_leads():
    db = FakeDb()
    await add(db, "a1", "s1")
    s = await seats.resolve(db, person("s1"))
    assert (s.person, s.account, s.role, s.only) == ("s1", "a1", "sales", "s1")
    assert not s.runs_team and not s.can("see_numbers") and not s.can("listings")


@pytest.mark.asyncio
async def test_root_presales_can_also_be_an_agents_sales_person():
    db = FakeDb()
    await add(db, "a1", "p1")
    p = person("p1", "presales")
    root, sales = await seats.resolve(db, p), await seats.resolve(db, p, "a1")
    assert (root.account, root.role, root.only) == ("owner", "presales", None)
    assert (sales.account, sales.role, sales.only) == ("a1", "sales", "p1")
    assert root.can("see_numbers") and not sales.can("see_numbers")


@pytest.mark.asyncio
@pytest.mark.parametrize("active", [None, False])
async def test_a_team_they_are_not_in_is_refused_and_not_swapped_for_another(active):
    db = FakeDb()
    await add(db, "a2", "s1")
    if active is False:
        await add(db, "a1", "s1", active=False)
    with pytest.raises(HTTPException) as e:
        await seats.resolve(db, person("s1"), "a1")
    assert e.value.status_code == 403


@pytest.mark.asyncio
async def test_a_removed_sales_person_does_not_become_an_agent():
    db = FakeDb()
    await add(db, "a1", "s1", active=False)
    for wanted in (None, "own"):
        with pytest.raises(HTTPException):
            await seats.resolve(db, person("s1"), wanted)


@pytest.mark.asyncio
async def test_a_route_for_the_whole_account_refuses_a_sales_chair():
    with pytest.raises(HTTPException):
        await seats.whole_desk(seats.Seat("s1", "a1", "sales", only="s1", team="a1"))
    own = seats.Seat("a1", "a1", "agent")
    assert await seats.whole_desk(own) is own
