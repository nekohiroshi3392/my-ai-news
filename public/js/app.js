import { BgmManager } from "./bgm.js";
import { AudioLipSyncEngine } from "./lip-sync.js";
import { getLinePauseMs } from "./pacing.js";
import { ScreenSleepManager, getNextSleepSummary } from "./screen-sleep.js";
import { BroadcastStage } from "./stage.js";
import { SCHEDULED_HOURS, TimeSignalManager } from "./time-signal.js";

const DEMO_PROGRAM = {
  id: "demo-program",
  slot: "morning",
  weather: {
    text: "晴れ時々曇り",
    icon: "⛅",
    max: 14,
    min: 5,
    rain: 20,
  },
  headlines: [
    "次世代AIを活用した自治体サービスの実証実験が各地で拡大",
    "冬型の気圧配置が緩み、日中は穏やかな晴れの予想",
    "省エネ家電の買い替え支援、今月末で申請締切へ",
  ],
  economy: [
    {
      category: "生成AI",
      title: "Google、音楽生成AI「Lyria 4」発表 鼻歌から部分編集も",
      summary: "鼻歌や歌声の入力に加え、生成した楽曲の歌詞や楽器の一部だけを対話的に修正できる新モデルが発表されました。",
      source: "ITmedia AI+",
    },
    {
      category: "ロボット",
      title: "迎撃ドローンを「群れ」で自律運用 防衛省向けにAI共同開発",
      summary: "複数の無人機をAIで連携させ、少人数で同時に運用する自律制御システムの開発契約が新たに締結されました。",
      source: "CNET Japan",
    },
    {
      category: "ガジェット",
      title: "2027年もPC・スマホ価格の高止まり継続か AI向け部品需要が影響",
      summary: "メモリ相場の一部に落ち着きが見られるものの、AIサーバー向け需要が続き携帯端末やPCの高価格傾向が懸念されています。",
      source: "GIZMODO JP",
    },
  ],
  sports: [
    {
      category: "サッカー",
      title: "日本プロサッカー選手会 設立30年を祝う式典",
      summary: "選手の処遇改善などにあたってきた日本プロサッカー選手会が設立30年を迎え、記念式典におよそ200人が出席しました。",
      presenter: "caster",
      source: "NHK スポーツ",
    },
    {
      category: "NBA",
      title: "八村塁がスパーズ戦で14得点 チームは延長で惜敗",
      summary: "NBAクリッパーズの八村塁選手はスパーズ戦で14得点をあげましたが、チームは延長戦の末に敗れ4連敗となりました。",
      presenter: "caster",
      source: "NHK スポーツ",
    },
    {
      category: "スノーボード",
      title: "W杯スロープスタイル第1戦で村瀬心椛が優勝",
      summary: "アメリカで行われたワールドカップ開幕戦の女子スロープスタイル決勝で、村瀬心椛選手が優勝を飾りました。",
      presenter: "commentator",
      source: "NHK スポーツ",
    },
  ],
  sns_trend: {
    keyword: "#朝活ルーティン",
    summary: "温かい白湯や5分ストレッチなど、無理なく続く朝の習慣がSNSで話題に。",
    source: "Google Trends JP (Demo)",
  },
  lines: [
    {
      speaker: "caster",
      scene: "studio",
      emotion: "happy",
      text: "おはようございます！朝のAIニュースです。今日も最新の話題と天気をお届けします。",
      durationMs: 3200,
    },
    {
      speaker: "caster",
      scene: "studio",
      emotion: "neutral",
      text: "最初のニュースです。自治体でのAI窓口の実証実験が全国で広がっています。",
      durationMs: 3200,
    },
    {
      speaker: "commentator",
      scene: "discussion",
      emotion: "serious",
      text: "待ち時間短縮に期待が集まる一方、高齢者へのサポート体制が今後の鍵になりそうですね。",
      durationMs: 3400,
    },
    {
      speaker: "caster",
      scene: "discussion",
      emotion: "neutral",
      text: "確かに、誰でも使いやすい案内設計が大切ですね。",
      durationMs: 2600,
    },
    {
      speaker: "caster",
      scene: "economy",
      emotion: "happy",
      economy_index: 0,
      text: "続いてはAIや最新テックの経済ニュースです。Googleが鼻歌から楽曲を作り、部分的な編集もできる音楽生成AIを発表しました。",
      durationMs: 3400,
    },
    {
      speaker: "commentator",
      scene: "economy",
      emotion: "neutral",
      economy_index: 0,
      text: "一発生成から『部分的な作り直し』へ進化したことで、プロの制作現場やクリエイター経済での実用性が一気に高まりますね。",
      durationMs: 3500,
    },
    {
      speaker: "caster",
      scene: "economy",
      emotion: "neutral",
      economy_index: 1,
      text: "2本目はロボットとドローンの話題です。複数の迎撃ドローンをAIで『群れ』として自律運用する技術の共同開発が決まりました。",
      durationMs: 3400,
    },
    {
      speaker: "commentator",
      scene: "economy",
      emotion: "serious",
      economy_index: 1,
      text: "少人数で複数機を動かせる自律制御は人手不足対策にも直結するため、今後は防災やインフラ点検への波及も注目されます。",
      durationMs: 3500,
    },
    {
      speaker: "caster",
      scene: "economy",
      emotion: "neutral",
      economy_index: 2,
      text: "3本目はガジェット価格の動向です。AIデータセンター向け部品需要の高まりを背景に、来年もPCやスマホの高値圏が続く見通しです。",
      durationMs: 3500,
    },
    {
      speaker: "commentator",
      scene: "economy",
      emotion: "neutral",
      economy_index: 2,
      text: "消費者の買い替えサイクルが延びる分、メーカー各社には長く使える付加価値やAI機能の差別化がいっそう求められそうです。",
      durationMs: 3400,
    },
    {
      speaker: "caster",
      scene: "sports",
      emotion: "happy",
      sports_index: 0,
      text: "続いてスポーツニュースです。日本プロサッカー選手会が設立30年を祝う式典を開き、およそ200人が出席しました。",
      durationMs: 3200,
    },
    {
      speaker: "caster",
      scene: "sports",
      emotion: "neutral",
      sports_index: 1,
      text: "バスケットボールNBAでは、クリッパーズの八村塁選手がスパーズ戦で14得点をあげましたが、チームは延長で惜しくも敗れています。",
      durationMs: 3300,
    },
    {
      speaker: "commentator",
      scene: "sports",
      emotion: "happy",
      sports_index: 2,
      text: "村瀬心椛選手に注目しているのですが、W杯の開幕戦でいきなり優勝を決めたのは見事ですね。シーズン序盤のこの勢いが今後さらに効いてきそうです。",
      durationMs: 3600,
    },
    {
      speaker: "weather",
      scene: "weather_map",
      emotion: "happy",
      text: "続いて高松市のお天気です！今日は晴れ時々曇り、最高気温は14度の予想です。",
      durationMs: 3200,
    },
    {
      speaker: "caster",
      scene: "sns_trend",
      emotion: "happy",
      text: "最後はSNSで話題の『#朝活ルーティン』。5分のストレッチだけでも気分がシャキッとしますね。それでは今日も良い一日を！",
      durationMs: 3800,
    },
  ],
};

