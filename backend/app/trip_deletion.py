"""Deleting a trip and everything in it: the owner deleting one trip
(routers/trips.py delete_trip), or someone deleting their account
(routers/account.py), which deletes the trips they own alone.

The trip's mirrored photos live in blob storage, not the database. The
caller deletes them after it commits (photo_storage.delete_trip_photos).
"""

from __future__ import annotations

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from .models import (
    AvailabilityOverride,
    AvailabilityRule,
    Comment,
    Contest,
    Contributor,
    Pin,
    PinHeart,
    Plan,
    PlanItem,
    Split,
    SplitBranch,
    TravelItem,
    Traveler,
    Trip,
    TripDayPlace,
    TripInvite,
    TripRegion,
    Vote,
)


def delete_trip(db: Session, trip_id: int) -> None:
    """Delete a trip and everything in it, without committing. Spelled out
    table by table rather than left to ON DELETE CASCADE, so it doesn't
    depend on the database enforcing foreign keys (the tests' SQLite
    doesn't), and so the two circular references (a contest's winning plan,
    a plan's contest) are broken before either side goes."""
    pin_ids = select(Pin.id).where(Pin.trip_id == trip_id)
    plan_ids = select(Plan.id).where(Plan.trip_id == trip_id)
    contest_ids = select(Contest.id).where(Contest.trip_id == trip_id)
    split_ids = select(Split.id).where(Split.trip_id == trip_id)

    statements = [
        delete(Vote).where(Vote.contest_id.in_(contest_ids)),
        delete(Comment).where(or_(Comment.pin_id.in_(pin_ids), Comment.plan_id.in_(plan_ids), Comment.trip_id == trip_id)),
        delete(PlanItem).where(PlanItem.plan_id.in_(plan_ids)),
        delete(PinHeart).where(PinHeart.pin_id.in_(pin_ids)),
        delete(AvailabilityOverride).where(AvailabilityOverride.pin_id.in_(pin_ids)),
        delete(AvailabilityRule).where(AvailabilityRule.pin_id.in_(pin_ids)),
        update(Contest).where(Contest.trip_id == trip_id).values(winning_plan_id=None),
        update(Plan).where(Plan.trip_id == trip_id).values(contest_id=None),
        delete(Plan).where(Plan.trip_id == trip_id),
        delete(Contest).where(Contest.trip_id == trip_id),
        delete(SplitBranch).where(SplitBranch.split_id.in_(split_ids)),
        delete(Split).where(Split.trip_id == trip_id),
        delete(TripDayPlace).where(TripDayPlace.trip_id == trip_id),
        delete(TripRegion).where(TripRegion.trip_id == trip_id),
        delete(Pin).where(Pin.trip_id == trip_id),
        delete(TravelItem).where(TravelItem.trip_id == trip_id),
        update(Contributor).where(Contributor.trip_id == trip_id).values(joined_via_invite_id=None),
        delete(TripInvite).where(TripInvite.trip_id == trip_id),
        delete(Traveler).where(Traveler.trip_id == trip_id),
        delete(Contributor).where(Contributor.trip_id == trip_id),
        delete(Trip).where(Trip.id == trip_id),
    ]
    for statement in statements:
        db.execute(statement, execution_options={"synchronize_session": False})
