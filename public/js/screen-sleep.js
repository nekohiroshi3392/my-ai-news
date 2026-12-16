import { formatDateKey, isWeekendOrHoliday } from "./time-signal.js";

export const SLEEP_CONFIG_STORAGE_KEY = "screenSleepConfig";
export const SKIP_AWAY_DATE_STORAGE_KEY = "screenSleepSkipAwayDate";
export const DEFAULT_UPCOMING_NEWS_LEAD_MS = 2 * 60 * 1000;
export const DEFAULT_POST_PLAYBACK_GRACE_MS = 30 * 1000;
const PAST_SCHEDULED_NEWS_WINDOW_MS = 10 * 60 * 1000;

export const DEFAULT_SLEEP_CONFIG = Object.freeze({
  enabled: true,
  displayMode: "black", // "black" | "dim_clock"
  night: Object.freeze({ enabled: true, start: "02:00", end: "07:00" }),
  weekdayAway: Object.freeze({ enabled: true, start: "09:00", end: "18:00" }),
  tapWakeMinutes: 10,
  fullyBrightnessOnSleep: 0,
});

export function parseTimeToMinutes(value) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  const match = /^(\d{1,2}):(\d{2})$/.exec(trimmed);
  if (!match) return null;
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  if (!Number.isInteger(hour) || !Number.isInteger(minute)) return null;
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return null;
  return hour * 60 + minute;
}

export function normalizeTimeString(value, fallback) {
  const mins = parseTimeToMinutes(value);
  if (mins === null) return fallback;
  const hh = String(Math.floor(mins / 60)).padStart(2, "0");
  const mm = String(mins % 60).padStart(2, "0");
  return `${hh}:${mm}`;
}

function normalizeWindowConfig(rawWindow, defaultWindow) {
  const src = rawWindow && typeof rawWindow === "object" ? rawWindow : {};
  return {
    enabled: typeof src.enabled === "boolean" ? src.enabled : defaultWindow.enabled,
    start: normalizeTimeString(src.start, defaultWindow.start),
    end: normalizeTimeString(src.end, defaultWindow.end),
  };
}