const stage = new BroadcastStage();
const lipSync = new AudioLipSyncEngine();
const bgm = new BgmManager();
const timeSignal = new TimeSignalManager();
const screenSleep = new ScreenSleepManager();

const SLEEP_WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];

let isPlaying = false;
let latestProgramData = null;
let manualMouthState = null;
let scheduledTimerId = null;
let programPauseTimerId = null;
let programPauseResolver = null;
let demoEconomyPreviewIdx = 0;
let demoSportsPreviewIdx = 0;
let sleepClockTimerId = null;
let lastBurnInShiftBucket = -1;

const playBtn = document.getElementById("playBtn");
const bannerEl = document.getElementById("autoplay-banner");
const bannerPlayBtn = document.getElementById("bannerPlayBtn");
const demoToggleBtn = document.getElementById("demoToggleBtn");
const demoDrawer = document.getElementById("demo-drawer");
const closeDemoBtn = document.getElementById("closeDemoBtn");
const demoPlayBtn = document.getElementById("demoPlayBtn");
const demoStopBtn = document.getElementById("demoStopBtn");
const testBlinkBtn = document.getElementById("testBlinkBtn");
const testMouthBtn = document.getElementById("testMouthBtn");
const testIdlePanicBtn = document.getElementById("testIdlePanicBtn");
const testWeatherOutfitBtn = document.getElementById("testWeatherOutfitBtn");
const testTimeSignalHour = document.getElementById("testTimeSignalHour");
const testTimeSignalBtn = document.getElementById("testTimeSignalBtn");
const casterSlotEl = document.getElementById("slot-caster");

