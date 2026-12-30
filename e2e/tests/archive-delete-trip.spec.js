import { test, expect } from "../support/fixtures.js";
import { ok } from "../support/api.js";

// Taking a trip off Trips Home: archiving it for yourself, which can be
// undone, and deleting it for everyone, which can't. Both are at the foot
// of trip settings.

async function savedTrip(api, trip) {
  const trips = await ok(api.get("/api/trips"), "list trips");
  return trips.find((t) => t.id === trip.id);
}

const openSettings = (page, trip) => page.goto(`/trips/${trip.id}/trip-settings`);

test("an archived trip moves to Archived, and can be restored", async ({ page, api, seed }) => {
  const trip = await seed();
  await openSettings(page, trip);
  await page.getByRole("button", { name: "Archive trip" }).click();

  await expect(page.getByRole("status")).toContainText(`${trip.name} archived`);
  await expect(page.getByRole("button", { name: `Switch to ${trip.name}` })).toHaveCount(0);
  expect((await savedTrip(api, trip)).archived_at).not.toBeNull();

  // Still filed there after coming back to the app.
  await page.reload();
  await page.getByRole("button", { name: /^Archived ·/ }).click();
  await page.getByRole("button", { name: `Restore ${trip.name}` }).click();

  await expect(page.getByRole("status")).toContainText(`${trip.name} restored`);
  await expect(page.getByRole("button", { name: `Restore ${trip.name}` })).toHaveCount(0);
  expect((await savedTrip(api, trip)).archived_at).toBeNull();
});

test("an archived trip can be opened, and restored from its settings", async ({ page, api, seed }) => {
  const trip = await seed();
  await ok(api.put(`/api/trips/${trip.id}/archive`), "archive trip");

  await page.goto("/");
  await page.getByRole("button", { name: /^Archived ·/ }).click();
  await page.getByRole("button", { name: `Open ${trip.name}` }).click();
  await expect(page.getByText("Archived", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Open board" }).click();
  await expect(page).toHaveURL(new RegExp(`/trips/${trip.id}/board`));

  await openSettings(page, trip);
  await page.getByRole("button", { name: "Restore trip" }).click();
  await expect(page.getByRole("button", { name: "Archive trip" })).toBeVisible();
  expect((await savedTrip(api, trip)).archived_at).toBeNull();
});

test("deleting a trip asks first, then removes it", async ({ page, api, seed }) => {
  const trip = await seed({ pins: [{ title: "Night market" }] });
  await openSettings(page, trip);
  const sheet = page.getByRole("dialog", { name: `Delete ${trip.name}?` });

  await page.getByRole("button", { name: "Delete trip" }).click();
  await sheet.getByRole("button", { name: "Cancel" }).click();
  await expect(sheet).toHaveCount(0);
  expect(await savedTrip(api, trip)).toBeDefined();

  await page.getByRole("button", { name: "Delete trip" }).click();
  await sheet.getByRole("button", { name: "Delete trip" }).click();
  await expect(page.getByRole("status")).toContainText(`${trip.name} deleted`);
  expect(await savedTrip(api, trip)).toBeUndefined();
});