function clampInt(value, min, max, fallback) {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

export function normalizeSleepConfig(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const displayMode =
    src.displayMode === "dim_clock" || src.displayMode === "black"
      ? src.displayMode
      : DEFAULT_SLEEP_CONFIG.displayMode;

  return {
    enabled: typeof src.enabled === "boolean" ? src.enabled : DEFAULT_SLEEP_CONFIG.enabled,
    displayMode,
    night: normalizeWindowConfig(src.night, DEFAULT_SLEEP_CONFIG.night),
    weekdayAway: normalizeWindowConfig(src.weekdayAway, DEFAULT_SLEEP_CONFIG.weekdayAway),
    tapWakeMinutes: clampInt(src.tapWakeMinutes, 1, 180, DEFAULT_SLEEP_CONFIG.tapWakeMinutes),
    fullyBrightnessOnSleep: clampInt(
      src.fullyBrightnessOnSleep,
      0,
      255,
      DEFAULT_SLEEP_CONFIG.fullyBrightnessOnSleep
    ),
  };
}

export function isMinuteInRange(minute, startMin, endMin) {
  if (
    !Number.isInteger(minute) ||
    !Number.isInteger(startMin) ||
    !Number.isInteger(endMin) ||
    minute < 0 ||
    minute >= 1440 ||
    startMin < 0 ||
    startMin >= 1440 ||
    endMin < 0 ||
    endMin >= 1440
  ) {
    return false;
  }
  if (startMin === endMin) return false;
  if (startMin < endMin) {
    return minute >= startMin && minute < endMin;
  }
  // Overnight wrap (e.g., 23:30 -> 07:00)
  return minute >= startMin || minute < endMin;
}

export function evaluateSleepWindow(now, config, holidaySet = new Set()) {
  const cfg = normalizeSleepConfig(config);
  const minute = now.getHours() * 60 + now.getMinutes();

  if (cfg.night.enabled) {
    const startMin = parseTimeToMinutes(cfg.night.start);
    const endMin = parseTimeToMinutes(cfg.night.end);
    if (isMinuteInRange(minute, startMin, endMin)) {
      return {
        inWindow: true,
        reason: "night",
        windowKey: "night",
        startTime: cfg.night.start,
        endTime: cfg.night.end,
      };
    }
  }

  if (cfg.weekdayAway.enabled && !isWeekendOrHoliday(now, holidaySet)) {
    const startMin = parseTimeToMinutes(cfg.weekdayAway.start);
    const endMin = parseTimeToMinutes(cfg.weekdayAway.end);
    if (isMinuteInRange(minute, startMin, endMin)) {
      return {
        inWindow: true,
        reason: "away",
        windowKey: "weekdayAway",
        startTime: cfg.weekdayAway.start,
        endTime: cfg.weekdayAway.end,
      };
    }
  }

  return {
    inWindow: false,
    reason: null,
    windowKey: null,
    startTime: null,
    endTime: null,
  };
}

export function hasUpcomingNewsSoon(
  now,
  programData,
  lastNewsId,
  leadMs = DEFAULT_UPCOMING_NEWS_LEAD_MS
) {
  if (!programData?.scheduled_at) return false;
  if (lastNewsId && programData.id === lastNewsId) return false;
  const scheduledMs = Date.parse(programData.scheduled_at);
  if (Number.isNaN(scheduledMs)) return false;
  const deltaMs = scheduledMs - now.getTime();
  return deltaMs >= -PAST_SCHEDULED_NEWS_WINDOW_MS && deltaMs <= leadMs;
}

function findNextWindowStart(now, config, holidaySet, skipAwayDate) {
  const cfg = normalizeSleepConfig(config);
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const candidates = [];

  for (let dayOffset = 0; dayOffset <= 7; dayOffset++) {
    const dayDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() + dayOffset);
    const dayKey = formatDateKey(dayDate);
    const isHoliday = isWeekendOrHoliday(dayDate, holidaySet);

    if (cfg.night.enabled) {
      const startMin = parseTimeToMinutes(cfg.night.start);
      const endMin = parseTimeToMinutes(cfg.night.end);
      if (startMin !== null && endMin !== null && startMin !== endMin) {
        if (dayOffset > 0 || startMin > nowMin) {
          candidates.push({
            offsetMinutes: dayOffset * 1440 + startMin - nowMin,
            time: cfg.night.start,
          });
        }
      }
    }

    if (cfg.weekdayAway.enabled && !isHoliday && skipAwayDate !== dayKey) {
      const startMin = parseTimeToMinutes(cfg.weekdayAway.start);
      const endMin = parseTimeToMinutes(cfg.weekdayAway.end);
      if (startMin !== null && endMin !== null && startMin !== endMin) {
        if (dayOffset > 0 || startMin > nowMin) {
          candidates.push({
            offsetMinutes: dayOffset * 1440 + startMin - nowMin,
            time: cfg.weekdayAway.start,
          });
        }
      }
    }
  }

  if (candidates.length === 0) return null;
  candidates.sort((a, b) => a.offsetMinutes - b.offsetMinutes);
  return candidates[0].time;
}

export function getNextSleepSummary(now, config, holidaySet = new Set(), skipAwayDate = null) {
  const cfg = normalizeSleepConfig(config);
  if (!cfg.enabled) return "自動スリープ OFF";

  const todayKey = formatDateKey(now);
  const windowInfo = evaluateSleepWindow(now, cfg, holidaySet);

  if (windowInfo.inWindow) {
    if (windowInfo.reason === "night") {
      return `就寝消灯中（${windowInfo.endTime} 復帰）`;
    }
    if (windowInfo.reason === "away") {
      if (skipAwayDate === todayKey) {
        const nextTime = findNextWindowStart(now, cfg, holidaySet, skipAwayDate);
        return nextTime ? `在宅スキップ中（次の消灯 ${nextTime}）` : "在宅スキップ中";
      }
      return `平日留守消灯中（${windowInfo.endTime} 復帰）`;
    }
  }

  const nextTime = findNextWindowStart(now, cfg, holidaySet, skipAwayDate);
  if (!nextTime) return "消灯スケジュールなし";
  return `次の消灯 ${nextTime}`;
}