const sleepNowBtn = document.getElementById("sleepNowBtn");
const sleepStatusPillEl = document.getElementById("sleep-status-pill");
const sleepOverlayEl = document.getElementById("sleep-overlay");
const sleepClockContentEl = document.getElementById("sleep-clock-content");
const sleepClockTimeEl = document.getElementById("sleep-clock-time");
const sleepClockDateEl = document.getElementById("sleep-clock-date");
const sleepClockMetaEl = document.getElementById("sleep-clock-meta");
const sleepStatusTextEl = document.getElementById("sleepStatusText");
const sleepEnabledToggle = document.getElementById("sleepEnabledToggle");
const sleepSkipAwayToggle = document.getElementById("sleepSkipAwayToggle");
const sleepDisplayModeEl = document.getElementById("sleepDisplayMode");
const sleepNightEnabledEl = document.getElementById("sleepNightEnabled");
const sleepNightStartEl = document.getElementById("sleepNightStart");
const sleepNightEndEl = document.getElementById("sleepNightEnd");
const sleepAwayEnabledEl = document.getElementById("sleepAwayEnabled");
const sleepAwayStartEl = document.getElementById("sleepAwayStart");
const sleepAwayEndEl = document.getElementById("sleepAwayEnd");
const sleepTestBtn = document.getElementById("sleepTestBtn");
const sleepResetBtn = document.getElementById("sleepResetBtn");
const bgmStatusTextEl = document.getElementById("bgmStatusText");
const bgmEnabledToggle = document.getElementById("bgmEnabledToggle");
const bgmVolumeSlider = document.getElementById("bgmVolumeSlider");
const bgmVolumeValueEl = document.getElementById("bgmVolumeValue");
const bgmStopPreviewBtn = document.getElementById("bgmStopPreviewBtn");

function updateSleepClockDisplay(state) {
  if (!sleepClockTimeEl || !sleepClockDateEl || !sleepClockMetaEl) return;
  const now = new Date();
  const yyyy = now.getFullYear();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  const w = SLEEP_WEEKDAYS[now.getDay()];
  const hh = String(now.getHours()).padStart(2, "0");
  const mi = String(now.getMinutes()).padStart(2, "0");
  const nextTimeText = `${hh}:${mi}`;
  const nextDateText = `${yyyy}/${mm}/${dd} (${w})`;

  if (sleepClockTimeEl.textContent !== nextTimeText) {
    sleepClockTimeEl.textContent = nextTimeText;
  }
  if (sleepClockDateEl.textContent !== nextDateText) {
    sleepClockDateEl.textContent = nextDateText;
  }

  let metaText = "タップで点灯";
  if (state?.reason === "night" && state.endTime) {
    metaText = `おやすみ中 ・ ${state.endTime} 復帰`;
  } else if (state?.reason === "away" && state.endTime) {
    metaText = `留守モード ・ ${state.endTime} 復帰`;
  } else if (state?.reason === "manual") {
    metaText = state.endTime ? `手動スリープ ・ ${state.endTime} 復帰` : "手動スリープ ・ タップで点灯";
  }
  if (sleepClockMetaEl.textContent !== metaText) {
    sleepClockMetaEl.textContent = metaText;
  }

  if (sleepClockContentEl) {
    const bucket = Math.floor((now.getHours() * 60 + now.getMinutes()) / 5);
    if (bucket !== lastBurnInShiftBucket) {
      lastBurnInShiftBucket = bucket;
      const dx = ((bucket * 7) % 25) - 12;
      const dy = ((bucket * 11) % 25) - 12;
      sleepClockContentEl.style.transform = `translate(${dx}px, ${dy}px)`;
    }
  }
}

function stopSleepClockTimer() {
  if (sleepClockTimerId !== null) {
    clearInterval(sleepClockTimerId);
    sleepClockTimerId = null;
  }
}

function syncSleepSettingsInputs() {
  const cfg = screenSleep.getConfig();
  if (sleepEnabledToggle) sleepEnabledToggle.checked = cfg.enabled;
  if (sleepSkipAwayToggle) sleepSkipAwayToggle.checked = screenSleep.isSkipAwayToday();
  if (sleepDisplayModeEl) sleepDisplayModeEl.value = cfg.displayMode;
  if (sleepNightEnabledEl) sleepNightEnabledEl.checked = cfg.night.enabled;
  if (sleepNightStartEl) sleepNightStartEl.value = cfg.night.start;
  if (sleepNightEndEl) sleepNightEndEl.value = cfg.night.end;
  if (sleepAwayEnabledEl) sleepAwayEnabledEl.checked = cfg.weekdayAway.enabled;
  if (sleepAwayStartEl) sleepAwayStartEl.value = cfg.weekdayAway.start;
  if (sleepAwayEndEl) sleepAwayEndEl.value = cfg.weekdayAway.end;
}

