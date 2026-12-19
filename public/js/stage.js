import { CharacterView } from "./character.js";
import {
  normalizeEconomyArticles,
  resolveEconomyArticleIndex,
} from "./economy.js";
import { resolveTopicHeading } from "./headlines.js";
import { IdleDirector } from "./idle-director.js";
import {
  buildTickerText,
  normalizeSportsArticles,
  resolveSportsArticleIndex,
} from "./sports.js";

const SPEAKER_META = {
  opening: { label: "OPENING", roleClass: "role-opening" },
  caster: { label: "キャスター", roleClass: "role-caster" },
  commentator: { label: "コメンテーター", roleClass: "role-commentator" },
  weather: { label: "お天気キャスター", roleClass: "role-weather" },
  idle: { label: "待機中", roleClass: "role-idle" },
};

const SCENE_BADGES = {
  idle: "待機中",
  opening: "OPENING / オープニング",
  time_signal: "TIME SIGNAL / 時報",
  studio: "STUDIO / ニュース",
  discussion: "DISCUSSION / 解説",
  economy: "ECONOMY / 経済・テック",
  sports: "SPORTS / スポーツ",
  weather_map: "WEATHER / お天気",
  sns_trend: "SNS TREND / 話題",
};

const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"];

export class BroadcastStage {
  constructor() {
    this.appEl = document.getElementById("app");
    this.onAirLabel = document.getElementById("on-air-label");
    this.clockDisplay = document.getElementById("clock-display");
    this.idleTimeEl = document.getElementById("idle-time");
    this.idleDateEl = document.getElementById("idle-date");
    this.cornerBadge = document.getElementById("corner-badge");

    this.idleWeatherIcon = document.getElementById("idle-weather-icon");
    this.idleWeatherCityEl = document.getElementById("idle-weather-city");
    this.idleWeatherSummary = document.getElementById("idle-weather-summary");
    this.topicHeadingEl = document.getElementById("topic-heading");
    this.topicListEl = document.getElementById("topic-list");

    this.economyPanelEl = document.getElementById("economy-panel");
    this.economyCounterEl = document.getElementById("economy-counter");
    this.economyCategoryEl = document.getElementById("economy-category");
    this.economyTitleEl = document.getElementById("economy-title");
    this.economySummaryEl = document.getElementById("economy-summary");
    this.economyDotsEl = document.getElementById("economy-dots");
    this.economySourceEl = document.getElementById("economy-source");

    this.sportsPanelEl = document.getElementById("sports-panel");
    this.sportsCounterEl = document.getElementById("sports-counter");
    this.sportsCategoryEl = document.getElementById("sports-category");
    this.sportsRoleBadgeEl = document.getElementById("sports-role-badge");
    this.sportsTitleEl = document.getElementById("sports-title");
    this.sportsSummaryEl = document.getElementById("sports-summary");
    this.sportsDotsEl = document.getElementById("sports-dots");
    this.sportsSourceEl = document.getElementById("sports-source");

    this.weatherHeadingEl = document.getElementById("weather-heading");
    this.weatherIconEl = document.getElementById("weather-icon");
    this.weatherTextEl = document.getElementById("weather-text");
    this.weatherMaxEl = document.getElementById("weather-max");
    this.weatherMinEl = document.getElementById("weather-min");
    this.weatherRainEl = document.getElementById("weather-rain");
    this.weatherRainBarEl = document.getElementById("weather-rain-bar");

    this.snsKeywordEl = document.getElementById("sns-keyword");
    this.snsSummaryEl = document.getElementById("sns-summary");
    this.snsSourceEl = document.getElementById("sns-source");

    this.speakerTagEl = document.getElementById("speaker-tag");
    this.telopEl = document.getElementById("telop");
    this.progressBarEl = document.getElementById("progress-bar");
    this.tickerContentEl = document.getElementById("ticker-content");
    this.studioBgImgEl = document.getElementById("studio-bg-img");

    this.characters = {
      caster: new CharacterView(document.getElementById("slot-caster"), "caster"),
      commentator: new CharacterView(document.getElementById("slot-commentator"), "commentator"),
      weather: new CharacterView(document.getElementById("slot-weather"), "weather"),
    };
    this.idleDirector = new IdleDirector(this);
    this.manualOutfitOverride = false;
    this._programSlot = null;
    this._headlines = [];
    this._economyArticles = [];
    this._activeEconomyIndex = 0;
    this._sportsArticles = [];
    this._activeSportsIndex = 0;
    this._isSleeping = false;

    this._startClock();
  }