export class FullyKioskDisplayBridge {
  constructor({ fully = globalThis.fully ?? null } = {}) {
    this.fully = fully;
    this._dimmed = false;
    this._savedBrightness = null;
  }

  isAvailable() {
    return Boolean(this.fully && typeof this.fully.setScreenBrightness === "function");
  }

  isDimmed() {
    return this._dimmed;
  }

  enterSleep(dimLevel = 0) {
    if (!this.isAvailable()) return false;
    const clampedDim = clampInt(dimLevel, 0, 255, 0);
    try {
      if (!this._dimmed) {
        let saved = -1;
        if (typeof this.fully.getScreenBrightness === "function") {
          const current = Number(this.fully.getScreenBrightness());
          if (Number.isFinite(current) && current >= 1 && current <= 255) {
            saved = Math.round(current);
          }
        }
        this._savedBrightness = saved;
      }
      this.fully.setScreenBrightness(clampedDim);
      this._dimmed = true;
      return true;
    } catch (err) {
      console.warn("FullyKioskDisplayBridge.enterSleep failed:", err);
      return false;
    }
  }

  exitSleep() {
    if (!this.isAvailable() || !this._dimmed) return false;
    const restoreValue =
      Number.isInteger(this._savedBrightness) && this._savedBrightness >= 1
        ? this._savedBrightness
        : -1;
    try {
      this.fully.setScreenBrightness(restoreValue);
      this._dimmed = false;
      this._savedBrightness = null;
      return true;
    } catch (err) {
      console.warn("FullyKioskDisplayBridge.exitSleep failed:", err);
      return false;
    }
  }

  recoverBrightnessIfAwake() {
    if (!this.isAvailable() || typeof this.fully.getScreenBrightness !== "function") {
      return false;
    }
    try {
      const current = Number(this.fully.getScreenBrightness());
      if (Number.isFinite(current) && current === 0) {
        this.fully.setScreenBrightness(-1);
        this._dimmed = false;
        this._savedBrightness = null;
        return true;
      }
    } catch (err) {
      console.warn("FullyKioskDisplayBridge.recoverBrightnessIfAwake failed:", err);
    }
    return false;
  }
}

export class ScreenSleepManager {
  constructor({
    storage = globalThis.localStorage ?? null,
    bridge = null,
    postPlaybackGraceMs = DEFAULT_POST_PLAYBACK_GRACE_MS,
    checkIntervalMs = 15 * 1000,
  } = {}) {
    this.storage = storage;
    this.bridge = bridge || new FullyKioskDisplayBridge();
    this.postPlaybackGraceMs = postPlaybackGraceMs;
    this.checkIntervalMs = checkIntervalMs;

    this.holidays = new Set();
    this.config = this._loadConfig();
    this.skipAwayDate = this._loadSkipAwayDate();

    this.manualSleep = false;
    this.tempWakeUntilMs = 0;
    this.postPlaybackUntilMs = 0;

    this._getContext = () => ({});
    this._onStateChange = null;
    this._timerId = null;
    this._lastStateKey = null;
    this._lastState = null;
  }

  _loadConfig() {
    try {
      const raw = this.storage?.getItem(SLEEP_CONFIG_STORAGE_KEY);
      if (!raw) return normalizeSleepConfig(null);
      return normalizeSleepConfig(JSON.parse(raw));
    } catch {
      return normalizeSleepConfig(null);
    }
  }

  _saveConfig() {
    try {
      this.storage?.setItem(SLEEP_CONFIG_STORAGE_KEY, JSON.stringify(this.config));
    } catch {
      // Ignore storage write errors
    }
  }

  _loadSkipAwayDate() {
    try {
      const val = this.storage?.getItem(SKIP_AWAY_DATE_STORAGE_KEY);
      if (typeof val === "string" && /^\d{4}-\d{2}-\d{2}$/.test(val)) {
        return val;
      }
    } catch {
      // Ignore storage read errors
    }
    return null;
  }

