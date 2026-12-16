import { AudioLipSyncEngine } from "./lip-sync.js";
import { BroadcastStage } from "./stage.js";
import { SCHEDULED_HOURS, TimeSignalManager } from "./time-signal.js";

const DEMO_PROGRAM = {
  id: "demo-program",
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
const timeSignal = new TimeSignalManager();

let isPlaying = false;
let latestProgramData = null;
let manualMouthState = null;
let scheduledTimerId = null;
let demoEconomyPreviewIdx = 0;
let demoSportsPreviewIdx = 0;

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

async function fetchNews() {
  const res = await fetch(`data/script.json?t=${Date.now()}`);
  if (!res.ok) return null;
  return await res.json();
}

function hydrateProgramMeta(data) {
  if (!data) return;
  if (data.weather) stage.updateWeather(data.weather, data.slot ?? null);
  if (data.headlines) stage.updateHeadlines(data.headlines);
  stage.updateEconomy(data.economy || []);
  stage.updateSports(data.sports || []);
  if (data.sns_trend) stage.updateSnsTrend(data.sns_trend);
  if (Array.isArray(data.holidays)) timeSignal.updateHolidays(data.holidays);
}

async function playProgram(data, { isDemo = false } = {}) {
  const lines = data?.lines || [];
  hydrateProgramMeta(data);
  bannerEl.classList.add("hidden");

  for (let i = 0; i < lines.length; i++) {
    if (!isPlaying) return false;
    const line = lines[i];
    const speaker = line.speaker || "caster";
    stage.presentLine(line, i, lines.length);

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
      stage.clearSpeaking();
      bannerEl.classList.remove("hidden");
      stage.telopEl.textContent =
        "自動再生がブロックされました。右上の「▶ ニュースを再生」を押してください";
      return false; // 再生済みにしない
    }
    if (result === "stopped") {
      return false;
    }
  }

  stage.clearSpeaking();
  stage.setIdle(data?.weather, data?.headlines);
  return true;
}

async function checkNews(force = false) {
  if (isPlaying) return;
  try {
    const data = await fetchNews();
    if (!data) return;

    latestProgramData = data;
    hydrateProgramMeta(data);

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
    const completed = await playProgram(data, { isDemo: false });
    if (completed) {
      localStorage.setItem("lastNewsId", data.id);
    }
    isPlaying = false;
  } catch (e) {
    console.error(e);
    isPlaying = false;
  }
}

function stopPlayback() {
  isPlaying = false;
  lipSync.stop();
  stage.clearSpeaking();
  stage.setIdle(latestProgramData?.weather || DEMO_PROGRAM.weather, latestProgramData?.headlines);
}

async function startDemo() {
  if (isPlaying) stopPlayback();
  isPlaying = true;
  await playProgram(DEMO_PROGRAM, { isDemo: true });
  isPlaying = false;
}

async function playTimeSignal(hour, { isTest = false } = {}) {
  if (!isTest && isPlaying) return "busy";
  if (isTest && isPlaying) stopPlayback();

  const announcement = timeSignal.getAnnouncement(hour);
  const speaker = announcement.speaker || "caster";
  isPlaying = true;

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
    return result;
  } finally {
    isPlaying = false;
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

function setupControls() {
  playBtn.addEventListener("click", () => checkNews(true));
  bannerPlayBtn.addEventListener("click", () => checkNews(true));

  demoToggleBtn.addEventListener("click", () => {
    demoDrawer.classList.toggle("hidden");
  });
  closeDemoBtn.addEventListener("click", () => {
    demoDrawer.classList.add("hidden");
  });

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
  }
}

async function init() {
  await Promise.all([stage.preloadAssets(), timeSignal.loadManifest()]);
  stage.setIdle(null, null);
  setupControls();

  // 起動時と1分おきに自動チェック（Fire HD 8等ではそのまま自動再生される）
  checkNews(false);
  setInterval(() => checkNews(false), 60 * 1000);
  timeSignal.start(checkTimeSignal);
}

init();
