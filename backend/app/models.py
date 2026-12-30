"""SQLAlchemy models for the vacation planner.

This schema is deliberately more normalized than the design prototype's flat
in-memory state (see the design handoff README "State management") because
it needs to support real multi-user data: candidate sets are rows a group
can create at will (not just fixed keys "A"/"B"), votes are per-contributor
records, and availability is derived from a rule plus explicit overrides.

Every id is a plain autoincrementing integer, not a UUID — the app builds
shareable URLs straight out of these ids (see the frontend's
state/PlannerContext.jsx and App.jsx), and short integers keep those links
readable. Nothing here is exposed in a way that depends on ids being
unguessable, so there's no security tradeoff in dropping UUIDs.

Scheduling model (Plan/PlanItem/Contest/Vote/TravelItem — see
docs/features/scheduling-feature-spec.md) replaces an earlier
Block/CandidateSet design: instead of pre-carved fixed-length "blocks" on a
day with pre-seeded candidate groupings, contributors place pins and
TravelItems directly onto a start_min/end_min range; a conflict is
resolved by proposing competing Plans against each other (a Contest) rather
than always having exactly two pre-existing options.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    region_line: Mapped[str] = mapped_column(String(300), default="")
    # When the trip is. Everything on its calendar is stored by day of the
    # trip, not by date (TripDayPlace.day, Plan.start_min, ...), so these
    # only say which real dates those days fall on. A trip whose dates
    # aren't known yet has neither, and `length_days` says how many days
    # to plan instead ("about 5 days"), with `rough_month` (1-12) as an
    # optional "sometime in March". See app/tripdays.py.
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    length_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rough_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # There is no traveller count any more: the people going are the
    # Traveler rows below, and how many there are is simply how many are
    # listed (see Traveler).
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    contributors: Mapped[list["Contributor"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    pins: Mapped[list["Pin"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    travel_items: Mapped[list["TravelItem"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    plans: Mapped[list["Plan"]] = relationship(back_populates="trip", cascade="all, delete-orphan", foreign_keys="Plan.trip_id")
    contests: Mapped[list["Contest"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    invites: Mapped[list["TripInvite"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    splits: Mapped[list["Split"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    travelers: Mapped[list["Traveler"]] = relationship(
        back_populates="trip", cascade="all, delete-orphan", order_by="Traveler.position, Traveler.id"
    )
    regions: Mapped[list["TripRegion"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    day_places: Mapped[list["TripDayPlace"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    day_comments: Mapped[list["Comment"]] = relationship(back_populates="trip", cascade="all, delete-orphan")


class Contributor(Base):
    """A trip member. `email` is matched against the Easy Auth principal at
    request time (see app/auth.py); there is no password/credential stored
    here.

    `role` is owner | planner | companion | reader, and it is the whole of what a
    member may do on this trip: app/permissions.py maps each role to a
    fixed set of scopes. A trip has exactly one owner, who is the person
    that created it."""

    __tablename__ = "contributors"
    __table_args__ = (
        UniqueConstraint("trip_id", "email", name="uq_contributor_trip_email"),
        CheckConstraint("role IN ('owner', 'planner', 'companion', 'reader')", name="ck_contributor_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    display_name: Mapped[str] = mapped_column(String(120))
    initial: Mapped[str] = mapped_column(String(4))
    tint: Mapped[str] = mapped_column(String(32), default="var(--who-1)")
    role: Mapped[str] = mapped_column(String(16), default="planner")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # The link this person joined through, if any — what the owner's
    # "N joined" count on each invite link reads. Nulled, not cascaded, when
    # a link row is ever removed; revoking a link only stamps revoked_at.
    joined_via_invite_id: Mapped[int | None] = mapped_column(
        ForeignKey("trip_invites.id", ondelete="SET NULL", use_alter=True), nullable=True
    )

    # When this person archived the trip, or None. Theirs alone: it moves
    # the trip to the Archived list on their own Trips screen and changes
    # nothing for anyone else, or about what they can do on it.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped[Trip] = relationship(back_populates="contributors")

    def __init__(self, *, is_owner: bool | None = None, **kwargs):
        # Accepts the old is_owner flag so fixtures and seed code can keep
        # saying is_owner=True; role wins when both are given.
        if is_owner is not None and "role" not in kwargs:
            kwargs["role"] = "owner" if is_owner else "planner"
        super().__init__(**kwargs)

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


class TripRegion(Base):
    """Where one of the trip's regions is on the map.

    Regions are the free-text `Pin.region` names ("Cozumel"). A pin with
    no exact spot of its own is shown in its region on the Map tab, so the
    region needs a place: the frontend looks the name up on Google the
    first time the trip uses it (frontend lib/regions.js) and stores the
    result here, once per trip, rather than on every page view.

    `name_key` is the lowercased, trimmed name, which is what pins are
    matched on, so "cozumel" and "Cozumel" are the same region."""

    __tablename__ = "trip_regions"
    __table_args__ = (UniqueConstraint("trip_id", "name_key", name="uq_trip_region_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120))
    # The centre, and the area Google gave for the name (its viewport).
    lat: Mapped[float] = mapped_column()
    lng: Mapped[float] = mapped_column()
    south: Mapped[float] = mapped_column()
    west: Mapped[float] = mapped_column()
    north: Mapped[float] = mapped_column()
    east: Mapped[float] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    trip: Mapped[Trip] = relationship(back_populates="regions")


class TripDayPlace(Base):
    """One place the group is in on one day of the trip ("Where we'll be").

    A day has at most one place it's staying in (where the group sleeps
    that night) and any number of day trips (there and back the same day,
    in the order they're gone to). Places are region names, the same
    free-text names pins use, matched on `name_key` whatever the case.

    Days are stored by day of the trip (1 is the first day), like plans,
    so a trip can be planned before it has dates. When the dates move,
    the person moving them chooses whether these move too
    (app/tripdays.py); a day that ends up outside the trip is kept but
    not shown.

    `position` 0 is the stay and 1.. are the day trips in order, which is
    what lets the database hold "one stay per day" (the unique position per
    day plus the check below) without a partial index."""

    __tablename__ = "trip_day_places"
    __table_args__ = (
        UniqueConstraint("trip_id", "day", "position", name="uq_trip_day_place_position"),
        UniqueConstraint("trip_id", "day", "name_key", name="uq_trip_day_place_name"),
        CheckConstraint("kind IN ('stay', 'visit')", name="ck_trip_day_place_kind"),
        CheckConstraint("(kind = 'stay') = (position = 0)", name="ck_trip_day_place_stay_first"),
        CheckConstraint("pin_id IS NULL OR kind = 'stay'", name="ck_trip_day_place_lodging_on_stay"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    day: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(8))
    position: Mapped[int] = mapped_column(Integer)
    # The idea the group is staying at that night — the hotel — on the
    # stay row only. It's where a trip planned from the map starts and
    # ends (frontend lib/tripPlan.js), so it has to be an exact spot, not
    # just the town the stay names. Deleting the idea clears it
    # (routers/pins.py delete_pin; SET NULL is the backstop).
    pin_id: Mapped[int | None] = mapped_column(ForeignKey("pins.id", ondelete="SET NULL"), nullable=True)

    trip: Mapped[Trip] = relationship(back_populates="day_places")


class Traveler(Base):
    """Someone going on the trip — which is a different question from
    who is on the app. Mei's nine-year-old and her mother are going and
    will never sign in; Priya is helping plan and isn't going. Members
    (Contributor) are who can see and change the trip; travelers are who
    the plan is for and who the costs are split between.

    - `contributor_id` links a traveler to the member who is them, when
      there is one. At most one traveler per member.
    - `paid_by_id` is the traveler who pays this one's costs, None for
      someone who pays their own. One level only: a traveler paid for by
      someone else can't pay for others (routers/travelers.py enforces it),
      so "what I'm paying" is always me plus the people pointing at me.

    SplitBranch.traveler_ids holds traveler ids."""

    __tablename__ = "travelers"
    __table_args__ = (UniqueConstraint("trip_id", "contributor_id", name="uq_traveler_trip_contributor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    initial: Mapped[str] = mapped_column(String(4))
    tint: Mapped[str] = mapped_column(String(32), default="var(--who-1)")
    contributor_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id", ondelete="SET NULL"), nullable=True)
    paid_by_id: Mapped[int | None] = mapped_column(ForeignKey("travelers.id", ondelete="SET NULL"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    trip: Mapped[Trip] = relationship(back_populates="travelers")
    contributor: Mapped["Contributor | None"] = relationship()


class TripInvite(Base):
    """A shareable join link for one trip, or a direct invite to one
    person (`invitee_email`). Anyone signed in who opens a link can
    add the trip to their list with `role`. One live link per role is
    reused (routers/sharing.py); a link works until the owner revokes it,
    which stamps revoked_at and leaves already-joined members alone."""

    __tablename__ = "trip_invites"
    __table_args__ = (CheckConstraint("role IN ('planner', 'companion', 'reader')", name="ck_trip_invite_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # A link made for one listed traveler ("Invite Grandma Hua"): whoever
    # accepts it becomes that traveler rather than a new one. Not one of
    # the per-role links — each is its own row, and it stops working once
    # the traveler is claimed.
    traveler_id: Mapped[int | None] = mapped_column(ForeignKey("travelers.id", ondelete="CASCADE"), nullable=True)
    # An invite sent to one person the owner has planned with before
    # (routers/people.py), rather than a link to pass around. It shows up
    # on that person's Trips screen and only they can accept or decline
    # it. Single use: accepting or declining stamps revoked_at. Not one of
    # the per-role links either.
    invitee_email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    invitee_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # A direct invite that swaps its invitee in for a traveler who was
    # listed before the invite ("Jonah", "Traveler 5"), rather than one
    # listed for it. Declining leaves that traveler on the roster, since
    # they were going before anyone was invited.
    keeps_traveler: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    trip: Mapped[Trip] = relationship(back_populates="invites")


class Pin(Base):
    __tablename__ = "pins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    place: Mapped[str] = mapped_column(String(200))
    region: Mapped[str] = mapped_column(String(120))

    # Where the pin is. Set when it's added by searching for a place
    # (frontend pages/NewPin.jsx); null for pins added from a link or by
    # name. Always both or neither (schemas.py _check_location).
    lat: Mapped[float | None] = mapped_column(nullable=True)
    lng: Mapped[float | None] = mapped_column(nullable=True)
    # The Google place it was added from, or None. Place IDs are the one
    # piece of Places data Google lets an app keep indefinitely, so this is
    # what spots the same place being added twice, and what a later refresh
    # of lat/lng would go by (Google limits how long those may be cached).
    google_place_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Someone answered "None of these" (or "Not it") for this idea in the
    # Map tab's "On Google Maps?" review (frontend pages/LinkReview.jsx), so
    # the review leaves it out from then on. It can still be found on
    # Google Maps from the idea itself.
    google_review_dismissed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    # "activity" (something to do: it takes time on the Plan tab) or
    # "stay" (somewhere to sleep). A stay is never put on the calendar, so
    # it never uses up a day's hours; it's picked as where the group is
    # staying in "Where we'll be" instead (TripDayPlace.pin_id).
    # Or "expense": a cost that isn't a place at all — a park ticket, a
    # rental car, parking. It's added and kept in Expenses, never on the
    # Ideas board, the map or the calendar, and a pin never turns into or
    # out of one (routers/pins.py). Its days are cost_start_day/
    # cost_end_day, as for anything else paid by the day.
    kind: Mapped[str] = mapped_column(String(16), default="activity", server_default="activity")
    # What an expense is, for its label and icon: "rental", "pass" or
    # "other". None on anything that isn't an expense.
    expense_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # Who an expense is for: traveler ids, or None for everyone on the
    # trip (a ticket only some of the group are buying). Only expenses
    # have it; anyone no longer on the roster just stops counting.
    traveler_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    # The ideas a pass gets its holders into (a 5-day ticket covers the
    # Universal parks): on a covered idea's plan, its holders don't pay
    # its own price, on the pass's days if it has them. See app/derive.py
    # pass_holders. Only a pass (expense_type "pass") has it.
    covers_pin_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    # The whole cost of visiting this pin, for everyone it's shared
    # between — never a per-person price. Per-head is a display division
    # (cost_cents / headcount), so rounding can never accumulate into a
    # wrong trip total; see docs/features/proposals-and-expenses-feature-
    # spec.md decision 3.
    cost_cents: Mapped[int] = mapped_column(Integer, default=0)
    # What cost_cents means: "per_head" is what one person pays (the
    # default for anything new), "group" is one price for everyone sharing
    # it, like a van or a villa. Items from before per-person prices are
    # "group", so their totals didn't move. See app/derive.py item_money.
    cost_basis: Mapped[str] = mapped_column(String(16), default="per_head")
    # How often cost_cents is paid: "once", or "day" — a price per 24
    # hours, so having it from the first day to the last of n days costs
    # (n - 1) days (a hotel's nights, a rental car's days). See
    # frontend/src/lib/dailyCosts.js, which counts the days.
    cost_per: Mapped[str] = mapped_column(String(8), default="once", server_default="once")
    # The first and last day of something paid by the day that isn't a
    # stay (a rental car: picked up, dropped off). Both or neither. A
    # stay's days come from "Where we'll be" instead — the nights it's
    # picked as where the group is staying (TripDayPlace.pin_id).
    # Days of the trip (1 is the first), like TripDayPlace.day.
    cost_start_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_end_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)

    # The pin's photo, picked in the frontend's PhotoPicker: an image link,
    # mirrored into blob storage (routers/pins.py), and the page it came
    # from. Null means no photo, or a Google one (photo_google_index).
    photo_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    photo_source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # Set instead of photo_url when the photo is one of the pin's Google
    # place's own photos: which one, by its position in what Google returns
    # for google_place_id. Google's terms don't allow copying those photos
    # (or keeping their names), so the frontend looks the image up fresh
    # each time it's shown (components/photos/usePinPhoto.js). Cleared when
    # the place changes or another photo is picked (routers/pins.py).
    photo_google_index: Mapped[int | None] = mapped_column(Integer, nullable=True)

    added_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id"), nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    trip: Mapped[Trip] = relationship(back_populates="pins")
    added_by: Mapped[Contributor | None] = relationship()
    availability_rule: Mapped["AvailabilityRule | None"] = relationship(back_populates="pin", uselist=False, cascade="all, delete-orphan")
    availability_overrides: Mapped[list["AvailabilityOverride"]] = relationship(back_populates="pin", cascade="all, delete-orphan")
    # Loaded with the pin (selectin), since every pin response carries who
    # hearted it — the board's count and the place/propose sort read it.
    hearts: Mapped[list["PinHeart"]] = relationship(
        back_populates="pin", cascade="all, delete-orphan", lazy="selectin", order_by="PinHeart.created_at"
    )

    @property
    def hearted_by(self) -> list[int]:
        """Contributor ids, earliest heart first."""
        return [heart.contributor_id for heart in self.hearts]


class PinHeart(Base):
    """One person saying "I'd like to do this" about an idea on the board.
    A toggle, at most one per person per pin. The count is how popular the
    idea is, which is what "Most hearted" sorts by when placing a pin or
    pulling one into a proposal. Unlike a Vote it decides nothing: it's a
    signal for whoever does the planning, so anyone who may vote may heart.
    Goes with its person when they leave the trip or become a reader, the
    same as their votes (routers/sharing.py)."""

    __tablename__ = "pin_hearts"
    __table_args__ = (UniqueConstraint("pin_id", "contributor_id", name="uq_pin_heart_pin_contributor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pin_id: Mapped[int] = mapped_column(ForeignKey("pins.id", ondelete="CASCADE"))
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    pin: Mapped[Pin] = relationship(back_populates="hearts")


class AvailabilityRule(Base):
    """At most one base rule per pin. `days`/`bands` are the trip-day
    numbers and AM/PM/EVE bands the pin is available in; `reasons` are shown
    to the group alongside the hatched cells (never assert a restriction
    without explaining it — design_system readme "Content fundamentals")."""

    __tablename__ = "availability_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pin_id: Mapped[int] = mapped_column(ForeignKey("pins.id", ondelete="CASCADE"), unique=True)
    days: Mapped[list[int]] = mapped_column(JSON, default=list)
    bands: Mapped[list[str]] = mapped_column(JSON, default=list)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)

    pin: Mapped[Pin] = relationship(back_populates="availability_rule")


class AvailabilityOverride(Base):
    __tablename__ = "availability_overrides"
    __table_args__ = (UniqueConstraint("pin_id", "day", "band", name="uq_override_pin_day_band"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pin_id: Mapped[int] = mapped_column(ForeignKey("pins.id", ondelete="CASCADE"))
    day: Mapped[int] = mapped_column(Integer)
    band: Mapped[str] = mapped_column(String(8))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    pin: Mapped[Pin] = relationship(back_populates="availability_overrides")


class TravelItem(Base):
    """A logistics leg — a journey, a lodging stay, or anything else on the
    schedule that isn't a Pin (a place to visit). Not tied to any
    particular day until it's placed into a Plan; `kind` is a free string
    (not a DB enum) since the spec's own set of suggested values
    ("travel"/"lodging"/"other") is a UI affordance, not a hard constraint
    — see schemas.py TravelItemKind for where that set is validated, and
    for why the old flight/train/drive split collapsed into "travel"."""

    __tablename__ = "travel_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="other")
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    cost_cents: Mapped[int] = mapped_column(Integer, default=0)
    cost_basis: Mapped[str] = mapped_column(String(16), default="per_head")  # as Pin.cost_basis
    notes: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    # How a travel item goes (car/bus/train/walk/flight — schemas.py
    # TravelMode): a ride planned from the Map tab's trip builder, or one
    # added from the day's Travel form. NULL for "Other" and for custom
    # events. Only a "travel" item has one; `distance_meters` is
    # the route's length as Google measured it, kept so a ride can say how
    # far it goes without asking Google again.
    mode: Mapped[str | None] = mapped_column(String(8), nullable=True)
    distance_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Where a travel item leaves from and goes to, as typed. Empty when
    # nobody said; only a "travel" item has them.
    from_label: Mapped[str] = mapped_column(String(200), default="", server_default="")
    to_label: Mapped[str] = mapped_column(String(200), default="", server_default="")
    added_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id"), nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    trip: Mapped[Trip] = relationship(back_populates="travel_items")
    added_by: Mapped[Contributor | None] = relationship()


class PlanStatus(str, enum.Enum):
    # Author-visible only, and deliberately *not* occupying: a private
    # draft never blocks anyone else's placement, never appears on another
    # contributor's calendar, and never reaches the trip's event channel.
    # See docs/features/proposals-and-expenses-feature-spec.md §6.4 and
    # routers/plans.py's visible_plans_condition, which is the one place
    # the read filter lives.
    draft = "draft"
    placed = "placed"
    pencilled = "pencilled"
    contested = "contested"
    locked = "locked"


# Every status that holds real time on the calendar and so can collide with
# a placement. `draft` is deliberately absent: a private draft nobody else
# can see must never block anybody else (proposals-and-expenses spec §6.1).
OCCUPYING_STATUSES = (PlanStatus.placed, PlanStatus.pencilled, PlanStatus.contested, PlanStatus.locked)


class ContestStatus(str, enum.Enum):
    open = "open"
    resolved = "resolved"


class Plan(Base):
    """One scheduled placement of one or more pins/travel items onto a
    start_min/end_min range. `contest_id` is set only once this plan
    is competing against at least one alternative (see Contest below);
    a plan with no contest_id is freely placed/pencilled/locked.

    Picking a set (routers/contests.py pick_set) replaces the whole contest
    with one plain placed plan per stop, so nothing new carries a
    contest_id once its decision is settled. Rows from before that change
    may still be `locked` with contest_id pointing at a `resolved` Contest;
    reopen_plan still handles those."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    # Minutes from 00:00 on the trip's first day: 09:00 on day 3 is
    # 2 * 1440 + 540. Wall-clock time wherever the trip is (app/tripdays.py).
    start_min: Mapped[int] = mapped_column(Integer)
    end_min: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(200), default="")
    color: Mapped[str] = mapped_column(String(32), default="var(--accent)")
    # The proposer's case for this plan, shown to voters on the compare
    # screen ("Why (optional)" in the proposal flow's review step). Empty
    # for every plan that wasn't proposed through that flow.
    rationale: Mapped[str] = mapped_column(Text, default="")
    # Which group this plan is for when the group has split up (see Split
    # below). None is everyone. A plan in a branch lies inside its split's
    # hours; a plan for everyone never overlaps a split (app/splits.py).
    # SET NULL only matters for drafts: a branch is removed deliberately,
    # and every path that removes one deals with its placed plans first.
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("split_branches.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[PlanStatus] = mapped_column(Enum(PlanStatus), default=PlanStatus.placed)
    # Circular with Contest.winning_plan_id (a Contest is created only after
    # a Plan already exists to contest against) — use_alter, same pattern as
    # the old Block.locked_set_id -> CandidateSet.id FK it replaces.
    contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", use_alter=True, ondelete="CASCADE"), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    trip: Mapped[Trip] = relationship(back_populates="plans", foreign_keys=[trip_id])
    items: Mapped[list["PlanItem"]] = relationship(back_populates="plan", cascade="all, delete-orphan", order_by="PlanItem.position")
    contest: Mapped["Contest | None"] = relationship(back_populates="plans", foreign_keys=[contest_id])
    created_by: Mapped[Contributor | None] = relationship()
    votes: Mapped[list["Vote"]] = relationship(back_populates="plan", cascade="all, delete-orphan")
    branch: Mapped["SplitBranch | None"] = relationship()

    @property
    def title(self) -> str:
        """What a person would call this plan: its name, else its first
        stop. Used wherever a refusal has to say which plan is in the way."""
        if self.label:
            return self.label
        for item in self.items:
            source = item.pin or item.travel_item
            if source is not None:
                return source.title
        return "another plan"


class PlanItem(Base):
    """One pin or travel item within a plan. Deleting a PlanItem never
    deletes the Pin/TravelItem it points to — only the placement row.

    `duration_minutes` and `offset_minutes` are both overrides, both
    nullable, and both local to this placement — the Pin/TravelItem behind
    them is never touched, so trimming a stop in one proposal can't shorten
    the same pin somewhere else on the calendar. See app/derive.py, which
    is the only place that resolves either of them."""

    __tablename__ = "plan_items"
    __table_args__ = (
        CheckConstraint(
            "(pin_id IS NOT NULL) != (travel_item_id IS NOT NULL)",
            name="ck_plan_item_exactly_one_target",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    pin_id: Mapped[int | None] = mapped_column(ForeignKey("pins.id"), nullable=True)
    travel_item_id: Mapped[int | None] = mapped_column(ForeignKey("travel_items.id"), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    # NULL = read the duration off the pin/travel item. Set only when this
    # placement is deliberately shorter (or longer) than the item's own
    # duration — the proposal flow's "SHORTENED FROM 3H".
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Start, in minutes from plan.start_min. NULL = packed end to end in
    # position order, which is what a plan built by the proposal flow
    # always is. Set explicitly when several plans are captured into one
    # incumbent option (routers/contests.py) so the captured stops keep
    # their real clock times inside the wider window instead of sliding to
    # its start.
    offset_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    plan: Mapped[Plan] = relationship(back_populates="items")
    pin: Mapped[Pin | None] = relationship()
    travel_item: Mapped[TravelItem | None] = relationship()


class Contest(Base):
    """Created on demand when an alternative is proposed for a range of
    hours. Picking a set deletes the contest outright (routers/contests.py
    pick_set); `resolved`/`winning_plan_id` only appear on rows settled by
    the older lock-the-whole-window behaviour.

    The contest owns the window, not its plans: `start_min`/`end_min` are
    the hours being decided, and every option in the contest spans exactly
    those hours. That's what makes locking safe — everything that was in
    those hours was captured into an option, so there's nothing left
    outside the contest to collide with the winner. See docs/features/
    proposals-and-expenses-feature-spec.md decision 1."""

    __tablename__ = "contests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    # Minutes from 00:00 on the trip's first day: 09:00 on day 3 is
    # 2 * 1440 + 540. Wall-clock time wherever the trip is (app/tripdays.py).
    start_min: Mapped[int] = mapped_column(Integer)
    end_min: Mapped[int] = mapped_column(Integer)
    status: Mapped[ContestStatus] = mapped_column(Enum(ContestStatus), default=ContestStatus.open)
    # The group this decision is for, same meaning as Plan.branch_id. Every
    # option in the contest is in it, only its travelers vote, and the
    # majority is counted against them. None is the whole trip.
    branch_id: Mapped[int | None] = mapped_column(ForeignKey("split_branches.id", ondelete="SET NULL"), nullable=True, index=True)
    winning_plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id", use_alter=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped[Trip] = relationship(back_populates="contests")
    plans: Mapped[list[Plan]] = relationship(back_populates="contest", cascade="all, delete-orphan", foreign_keys="Plan.contest_id")
    votes: Mapped[list["Vote"]] = relationship(back_populates="contest", cascade="all, delete-orphan")
    branch: Mapped["SplitBranch | None"] = relationship()


class Split(Base):
    """The group splitting up for a stretch of hours: Ana and Lin on the
    Taroko Gorge trail from 08:00 to 11:00 while everyone else bikes Liyu
    Lake. Its branches say who is in which group; plans and contests in
    those hours belong to one branch each.

    The rules that keep the calendar drawable (app/splits.py):
    - splits on one trip never overlap each other;
    - a plan in a branch lies inside its split's hours, and a plan for
      everyone never overlaps a split;
    - so two plans collide exactly when their hours overlap and they are
      for the same branch (or both for everyone).

    A split has at least two branches, and nobody is on two of them.
    Someone on no branch is allowed: they're doing their own thing."""

    __tablename__ = "splits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    # Minutes from 00:00 on the trip's first day: 09:00 on day 3 is
    # 2 * 1440 + 540. Wall-clock time wherever the trip is (app/tripdays.py).
    start_min: Mapped[int] = mapped_column(Integer)
    end_min: Mapped[int] = mapped_column(Integer)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("contributors.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    trip: Mapped[Trip] = relationship(back_populates="splits")
    branches: Mapped[list["SplitBranch"]] = relationship(
        back_populates="split", cascade="all, delete-orphan", order_by="SplitBranch.position, SplitBranch.id"
    )


class SplitBranch(Base):
    """One group of a split. `traveler_ids` is exactly who is in it, and
    `takes_newcomers` marks the one branch (at most one per split) that a
    traveler added to the trip later joins — routers/travelers.py writes
    them onto it when they're added."""

    __tablename__ = "split_branches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    split_id: Mapped[int] = mapped_column(ForeignKey("splits.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    traveler_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    takes_newcomers: Mapped[bool] = mapped_column(Boolean, default=False)

    split: Mapped[Split] = relationship(back_populates="branches")

    @property
    def trip_id(self) -> int:
        return self.split.trip_id

    def members(self, roster: set[int]) -> set[int]:
        """The travelers in this group who are still on the trip."""
        return set(self.traveler_ids or ()) & roster


class Vote(Base):
    """One vote per contributor per contest — toggleable, and switching
    plans within a contest replaces the row rather than adding a second
    one (see docs/features/scheduling-feature-spec.md "Voting")."""

    __tablename__ = "votes"
    __table_args__ = (UniqueConstraint("contest_id", "contributor_id", name="uq_vote_contest_contributor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    contest_id: Mapped[int] = mapped_column(ForeignKey("contests.id", ondelete="CASCADE"))
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    contest: Mapped[Contest] = relationship(back_populates="votes")
    plan: Mapped[Plan] = relationship(back_populates="votes")


class Comment(Base):
    """Attributed to a person, per design_system readme ("Group software
    works when you can see who said what"). Threading is not designed yet
    (handoff README "Not yet designed") — comments are a flat list.
    Attaches to a pin, a plan, or a day of the trip: pin_id, plan_id, or
    trip_id + day.

    A day comment is on the whole day (the Plan tab's day line, the
    Itinerary), stored by day of the trip like TripDayPlace, so it moves
    with the trip's dates (app/tripdays.py). `edited_at` is set when its
    author changes it."""

    __tablename__ = "comments"
    __table_args__ = (CheckConstraint("(day IS NULL) = (trip_id IS NULL)", name="ck_comment_day_on_trip"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pin_id: Mapped[int | None] = mapped_column(ForeignKey("pins.id", ondelete="CASCADE"), nullable=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), nullable=True)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=True, index=True)
    day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped[Trip | None] = relationship(back_populates="day_comments")
