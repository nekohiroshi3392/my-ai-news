import test from "node:test";
import assert from "node:assert/strict";

import {
  SCHEDULED_HOURS,
  TimeSignalManager,
  formatDateKey,
  formatHourKey,
  formatTimeAnnouncementText,
  hasPendingNewsNear,
  isNewsBroadcastHour,
  isTimeSignalScheduledHour,
  isWeekendOrHoliday,
  msUntilNextTopOfHour,
} from "../public/js/time-signal.js";

function makeLocalDate(year, month, day, hour, minute = 0, second = 0) {
  return new Date(year, month - 1, day, hour, minute, second, 0);
}

test("SCHEDULED_HOURS matches the 14 non-news scheduled hours", () => {
  assert.deepEqual(SCHEDULED_HOURS, [1, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23]);
});

test("formatTimeAnnouncementText formats 12-hour Japanese announcements", () => {
  assert.equal(formatTimeAnnouncementText(0), "午前0時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(1), "午前1時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(9), "午前9時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(11), "午前11時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(12), "午後12時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(13), "午後1時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(20), "午後8時をお知らせします。");
  assert.equal(formatTimeAnnouncementText(23), "午後11時をお知らせします。");
});

test("Weekday schedule (Monday 2026-05-11): only 1, 20, 22, 23 trigger", () => {
  const holidays = new Set(["2026-05-04"]);
  const activeHours = [];
  for (let h = 0; h < 24; h++) {
    const dt = makeLocalDate(2026, 5, 11, h, 0, 0);
    if (isTimeSignalScheduledHour(dt, holidays)) {
      activeHours.push(h);
    }
  }
  assert.deepEqual(activeHours, [1, 20, 22, 23]);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 11, 0), holidays), true);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 11, 8), holidays), true);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 11, 12), holidays), false);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 11, 21), holidays), true);
});

test("Weekend schedule (Saturday 2026-05-09 & Sunday 2026-05-10): 9-11, 13-20, 22-23, 1 trigger", () => {
  const holidays = new Set();
  for (const day of [9, 10]) {
    const activeHours = [];
    for (let h = 0; h < 24; h++) {
      const dt = makeLocalDate(2026, 5, day, h, 0, 0);
      if (isTimeSignalScheduledHour(dt, holidays)) {
        activeHours.push(h);
      }
    }
    assert.deepEqual(activeHours, SCHEDULED_HOURS);
    assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, day, 0), holidays), true);
    assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, day, 8), holidays), false);
    assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, day, 12), holidays), true);
    assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, day, 21), holidays), true);
  }
});

test("Weekday national holiday (Monday 2026-05-04 Greenery Day) uses weekend/holiday schedule", () => {
  const holidays = new Set(["2026-05-04"]);
  const activeHours = [];
  for (let h = 0; h < 24; h++) {
    const dt = makeLocalDate(2026, 5, 4, h, 0, 0);
    assert.equal(isWeekendOrHoliday(dt, holidays), true);
    if (isTimeSignalScheduledHour(dt, holidays)) {
      activeHours.push(h);
    }
  }
  assert.deepEqual(activeHours, SCHEDULED_HOURS);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 4, 8), holidays), false);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 4, 12), holidays), true);
  assert.equal(isNewsBroadcastHour(makeLocalDate(2026, 5, 4, 21), holidays), true);
});

test("hasPendingNewsNear skips time signal when unplayed news is within +-5 minutes", () => {
  const now = new Date("2026-05-11T20:00:00+09:00");
  const unplayedNear = {
    id: "20260511-1945",
    scheduled_at: "2026-05-11T20:03:00+09:00",
  };
  assert.equal(hasPendingNewsNear(now, unplayedNear, null), true);
  assert.equal(hasPendingNewsNear(now, unplayedNear, "20260511-1945"), false);

  const unplayedFar = {
    id: "20260511-1945",
    scheduled_at: "2026-05-11T20:10:00+09:00",
  };
  assert.equal(hasPendingNewsNear(now, unplayedFar, null), false);
});

test("msUntilNextTopOfHour computes exact milliseconds to next :00:00", () => {
  const dt = makeLocalDate(2026, 5, 11, 20, 59, 30);
  assert.equal(msUntilNextTopOfHour(dt), 30 * 1000);

  const exact = makeLocalDate(2026, 5, 11, 20, 0, 0);
  assert.equal(msUntilNextTopOfHour(exact), 60 * 60 * 1000);
});

test("TimeSignalManager.shouldTriggerNow enforces grace window, playback guard, and deduplication", () => {
  const store = new Map();
  const storage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  };
  const mgr = new TimeSignalManager({ storage, fetchImpl: null });
  const monday20 = makeLocalDate(2026, 5, 11, 20, 0, 10);

  assert.equal(formatDateKey(monday20), "2026-05-11");
  assert.equal(formatHourKey(monday20), "2026-05-11-20");

  // Triggers within grace window
  assert.equal(mgr.shouldTriggerNow(monday20, { isPlaying: false }), true);
  // Blocked when news or another playback is active
  assert.equal(mgr.shouldTriggerNow(monday20, { isPlaying: true }), false);
  // Blocked outside grace window (46s) or non-zero minute
  assert.equal(mgr.shouldTriggerNow(makeLocalDate(2026, 5, 11, 20, 0, 46)), false);
  assert.equal(mgr.shouldTriggerNow(makeLocalDate(2026, 5, 11, 20, 1, 0)), false);

  // Deduplication via markAttempted and markPlayed
  mgr.markAttempted(monday20);
  assert.equal(mgr.shouldTriggerNow(monday20), false);

  const mgr2 = new TimeSignalManager({ storage, fetchImpl: null });
  assert.equal(mgr2.shouldTriggerNow(monday20), true);
  mgr2.markPlayed(monday20);
  assert.equal(mgr2.shouldTriggerNow(monday20), false);

  // 21:00 is a daily news broadcast hour; 22:00 triggers again
  assert.equal(mgr2.shouldTriggerNow(makeLocalDate(2026, 5, 11, 21, 0, 0)), false);
  assert.equal(mgr2.shouldTriggerNow(makeLocalDate(2026, 5, 11, 22, 0, 0)), true);
});