  async _loadStudioBackground() {
    if (!this.studioBgImgEl) return;
    const candidates = [
      "img/bg_studio.webp",
      "img/bg_studio.png",
      "img/スタジオ背景.webp",
      "img/スタジオ背景.png",
    ];
    for (const path of candidates) {
      const ok = await new Promise((resolve) => {
        const probe = new Image();
        probe.onload = () => resolve(true);
        probe.onerror = () => resolve(false);
        probe.src = encodeURI(path);
      });
      if (ok) {
        this.studioBgImgEl.src = encodeURI(path);
        this.studioBgImgEl.classList.remove("hidden");
        this.appEl.classList.add("has-studio-bg");
        return;
      }
    }
  }

  async preloadAssets() {
    await Promise.all([
      this._loadStudioBackground(),
      ...Object.values(this.characters).map((c) => c.preload()),
    ]);
    this.selectWeatherOutfit(null);
  }

  selectWeatherOutfit(weather) {
    if (this.manualOutfitOverride) return;
    const weatherChar = this.characters.weather;
    const available = weatherChar.getAvailableOutfits();
    const custom = available.filter((o) => o !== "default");
    if (custom.length === 0) return;

    if (weather) {
      const isRain = (weather.text && weather.text.includes("雨")) || (weather.rain ?? 0) >= 50;
      if (isRain && custom.includes("rain")) {
        weatherChar.setOutfit("rain");
        return;
      }
      if (typeof weather.max === "number" && weather.max <= 12 && custom.includes("winter")) {
        weatherChar.setOutfit("winter");
        return;
      }
      if (typeof weather.max === "number" && weather.max >= 26 && custom.includes("summer")) {
        weatherChar.setOutfit("summer");
        return;
      }
    }

    if (custom.length === 1) {
      weatherChar.setOutfit(custom[0]);
      return;
    }

    const now = new Date();
    const seed = now.getFullYear() * 10000 + (now.getMonth() + 1) * 100 + now.getDate();
    weatherChar.setOutfit(available[seed % available.length]);
  }

  _updateClock() {
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, "0");
    const dd = String(now.getDate()).padStart(2, "0");
    const w = WEEKDAYS[now.getDay()];
    const hh = String(now.getHours()).padStart(2, "0");
    const mi = String(now.getMinutes()).padStart(2, "0");
    const ss = String(now.getSeconds()).padStart(2, "0");

