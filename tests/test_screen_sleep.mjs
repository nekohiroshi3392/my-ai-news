import test from "node:test";
import assert from "node:assert/strict";

import {
  DEFAULT_SLEEP_CONFIG,
  FullyKioskDisplayBridge,
  SLEEP_CONFIG_STORAGE_KEY,
  SKIP_AWAY_DATE_STORAGE_KEY,
  ScreenSleepManager,
  evaluateSleepWindow,
  getNextSleepSummary,
  hasUpcomingNewsSoon,
  isMinuteInRange,
  normalizeSleepConfig,
  normalizeTimeString,
  parseTimeToMinutes,
} from "../public/js/screen-sleep.js";

function makeLocalDate(year, month, day, hour, minute = 0, second = 0) {
  return new Date(year, month - 1, day, hour, minute, second, 0);
}

function createMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  };
}

test("parseTimeToMinutes, normalizeTimeString, and normalizeSleepConfig handle valid and invalid inputs", () => {
  assert.equal(parseTimeToMinutes("02:00"), 120);
  assert.equal(parseTimeToMinutes("9:05"), 545);
  assert.equal(parseTimeToMinutes("23:59"), 1439);
  assert.equal(parseTimeToMinutes("24:00"), null);
  assert.equal(parseTimeToMinutes("12:60"), null);
  assert.equal(parseTimeToMinutes("invalid"), null);
  assert.equal(parseTimeToMinutes(null), null);

  assert.equal(normalizeTimeString("9:05", "09:00"), "09:05");
  assert.equal(normalizeTimeString("bad", "09:00"), "09:00");

  const defaults = normalizeSleepConfig(null);
  assert.deepEqual(defaults, DEFAULT_SLEEP_CONFIG);

  const partial = normalizeSleepConfig({
    enabled: false,
    displayMode: "dim_clock",
    night: { start: "1:30", end: "bad" },
    weekdayAway: { enabled: false },
    tapWakeMinutes: 999,
    fullyBrightnessOnSleep: -10,
  });
  assert.equal(partial.enabled, false);
  assert.equal(partial.displayMode, "dim_clock");
  assert.deepEqual(partial.night, { enabled: true, start: "01:30", end: "07:00" });
  assert.deepEqual(partial.weekdayAway, { enabled: false, start: "09:00", end: "18:00" });
  assert.equal(partial.tapWakeMinutes, 180);
  assert.equal(partial.fullyBrightnessOnSleep, 0);

  const badMode = normalizeSleepConfig({ displayMode: "unknown" });
  assert.equal(badMode.displayMode, "black");
});

test("isMinuteInRange handles standard, equal, and overnight wrap ranges", () => {
  assert.equal(isMinuteInRange(120, 120, 420), true);
  assert.equal(isMinuteInRange(419, 120, 420), true);
  assert.equal(isMinuteInRange(420, 120, 420), false);
  assert.equal(isMinuteInRange(119, 120, 420), false);

  // Equal start/end means disabled
  assert.equal(isMinuteInRange(120, 120, 120), false);

  // Overnight wrap 23:30 (1410) -> 07:00 (420)
  assert.equal(isMinuteInRange(1409, 1410, 420), false);
  assert.equal(isMinuteInRange(1410, 1410, 420), true);
  assert.equal(isMinuteInRange(0, 1410, 420), true);
  assert.equal(isMinuteInRange(419, 1410, 420), true);
  assert.equal(isMinuteInRange(420, 1410, 420), false);
});

test("Weekday default schedule sleeps during 02:00-07:00 (night) and 09:00-18:00 (away)", () => {
  const holidays = new Set(["2026-05-04"]);
  const cfg = DEFAULT_SLEEP_CONFIG;

  const expectWindow = (hour, minute, expectedIn, expectedReason = null) => {
    const dt = makeLocalDate(2026, 5, 11, hour, minute); // Monday
    const res = evaluateSleepWindow(dt, cfg, holidays);
    assert.equal(res.inWindow, expectedIn, `2026-05-11 ${hour}:${minute}`);
    assert.equal(res.reason, expectedReason);
  };

  expectWindow(1, 59, false, null);
  expectWindow(2, 0, true, "night");
  expectWindow(6, 59, true, "night");
  expectWindow(7, 0, false, null);
  expectWindow(8, 59, false, null);
  expectWindow(9, 0, true, "away");
  expectWindow(12, 30, true, "away");
  expectWindow(17, 59, true, "away");
  expectWindow(18, 0, false, null);
  expectWindow(23, 59, false, null);
});

test("Weekend and Japanese national holiday sleep only during night window (02:00-07:00)", () => {
  const holidays = new Set(["2026-05-04"]);
  const cfg = DEFAULT_SLEEP_CONFIG;

  const days = [
    [2026, 5, 9],  // Saturday
    [2026, 5, 10], // Sunday
    [2026, 5, 4],  // Monday (Greenery Day national holiday)
  ];

  for (const [y, m, d] of days) {
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 2, 0), cfg, holidays).reason, "night");
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 6, 59), cfg, holidays).reason, "night");
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 7, 0), cfg, holidays).inWindow, false);
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 9, 0), cfg, holidays).inWindow, false);
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 14, 0), cfg, holidays).inWindow, false);
    assert.equal(evaluateSleepWindow(makeLocalDate(y, m, d, 17, 59), cfg, holidays).inWindow, false);
  }
});

