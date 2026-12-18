export const BGM_CONFIG_STORAGE_KEY = "myAiNews.bgmConfig.v1";

export const DEFAULT_BGM_CONFIG = Object.freeze({
  enabled: true,
  masterVolume: 1.0,
});

export const DEFAULT_BGM_MANIFEST = Object.freeze({
  openingDurationMs: 10000,
  crossfadeMs: 2000,
  outroHoldMs: 700,
  outroFadeOutMs: 1800,
  tracks: {
    opening: {
      src: "audio/bgm/opening.mp3",
      volume: 0.82,
      startSec: 0,
      loop: false,
      label: "オープニング",
    },
    news: {
      src: "audio/bgm/news.mp3",
      volume: 0.36,
      startSec: 30,
      loop: true,
      label: "ニュース",
    },
    weather: {
      src: "audio/bgm/weather.mp3",
      volume: 0.42,
      startSec: 0,
      loop: true,
      label: "お天気",
    },
    ending: {
      src: "audio/bgm/ending.mp3",
      volume: 0.45,
      outroVolume: 0.68,
      startSec: 0,
      loop: true,
      label: "エンディング",
    },
  },
});

function clamp01(value, fallback = 1.0) {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(0, Math.min(1, num));
}

function clampNonNegMs(value, fallback) {
  const num = Number(value);
  if (!Number.isFinite(num) || num < 0) return fallback;
  return Math.round(num);
}

function clampNonNegSec(value, fallback = 0) {
  const num = Number(value);
  if (!Number.isFinite(num) || num < 0) return fallback;
  return num;
}

export function normalizeBgmConfig(raw) {
  const source = raw && typeof raw === "object" ? raw : {};
  return {
    enabled:
      typeof source.enabled === "boolean"
        ? source.enabled
        : DEFAULT_BGM_CONFIG.enabled,
    masterVolume: clamp01(source.masterVolume, DEFAULT_BGM_CONFIG.masterVolume),
  };
}

export function normalizeBgmManifest(raw) {
  const source = raw && typeof raw === "object" ? raw : {};
  const rawTracks =
    source.tracks && typeof source.tracks === "object" ? source.tracks : {};

  const tracks = {};
  const allKeys = new Set([
    ...Object.keys(DEFAULT_BGM_MANIFEST.tracks),
    ...Object.keys(rawTracks),
  ]);

  for (const key of allKeys) {
    const base = DEFAULT_BGM_MANIFEST.tracks[key] || {};
    const custom =
      rawTracks[key] && typeof rawTracks[key] === "object" ? rawTracks[key] : {};
    const merged = {
      src:
        custom.src === null || typeof custom.src === "string"
          ? custom.src
          : base.src ?? null,
      volume: clamp01(custom.volume, base.volume ?? 0.15),
      startSec: clampNonNegSec(custom.startSec, base.startSec ?? 0),
      loop:
        typeof custom.loop === "boolean"
          ? custom.loop
          : typeof base.loop === "boolean"
            ? base.loop
            : true,
      label:
        typeof custom.label === "string" && custom.label.trim()
          ? custom.label.trim()
          : base.label || key,
    };
    const rawOutro = custom.outroVolume ?? base.outroVolume;
    if (rawOutro !== undefined && rawOutro !== null) {
      merged.outroVolume = clamp01(rawOutro, merged.volume);
    }
    tracks[key] = merged;
  }

  return {
    openingDurationMs: clampNonNegMs(
      source.openingDurationMs,
      DEFAULT_BGM_MANIFEST.openingDurationMs
    ),
    crossfadeMs: clampNonNegMs(
      source.crossfadeMs,
      DEFAULT_BGM_MANIFEST.crossfadeMs
    ),
    outroHoldMs: clampNonNegMs(
      source.outroHoldMs,
      DEFAULT_BGM_MANIFEST.outroHoldMs
    ),
    outroFadeOutMs: clampNonNegMs(
      source.outroFadeOutMs,
      DEFAULT_BGM_MANIFEST.outroFadeOutMs
    ),
    tracks,
  };
}