function updateSleepStatusIndicators(state) {
  const now = new Date();
  const cfg = screenSleep.getConfig();
  if (sleepStatusTextEl) {
    const summary = getNextSleepSummary(
      now,
      cfg,
      screenSleep.holidays,
      screenSleep.skipAwayDate
    );
    const bridgeLabel = state?.fullyBridgeAvailable ? " / Fully輝度連携" : "";
    sleepStatusTextEl.textContent = `${summary}${bridgeLabel}`;
  }

  if (sleepStatusPillEl) {
    if (state?.wakeReason === "tap_wake" && state.tempWakeRemainingMs > 0) {
      const mins = Math.max(1, Math.ceil(state.tempWakeRemainingMs / 60000));
      sleepStatusPillEl.textContent = `一時点灯 残り${mins}分`;
      sleepStatusPillEl.classList.remove("hidden");
    } else if (state?.skipAwayToday) {
      sleepStatusPillEl.textContent = "在宅モード";
      sleepStatusPillEl.classList.remove("hidden");
    } else {
      sleepStatusPillEl.classList.add("hidden");
    }
  }
}

function applySleepUi(state) {
  if (!state) return;
  stage.setSleeping(state.shouldSleep);
  syncSleepSettingsInputs();
  updateSleepStatusIndicators(state);

  if (!sleepOverlayEl) return;

  if (state.shouldSleep) {
    bgm.stopImmediate();
    demoDrawer.classList.add("hidden");
    sleepOverlayEl.classList.remove("hidden", "mode-black", "mode-dim-clock");
    if (state.displayMode === "dim_clock") {
      sleepOverlayEl.classList.add("mode-dim-clock");
      updateSleepClockDisplay(state);
      stopSleepClockTimer();
      sleepClockTimerId = setInterval(() => {
        updateSleepClockDisplay(screenSleep._lastState || state);
      }, 15 * 1000);
    } else {
      sleepOverlayEl.classList.add("mode-black");
      stopSleepClockTimer();
    }
  } else {
    stopSleepClockTimer();
    sleepOverlayEl.classList.add("hidden");
  }
}

function cancelProgramPause() {
  if (programPauseTimerId !== null) {
    clearTimeout(programPauseTimerId);
    programPauseTimerId = null;
  }
  if (programPauseResolver) {
    const resolve = programPauseResolver;
    programPauseResolver = null;
    resolve("stopped");
  }
}

function waitProgramPause(ms) {
  if (!ms || ms <= 0 || !isPlaying) {
    return Promise.resolve(isPlaying ? "ok" : "stopped");
  }
  cancelProgramPause();
  return new Promise((resolve) => {
    programPauseResolver = resolve;
    programPauseTimerId = setTimeout(() => {
      programPauseTimerId = null;
      programPauseResolver = null;
      resolve(isPlaying ? "ok" : "stopped");
    }, ms);
  });
}

async function fetchNews() {
  const res = await fetch(`data/script.json?t=${Date.now()}`);
  if (!res.ok) return null;
  return await res.json();
}

function hydrateProgramMeta(data) {
  if (!data) return;
  const slot = data.slot ?? null;
  stage.setProgramSlot(slot);
  if (data.weather) stage.updateWeather(data.weather, slot);
  if (data.headlines) stage.updateHeadlines(data.headlines, slot);
  stage.updateEconomy(data.economy || []);
  stage.updateSports(data.sports || []);
  if (data.sns_trend) stage.updateSnsTrend(data.sns_trend);
  if (Array.isArray(data.holidays)) {
    timeSignal.updateHolidays(data.holidays);
    screenSleep.updateHolidays(data.holidays);
  }
}