    this.clockDisplay.textContent = `${mm}/${dd} (${w}) ${hh}:${mi}:${ss}`;
    this.idleTimeEl.textContent = `${hh}:${mi}`;
    this.idleDateEl.textContent = `${yyyy}/${mm}/${dd} (${w})`;
  }

  _startClock() {
    this._updateClock();
    setInterval(() => {
      if (this._isSleeping) return;
      this._updateClock();
    }, 1000);
  }

  setSleeping(sleeping) {
    const next = Boolean(sleeping);
    if (this._isSleeping === next) return;
    this._isSleeping = next;
    this.appEl.classList.toggle("is-screen-sleeping", next);
    for (const charView of Object.values(this.characters)) {
      charView.setPaused(next);
    }
    if (next) {
      this.idleDirector.stop();
    } else {
      this._updateClock();
      if (this.appEl.classList.contains("scene-idle")) {
        this.idleDirector.start();
      }
    }
  }

  setProgramSlot(slot) {
    if (slot !== undefined) {
      this._programSlot = slot || null;
    }
    if (this.topicHeadingEl) {
      this.topicHeadingEl.textContent = resolveTopicHeading(this._programSlot);
    }
  }

  updateWeather(weather, slot) {
    if (!weather) return;
    if (slot !== undefined) {
      this.setProgramSlot(slot);
    }
    const isTomorrow = this._programSlot === "night";
    if (this.weatherHeadingEl) {
      this.weatherHeadingEl.textContent = isTomorrow ? "高松市 明日の天気" : "高松市 今日の天気";
    }
    if (this.idleWeatherCityEl) {
      this.idleWeatherCityEl.textContent = isTomorrow ? "高松市 明日の天気" : "高松市の天気";
    }

    const icon = weather.icon || "☀️";
    const text = weather.text || "晴れ";
    const max = weather.max ?? "--";
    const min = weather.min ?? "--";
    const rain = weather.rain ?? 0;

    this.idleWeatherIcon.textContent = icon;
    this.idleWeatherSummary.textContent = `${text}  最高 ${max}℃ / 最低 ${min}℃  降水 ${rain}%`;

    this.weatherIconEl.textContent = icon;
    this.weatherTextEl.textContent = text;
    this.weatherMaxEl.textContent = `${max}℃`;
    this.weatherMinEl.textContent = `${min}℃`;
    this.weatherRainEl.textContent = `${rain}%`;
    this.weatherRainBarEl.style.width = `${Math.max(0, Math.min(100, Number(rain) || 0))}%`;
    this.selectWeatherOutfit(weather);
  }

  _renderTicker() {
    const tickerText = buildTickerText(
      this._headlines,
      this._sportsArticles,
      this._economyArticles
    );
    if (tickerText) {
      this.tickerContentEl.textContent = tickerText;
    }
  }

  updateHeadlines(headlines, slot) {
    if (slot !== undefined) {
      this.setProgramSlot(slot);
    }
    if (!Array.isArray(headlines) || headlines.length === 0) return;
    this._headlines = headlines;
    this.topicListEl.innerHTML = "";
    for (const h of headlines) {
      const li = document.createElement("li");
      li.textContent = h;
      this.topicListEl.appendChild(li);
    }
    this._renderTicker();
  }

  updateEconomy(economy) {
    this._economyArticles = normalizeEconomyArticles(economy);
    this._activeEconomyIndex = 0;
    if (this._economyArticles.length > 0) {
      this.showEconomyArticle(0);
    } else if (this.economyPanelEl) {
      if (this.economyCounterEl) this.economyCounterEl.textContent = "";
      if (this.economyCategoryEl) this.economyCategoryEl.textContent = "AI・テック";
      if (this.economyTitleEl) this.economyTitleEl.textContent = "経済・テックニュース";
      if (this.economySummaryEl) this.economySummaryEl.textContent = "";
      if (this.economySourceEl) this.economySourceEl.textContent = "";
      if (this.economyDotsEl) this.economyDotsEl.innerHTML = "";
    }
    this._renderTicker();
  }

  showEconomyArticle(index) {
    const articles = this._economyArticles;
    if (!Array.isArray(articles) || articles.length === 0) return;
    const safeIdx = Math.max(0, Math.min(articles.length - 1, Number(index) || 0));
    this._activeEconomyIndex = safeIdx;
    const article = articles[safeIdx];

    if (this.economyCounterEl) {
      this.economyCounterEl.textContent = `${safeIdx + 1} / ${articles.length}`;
    }
    if (this.economyCategoryEl) {
      this.economyCategoryEl.textContent = article.category || "AI・テック";
    }
    if (this.economyTitleEl) {
      this.economyTitleEl.textContent = article.title;
    }
    if (this.economySummaryEl) {
      this.economySummaryEl.textContent = article.summary;
    }
    if (this.economySourceEl) {
      this.economySourceEl.textContent = article.source || "テック経済ニュース";
    }
    if (this.economyDotsEl) {
      this.economyDotsEl.innerHTML = "";
      for (let i = 0; i < articles.length; i++) {
        const dot = document.createElement("span");
        dot.className = i === safeIdx ? "economy-dot active" : "economy-dot";
        this.economyDotsEl.appendChild(dot);
      }
    }
  }

  updateSports(sports) {
    this._sportsArticles = normalizeSportsArticles(sports);
    this._activeSportsIndex = 0;
    if (this._sportsArticles.length > 0) {
      this.showSportsArticle(0);
    } else if (this.sportsPanelEl) {
      this.sportsPanelEl.classList.remove("is-commentator-pick");
      if (this.sportsCounterEl) this.sportsCounterEl.textContent = "";
      if (this.sportsCategoryEl) this.sportsCategoryEl.textContent = "スポーツ";
      if (this.sportsRoleBadgeEl) this.sportsRoleBadgeEl.classList.add("hidden");
      if (this.sportsTitleEl) this.sportsTitleEl.textContent = "スポーツニュース";
      if (this.sportsSummaryEl) this.sportsSummaryEl.textContent = "";
      if (this.sportsDotsEl) this.sportsDotsEl.innerHTML = "";
    }
    this._renderTicker();
  }

  showSportsArticle(index) {
    const articles = this._sportsArticles;
    if (!Array.isArray(articles) || articles.length === 0) return;
    const safeIdx = Math.max(0, Math.min(articles.length - 1, Number(index) || 0));
    this._activeSportsIndex = safeIdx;
    const article = articles[safeIdx];
    const isPick = article.presenter === "commentator";

    if (this.sportsCounterEl) {
      this.sportsCounterEl.textContent = `${safeIdx + 1} / ${articles.length}`;
    }
    if (this.sportsCategoryEl) {
      this.sportsCategoryEl.textContent = article.category || "スポーツ";
    }
    if (this.sportsRoleBadgeEl) {
      this.sportsRoleBadgeEl.classList.toggle("hidden", !isPick);
    }
    if (this.sportsPanelEl) {
      this.sportsPanelEl.classList.toggle("is-commentator-pick", isPick);
    }
    if (this.sportsTitleEl) {
      this.sportsTitleEl.textContent = article.title;
    }
    if (this.sportsSummaryEl) {
      this.sportsSummaryEl.textContent = article.summary;
    }
    if (this.sportsSourceEl) {
      this.sportsSourceEl.textContent = article.source || "NHK スポーツ";
    }
    if (this.sportsDotsEl) {
      this.sportsDotsEl.innerHTML = "";
      for (let i = 0; i < articles.length; i++) {
        const dot = document.createElement("span");
        dot.className = i === safeIdx ? "sports-dot active" : "sports-dot";
        this.sportsDotsEl.appendChild(dot);
      }
    }
  }

  updateSnsTrend(snsTrend) {
    if (!snsTrend) return;
    if (snsTrend.keyword) {
      this.snsKeywordEl.textContent = snsTrend.keyword;
    }
    if (snsTrend.summary) {
      this.snsSummaryEl.textContent = snsTrend.summary;
    }
    if (snsTrend.source) {
      this.snsSourceEl.textContent = snsTrend.source;
    }
  }

  _applySceneClasses(scene) {
    const validScenes = [
      "idle",
      "opening",
      "time_signal",
      "studio",
      "discussion",
      "economy",
      "sports",
      "weather_map",
      "sns_trend",
    ];
    const target = validScenes.includes(scene) ? scene : "studio";
    this.appEl.classList.remove(...validScenes.map((s) => `scene-${s}`));
    this.appEl.classList.add(`scene-${target}`);

    const isOnAir = target !== "idle";
    this.appEl.classList.toggle("is-on-air", isOnAir);
    this.onAirLabel.textContent = isOnAir ? "ON AIR" : "STANDBY";
    this.cornerBadge.textContent = SCENE_BADGES[target] || target;
    return target;
  }

  _setSpeakerTag(speaker) {
    const meta = SPEAKER_META[speaker] || SPEAKER_META.caster;
    this.speakerTagEl.textContent = meta.label;
    this.speakerTagEl.className = `speaker-tag ${meta.roleClass}`;
  }

  setIdle(weather, headlines) {
    if (weather) this.updateWeather(weather);
    if (headlines) this.updateHeadlines(headlines);
    this._applySceneClasses("idle");
    this._setSpeakerTag("idle");
    this.telopEl.textContent = "待機中...";
    this.progressBarEl.style.width = "0%";

    this.characters.caster.setVisible(true);
    this.characters.caster.setEmotion("neutral");
    this.characters.caster.setSpeakingState("idle");

    this.characters.commentator.setVisible(true);
    this.characters.commentator.setEmotion("neutral");
    this.characters.commentator.setSpeakingState("idle");

    this.characters.weather.setVisible(false);
    this.characters.weather.setSpeakingState("idle");

    if (!this._isSleeping) {
      this.idleDirector.start();
    }
  }

  playIdleAction(speaker = "caster", actionName = "panic") {
    return this.idleDirector.playAction(speaker, actionName);
  }

  stopIdleActions() {
    this.idleDirector.stop();
  }

  presentOpening() {
    this.idleDirector.stop();
    this._applySceneClasses("opening");
    this._setSpeakerTag("opening");
    this.telopEl.textContent = "まもなくニュースをお伝えします — MORNING AI NEWS";
    this.progressBarEl.style.width = "0%";

    this.characters.caster.setVisible(true);
    this.characters.caster.setEmotion("happy");
    this.characters.caster.setSpeakingState("idle");

    this.characters.commentator.setVisible(true);
    this.characters.commentator.setEmotion("neutral");
    this.characters.commentator.setSpeakingState("idle");

    this.characters.weather.setVisible(false);
    this.characters.weather.setSpeakingState("idle");
  }

  presentOutro() {
    this.clearSpeaking();
    this.characters.caster.setSpeakingState("idle");
    this.characters.commentator.setSpeakingState("idle");
    this.characters.weather.setSpeakingState("idle");
  }

  presentLine(line, index, total) {
    this.idleDirector.stop();
    const scene = this._applySceneClasses(line.scene || "studio");
    const speaker = line.speaker && this.characters[line.speaker] ? line.speaker : "caster";
    const emotion = line.emotion || "neutral";

    this._setSpeakerTag(speaker);
    this.telopEl.textContent = line.text || "";
    const pct = total > 0 ? Math.round(((index + 1) / total) * 100) : 0;
    this.progressBarEl.style.width = `${pct}%`;

    if (scene === "time_signal") {
      this.characters.caster.setVisible(true);
      this.characters.caster.setEmotion(emotion);
      this.characters.caster.setSpeakingState("speaking");
      this.characters.commentator.setVisible(true);
      this.characters.commentator.setSpeakingState("listening");
      this.characters.weather.setVisible(false);
      this.characters.weather.setSpeakingState("idle");
      return;
    }

    if (scene === "studio" || scene === "discussion" || scene === "economy" || scene === "sports") {
      this.characters.caster.setVisible(true);
      this.characters.commentator.setVisible(true);
      this.characters.weather.setVisible(false);
      this.characters.weather.setSpeakingState("idle");

      this.characters.caster.setSpeakingState(speaker === "caster" ? "speaking" : "listening");
      this.characters.commentator.setSpeakingState(
        speaker === "commentator" ? "speaking" : "listening"
      );
      if (emotion === "serious") {
        this.characters.caster.setEmotion("serious");
        this.characters.commentator.setEmotion("serious");
      } else if (speaker === "caster" || speaker === "commentator") {
        this.characters[speaker].setEmotion(emotion);
        const listener = speaker === "caster" ? this.characters.commentator : this.characters.caster;
        if (listener.emotion === "serious") {
          listener.setEmotion("neutral");
        }
      }
      if (scene === "economy") {
        const economyIdx = resolveEconomyArticleIndex(
          this._economyArticles,
          line,
          this._activeEconomyIndex
        );
        if (economyIdx >= 0) {
          this.showEconomyArticle(economyIdx);
        }
      } else if (scene === "sports") {
        const sportsIdx = resolveSportsArticleIndex(
          this._sportsArticles,
          line,
          this._activeSportsIndex
        );
        if (sportsIdx >= 0) {
          this.showSportsArticle(sportsIdx);
        }
      }
      return;
    }

    if (scene === "weather_map") {
      this.characters.caster.setVisible(false);
      this.characters.caster.setSpeakingState("idle");
      this.characters.commentator.setVisible(false);
      this.characters.commentator.setSpeakingState("idle");
      this.characters.weather.setVisible(true);
      this.characters.weather.setEmotion(emotion);
      this.characters.weather.setSpeakingState("speaking");
      return;
    }

    if (scene === "sns_trend") {
      // Caster leads the SNS trend wrap-up while commentator stays seated listening
      this.characters.caster.setVisible(true);
      this.characters.caster.setEmotion(emotion);
      this.characters.caster.setSpeakingState("speaking");
      this.characters.commentator.setVisible(true);
      this.characters.commentator.setSpeakingState("listening");
      this.characters.weather.setVisible(false);
      this.characters.weather.setSpeakingState("idle");
      return;
    }
  }

  applyVoiceFrame(speaker, frame) {
    const target = this.characters[speaker];
    if (target) target.setVoiceFrame(frame);
  }

  clearSpeaking() {
    for (const charView of Object.values(this.characters)) {
      charView.setVoiceFrame({ mouthOpen: false, level: 0 });
    }
  }
}