export function resolveTrackKeyForScene(scene, manifest = DEFAULT_BGM_MANIFEST) {
  const tracks = manifest?.tracks || {};
  switch (scene) {
    case "opening":
      return "opening";
    case "studio":
    case "discussion":
      return "news";
    case "economy":
      return tracks.economy?.src ? "economy" : "news";
    case "sports":
      return tracks.sports?.src ? "sports" : "news";
    case "weather_map":
      return "weather";
    case "sns_trend":
      return "ending";
    case "idle":
    case "time_signal":
    default:
      return null;
  }
}

export function computeTrackGain(
  trackVolume,
  masterVolume,
  enabled = true
) {
  if (!enabled) return 0;
  return clamp01(trackVolume, 0) * clamp01(masterVolume, 1);
}

class BrowserAudioDeck {
  constructor(getAudioGraph) {
    this.audio = new Audio();
    this.audio.preload = "auto";
    this._getAudioGraph = getAudioGraph;
    this._gainNode = null;
    this._sourceNode = null;
    this._graphAttempted = false;
    this._fadeTimerId = null;
    this._currentGain = 0;
    this._endedHandler = null;
    this._errorHandler = null;
    this._metadataHandler = null;
    this._metadataTimerId = null;
    this._playSeq = 0;
  }

  _ensureGainNode() {
    if (this._gainNode || this._graphAttempted) return;
    this._graphAttempted = true;
    const graph = this._getAudioGraph();
    if (!graph || !graph.ctx || !graph.masterGain) return;
    try {
      this._sourceNode = graph.ctx.createMediaElementSource(this.audio);
      this._gainNode = graph.ctx.createGain();
      this._gainNode.gain.setValueAtTime(0, graph.ctx.currentTime);
      this._sourceNode.connect(this._gainNode);
      this._gainNode.connect(graph.masterGain);
    } catch (err) {
      console.warn("BGM Web Audio deck init failed; falling back to element volume:", err);
      this._gainNode = null;
    }
  }

  _clearFadeTimer() {
    if (this._fadeTimerId !== null) {
      clearInterval(this._fadeTimerId);
      this._fadeTimerId = null;
    }
  }

  _clearListeners() {
    if (this._endedHandler) {
      this.audio.removeEventListener("ended", this._endedHandler);
      this._endedHandler = null;
    }
    if (this._errorHandler) {
      this.audio.removeEventListener("error", this._errorHandler);
      this._errorHandler = null;
    }
    if (this._metadataHandler) {
      this.audio.removeEventListener("loadedmetadata", this._metadataHandler);
      this._metadataHandler = null;
    }
    if (this._metadataTimerId !== null) {
      clearTimeout(this._metadataTimerId);
      this._metadataTimerId = null;
    }
  }

  _seekSafely(sec) {
    if (!Number.isFinite(sec) || sec <= 0) return;
    try {
      const dur = this.audio.duration;
      const clamped =
        Number.isFinite(dur) && dur > 0.2 ? Math.min(sec, Math.max(0, dur - 0.1)) : sec;
      this.audio.currentTime = clamped;
    } catch {
      // ignore if browser refuses seek
    }
  }

  _waitForMetadata(seq, timeoutMs = 3000) {
    if (this.audio.readyState >= 1) return Promise.resolve(true);
    return new Promise((resolve) => {
      let done = false;
      const finish = (ok) => {
        if (done) return;
        done = true;
        if (this._metadataHandler) {
          this.audio.removeEventListener("loadedmetadata", this._metadataHandler);
          this._metadataHandler = null;
        }
        if (this._metadataTimerId !== null) {
          clearTimeout(this._metadataTimerId);
          this._metadataTimerId = null;
        }
        resolve(ok && seq === this._playSeq);
      };
      this._metadataHandler = () => finish(true);
      this.audio.addEventListener("loadedmetadata", this._metadataHandler, { once: true });
      this._metadataTimerId = setTimeout(() => finish(false), timeoutMs);
    });
  }

  setGainImmediate(value) {
    const target = clamp01(value, 0);
    this._clearFadeTimer();
    this._currentGain = target;
    const graph = this._getAudioGraph();
    if (this._gainNode && graph?.ctx) {
      const now = graph.ctx.currentTime;
      this._gainNode.gain.cancelScheduledValues(now);
      this._gainNode.gain.setValueAtTime(target, now);
      this.audio.volume = 1;
    } else {
      this.audio.volume = target;
    }
  }