  _saveSkipAwayDate(dateStr) {
    try {
      if (dateStr) {
        this.storage?.setItem(SKIP_AWAY_DATE_STORAGE_KEY, dateStr);
      } else {
        this.storage?.removeItem(SKIP_AWAY_DATE_STORAGE_KEY);
      }
    } catch {
      // Ignore storage write errors
    }
  }

  updateHolidays(holidays) {
    if (!Array.isArray(holidays)) return;
    for (const dateStr of holidays) {
      if (typeof dateStr === "string" && /^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
        this.holidays.add(dateStr);
      }
    }
  }

  getConfig() {
    return normalizeSleepConfig(this.config);
  }

  updateConfig(patch) {
    const src = patch && typeof patch === "object" ? patch : {};
    const merged = {
      ...this.config,
      ...src,
      night:
        src.night && typeof src.night === "object"
          ? { ...this.config.night, ...src.night }
          : this.config.night,
      weekdayAway:
        src.weekdayAway && typeof src.weekdayAway === "object"
          ? { ...this.config.weekdayAway, ...src.weekdayAway }
          : this.config.weekdayAway,
    };
    this.config = normalizeSleepConfig(merged);
    this._saveConfig();
    this.evaluateNow();
    return this.getConfig();
  }

  resetConfig() {
    this.config = normalizeSleepConfig(null);
    this._saveConfig();
    this.evaluateNow();
    return this.getConfig();
  }

  isSkipAwayToday(now = new Date()) {
    return Boolean(this.skipAwayDate && this.skipAwayDate === formatDateKey(now));
  }

  setSkipAwayToday(skip, now = new Date()) {
    const nextDate = skip ? formatDateKey(now) : null;
    this.skipAwayDate = nextDate;
    this._saveSkipAwayDate(nextDate);
    this.evaluateNow(now);
    return this.isSkipAwayToday(now);
  }

  computeState(now = new Date(), context = {}) {
    const nowMs = now.getTime();
    const isPlaying = Boolean(context?.isPlaying);
    const latestProgramData = context?.latestProgramData ?? null;
    const lastNewsId = context?.lastNewsId ?? null;

    const windowInfo = evaluateSleepWindow(now, this.config, this.holidays);
    const skipAwayToday = this.isSkipAwayToday(now);
    const tempWakeRemainingMs = Math.max(0, this.tempWakeUntilMs - nowMs);
    const base = {
      displayMode: this.config.displayMode,
      windowInfo,
      skipAwayToday,
      tempWakeRemainingMs,
      manualSleep: this.manualSleep,
      fullyBridgeAvailable: this.bridge.isAvailable(),
    };

    if (isPlaying) {
      return { ...base, shouldSleep: false, reason: null, endTime: null, wakeReason: "playing" };
    }
    if (hasUpcomingNewsSoon(now, latestProgramData, lastNewsId)) {
      return {
        ...base,
        shouldSleep: false,
        reason: null,
        endTime: null,
        wakeReason: "upcoming_news",
      };
    }
    if (this.postPlaybackUntilMs > nowMs) {
      return {
        ...base,
        shouldSleep: false,
        reason: null,
        endTime: null,
        wakeReason: "post_playback",
      };
    }
    if (this.manualSleep) {
      return {
        ...base,
        shouldSleep: true,
        reason: "manual",
        endTime: windowInfo.inWindow ? windowInfo.endTime : null,
        wakeReason: null,
      };
    }
    if (!this.config.enabled) {
      return { ...base, shouldSleep: false, reason: null, endTime: null, wakeReason: "disabled" };
    }
    if (!windowInfo.inWindow) {
      return {
        ...base,
        shouldSleep: false,
        reason: null,
        endTime: null,
        wakeReason: "outside_window",
      };
    }
    if (windowInfo.reason === "away" && skipAwayToday) {
      return {
        ...base,
        shouldSleep: false,
        reason: null,
        endTime: null,
        wakeReason: "skip_away_today",
      };
    }
    if (tempWakeRemainingMs > 0) {
      return {
        ...base,
        shouldSleep: false,
        reason: null,
        endTime: null,
        wakeReason: "tap_wake",
      };
    }

    return {
      ...base,
      shouldSleep: true,
      reason: windowInfo.reason,
      endTime: windowInfo.endTime,
      wakeReason: null,
    };
  }