test("Custom overnight night window (23:30-07:00) stays continuous across midnight", () => {
  const cfg = normalizeSleepConfig({
    night: { enabled: true, start: "23:30", end: "07:00" },
  });
  const holidays = new Set();

  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 10, 23, 29), cfg, holidays).inWindow, false);
  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 10, 23, 30), cfg, holidays).reason, "night");
  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 10, 23, 59), cfg, holidays).reason, "night");
  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 11, 0, 0), cfg, holidays).reason, "night");
  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 11, 6, 59), cfg, holidays).reason, "night");
  assert.equal(evaluateSleepWindow(makeLocalDate(2026, 5, 11, 7, 0), cfg, holidays).inWindow, false);
});

test("hasUpcomingNewsSoon and getNextSleepSummary work as expected", () => {
  const now = new Date("2026-05-11T17:58:30+09:00");
  const unplayedSoon = { id: "n1", scheduled_at: "2026-05-11T18:00:00+09:00" };
  assert.equal(hasUpcomingNewsSoon(now, unplayedSoon, null), true);
  assert.equal(hasUpcomingNewsSoon(now, unplayedSoon, "n1"), false);

  const far = { id: "n2", scheduled_at: "2026-05-11T18:05:00+09:00" };
  assert.equal(hasUpcomingNewsSoon(now, far, null), false);

  const holidays = new Set(["2026-05-04"]);
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 3, 0), DEFAULT_SLEEP_CONFIG, holidays),
    "就寝消灯中（07:00 復帰）"
  );
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 10, 0), DEFAULT_SLEEP_CONFIG, holidays),
    "平日留守消灯中（18:00 復帰）"
  );
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 10, 0), DEFAULT_SLEEP_CONFIG, holidays, "2026-05-11"),
    "在宅スキップ中（次の消灯 02:00）"
  );
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 8, 0), DEFAULT_SLEEP_CONFIG, holidays),
    "次の消灯 09:00"
  );
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 20, 0), DEFAULT_SLEEP_CONFIG, holidays),
    "次の消灯 02:00"
  );
  assert.equal(
    getNextSleepSummary(makeLocalDate(2026, 5, 11, 20, 0), { enabled: false }, holidays),
    "自動スリープ OFF"
  );
});