async function playProgram(data, { isDemo = false } = {}) {
  const lines = data?.lines || [];
  hydrateProgramMeta(data);
  bannerEl.classList.add("hidden");

  if (lines.length > 0 && bgm.getConfig().enabled) {
    stage.presentOpening();
    const openResult = await bgm.playOpening();
    if (!isDemo && openResult === "blocked") {
      bgm.stopImmediate();
      stage.clearSpeaking();
      bannerEl.classList.remove("hidden");
      stage.telopEl.textContent =
        "自動再生がブロックされました。右上の「▶ ニュースを再生」を押してください";
      return "blocked"; // 再生済みにしない
    }
    if (openResult === "stopped" || !isPlaying) {
      bgm.stopImmediate();
      return "stopped";
    }
  }

  for (let i = 0; i < lines.length; i++) {
    if (!isPlaying) {
      bgm.stopImmediate();
      return "stopped";
    }
    const line = lines[i];
    const speaker = line.speaker || "caster";
    stage.presentLine(line, i, lines.length);
    bgm.transitionForScene(line.scene);

    let result;
    if (isDemo || !line.audio) {
      result = await lipSync.playDemoSpeech(line.durationMs || 3000, (frame) => {
        stage.applyVoiceFrame(speaker, frame);
      });
    } else {
      result = await lipSync.playAudio(line.audio, (frame) => {
        stage.applyVoiceFrame(speaker, frame);
      });
    }

    if (result === "blocked") {
      bgm.stopImmediate();
      stage.clearSpeaking();
      bannerEl.classList.remove("hidden");
      stage.telopEl.textContent =
        "自動再生がブロックされました。右上の「▶ ニュースを再生」を押してください";
      return "blocked"; // 再生済みにしない
    }
    if (result === "stopped") {
      bgm.stopImmediate();
      return "stopped";
    }

    if (i + 1 < lines.length) {
      const pauseMs = getLinePauseMs(line, lines[i + 1]);
      if (pauseMs > 0) {
        stage.clearSpeaking();
        const pauseRes = await waitProgramPause(pauseMs);
        if (pauseRes === "stopped" || !isPlaying) {
          bgm.stopImmediate();
          return "stopped";
        }
      }
    }
  }

  stage.presentOutro();
  const outroResult = await bgm.playOutroAndStop();
  if (outroResult === "stopped" || !isPlaying) {
    bgm.stopImmediate();
    return "stopped";
  }

  stage.clearSpeaking();
  stage.setIdle(data?.weather, data?.headlines);
  return "completed";
}

async function checkNews(force = false) {
  if (isPlaying) return;
  try {
    const data = await fetchNews();
    if (!data) return;

    latestProgramData = data;
    hydrateProgramMeta(data);
    screenSleep.evaluateNow();

    const lastPlayed = localStorage.getItem("lastNewsId");
    if (!force && data.id === lastPlayed) return;

    if (!force && data.scheduled_at) {
      const scheduledMs = Date.parse(data.scheduled_at);
      if (!Number.isNaN(scheduledMs) && Date.now() < scheduledMs) {
        const waitMs = scheduledMs - Date.now() + 250;
        if (waitMs <= 35 * 60 * 1000) {
          clearTimeout(scheduledTimerId);
          scheduledTimerId = setTimeout(() => checkNews(false), waitMs);
        }
        return;
      }
    }

    clearTimeout(scheduledTimerId);
    scheduledTimerId = null;
    isPlaying = true;
    screenSleep.notifyPlaybackStart();
    let outcome = "stopped";
    try {
      outcome = await playProgram(data, { isDemo: false });
      if (outcome === "completed") {
        localStorage.setItem("lastNewsId", data.id);
      }
    } finally {
      isPlaying = false;
      if (outcome === "blocked") {
        screenSleep.notifyPlaybackBlocked();
      } else {
        screenSleep.notifyPlaybackEnd();
      }
    }
  } catch (e) {
    console.error(e);
    isPlaying = false;
  }
}

function stopPlayback() {
  const wasPlaying = isPlaying;
  isPlaying = false;
  cancelProgramPause();
  bgm.stopImmediate();
  lipSync.stop();
  stage.clearSpeaking();
  stage.setIdle(latestProgramData?.weather || DEMO_PROGRAM.weather, latestProgramData?.headlines);
  if (wasPlaying) {
    screenSleep.notifyPlaybackEnd();
  }
}

async function startDemo() {
  if (isPlaying) stopPlayback();
  isPlaying = true;
  screenSleep.notifyPlaybackStart();
  try {
    await playProgram(DEMO_PROGRAM, { isDemo: true });
  } finally {
    isPlaying = false;
    screenSleep.notifyPlaybackEnd();
  }
}

async function playTimeSignal(hour, { isTest = false } = {}) {
  if (!isTest && isPlaying) return "busy";
  if (isTest && isPlaying) stopPlayback();

  const announcement = timeSignal.getAnnouncement(hour);
  const speaker = announcement.speaker || "caster";
  isPlaying = true;
  cancelProgramPause();
  bgm.stopImmediate();
  screenSleep.notifyPlaybackStart();
  let finalResult = "stopped";

  try {
    bannerEl.classList.add("hidden");
    stage.presentLine(
      {
        speaker,
        scene: "time_signal",
        emotion: "happy",
        text: announcement.text,
      },
      0,
      1
    );

    const chimeResult = await lipSync.playChime();
    if (chimeResult === "stopped" || !isPlaying) {
      return "stopped";
    }

    let result = await lipSync.playAudio(announcement.audio, (frame) => {
      stage.applyVoiceFrame(speaker, frame);
    });

    if (result === "error" && isTest) {
      stage.telopEl.textContent = `${announcement.text}（音声未生成・デモ再生）`;
      result = await lipSync.playDemoSpeech(2200, (frame) => {
        stage.applyVoiceFrame(speaker, frame);
      });
    }

    if (result !== "stopped" && isPlaying) {
      stage.clearSpeaking();
      stage.setIdle(latestProgramData?.weather, latestProgramData?.headlines);
    }
    finalResult = result;
    return result;
  } finally {
    isPlaying = false;
    if (finalResult === "blocked") {
      screenSleep.notifyPlaybackBlocked();
    } else {
      screenSleep.notifyPlaybackEnd();
    }
  }
}

