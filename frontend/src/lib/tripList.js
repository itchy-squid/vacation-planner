// Which of your trips is which on Trips Home. Takes trips as GET /api/trips
// returns them; `archived_at` is set on the ones you've archived for
// yourself (backend/app/models.py Contributor.archived_at).

const isArchived = (trip) => trip.archived_at != null;
const hasId = (id) => (trip) => String(trip.id) === String(id);

/** Your trips apart from the one that's open: current ones in the order
 * they came, archived ones with the latest archived first. */
export function sortTrips(trips, openTripId = null) {
  const rest = trips.filter((trip) => trip.id !== openTripId);
  return {
    current: rest.filter((trip) => !isArchived(trip)),
    archived: rest.filter(isArchived).sort((a, b) => Date.parse(b.archived_at) - Date.parse(a.archived_at)),
  };
}

/** The trip to open when nobody picked one: the last one you had open,
 * otherwise your first. Never an archived one; null when that's all there
 * is. */
export function defaultTrip(trips, lastTripId = null) {
  const { current } = sortTrips(trips);
  return current.find(hasId(lastTripId)) ?? current[0] ?? null;
}
