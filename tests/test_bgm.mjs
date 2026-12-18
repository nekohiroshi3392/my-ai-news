import test from "node:test";
import assert from "node:assert/strict";

import {
  BGM_CONFIG_STORAGE_KEY,
  BgmManager,
  DEFAULT_BGM_CONFIG,
  DEFAULT_BGM_MANIFEST,
  computeTrackGain,
  normalizeBgmConfig,
  normalizeBgmManifest,
  resolveTrackKeyForScene,
} from "../public/js/bgm.js";

function createMemoryStorage() {
  const map = new Map();
  return {
    getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    setItem(k, v) {
      map.set(k, String(v));
    },
    removeItem(k) {
      map.delete(k);
    },
  };
}

function createFakeDeckFactory(behavior = {}) {
  const decks = [];
  const factory = () => {
    const deck = {
      id: decks.length,
      gain: 0,
      playCalls: [],
      rampCalls: [],
      stopCount: 0,
      _onEnded: null,
      setGainImmediate(v) {
        this.gain = v;
      },
      rampGain(target, durationMs) {
        this.gain = target;
        this.rampCalls.push({ target, durationMs });
      },
      async play(src, opts = {}) {
        this.playCalls.push({ src, opts });
        this._onEnded = opts.onEnded || null;
        if (typeof behavior.onPlay === "function") {
          return await behavior.onPlay(src, opts, this);
        }
        return "ok";
      },
      stop() {
        this.stopCount += 1;
        this.gain = 0;
        this._onEnded = null;
      },
      triggerEnded() {
        if (typeof this._onEnded === "function") {
          this._onEnded();
        }
      },
    };
    decks.push(deck);
    return deck;
  };
  return { factory, decks };
}

test("resolveTrackKeyForScene maps all broadcast scenes and supports optional economy/sports tracks", () => {
  assert.equal(resolveTrackKeyForScene("opening"), "opening");
  assert.equal(resolveTrackKeyForScene("studio"), "news");
  assert.equal(resolveTrackKeyForScene("discussion"), "news");
  assert.equal(resolveTrackKeyForScene("economy"), "news");
  assert.equal(resolveTrackKeyForScene("sports"), "news");
  assert.equal(resolveTrackKeyForScene("weather_map"), "weather");
  assert.equal(resolveTrackKeyForScene("sns_trend"), "ending");
  assert.equal(resolveTrackKeyForScene("idle"), null);
  assert.equal(resolveTrackKeyForScene("time_signal"), null);

  const customManifest = normalizeBgmManifest({
    tracks: {
      economy: { src: "audio/bgm/economy.mp3", volume: 0.14 },
      sports: { src: "audio/bgm/sports.mp3", volume: 0.16 },
    },
  });
  assert.equal(resolveTrackKeyForScene("economy", customManifest), "economy");
  assert.equal(resolveTrackKeyForScene("sports", customManifest), "sports");
});

test("normalizeBgmConfig and computeTrackGain clamp values safely", () => {
  assert.deepEqual(normalizeBgmConfig(null), DEFAULT_BGM_CONFIG);
  assert.deepEqual(
    normalizeBgmConfig({ enabled: false, masterVolume: 1.8 }),
    { enabled: false, masterVolume: 1 }
  );
  assert.deepEqual(
    normalizeBgmConfig({ enabled: true, masterVolume: -0.5 }),
    { enabled: true, masterVolume: 0 }
  );
  assert.deepEqual(
    normalizeBgmConfig({ enabled: "yes", masterVolume: "bad" }),
    { enabled: true, masterVolume: 1 }
  );

  assert.equal(computeTrackGain(0.2, 0.5, true), 0.1);
  assert.equal(computeTrackGain(0.2, 0.5, false), 0);
  assert.equal(computeTrackGain(2, 1, true), 1);
});

test("normalizeBgmManifest merges partial overrides with defaults and preserves startSec", () => {
  assert.equal(DEFAULT_BGM_MANIFEST.openingDurationMs, 10000);
  assert.equal(DEFAULT_BGM_MANIFEST.crossfadeMs, 2000);
  assert.equal(DEFAULT_BGM_MANIFEST.tracks.news.startSec, 30);
  assert.equal(DEFAULT_BGM_MANIFEST.tracks.opening.startSec, 0);

  const m = normalizeBgmManifest({
    openingDurationMs: 2500,
    tracks: {
      news: { volume: 0.1, startSec: 18 },
      weather: { startSec: -5 },
    },
  });
  assert.equal(m.openingDurationMs, 2500);
  assert.equal(m.crossfadeMs, DEFAULT_BGM_MANIFEST.crossfadeMs);
  assert.equal(m.tracks.news.volume, 0.1);
  assert.equal(m.tracks.news.startSec, 18);
  assert.equal(m.tracks.weather.startSec, 0);
  assert.equal(m.tracks.news.src, "audio/bgm/news.mp3");
  assert.equal(m.tracks.ending.outroVolume, 0.68);
});