  rampGain(targetValue, durationMs) {
    const target = clamp01(targetValue, 0);
    const ms = Math.max(0, Number(durationMs) || 0);
    if (ms === 0) {
      this.setGainImmediate(target);
      return;
    }

    this._clearFadeTimer();
    const graph = this._getAudioGraph();
    if (this._gainNode && graph?.ctx && graph.ctx.state === "running") {
      const now = graph.ctx.currentTime;
      this._gainNode.gain.cancelScheduledValues(now);
      this._gainNode.gain.setValueAtTime(this._currentGain, now);
      this._gainNode.gain.linearRampToValueAtTime(target, now + ms / 1000);
      this._currentGain = target;
      return;
    }

    const startGain = this._currentGain;
    const startTime = Date.now();
    const stepMs = 40;
    this._fadeTimerId = setInterval(() => {
      const elapsed = Date.now() - startTime;
      const ratio = Math.min(1, elapsed / ms);
      const val = startGain + (target - startGain) * ratio;
      this._currentGain = val;
      if (this._gainNode && graph?.ctx) {
        this._gainNode.gain.setValueAtTime(val, graph.ctx.currentTime);
      } else {
        this.audio.volume = clamp01(val, 0);
      }
      if (ratio >= 1) {
        this._clearFadeTimer();
      }
    }, stepMs);
  }

  async play(src, { loop = true, startSec = 0, initialGain = 0, onEnded = null } = {}) {
    this._playSeq += 1;
    const seq = this._playSeq;
    this._clearListeners();
    this._ensureGainNode();

    const graph = this._getAudioGraph();
    if (graph?.ctx && graph.ctx.state === "suspended") {
      try {
        await Promise.race([
          graph.ctx.resume(),
          new Promise((resolve) => setTimeout(resolve, 250)),
        ]);
      } catch {
        // play() below handles NotAllowedError if still suspended/blocked
      }
    }

    if (seq !== this._playSeq) return "stopped";

    const safeStartSec = clampNonNegSec(startSec, 0);
    const shouldCustomLoop = Boolean(loop) && safeStartSec > 0;
    this.audio.loop = Boolean(loop) && !shouldCustomLoop;
    this.setGainImmediate(safeStartSec > 0 ? 0 : initialGain);
    this.audio.src = src;
    this.audio.currentTime = 0;

    const startResult = await new Promise((resolve) => {
      let settled = false;
      const settle = (status) => {
        if (settled) return;
        settled = true;
        resolve(status);
      };

      this._endedHandler = () => {
        if (seq !== this._playSeq) return;
        if (shouldCustomLoop) {
          this._seekSafely(safeStartSec);
          try {
            const p = this.audio.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          } catch {
            // ignore
          }
          return;
        }
        if (typeof onEnded === "function") onEnded();
      };
      this._errorHandler = () => {
        settle("missing");
      };

      this.audio.addEventListener("ended", this._endedHandler);
      this.audio.addEventListener("error", this._errorHandler);

      try {
        const playPromise = this.audio.play();
        if (playPromise && typeof playPromise.then === "function") {
          playPromise
            .then(() => settle("ok"))
            .catch((err) => {
              if (err && err.name === "NotAllowedError") {
                settle("blocked");
              } else {
                settle("missing");
              }
            });
        } else {
          settle("ok");
        }
      } catch (err) {
        if (err && err.name === "NotAllowedError") {
          settle("blocked");
        } else {
          settle("missing");
        }
      }
    });

    if (seq !== this._playSeq) {
      return "stopped";
    }
    if (startResult !== "ok") {
      return startResult;
    }

    if (safeStartSec > 0) {
      await this._waitForMetadata(seq);
      if (seq !== this._playSeq) {
        return "stopped";
      }
      this._seekSafely(safeStartSec);
      this.setGainImmediate(initialGain);
    }

    return "ok";
  }

  stop() {
    this._playSeq += 1;
    this._clearFadeTimer();
    this._clearListeners();
    this.setGainImmediate(0);
    try {
      this.audio.pause();
      this.audio.currentTime = 0;
    } catch {
      // ignore
    }
  }
}

