import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Button from "../core/Button";
import { usePlannerDispatch, usePlannerState } from "../../state/PlannerContext";

// Archive the open trip, or restore it if it's archived. On the gear's
// page for everyone (pages/TripSettings.jsx, pages/TripInfo.jsx), since
// archiving only changes your own Trips screen. No confirmation: it's
// undone with one tap.
export default function ArchiveTrip() {
  const navigate = useNavigate();
  const dispatch = usePlannerDispatch();
  const { trip } = usePlannerState();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function handleClick() {
    const { id, name, archived } = trip;
    setSaving(true);
    setError("");
    const result = await dispatch(archived ? { type: "RESTORE_TRIP", tripId: id } : { type: "ARCHIVE_TRIP" });
    setSaving(false);
    if (!result.ok) {
      setError(`Couldn’t ${archived ? "restore" : "archive"} the trip. Try again.`);
      return;
    }
    if (!archived) navigate("/", { replace: true, state: { toast: `${name} archived` } });
  }

  return (
    <div>
      <Button variant="secondary" onClick={handleClick} disabled={saving}>
        {trip.archived ? "Restore trip" : "Archive trip"}
      </Button>
      <div style={{ marginTop: 8, textAlign: "center", font: "var(--type-caption)", color: "var(--text-muted)" }}>
        {trip.archived
          ? "You archived this trip. Restoring puts it back with your other trips."
          : "Moves it to Archived on your Trips screen. Nothing changes for anyone else, and you can restore it any time."}
      </div>
      {error ? (
        <div role="alert" style={{ marginTop: 8, font: "500 12.5px var(--font-sans)", color: "var(--warn)" }}>{error}</div>
      ) : null}
    </div>
  );
}
