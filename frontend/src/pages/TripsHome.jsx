import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import PhotoPlaceholder from "../components/core/PhotoPlaceholder";
import Button from "../components/core/Button";
import AvatarStack from "../components/planner/AvatarStack";
import MetricTile from "../components/planner/MetricTile";
import { usePlannerState, usePlannerDispatch, roleLabel } from "../state/PlannerContext";
import RoleTag from "../components/core/RoleTag";
import HomeTabBar from "../components/core/HomeTabBar";
import WaitingInvites from "../components/sharing/WaitingInvites";
import ArchivedTrips from "../components/trip/ArchivedTrips";

// Screen 1 — "pick a trip." Handoff README
// screen 1. "Add trip" opens the new-trip form (see pages/NewTrip.jsx);
// tapping an "also planning" trip swaps it into the primary trip card
// (see PlannerContext's OPEN_TRIP) so its overview is visible before the
// user chooses "Open board" or "Open schedule" — it does not navigate away
// from this screen. Each card's photo is one the server picks from the
// trip's stays and longer activities (TRIP.coverPhotoUrl).
//
// It's the first of three tabs outside any trip (components/core/
// HomeTabBar.jsx: Trips | People | You). Invites sent straight to you sit
// above your trips (components/sharing/WaitingInvites.jsx), and trips
// you've archived are folded away below them (components/trip/
// ArchivedTrips.jsx); signing out
// and deleting your account moved to the You tab (pages/You.jsx).
export default function TripsHome() {
  const navigate = useNavigate();
  const location = useLocation();
  const dispatch = usePlannerDispatch();
  // "Taiwan added to your trips" — set by pages/JoinTrip.jsx when it
  // lands here after a join — or "Japan created · 2 invites sent" from
  // pages/NewTrip.jsx, or "Taiwan archived" from its settings. Read once,
  // then cleared from history so a refresh or back-navigation doesn't show
  // it again. This screen can already be up when it arrives: archiving or
  // deleting your only trip lands here before its page navigates. Joining
  // from an invite card on this screen sets it directly.
  const [toast, setToast] = useState(null);
  const dismissToast = useCallback(() => setToast(null), []);
  const showJoined = useCallback((name) => setToast(`${name} added to your trips`), []);
  const showRestored = useCallback((name) => setToast(`${name} restored`), []);
  useEffect(() => {
    const message = toastFrom(location.state);
    if (message) {
      setToast(message);
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.state, location.pathname, navigate]);
  const {
    trip: TRIP,
    otherTrips: OTHER_TRIPS,
    contributors: allContributors,
    contributorOverflowCount,
    switchingTripId,
  } = usePlannerState();
  const CONTRIBUTORS = allContributors.slice(0, 4);
  const CONTRIBUTOR_OVERFLOW_COUNT = contributorOverflowCount;

  // No trip to show — a new user who hasn't started one, or someone who
  // has archived them all (see PlannerContext's emptyTripView). Its own
  // screen rather than a blank version of the one below: with no trip
  // there is no primary card, no "also planning" list and no contributors
  // to stack, so all that's left is the one thing to do next.
  if (TRIP === null) {
    return (
      <NoTripsYet
        onCreate={() => navigate("/new-trip")}
        onJoined={showJoined}
        onOpen={openTrip}
        onRestored={showRestored}
        toast={toast}
        onDismissToast={dismissToast}
      />
    );
  }

  async function openTrip(tripId) {
    // Swaps this "also planning" trip into the primary card (OPEN_TRIP
    // re-derives both `trip` and `otherTrips`, so the former primary trip
    // reappears in the "also planning" list automatically). Deliberately
    // stays on this screen instead of navigating — the user sees the
    // swapped-in trip's overview here and picks "Open board" or "Open
    // schedule" themselves when ready.
    if (switchingTripId) return; // one switch at a time
    try {
      await dispatch({ type: "OPEN_TRIP", tripId });
    } catch (err) {
      console.error("open trip failed", err);
    }
  }

  return (
    <div className="screen" style={{ position: "relative" }}>
      <div className="screen-scroll" style={{ paddingBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", padding: "20px var(--gutter-text) 14px" }}>
          <h1 style={{ font: "700 26px var(--font-sans)", color: "var(--text-primary)" }}>Trips</h1>
          <div style={{ display: "flex", gap: 8 }}>
            <CircleGlyph glyph="+" label="Add trip" onClick={() => navigate("/new-trip")} />
          </div>
        </div>

        <WaitingInvites onJoined={showJoined} />

        <div style={{ padding: "0 var(--gutter-screen)" }}>
          <div
            style={{
              borderRadius: "var(--radius-2xl)",
              border: "1px solid var(--hairline)",
              boxShadow: "var(--shadow-raised)",
              background: "var(--surface-card)",
              overflow: "hidden",
            }}
          >
            <PhotoPlaceholder height={158} label="" src={TRIP.coverPhotoUrl} />
            <div style={{ padding: "16px 18px 18px" }}>
              <div className="serif-place" style={{ fontSize: 27, lineHeight: 1.15, color: "var(--text-primary)" }}>{TRIP.name}</div>
              <div style={{ font: "400 13px var(--font-sans)", color: "var(--text-secondary)", marginTop: 4 }}>
                {TRIP.dateLine}
                {TRIP.locationsLine ? ` · ${TRIP.locationsLine}` : ""}
                {!TRIP.startDate && TRIP.lengthDays ? (
                  <span
                    className="mono-caption"
                    style={{ marginLeft: 6, padding: "2px 5px", borderRadius: 4, background: "var(--geo-quiet)", color: "var(--geo)", verticalAlign: "1px" }}
                  >
                    Dates not set
                  </span>
                ) : null}
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 12 }}>
                <AvatarStack contributors={CONTRIBUTORS} overflowCount={CONTRIBUTOR_OVERFLOW_COUNT} />
                <span style={{ font: "400 12px var(--font-sans)", color: "var(--text-muted)" }}>{TRIP.contributorCount} planning</span>
              </div>

              {/* Whose trip this is, and where the viewer stands on it. */}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  marginTop: 12,
                  paddingTop: 12,
                  borderTop: "1px solid var(--hairline)",
                }}
              >
                <span style={{ font: "400 12px var(--font-sans)", color: "var(--text-secondary)" }}>
                  {TRIP.role === "owner" ? "Your trip" : `${TRIP.owner?.name ?? "Someone"}'s trip`}
                </span>
                {TRIP.archived ? (
                  <RoleTag>Archived</RoleTag>
                ) : TRIP.role === "owner" ? (
                  <RoleTag role="owner" />
                ) : (
                  <RoleTag role={TRIP.role}>You&rsquo;re a {roleLabel(TRIP.role).toLowerCase()}</RoleTag>
                )}
              </div>

              <div style={{ display: "flex", gap: 6, marginTop: 14 }}>
                <MetricTile value={TRIP.metrics.pins} label="pins" size={17} />
                <MetricTile value={TRIP.metrics.regions} label="regions" size={17} />
                <MetricTile value={TRIP.metrics.toDecide} label="to decide" size={17} />
              </div>

              <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
                <Button variant="primary" onClick={() => navigate(`/trips/${TRIP.id}/board`)}>Open board</Button>
                <Button variant="secondary" onClick={() => navigate(`/trips/${TRIP.id}/schedule/5`)}>
                  Open schedule
                </Button>
              </div>
            </div>
          </div>
        </div>

        {/* Hidden rather than shown empty — with one trip (the common case
            right after creating the first one) there is nothing "also"
            about it. */}
        {OTHER_TRIPS.length > 0 ? (
          <div className="mono-caption" style={{ padding: "20px var(--gutter-text) 10px" }}>Also planning</div>
        ) : null}
        <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "0 var(--gutter-screen)" }}>
          {OTHER_TRIPS.map((t) => {
            const isOpening = switchingTripId === t.id;
            return (
              <div
                key={t.id}
                role="button"
                tabIndex={0}
                aria-label={`Switch to ${t.name}`}
                onClick={() => openTrip(t.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    openTrip(t.id);
                  }
                }}
                style={{
                  display: "flex",
                  gap: 12,
                  alignItems: "center",
                  background: "var(--surface-card)",
                  borderRadius: "var(--radius-xl)",
                  border: "1px solid var(--hairline)",
                  padding: 10,
                  cursor: switchingTripId ? "default" : "pointer",
                  opacity: isOpening ? 0.6 : 1,
                }}
              >
                <div style={{ width: 56, flex: "none", borderRadius: "var(--radius-md)", overflow: "hidden" }}>
                  <PhotoPlaceholder height={56} label="" src={t.coverPhotoUrl} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="serif-place" style={{ fontSize: 18, color: "var(--text-primary)" }}>{t.name}</div>
                  <div style={{ font: "400 12px var(--font-sans)", color: "var(--text-secondary)", marginTop: 2 }}>
                    {isOpening ? "Opening…" : [t.meta, t.ownership].filter(Boolean).join(" · ")}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <ArchivedTrips onOpen={openTrip} onRestored={showRestored} />
      </div>
      <HomeTabBar />
      {toast ? <HomeToast message={toast} onDismiss={dismissToast} /> : null}
    </div>
  );
}

function toastFrom(state) {
  if (state?.joinedTripName) return `${state.joinedTripName} added to your trips`;
  return state?.toast ?? null;
}

function HomeToast({ message, onDismiss }) {
  useEffect(() => {
    const t = window.setTimeout(onDismiss, 5000);
    return () => window.clearTimeout(t);
  }, [onDismiss]);
  return (
    <div
      role="status"
      style={{
        position: "absolute",
        left: "var(--gutter-screen)",
        right: "var(--gutter-screen)",
        // Clear of the tab bar below it.
        bottom: 84,
        background: "var(--surface-inverse)",
        color: "var(--text-on-dark)",
        borderRadius: "var(--radius-lg)",
        padding: "0 6px 0 16px",
        minHeight: 46,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        boxShadow: "var(--shadow-select)",
        zIndex: 20,
      }}
    >
      <span style={{ font: "500 13px var(--font-sans)" }}>{message}</span>
      <button
        type="button"
        className="hit-target"
        onClick={onDismiss}
        style={{ padding: "0 10px", height: 44, font: "600 12.5px var(--font-sans)", color: "var(--text-on-dark-muted)" }}
      >
        Dismiss
      </button>
    </div>
  );
}

// The no-trips screen. The header keeps only the title: with no trips
// there is nothing for a second, smaller "add" affordance to sit
// alongside, and the "New trip" button on the card below is the one
// obvious thing to do. The "+" returns to the header as soon as there is
// a first trip.
function NoTripsYet({ onCreate, onJoined, onOpen, onRestored, toast, onDismissToast }) {
  const { archivedTrips } = usePlannerState();
  return (
    <div className="screen" style={{ position: "relative" }}>
      <div className="screen-scroll" style={{ paddingBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "flex-end", padding: "20px var(--gutter-text) 14px" }}>
          <h1 style={{ font: "700 26px var(--font-sans)", color: "var(--text-primary)" }}>Trips</h1>
        </div>

        <WaitingInvites onJoined={onJoined} />

        <div style={{ padding: "0 var(--gutter-screen)" }}>
          <div
            style={{
              borderRadius: "var(--radius-2xl)",
              border: "1px dashed var(--border-strong)",
              background: "var(--surface-card)",
              padding: "36px 22px",
              textAlign: "center",
            }}
          >
            <div className="serif-place" style={{ fontSize: 23, lineHeight: 1.2, color: "var(--text-primary)" }}>
              {archivedTrips.length ? "No current trips" : "No trips yet"}
            </div>
            <div
              style={{
                font: "400 13px var(--font-sans)",
                color: "var(--text-secondary)",
                marginTop: 8,
                maxWidth: 268,
                marginInline: "auto",
              }}
            >
              Create a new trip to get started.
            </div>
            <div style={{ display: "flex", justifyContent: "center", marginTop: 20 }}>
              <Button variant="primary" fullWidth={false} onClick={onCreate} style={{ padding: "0 24px" }}>
                New trip
              </Button>
            </div>
          </div>
        </div>

        <ArchivedTrips onOpen={onOpen} onRestored={onRestored} />
      </div>
      <HomeTabBar />
      {toast ? <HomeToast message={toast} onDismiss={onDismissToast} /> : null}
    </div>
  );
}

function CircleGlyph({ glyph, label, onClick }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      style={{
        width: 36,
        height: 36,
        borderRadius: "50%",
        background: "var(--surface-card)",
        border: "1px solid var(--border)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        font: "400 16px var(--font-sans)",
        color: "var(--text-primary)",
      }}
    >
      {glyph}
    </button>
  );
}