async function checkTimeSignal() {
  const now = new Date();
  const lastNewsId = localStorage.getItem("lastNewsId");
  if (!timeSignal.shouldTriggerNow(now, { isPlaying, latestProgramData, lastNewsId })) {
    return;
  }
  timeSignal.markAttempted(now);
  const result = await playTimeSignal(now.getHours(), { isTest: false });
  if (result === "ok") {
    timeSignal.markPlayed(now);
  }
}

function setupSleepControls() {
  syncSleepSettingsInputs();

  if (sleepOverlayEl) {
    const wakeFromOverlay = (e) => {
      e.stopPropagation();
      e.preventDefault();
      screenSleep.handleUserTapWake();
    };
    sleepOverlayEl.addEventListener("click", wakeFromOverlay);
    sleepOverlayEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        wakeFromOverlay(e);
      }
    });
  }

  const triggerManualSleep = () => {
    if (isPlaying) stopPlayback();
    screenSleep.enterManualSleep();
  };
  if (sleepNowBtn) sleepNowBtn.addEventListener("click", triggerManualSleep);
  if (sleepTestBtn) sleepTestBtn.addEventListener("click", triggerManualSleep);

  if (demoDrawer) {
    const extendWake = () => screenSleep.extendTempWakeIfActive();
    demoDrawer.addEventListener("pointerdown", extendWake);
    demoDrawer.addEventListener("change", extendWake);
    demoDrawer.addEventListener("input", extendWake);
  }

  const refreshSleepUi = () => {
    syncSleepSettingsInputs();
    updateSleepStatusIndicators(screenSleep._lastState);
  };

  if (sleepEnabledToggle) {
    sleepEnabledToggle.addEventListener("change", () => {
      screenSleep.updateConfig({ enabled: Boolean(sleepEnabledToggle.checked) });
      refreshSleepUi();
    });
  }

  if (sleepSkipAwayToggle) {
    sleepSkipAwayToggle.addEventListener("change", () => {
      screenSleep.setSkipAwayToday(Boolean(sleepSkipAwayToggle.checked));
      refreshSleepUi();
    });
  }

  if (sleepDisplayModeEl) {
    sleepDisplayModeEl.addEventListener("change", () => {
      screenSleep.updateConfig({ displayMode: sleepDisplayModeEl.value });
      refreshSleepUi();
    });
  }

  const updateNightWindow = () => {
    screenSleep.updateConfig({
      night: {
        enabled: Boolean(sleepNightEnabledEl?.checked),
        start: sleepNightStartEl?.value,
        end: sleepNightEndEl?.value,
      },
    });
    refreshSleepUi();
  };
  if (sleepNightEnabledEl) sleepNightEnabledEl.addEventListener("change", updateNightWindow);
  if (sleepNightStartEl) sleepNightStartEl.addEventListener("change", updateNightWindow);
  if (sleepNightEndEl) sleepNightEndEl.addEventListener("change", updateNightWindow);

  const updateAwayWindow = () => {
    screenSleep.updateConfig({
      weekdayAway: {
        enabled: Boolean(sleepAwayEnabledEl?.checked),
        start: sleepAwayStartEl?.value,
        end: sleepAwayEndEl?.value,
      },
    });
    refreshSleepUi();
  };
  if (sleepAwayEnabledEl) sleepAwayEnabledEl.addEventListener("change", updateAwayWindow);
  if (sleepAwayStartEl) sleepAwayStartEl.addEventListener("change", updateAwayWindow);
  if (sleepAwayEndEl) sleepAwayEndEl.addEventListener("change", updateAwayWindow);

  if (sleepResetBtn) {
    sleepResetBtn.addEventListener("click", () => {
      screenSleep.resetConfig();
      refreshSleepUi();
    });
  }
}

