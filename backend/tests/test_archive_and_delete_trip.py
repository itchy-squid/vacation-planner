"""Archiving a trip for yourself, and deleting one for everyone — see
app/routers/trips.py and app/trip_deletion.py."""

import pytest

from app import photo_storage
from app.db import Base
from app.models import (
    Comment,
    Contributor,
    Pin,
    PinHeart,
    Traveler,
    Trip,
    TripDayPlace,
    TripInvite,
    TripRegion,
)

from conftest import as_user

MEI = as_user("mei@example.com")  # owns the fixture trip
JAE = as_user("jae@example.com")  # planner on it
RAE = as_user("rae@example.com")  # reader, added by the fixture below
SAM = as_user("sam@example.com")  # not on it


@pytest.fixture
def reader(trip, db):
    rae = Contributor(trip_id=trip.id, email="rae@example.com", display_name="Rae", initial="R", role="reader")
    db.add(rae)
    db.commit()
    return rae


@pytest.fixture
def deleted_photos(monkeypatch):
    calls = []
    monkeypatch.setattr(photo_storage, "delete_trip_photos", lambda trip_id: calls.append(trip_id))
    return calls


def _archived_at(client, trip_id, headers):
    """archived_at as that person's own trip list has it."""
    return next(t for t in client.get("/api/trips", headers=headers).json() if t["id"] == trip_id)["archived_at"]


# --- archiving ----------------------------------------------------------------


def test_a_trip_starts_out_unarchived(client, trip):
    assert _archived_at(client, trip.id, MEI) is None


def test_archiving_is_only_for_the_person_who_did_it(client, trip):
    res = client.put(f"/api/trips/{trip.id}/archive", headers=MEI)
    assert res.status_code == 200, res.text
    assert res.json()["archived_at"] is not None

    assert _archived_at(client, trip.id, MEI) is not None
    assert _archived_at(client, trip.id, JAE) is None


def test_restoring_brings_it_back(client, trip):
    client.put(f"/api/trips/{trip.id}/archive", headers=MEI)
    res = client.delete(f"/api/trips/{trip.id}/archive", headers=MEI)
    assert res.status_code == 200, res.text
    assert res.json()["archived_at"] is None
    assert _archived_at(client, trip.id, MEI) is None


def test_archiving_and_restoring_are_idempotent(client, trip):
    first = client.put(f"/api/trips/{trip.id}/archive", headers=MEI).json()["archived_at"]
    assert client.put(f"/api/trips/{trip.id}/archive", headers=MEI).json()["archived_at"] == first

    for _ in range(2):
        assert client.delete(f"/api/trips/{trip.id}/archive", headers=MEI).status_code == 200


def test_a_reader_can_archive(client, trip, reader):
    assert client.put(f"/api/trips/{trip.id}/archive", headers=RAE).status_code == 200


def test_an_archived_trip_still_works(client, trip):
    client.put(f"/api/trips/{trip.id}/archive", headers=MEI)
    assert client.get(f"/api/trips/{trip.id}/pins", headers=MEI).status_code == 200
    assert client.patch(f"/api/trips/{trip.id}", headers=MEI, json={"name": "Taiwan 2026"}).status_code == 200
    assert _archived_at(client, trip.id, MEI) is not None


def test_outsiders_cannot_archive_or_restore(client, trip):
    assert client.put(f"/api/trips/{trip.id}/archive", headers=SAM).status_code == 403
    assert client.delete(f"/api/trips/{trip.id}/archive", headers=SAM).status_code == 403


# --- deleting -----------------------------------------------------------------


def test_the_owner_deletes_the_trip_for_everyone(client, trip, deleted_photos):
    trip_id = trip.id
    assert client.delete(f"/api/trips/{trip_id}", headers=MEI).status_code == 204

    assert client.get("/api/trips", headers=MEI).json() == []
    assert client.get("/api/trips", headers=JAE).json() == []
    assert client.get(f"/api/trips/{trip_id}", headers=MEI).status_code == 404
    assert client.delete(f"/api/trips/{trip_id}", headers=MEI).status_code == 404
    assert deleted_photos == [trip_id]


def test_only_the_owner_can_delete(client, trip, reader, db, deleted_photos):
    for headers in (JAE, RAE, SAM):
        assert client.delete(f"/api/trips/{trip.id}", headers=headers).status_code == 403
    db.expire_all()
    assert db.get(Trip, trip.id) is not None
    assert deleted_photos == []


def test_deleting_leaves_no_rows_behind(client, trip, db, deleted_photos):
    """Checked across every table, so a model added later that belongs to a
    trip fails here until app/trip_deletion.py knows about it, provided
    this test gives it a row."""
    vase = trip.pins["vase"].id
    placed = trip.place(day=2, start=840, end=900, pin="tide", created_by="mei")
    trip.split(("mei",), ("jae",), day=3, start=600, end=720)
    trip.travelers["ana"].paid_by_id = trip.travelers["mei"].id
    db.add_all(
        [
            Comment(pin_id=vase, contributor_id=trip.mei.id, body="must see"),
            Comment(plan_id=placed.id, contributor_id=trip.jae.id, body="ok"),
            Comment(trip_id=trip.id, day=1, contributor_id=trip.jae.id, body="long day"),
            PinHeart(pin_id=vase, contributor_id=trip.jae.id),
            TripDayPlace(
                trip_id=trip.id, day=1, name="Xiaoliuqiu", name_key="xiaoliuqiu", kind="stay", position=0, pin_id=vase
            ),
            TripRegion(
                trip_id=trip.id, name="Xiaoliuqiu", name_key="xiaoliuqiu", lat=22, lng=120, south=21, west=119, north=23, east=121
            ),
            TripInvite(trip_id=trip.id, token="t", role="reader", traveler_id=trip.travelers["lin"].id),
        ]
    )
    db.commit()
    contest = client.post(
        f"/api/trips/{trip.id}/contests",
        headers=JAE,
        json={"start_min": 840, "end_min": 900, "items": [{"pin_id": trip.pins["ice"].id}]},
    )
    assert contest.status_code == 201, contest.text
    trip.vote(contest.json()["id"], contest.json()["plans"][0]["id"], "mei")

    assert client.delete(f"/api/trips/{trip.id}", headers=MEI).status_code == 204

    db.expire_all()
    left = {table.name: db.query(table).count() for table in Base.metadata.sorted_tables}
    assert {name: count for name, count in left.items() if count} == {}


def test_deleting_leaves_other_trips_alone(client, trip, db, deleted_photos):
    other = client.post("/api/trips", headers=MEI, json={"name": "Lisbon"}).json()
    pin = Pin(trip_id=other["id"], title="Tram 28", place="Lisbon", region="", duration_minutes=60, cost_cents=0)
    db.add(pin)
    db.commit()

    assert client.delete(f"/api/trips/{trip.id}", headers=MEI).status_code == 204

    db.expire_all()
    assert [t["id"] for t in client.get("/api/trips", headers=MEI).json()] == [other["id"]]
    assert db.query(Pin).count() == 1
    assert db.query(Traveler).count() == 1


def test_an_archived_trip_can_be_deleted(client, trip, deleted_photos):
    client.put(f"/api/trips/{trip.id}/archive", headers=MEI)
    assert client.delete(f"/api/trips/{trip.id}", headers=MEI).status_code == 204