  _stateSignature(state) {
    const tempWakeMinutesBucket =
      state.tempWakeRemainingMs > 0 ? Math.ceil(state.tempWakeRemainingMs / 60000) : 0;
    return [
      state.shouldSleep ? 1 : 0,
      state.displayMode,
      state.reason || "",
      state.endTime || "",
      state.wakeReason || "",
      state.skipAwayToday ? 1 : 0,
      tempWakeMinutesBucket,
      state.manualSleep ? 1 : 0,
    ].join("|");
  }

  evaluateNow(now = new Date(), contextOverride = null) {
    const context = contextOverride ?? this._getContext();
    const state = this.computeState(now, context);

    if (!state.windowInfo.inWindow && this.tempWakeUntilMs > 0) {
      this.tempWakeUntilMs = 0;
      state.tempWakeRemainingMs = 0;
    }

    if (state.shouldSleep) {
      this.bridge.enterSleep(this.config.fullyBrightnessOnSleep);
    } else {
      this.bridge.exitSleep();
    }

    const sig = this._stateSignature(state);
    const changed = sig !== this._lastStateKey;
    this._lastStateKey = sig;
    this._lastState = state;

    if (changed && typeof this._onStateChange === "function") {
      this._onStateChange(state);
    }
    return state;
  }

  enterManualSleep(now = new Date()) {
    this.manualSleep = true;
    this.tempWakeUntilMs = 0;
    this.postPlaybackUntilMs = 0;
    return this.evaluateNow(now);
  }

  handleUserTapWake(now = new Date()) {
    const nowMs = now.getTime();
    this.manualSleep = false;
    const windowInfo = evaluateSleepWindow(now, this.config, this.holidays);
    const awaySkipped = windowInfo.reason === "away" && this.isSkipAwayToday(now);
    if (this.config.enabled && windowInfo.inWindow && !awaySkipped) {
      this.tempWakeUntilMs = nowMs + this.config.tapWakeMinutes * 60 * 1000;
    }
    return this.evaluateNow(now);
  }

  extendTempWakeIfActive(now = new Date()) {
    const nowMs = now.getTime();
    if (this.tempWakeUntilMs > nowMs) {
      this.tempWakeUntilMs = nowMs + this.config.tapWakeMinutes * 60 * 1000;
      return this.evaluateNow(now);
    }
    return this._lastState;
  }

  notifyPlaybackStart(now = new Date()) {
    this.manualSleep = false;
    this.postPlaybackUntilMs = 0;
    const baseContext = this._getContext();
    return this.evaluateNow(now, { ...baseContext, isPlaying: true });
  }

  notifyPlaybackEnd(now = new Date()) {
    if (this.manualSleep) {
      return this.evaluateNow(now);
    }
    this.postPlaybackUntilMs = now.getTime() + this.postPlaybackGraceMs;
    return this.evaluateNow(now);
  }

  notifyPlaybackBlocked(now = new Date()) {
    const nowMs = now.getTime();
    this.manualSleep = false;
    this.postPlaybackUntilMs = 0;
    const windowInfo = evaluateSleepWindow(now, this.config, this.holidays);
    const awaySkipped = windowInfo.reason === "away" && this.isSkipAwayToday(now);
    if (this.config.enabled && windowInfo.inWindow && !awaySkipped) {
      this.tempWakeUntilMs = Math.max(
        this.tempWakeUntilMs,
        nowMs + this.config.tapWakeMinutes * 60 * 1000
      );
    }
    return this.evaluateNow(now);
  }

  start(getContext, onStateChange) {
    this.stop();
    this._getContext = typeof getContext === "function" ? getContext : () => ({});
    this._onStateChange = typeof onStateChange === "function" ? onStateChange : null;
    this._lastStateKey = null;

    const state = this.evaluateNow(new Date());
    if (!state.shouldSleep) {
      this.bridge.recoverBrightnessIfAwake();
    }
    this._timerId = setInterval(() => this.evaluateNow(new Date()), this.checkIntervalMs);
    return state;
  }

  stop() {
    if (this._timerId !== null) {
      clearInterval(this._timerId);
      this._timerId = null;
    }
  }
}