export class BgmManager {
  constructor({
    storage = globalThis.localStorage,
    fetchImpl = globalThis.fetch,
    deckFactory = null,
  } = {}) {
    this.storage = storage || null;
    this.fetchImpl = typeof fetchImpl === "function" ? fetchImpl.bind(globalThis) : null;
    this.manifest = normalizeBgmManifest(DEFAULT_BGM_MANIFEST);
    this.config = this._loadConfig();

    this._audioCtx = null;
    this._masterGain = null;
    this._graphFailed = false;

    const createDeck =
      typeof deckFactory === "function"
        ? () => deckFactory()
        : () => new BrowserAudioDeck(() => this._ensureAudioGraph());

    this._decks = [createDeck(), createDeck()];
    this._activeDeckIndex = -1;
    this._activeTrackKey = null;

    this._operationId = 0;
    this._pendingTimers = new Set();
    this._pendingResolvers = new Set();
    this._transitionChain = Promise.resolve();
  }

  _ensureAudioGraph() {
    if (this._graphFailed) return null;
    if (this._audioCtx && this._masterGain) {
      return { ctx: this._audioCtx, masterGain: this._masterGain };
    }
    try {
      const Ctx = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!Ctx) {
        this._graphFailed = true;
        return null;
      }
      this._audioCtx = new Ctx();
      this._masterGain = this._audioCtx.createGain();
      this._masterGain.gain.setValueAtTime(1, this._audioCtx.currentTime);
      this._masterGain.connect(this._audioCtx.destination);
      return { ctx: this._audioCtx, masterGain: this._masterGain };
    } catch (err) {
      console.warn("BGM AudioContext init failed:", err);
      this._graphFailed = true;
      return null;
    }
  }

  _loadConfig() {
    if (!this.storage) return normalizeBgmConfig(DEFAULT_BGM_CONFIG);
    try {
      const raw = this.storage.getItem(BGM_CONFIG_STORAGE_KEY);
      if (!raw) return normalizeBgmConfig(DEFAULT_BGM_CONFIG);
      return normalizeBgmConfig(JSON.parse(raw));
    } catch {
      return normalizeBgmConfig(DEFAULT_BGM_CONFIG);
    }
  }

  _saveConfig() {
    if (!this.storage) return;
    try {
      this.storage.setItem(BGM_CONFIG_STORAGE_KEY, JSON.stringify(this.config));
    } catch {
      // ignore storage quota errors
    }
  }

  getConfig() {
    return { ...this.config };
  }

  updateConfig(patch) {
    const next = normalizeBgmConfig({ ...this.config, ...(patch || {}) });
    this.config = next;
    this._saveConfig();

    if (!next.enabled) {
      this.stopImmediate();
      return this.getConfig();
    }

    if (this._activeDeckIndex >= 0 && this._activeTrackKey) {
      const track = this.manifest.tracks[this._activeTrackKey];
      const activeDeck = this._decks[this._activeDeckIndex];
      if (track && activeDeck) {
        const gain = computeTrackGain(track.volume, this.config.masterVolume, true);
        activeDeck.rampGain(gain, 120);
      }
    }
    return this.getConfig();
  }

  resetConfig() {
    this.config = normalizeBgmConfig(DEFAULT_BGM_CONFIG);
    this._saveConfig();
    if (this._activeDeckIndex >= 0 && this._activeTrackKey) {
      const track = this.manifest.tracks[this._activeTrackKey];
      const activeDeck = this._decks[this._activeDeckIndex];
      if (track && activeDeck) {
        const gain = computeTrackGain(track.volume, this.config.masterVolume, true);
        activeDeck.rampGain(gain, 120);
      }
    }
    return this.getConfig();
  }

  async loadManifest(url = "audio/bgm/manifest.json") {
    if (!this.fetchImpl) return this.manifest;
    try {
      const res = await this.fetchImpl(url, { cache: "no-store" });
      if (!res.ok) return this.manifest;
      const json = await res.json();
      this.manifest = normalizeBgmManifest(json);
    } catch {
      // Keep default manifest on fetch/parse error
    }
    return this.manifest;
  }

  async probeTracks() {
    const tracks = this.manifest.tracks || {};
    const keys = Object.keys(tracks).filter((k) => Boolean(tracks[k]?.src));
    const statuses = {};

    if (!this.fetchImpl || keys.length === 0) {
      return {
        total: keys.length,
        ready: 0,
        missingKeys: keys,
        statuses,
      };
    }

    await Promise.all(
      keys.map(async (key) => {
        const src = tracks[key].src;
        try {
          const res = await this.fetchImpl(src, { method: "HEAD", cache: "no-store" });
          statuses[key] = res.ok;
        } catch {
          statuses[key] = false;
        }
      })
    );

    const ready = keys.filter((k) => statuses[k]).length;
    const missingKeys = keys.filter((k) => !statuses[k]);
    return {
      total: keys.length,
      ready,
      missingKeys,
      statuses,
    };
  }

  _scheduleTimeout(fn, ms) {
    const id = setTimeout(() => {
      this._pendingTimers.delete(id);
      fn();
    }, ms);
    this._pendingTimers.add(id);
    return id;
  }

  _clearPendingWaits(reason = "stopped") {
    for (const id of this._pendingTimers) {
      clearTimeout(id);
    }
    this._pendingTimers.clear();
    for (const resolve of this._pendingResolvers) {
      resolve(reason);
    }
    this._pendingResolvers.clear();
  }

  _waitCancellable(ms, opId) {
    if (opId !== this._operationId) return Promise.resolve("stopped");
    return new Promise((resolve) => {
      let settled = false;
      const finish = (status) => {
        if (settled) return;
        settled = true;
        this._pendingResolvers.delete(finish);
        resolve(status);
      };
      this._pendingResolvers.add(finish);
      this._scheduleTimeout(() => finish("ok"), ms);
    });
  }

  stopImmediate() {
    this._operationId += 1;
    this._clearPendingWaits("stopped");
    for (const deck of this._decks) {
      deck.stop();
    }
    this._activeDeckIndex = -1;
    this._activeTrackKey = null;
  }

  async playOpening() {
    if (!this.config.enabled) return "skipped";
    const track = this.manifest.tracks.opening;
    if (!track?.src) return "skipped";

    this.stopImmediate();
    const opId = this._operationId;
    const deckIndex = 0;
    const deck = this._decks[deckIndex];
    const targetGain = computeTrackGain(track.volume, this.config.masterVolume, true);

    let endedResolve = null;
    const endedPromise = new Promise((resolve) => {
      endedResolve = resolve;
      this._pendingResolvers.add(resolve);
    });

    const playStatus = await deck.play(track.src, {
      loop: false,
      startSec: track.startSec || 0,
      initialGain: 0,
      onEnded: () => {
        if (endedResolve) {
          this._pendingResolvers.delete(endedResolve);
          endedResolve("ended");
        }
      },
    });

    if (opId !== this._operationId) {
      deck.stop();
      return "stopped";
    }
    if (playStatus !== "ok") {
      deck.stop();
      return playStatus;
    }

    this._activeDeckIndex = deckIndex;
    this._activeTrackKey = "opening";
    deck.rampGain(targetGain, 120);

    const durationMs = this.manifest.openingDurationMs;
    if (durationMs <= 0) {
      return "ok";
    }

    const waitOutcome = await Promise.race([
      this._waitCancellable(durationMs, opId),
      endedPromise,
    ]);

    if (endedResolve) {
      this._pendingResolvers.delete(endedResolve);
    }

    if (opId !== this._operationId || waitOutcome === "stopped") {
      return "stopped";
    }
    return "ok";
  }

  transitionForScene(scene, { fadeMs } = {}) {
    const run = this._transitionChain.then(() =>
      this._transitionForSceneImpl(scene, { fadeMs })
    );
    this._transitionChain = run.catch(() => {});
    return run;
  }

  async _transitionForSceneImpl(scene, { fadeMs } = {}) {
    if (!this.config.enabled) return "skipped";

    const trackKey = resolveTrackKeyForScene(scene, this.manifest);
    if (!trackKey) {
      await this.fadeOutAndStop(fadeMs ?? this.manifest.crossfadeMs);
      return "ok";
    }

    if (this._activeTrackKey === trackKey && this._activeDeckIndex >= 0) {
      return "ok";
    }

    const track = this.manifest.tracks[trackKey];
    if (!track?.src) {
      await this.fadeOutAndStop(fadeMs ?? this.manifest.crossfadeMs);
      return "missing";
    }

    const opId = this._operationId;
    const prevDeckIndex = this._activeDeckIndex;
    const prevDeck = prevDeckIndex >= 0 ? this._decks[prevDeckIndex] : null;
    const nextDeckIndex = prevDeckIndex === 0 ? 1 : 0;
    const nextDeck = this._decks[nextDeckIndex];
    const effectiveFadeMs = clampNonNegMs(fadeMs, this.manifest.crossfadeMs);
    const targetGain = computeTrackGain(track.volume, this.config.masterVolume, true);

    const playStatus = await nextDeck.play(track.src, {
      loop: track.loop !== false,
      startSec: track.startSec || 0,
      initialGain: 0,
    });

    if (opId !== this._operationId) {
      nextDeck.stop();
      return "stopped";
    }

    if (playStatus !== "ok") {
      nextDeck.stop();
      if (prevDeck) {
        prevDeck.rampGain(0, Math.min(400, effectiveFadeMs));
        this._scheduleTimeout(() => {
          if (opId === this._operationId && this._activeDeckIndex !== prevDeckIndex) {
            prevDeck.stop();
          }
        }, Math.min(420, effectiveFadeMs + 20));
      }
      this._activeDeckIndex = -1;
      this._activeTrackKey = null;
      return playStatus;
    }

    this._activeDeckIndex = nextDeckIndex;
    this._activeTrackKey = trackKey;
    nextDeck.rampGain(targetGain, effectiveFadeMs);

    if (prevDeck && prevDeck !== nextDeck) {
      prevDeck.rampGain(0, effectiveFadeMs);
      this._scheduleTimeout(() => {
        if (opId === this._operationId && this._activeDeckIndex !== prevDeckIndex) {
          prevDeck.stop();
        }
      }, effectiveFadeMs + 40);
    }

    return "ok";
  }

  async fadeOutAndStop(fadeMs = 800) {
    if (this._activeDeckIndex < 0) return "skipped";
    const opId = this._operationId;
    const deck = this._decks[this._activeDeckIndex];
    const ms = Math.max(0, Number(fadeMs) || 0);

    if (deck && ms > 0) {
      deck.rampGain(0, ms);
      const waitRes = await this._waitCancellable(ms + 40, opId);
      if (opId !== this._operationId || waitRes === "stopped") {
        return "stopped";
      }
    }
    if (deck) deck.stop();
    this._activeDeckIndex = -1;
    this._activeTrackKey = null;
    return "ok";
  }

  async playOutroAndStop({ holdMs, fadeOutMs } = {}) {
    if (!this.config.enabled || this._activeDeckIndex < 0) {
      return "skipped";
    }

    const opId = this._operationId;
    const deck = this._decks[this._activeDeckIndex];
    const trackKey = this._activeTrackKey;
    const effectiveHoldMs = clampNonNegMs(holdMs, this.manifest.outroHoldMs);
    const effectiveFadeOutMs = clampNonNegMs(
      fadeOutMs,
      this.manifest.outroFadeOutMs
    );

    if (trackKey === "ending") {
      const endingTrack = this.manifest.tracks.ending;
      const outroVol = endingTrack?.outroVolume ?? endingTrack?.volume ?? 0.24;
      const outroGain = computeTrackGain(outroVol, this.config.masterVolume, true);
      deck.rampGain(outroGain, 400);

      if (effectiveHoldMs > 0) {
        const holdRes = await this._waitCancellable(effectiveHoldMs, opId);
        if (opId !== this._operationId || holdRes === "stopped") {
          return "stopped";
        }
      }
      return await this.fadeOutAndStop(effectiveFadeOutMs);
    }

    return await this.fadeOutAndStop(Math.min(800, effectiveFadeOutMs));
  }

  async previewTrack(trackKey) {
    if (!this.config.enabled) return "disabled";
    const track = this.manifest.tracks[trackKey];
    if (!track?.src) return "missing";

    this.stopImmediate();
    const opId = this._operationId;
    const deckIndex = 0;
    const deck = this._decks[deckIndex];
    const targetGain = computeTrackGain(track.volume, this.config.masterVolume, true);

    const status = await deck.play(track.src, {
      loop: track.loop !== false,
      startSec: track.startSec || 0,
      initialGain: 0,
      onEnded: () => {
        if (opId === this._operationId && this._activeDeckIndex === deckIndex) {
          this._activeDeckIndex = -1;
          this._activeTrackKey = null;
        }
      },
    });

    if (opId !== this._operationId) {
      deck.stop();
      return "stopped";
    }
    if (status !== "ok") {
      deck.stop();
      return status;
    }

    this._activeDeckIndex = deckIndex;
    this._activeTrackKey = trackKey;
    deck.rampGain(targetGain, 300);
    return "ok";
  }
}
