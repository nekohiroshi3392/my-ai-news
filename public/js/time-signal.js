export const SCHEDULED_HOURS = [1, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23];

const LAST_TIME_SIGNAL_KEY = "lastTimeSignalKey";
const DEFAULT_NEWS_GUARD_WINDOW_MS = 5 * 60 * 1000;

export function formatDateKey(date) {
  const yyyy = date.getFullYear();
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

export function formatHourKey(date) {
  const hh = String(date.getHours()).padStart(2, "0");
  return `${formatDateKey(date)}-${hh}`;
}

export function formatTimeAnnouncementText(hour) {
  if (hour < 12) {
    return `午前${hour}時をお知らせします。`;
  }
  if (hour === 12) {
    return "午後12時をお知らせします。";
  }
  return `午後${hour - 12}時をお知らせします。`;
}

export function isWeekendOrHoliday(date, holidaySet = new Set()) {
  const day = date.getDay();
  if (day === 0 || day === 6) return true;
  return holidaySet.has(formatDateKey(date));
}

export function isNewsBroadcastHour(date, holidaySet = new Set()) {
  const hour = date.getHours();
  if (hour === 0 || hour === 21) return true;
  const holidayOrWeekend = isWeekendOrHoliday(date, holidaySet);
  if (hour === 8 && !holidayOrWeekend) return true;
  if (hour === 12 && holidayOrWeekend) return true;
  return false;
}

export function isTimeSignalScheduledHour(date, holidaySet = new Set()) {
  if (isNewsBroadcastHour(date, holidaySet)) return false;
  const hour = date.getHours();
  if (hour === 1 || (hour >= 20 && hour <= 23)) {
    return true;
  }
  if (isWeekendOrHoliday(date, holidaySet) && hour >= 9 && hour <= 19) {
    return true;
  }
  return false;
}

export function hasPendingNewsNear(
  now,
  programData,
  lastNewsId,
  windowMs = DEFAULT_NEWS_GUARD_WINDOW_MS
) {
  if (!programData?.scheduled_at) return false;
  if (lastNewsId && programData.id === lastNewsId) return false;
  const scheduledMs = Date.parse(programData.scheduled_at);
  if (Number.isNaN(scheduledMs)) return false;
  return Math.abs(now.getTime() - scheduledMs) <= windowMs;
}

export function msUntilNextTopOfHour(now) {
  const elapsedInHourMs =
    now.getMinutes() * 60 * 1000 + now.getSeconds() * 1000 + now.getMilliseconds();
  return 60 * 60 * 1000 - elapsedInHourMs;
}

export class TimeSignalManager {
  constructor({
    storage = globalThis.localStorage ?? null,
    fetchImpl = globalThis.fetch?.bind(globalThis),
    graceSeconds = 45,
  } = {}) {
    this.storage = storage;
    this.fetchImpl = fetchImpl;
    this.graceSeconds = graceSeconds;

    this.speaker = "caster";
    this.hoursMap = new Map();
    this.holidays = new Set();
    this.attemptedHourKey = null;
    this.topOfHourTimer = null;
    this.heartbeatTimer = null;
  }

  updateHolidays(holidays) {
    if (!Array.isArray(holidays)) return;
    for (const dateStr of holidays) {
      if (typeof dateStr === "string" && /^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
        this.holidays.add(dateStr);
      }
    }
  }

  async loadManifest() {
    if (!this.fetchImpl) return false;
    try {
      const res = await this.fetchImpl(`audio/time/manifest.json?t=${Date.now()}`);
      if (!res.ok) return false;
      const data = await res.json();
      if (data.speaker) {
        this.speaker = data.speaker;
      }
      if (data.hours && typeof data.hours === "object") {
        this.hoursMap.clear();
        for (const [hourKey, entry] of Object.entries(data.hours)) {
          if (entry && entry.audio) {
            this.hoursMap.set(String(hourKey), {
              audio: entry.audio,
              text: entry.text || formatTimeAnnouncementText(Number(hourKey)),
              speaker: entry.speaker || this.speaker,
            });
          }
        }
      }
      this.updateHolidays(data.holidays);
      return true;
    } catch {
      return false;
    }
  }

  getAnnouncement(hour) {
    const entry = this.hoursMap.get(String(hour));
    if (entry) return entry;
    const hh = String(hour).padStart(2, "0");
    return {
      audio: `audio/time/${hh}.wav`,
      text: formatTimeAnnouncementText(hour),
      speaker: this.speaker,
    };
  }

  shouldTriggerNow(now, { isPlaying = false, latestProgramData = null, lastNewsId = null } = {}) {
    if (isPlaying) return false;
    if (now.getMinutes() !== 0 || now.getSeconds() > this.graceSeconds) {
      return false;
    }
    if (!isTimeSignalScheduledHour(now, this.holidays)) {
      return false;
    }
    if (hasPendingNewsNear(now, latestProgramData, lastNewsId)) {
      return false;
    }

    const hourKey = formatHourKey(now);
    if (this.attemptedHourKey === hourKey) return false;
    try {
      if (this.storage?.getItem(LAST_TIME_SIGNAL_KEY) === hourKey) {
        return false;
      }
    } catch {
      // Ignore storage read errors in restricted contexts
    }
    return true;
  }

  markAttempted(date) {
    this.attemptedHourKey = formatHourKey(date);
  }

  markPlayed(date) {
    const hourKey = formatHourKey(date);
    this.attemptedHourKey = hourKey;
    try {
      this.storage?.setItem(LAST_TIME_SIGNAL_KEY, hourKey);
    } catch {
      // Ignore storage write errors
    }
  }

  start(onCheck) {
    this.stop();
    const scheduleExactTopOfHour = () => {
      const waitMs = msUntilNextTopOfHour(new Date()) + 50;
      this.topOfHourTimer = setTimeout(() => {
        onCheck();
        scheduleExactTopOfHour();
      }, waitMs);
    };
    scheduleExactTopOfHour();
    this.heartbeatTimer = setInterval(onCheck, 20 * 1000);
    onCheck();
  }

  stop() {
    if (this.topOfHourTimer !== null) {
      clearTimeout(this.topOfHourTimer);
      this.topOfHourTimer = null;
    }
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }
}
