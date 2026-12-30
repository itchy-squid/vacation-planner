import test from "node:test";
import assert from "node:assert/strict";
import { defaultTrip, sortTrips } from "./tripList.js";

const taiwan = { id: 1, name: "Taiwan", archived_at: null };
const lisbon = { id: 2, name: "Lisbon", archived_at: "2026-11-01T09:00:00Z" };
const peru = { id: 3, name: "Peru", archived_at: null };
const oslo = { id: 4, name: "Oslo", archived_at: "2026-12-01T09:00:00Z" };
const all = [taiwan, lisbon, peru, oslo];

test("sortTrips leaves out the open trip and puts the latest archived first", () => {
  assert.deepEqual(sortTrips(all, 1), { current: [peru], archived: [oslo, lisbon] });
});

test("sortTrips leaves out an open trip that's archived", () => {
  assert.deepEqual(sortTrips(all, 4), { current: [taiwan, peru], archived: [lisbon] });
});

test("defaultTrip reopens the last trip, whose id comes from storage as text", () => {
  assert.equal(defaultTrip(all, "3"), peru);
});

test("defaultTrip skips a last trip that's archived or gone", () => {
  assert.equal(defaultTrip(all, "4"), taiwan);
  assert.equal(defaultTrip(all, "99"), taiwan);
  assert.equal(defaultTrip(all), taiwan);
});

test("defaultTrip is null when every trip is archived, or there are none", () => {
  assert.equal(defaultTrip([lisbon, oslo], "2"), null);
  assert.equal(defaultTrip([]), null);
});