function syncBgmSettingsInputs() {
  const cfg = bgm.getConfig();
  if (bgmEnabledToggle) bgmEnabledToggle.checked = cfg.enabled;
  const pct = Math.round(cfg.masterVolume * 100);
  if (bgmVolumeSlider) bgmVolumeSlider.value = String(pct);
  if (bgmVolumeValueEl) bgmVolumeValueEl.textContent = `${pct}%`;
}

async function refreshBgmStatusText() {
  if (!bgmStatusTextEl) return;
  const probe = await bgm.probeTracks();
  if (probe.total === 0) {
    bgmStatusTextEl.textContent = "音源未設定";
    return;
  }
  if (probe.ready === probe.total) {
    bgmStatusTextEl.textContent = `実音源 ${probe.ready}/${probe.total} 配置済み`;
  } else {
    bgmStatusTextEl.textContent = `実音源 ${probe.ready}/${probe.total}（未配置: ${probe.missingKeys.join(", ")}）`;
  }
}

function setupBgmControls() {
  syncBgmSettingsInputs();

  if (bgmEnabledToggle) {
    bgmEnabledToggle.addEventListener("change", () => {
      bgm.updateConfig({ enabled: Boolean(bgmEnabledToggle.checked) });
      syncBgmSettingsInputs();
    });
  }

  if (bgmVolumeSlider) {
    bgmVolumeSlider.addEventListener("input", () => {
      const pct = Number(bgmVolumeSlider.value);
      bgm.updateConfig({ masterVolume: Math.max(0, Math.min(1, pct / 100)) });
      if (bgmVolumeValueEl) bgmVolumeValueEl.textContent = `${Math.round(pct)}%`;
    });
  }

  document.querySelectorAll("[data-test-bgm]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (isPlaying) stopPlayback();
      const trackKey = btn.getAttribute("data-test-bgm");
      const res = await bgm.previewTrack(trackKey);
      if (!bgmStatusTextEl) return;
      if (res === "disabled") {
        bgmStatusTextEl.textContent = "BGMがOFFです（ONにして試聴）";
      } else if (res === "missing") {
        bgmStatusTextEl.textContent = `${trackKey} の音源ファイルが見つかりません`;
      } else if (res === "blocked") {
        bgmStatusTextEl.textContent = "ブラウザに再生がブロックされました";
      } else if (res === "ok") {
        const label = bgm.manifest.tracks[trackKey]?.label || trackKey;
        bgmStatusTextEl.textContent = `試聴中: ${label}`;
      }
    });
  });

  if (bgmStopPreviewBtn) {
    bgmStopPreviewBtn.addEventListener("click", () => {
      bgm.stopImmediate();
      refreshBgmStatusText();
    });
  }
}