test("BgmManager persists config to storage and updates/resets cleanly", () => {
  const storage = createMemoryStorage();
  const { factory } = createFakeDeckFactory();
  const mgr = new BgmManager({ storage, deckFactory: factory });

  assert.deepEqual(mgr.getConfig(), DEFAULT_BGM_CONFIG);

  mgr.updateConfig({ enabled: false, masterVolume: 0.4 });
  const saved = JSON.parse(storage.getItem(BGM_CONFIG_STORAGE_KEY));
  assert.deepEqual(saved, { enabled: false, masterVolume: 0.4 });

  const mgr2 = new BgmManager({ storage, deckFactory: factory });
  assert.deepEqual(mgr2.getConfig(), { enabled: false, masterVolume: 0.4 });

  mgr2.resetConfig();
  assert.deepEqual(mgr2.getConfig(), DEFAULT_BGM_CONFIG);
});

test("BgmManager runs full broadcast sequence: opening -> news -> weather -> ending -> outro", async () => {
  const storage = createMemoryStorage();
  const { factory, decks } = createFakeDeckFactory();
  const mgr = new BgmManager({ storage, deckFactory: factory });
  mgr.manifest = normalizeBgmManifest({
    openingDurationMs: 30,
    crossfadeMs: 20,
    outroHoldMs: 20,
    outroFadeOutMs: 20,
  });

  const openRes = await mgr.playOpening();
  assert.equal(openRes, "ok");
  assert.equal(decks[0].playCalls.length, 1);
  assert.equal(decks[0].playCalls[0].src, "audio/bgm/opening.mp3");
  assert.equal(mgr._activeTrackKey, "opening");

  // Transition to studio -> crossfades from deck 0 (opening) to deck 1 (news) at startSec=30
  assert.equal(await mgr.transitionForScene("studio"), "ok");
  assert.equal(decks[1].playCalls.length, 1);
  assert.equal(decks[1].playCalls[0].src, "audio/bgm/news.mp3");
  assert.equal(decks[1].playCalls[0].opts.startSec, 30);
  assert.equal(mgr._activeTrackKey, "news");

  // Subsequent news/discussion/economy/sports scenes keep the same news track without restarting
  assert.equal(await mgr.transitionForScene("discussion"), "ok");
  assert.equal(await mgr.transitionForScene("economy"), "ok");
  assert.equal(await mgr.transitionForScene("sports"), "ok");
  assert.equal(decks[1].playCalls.length, 1);

  // Weather scene -> crossfades to deck 0 (weather)
  assert.equal(await mgr.transitionForScene("weather_map"), "ok");
  assert.equal(decks[0].playCalls.length, 2);
  assert.equal(decks[0].playCalls[1].src, "audio/bgm/weather.mp3");
  assert.equal(mgr._activeTrackKey, "weather");

  // SNS trend -> crossfades to deck 1 (ending)
  assert.equal(await mgr.transitionForScene("sns_trend"), "ok");
  assert.equal(decks[1].playCalls.length, 2);
  assert.equal(decks[1].playCalls[1].src, "audio/bgm/ending.mp3");
  assert.equal(mgr._activeTrackKey, "ending");

  // Outro boosts to outroVolume then fades out and stops
  const outroRes = await mgr.playOutroAndStop();
  assert.equal(outroRes, "ok");
  assert.equal(mgr._activeDeckIndex, -1);
  assert.equal(mgr._activeTrackKey, null);
  const endingRamps = decks[1].rampCalls.map((c) => c.target);
  assert.ok(endingRamps.includes(0.68));
  assert.equal(endingRamps[endingRamps.length - 1], 0);
});

test("BgmManager distinguishes blocked vs missing audio and skips instantly when disabled", async () => {
  const storage = createMemoryStorage();

  // Blocked
  const blockedFactory = createFakeDeckFactory({
    onPlay: async () => "blocked",
  });
  const mgrBlocked = new BgmManager({ storage, deckFactory: blockedFactory.factory });
  assert.equal(await mgrBlocked.playOpening(), "blocked");

  // Missing (does not wait 4000ms)
  const missingFactory = createFakeDeckFactory({
    onPlay: async () => "missing",
  });
  const mgrMissing = new BgmManager({ storage, deckFactory: missingFactory.factory });
  const t0 = Date.now();
  assert.equal(await mgrMissing.playOpening(), "missing");
  assert.ok(Date.now() - t0 < 500);

  // Disabled
  mgrMissing.updateConfig({ enabled: false });
  assert.equal(await mgrMissing.playOpening(), "skipped");
  assert.equal(await mgrMissing.transitionForScene("studio"), "skipped");
  assert.equal(await mgrMissing.playOutroAndStop(), "skipped");
  assert.equal(await mgrMissing.previewTrack("news"), "disabled");
});

test("BgmManager stopImmediate cancels in-flight opening wait cleanly", async () => {
  const storage = createMemoryStorage();
  const { factory } = createFakeDeckFactory();
  const mgr = new BgmManager({ storage, deckFactory: factory });
  mgr.manifest = normalizeBgmManifest({ openingDurationMs: 5000 });

  const openPromise = mgr.playOpening();
  await new Promise((r) => setTimeout(r, 20));
  mgr.stopImmediate();
  const res = await openPromise;
  assert.equal(res, "stopped");
  assert.equal(mgr._activeDeckIndex, -1);
});

test("BgmManager previewTrack passes track startSec", async () => {
  const storage = createMemoryStorage();
  const { factory, decks } = createFakeDeckFactory();
  const mgr = new BgmManager({ storage, deckFactory: factory });

  assert.equal(await mgr.previewTrack("news"), "ok");
  assert.equal(decks[0].playCalls[0].src, "audio/bgm/news.mp3");
  assert.equal(decks[0].playCalls[0].opts.startSec, 30);
});
