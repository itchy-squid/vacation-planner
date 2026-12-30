import { useState } from "react";
import { useNavigate } from "react-router-dom";
import BottomSheet from "../core/BottomSheet";
import Button from "../core/Button";
import { usePlannerDispatch, usePlannerState } from "../../state/PlannerContext";

// "Delete Taiwan?": the owner's confirmation before the open trip is
// deleted for everyone on it (backend app/routers/trips.py delete_trip).
// Says who loses it, since archiving is what most people want when it's
// only their own list they're tidying.
export default function DeleteTripSheet({ onClose }) {
  const navigate = useNavigate();
  const dispatch = usePlannerDispatch();
  const { trip, contributors } = usePlannerState();
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const others = contributors.length - 1;

  async function handleDelete() {
    const { name } = trip;
    setDeleting(true);
    setError("");
    const result = await dispatch({ type: "DELETE_TRIP" });
    if (!result.ok) {
      setDeleting(false);
      setError("Couldn’t delete the trip. Try again.");
      return;
    }
    navigate("/", { replace: true, state: { toast: `${name} deleted` } });
  }

  return (
    <BottomSheet label={`Delete ${trip.name}?`} onClose={deleting ? () => {} : onClose}>
      <div style={{ padding: "4px 16px 16px", display: "flex", flexDirection: "column", gap: 12, overflowY: "auto" }}>
        <div className="serif-place" style={{ fontSize: 22, lineHeight: 1.2 }}>Delete {trip.name}?</div>
        <p style={{ font: "var(--type-body)", color: "var(--text-secondary)" }}>
          Its ideas, calendar, expenses, comments and photos are deleted
          {others > 0 ? ` for you and the ${others} other ${others === 1 ? "person" : "people"} on it` : ""}. This can’t be
          undone.
        </p>
        <p style={{ font: "var(--type-body-sm)", color: "var(--text-secondary)" }}>
          To take it off your own list and keep everything, archive it instead.
        </p>
        {error ? <div role="alert" style={{ font: "500 12.5px var(--font-sans)", color: "var(--warn)" }}>{error}</div> : null}
        <div style={{ display: "flex", gap: 8 }}>
          <Button variant="secondary" onClick={onClose} disabled={deleting} style={{ flex: 1 }}>
            Cancel
          </Button>
          <Button
            onClick={handleDelete}
            disabled={deleting}
            style={{ flex: 1, background: "var(--warn)", color: "var(--text-on-accent)" }}
          >
            {deleting ? "Deleting…" : "Delete trip"}
          </Button>
        </div>
      </div>
    </BottomSheet>
  );
}
