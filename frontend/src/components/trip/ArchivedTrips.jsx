import { useId, useState } from "react";
import PhotoPlaceholder from "../core/PhotoPlaceholder";
import { usePlannerDispatch, usePlannerState } from "../../state/PlannerContext";

// The trips you've archived, at the foot of Trips Home: closed until you
// tap it. A trip can be opened from here without restoring it.
export default function ArchivedTrips({ onOpen, onRestored }) {
  const dispatch = usePlannerDispatch();
  const { archivedTrips, switchingTripId } = usePlannerState();
  const [open, setOpen] = useState(false);
  const [restoringId, setRestoringId] = useState(null);
  const [error, setError] = useState("");
  const listId = useId();

  if (!archivedTrips.length) return null;

  async function restore(trip) {
    setRestoringId(trip.id);
    setError("");
    const result = await dispatch({ type: "RESTORE_TRIP", tripId: trip.id });
    setRestoringId(null);
    if (result.ok) onRestored(trip.name);
    else setError(`Couldn’t restore ${trip.name}. Try again.`);
  }

  return (
    <section style={{ padding: "12px var(--gutter-screen) 0" }}>
      <button
        type="button"
        className="mono-caption hit-target"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        style={{ display: "flex", alignItems: "center", gap: 6, padding: "0 6px" }}
      >
        Archived · {archivedTrips.length}
        <span aria-hidden="true">{open ? "▴" : "▾"}</span>
      </button>
      {error ? (
        <div role="alert" style={{ padding: "0 6px 8px", font: "500 12.5px var(--font-sans)", color: "var(--warn)" }}>{error}</div>
      ) : null}
      <ul id={listId} hidden={!open}>
        {archivedTrips.map((trip) => (
          <li
            key={trip.id}
            style={{
              display: "flex",
              alignItems: "center",
              marginBottom: 8,
              background: "var(--surface-card)",
              borderRadius: "var(--radius-xl)",
              border: "1px solid var(--hairline)",
            }}
          >
            <button
              type="button"
              aria-label={`Open ${trip.name}`}
              onClick={() => onOpen(trip.id)}
              style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center", gap: 12, padding: 10, textAlign: "left" }}
            >
              <span style={{ width: 44, flex: "none", borderRadius: "var(--radius-md)", overflow: "hidden", opacity: 0.7 }}>
                <PhotoPlaceholder height={44} label="" src={trip.coverPhotoUrl} />
              </span>
              <span style={{ minWidth: 0 }}>
                <span className="serif-place" style={{ display: "block", fontSize: 16, color: "var(--text-primary)" }}>{trip.name}</span>
                <span style={{ display: "block", font: "400 12px var(--font-sans)", color: "var(--text-secondary)", marginTop: 2 }}>
                  {switchingTripId === trip.id ? "Opening…" : [trip.dateLine, trip.ownership].filter(Boolean).join(" · ")}
                </span>
              </span>
            </button>
            <button
              type="button"
              className="hit-target"
              aria-label={`Restore ${trip.name}`}
              disabled={restoringId !== null}
              onClick={() => restore(trip)}
              style={{ flex: "none", padding: "0 14px", font: "600 12.5px var(--font-sans)", color: "var(--accent)" }}
            >
              {restoringId === trip.id ? "Restoring…" : "Restore"}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