function setupControls() {
  playBtn.addEventListener("click", () => checkNews(true));
  bannerPlayBtn.addEventListener("click", () => checkNews(true));

  demoToggleBtn.addEventListener("click", () => {
    demoDrawer.classList.toggle("hidden");
    if (!demoDrawer.classList.contains("hidden")) {
      syncSleepSettingsInputs();
      updateSleepStatusIndicators(screenSleep._lastState);
      syncBgmSettingsInputs();
      refreshBgmStatusText();
    }
  });
  closeDemoBtn.addEventListener("click", () => {
    demoDrawer.classList.add("hidden");
  });

  setupSleepControls();
  setupBgmControls();

  demoPlayBtn.addEventListener("click", startDemo);
  demoStopBtn.addEventListener("click", stopPlayback);

  document.querySelectorAll("[data-test-scene]").forEach((btn) => {
    btn.addEventListener("click", () => {
      stopPlayback();
      const scene = btn.getAttribute("data-test-scene");
      if (scene !== "economy") {
        demoEconomyPreviewIdx = 0;
      }
      if (scene !== "sports") {
        demoSportsPreviewIdx = 0;
      }
      if (scene === "idle") {
        stage.setIdle(DEMO_PROGRAM.weather, DEMO_PROGRAM.headlines);
        return;
      }
      hydrateProgramMeta(DEMO_PROGRAM);
      if (scene === "economy") {
        const articles = DEMO_PROGRAM.economy || [];
        const idx = articles.length > 0 ? demoEconomyPreviewIdx % articles.length : 0;
        const article = articles[idx];
        const speaker = idx % 2 === 1 ? "commentator" : "caster";
        const previewText = article
          ? `[テスト表示] 経済・テック (${idx + 1}/${articles.length}): ${article.title}`
          : "[テスト表示] シーン: economy";
        stage.presentLine(
          {
            speaker,
            scene: "economy",
            emotion: "neutral",
            economy_index: idx,
            text: previewText,
          },
          0,
          1
        );
        if (articles.length > 0) {
          demoEconomyPreviewIdx = (idx + 1) % articles.length;
        }
        return;
      }
      if (scene === "sports") {
        const articles = DEMO_PROGRAM.sports || [];
        const idx = articles.length > 0 ? demoSportsPreviewIdx % articles.length : 0;
        const article = articles[idx];
        const speaker = article?.presenter === "commentator" ? "commentator" : "caster";
        const previewText = article
          ? `[テスト表示] スポーツ (${idx + 1}/${articles.length}): ${article.title}`
          : "[テスト表示] シーン: sports";
        stage.presentLine(
          {
            speaker,
            scene: "sports",
            emotion: speaker === "commentator" ? "happy" : "neutral",
            sports_index: idx,
            text: previewText,
          },
          0,
          1
        );
        if (articles.length > 0) {
          demoSportsPreviewIdx = (idx + 1) % articles.length;
        }
        return;
      }
      const speaker =
        scene === "weather_map"
          ? "weather"
          : scene === "discussion"
            ? "commentator"
            : "caster";
      stage.presentLine(
        {
          speaker,
          scene,
          emotion: "neutral",
          text: `[テスト表示] シーン: ${scene}`,
        },
        0,
        1
      );
    });
  });

  document.querySelectorAll("[data-test-emotion]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const emo = btn.getAttribute("data-test-emotion");
      for (const charView of Object.values(stage.characters)) {
        charView.setEmotion(emo);
      }
    });
  });

  testBlinkBtn.addEventListener("click", () => {
    for (const charView of Object.values(stage.characters)) {
      charView.triggerBlink(false);
    }
  });

  testMouthBtn.addEventListener("click", () => {
    manualMouthState = manualMouthState === true ? null : true;
    for (const charView of Object.values(stage.characters)) {
      charView.setForcedMouth(manualMouthState);
    }
  });

  if (testIdlePanicBtn) {
    testIdlePanicBtn.addEventListener("click", () => {
      if (isPlaying) stopPlayback();
      if (!stage.appEl.classList.contains("scene-idle")) {
        stage.setIdle(latestProgramData?.weather || DEMO_PROGRAM.weather, latestProgramData?.headlines);
      }
      stage.playIdleAction("caster", "panic");
    });
  }

  if (testWeatherOutfitBtn) {
    testWeatherOutfitBtn.addEventListener("click", () => {
      if (isPlaying) stopPlayback();
      hydrateProgramMeta(DEMO_PROGRAM);
      stage.manualOutfitOverride = true;
      const outfit = stage.characters.weather.cycleOutfit();
      stage.presentLine(
        {
          speaker: "weather",
          scene: "weather_map",
          emotion: "happy",
          text: `[テスト表示] お天気衣装: ${outfit}`,
        },
        0,
        1
      );
    });
  }

  if (testTimeSignalHour && testTimeSignalBtn) {
    const currentHour = new Date().getHours();
    if (SCHEDULED_HOURS.includes(currentHour)) {
      testTimeSignalHour.value = String(currentHour);
    }
    testTimeSignalBtn.addEventListener("click", () => {
      playTimeSignal(Number(testTimeSignalHour.value), { isTest: true });
    });
  }

  if (casterSlotEl) {
    casterSlotEl.addEventListener("click", () => {
      if (isPlaying || !stage.appEl.classList.contains("scene-idle")) return;
      if (stage.idleDirector.isActionPlaying()) {
        stage.stopIdleActions();
        stage.idleDirector.start();
      } else {
        stage.playIdleAction("caster", "panic");
      }
    });
  }

  if (new URLSearchParams(window.location.search).get("demo") === "1") {
    demoDrawer.classList.remove("hidden");
    hydrateProgramMeta(DEMO_PROGRAM);
    syncSleepSettingsInputs();
    updateSleepStatusIndicators(screenSleep._lastState);
    syncBgmSettingsInputs();
    refreshBgmStatusText();
  }
}

async function init() {
  await Promise.all([stage.preloadAssets(), timeSignal.loadManifest(), bgm.loadManifest()]);
  screenSleep.updateHolidays(Array.from(timeSignal.holidays));
  stage.setIdle(null, null);
  setupControls();

  screenSleep.start(
    () => ({
      isPlaying,
      latestProgramData,
      lastNewsId: localStorage.getItem("lastNewsId"),
    }),
    applySleepUi
  );

  // 起動時と1分おきに自動チェック（Fire HD 8等ではそのまま自動再生される）
  checkNews(false);
  setInterval(() => checkNews(false), 60 * 1000);
  timeSignal.start(checkTimeSignal);
}

init();