test("ScreenSleepManager enforces precedence, skip-away, tap-wake, manual sleep, and persistence", () => {
  const storage = createMemoryStorage();
  const events = [];
  const mgr = new ScreenSleepManager({
    storage,
    postPlaybackGraceMs: 30 * 1000,
    checkIntervalMs: 60 * 1000,
  });
  mgr.updateHolidays(["2026-05-04"]);
  mgr._onStateChange = (s) => events.push(s);

  const monAway = makeLocalDate(2026, 5, 11, 10, 0, 0);
  const monNight = makeLocalDate(2026, 5, 11, 3, 0, 0);
  const monEvening = makeLocalDate(2026, 5, 11, 20, 0, 0);
  const tueAway = makeLocalDate(2026, 5, 12, 10, 0, 0);

  // During weekday away window -> sleeps
  let state = mgr.evaluateNow(monAway, { isPlaying: false });
  assert.equal(state.shouldSleep, true);
  assert.equal(state.reason, "away");

  // Playback overrides sleep
  state = mgr.evaluateNow(monAway, { isPlaying: true });
  assert.equal(state.shouldSleep, false);
  assert.equal(state.wakeReason, "playing");

  // Upcoming unplayed news (<=2 min) overrides sleep
  const upcoming = {
    id: "prog-1",
    scheduled_at: new Date(monAway.getTime() + 90 * 1000).toISOString(),
  };
  state = mgr.evaluateNow(monAway, {
    isPlaying: false,
    latestProgramData: upcoming,
    lastNewsId: null,
  });
  assert.equal(state.shouldSleep, false);
  assert.equal(state.wakeReason, "upcoming_news");

  // Post-playback grace keeps awake for 30s, then resumes sleep
  mgr._getContext = () => ({ isPlaying: false });
  mgr.notifyPlaybackEnd(monAway);
  assert.equal(mgr.evaluateNow(new Date(monAway.getTime() + 15000)).wakeReason, "post_playback");
  assert.equal(mgr.evaluateNow(new Date(monAway.getTime() + 31000)).shouldSleep, true);

  // Skip away today wakes away window, resets next day, does NOT skip night on same day
  const sameDayNightMgr = new ScreenSleepManager({ storage: createMemoryStorage() });
  sameDayNightMgr.setSkipAwayToday(true, monNight);
  assert.equal(sameDayNightMgr.evaluateNow(monNight).shouldSleep, true);
  assert.equal(sameDayNightMgr.evaluateNow(monNight).reason, "night");
  assert.equal(sameDayNightMgr.evaluateNow(monAway).shouldSleep, false);
  assert.equal(sameDayNightMgr.evaluateNow(monAway).wakeReason, "skip_away_today");

  const monAwayAfterGrace = new Date(monAway.getTime() + 60 * 1000);
  mgr.setSkipAwayToday(true, monAwayAfterGrace);
  assert.equal(storage.getItem(SKIP_AWAY_DATE_STORAGE_KEY), "2026-05-11");
  assert.equal(mgr.evaluateNow(monAwayAfterGrace).shouldSleep, false);
  assert.equal(mgr.evaluateNow(monAwayAfterGrace).wakeReason, "skip_away_today");
  assert.equal(mgr.evaluateNow(tueAway).shouldSleep, true);

  // Tap-wake wakes temporarily for tapWakeMinutes (10 min), then expires
  mgr.setSkipAwayToday(false, monAwayAfterGrace);
  state = mgr.handleUserTapWake(monAwayAfterGrace);
  assert.equal(state.shouldSleep, false);
  assert.equal(state.wakeReason, "tap_wake");
  assert.equal(
    mgr.evaluateNow(new Date(monAwayAfterGrace.getTime() + 9 * 60 * 1000)).shouldSleep,
    false
  );
  assert.equal(
    mgr.evaluateNow(new Date(monAwayAfterGrace.getTime() + 11 * 60 * 1000)).shouldSleep,
    true
  );

  // Leaving sleep window clears leftover tap-wake
  mgr.handleUserTapWake(monAwayAfterGrace);
  assert.equal(mgr.evaluateNow(monEvening).wakeReason, "outside_window");
  assert.equal(mgr.tempWakeUntilMs, 0);

  // Manual sleep works outside window; notifyPlaybackEnd right after manual sleep doesn't cancel it
  state = mgr.enterManualSleep(monEvening);
  assert.equal(state.shouldSleep, true);
  assert.equal(state.reason, "manual");
  state = mgr.notifyPlaybackEnd(monEvening);
  assert.equal(state.shouldSleep, true);
  assert.equal(state.reason, "manual");

  // Playback blocked clears manual sleep and wakes inside window
  mgr.enterManualSleep(monAway);
  state = mgr.notifyPlaybackBlocked(monAway);
  assert.equal(state.shouldSleep, false);
  assert.equal(state.wakeReason, "tap_wake");

  // Config persistence + reload + reset
  mgr.updateConfig({ displayMode: "dim_clock", night: { start: "01:30", end: "06:30" } });
  const reloaded = new ScreenSleepManager({ storage });
  assert.equal(reloaded.getConfig().displayMode, "dim_clock");
  assert.deepEqual(reloaded.getConfig().night, { enabled: true, start: "01:30", end: "06:30" });
  reloaded.resetConfig();
  assert.deepEqual(reloaded.getConfig(), DEFAULT_SLEEP_CONFIG);
  assert.ok(storage.getItem(SLEEP_CONFIG_STORAGE_KEY));
  assert.ok(events.length > 0);
});

test("FullyKioskDisplayBridge handles missing API, brightness save/restore, recovery, and errors", () => {
  // Missing global.fully
  const absent = new FullyKioskDisplayBridge({ fully: null });
  assert.equal(absent.isAvailable(), false);
  assert.equal(absent.enterSleep(0), false);
  assert.equal(absent.exitSleep(), false);
  assert.equal(absent.recoverBrightnessIfAwake(), false);

  // Present mock fully API
  let currentBrightness = 180;
  const calls = [];
  const mockFully = {
    getScreenBrightness: () => currentBrightness,
    setScreenBrightness: (val) => {
      calls.push(val);
      currentBrightness = val;
    },
  };
  const bridge = new FullyKioskDisplayBridge({ fully: mockFully });
  assert.equal(bridge.isAvailable(), true);
  assert.equal(bridge.enterSleep(0), true);
  assert.equal(bridge.isDimmed(), true);
  assert.equal(currentBrightness, 0);
  assert.equal(bridge.exitSleep(), true);
  assert.equal(bridge.isDimmed(), false);
  assert.equal(currentBrightness, 180);
  assert.deepEqual(calls, [0, 180]);

  // Recovery if stuck at 0 on awake startup
  currentBrightness = 0;
  assert.equal(bridge.recoverBrightnessIfAwake(), true);
  assert.equal(currentBrightness, -1);
  assert.equal(bridge.recoverBrightnessIfAwake(), false);

  // Error resilience
  const throwingBridge = new FullyKioskDisplayBridge({
    fully: {
      getScreenBrightness: () => {
        throw new Error("boom");
      },
      setScreenBrightness: () => {
        throw new Error("boom");
      },
    },
  });
  assert.equal(throwingBridge.enterSleep(0), false);
  assert.equal(throwingBridge.recoverBrightnessIfAwake(), false);
});
