const EMOTIONS = ["neutral", "happy", "serious"];
const VARIANTS = ["base", "talk", "blink", "blink_talk"];
const EXTENSIONS = ["webp", "png"];
const IDLE_ACTION_NAMES = ["panic", "sleep", "spaceout"];
const IDLE_ACTION_MAX_FRAMES = 6;
const OUTFIT_NAMES = ["girly", "casual", "spring", "summer", "autumn", "winter", "rain", "1", "2", "3", "4", "5"];

const SPEAKER_JP_NAMES = {
  caster: ["キャスター"],
  commentator: ["コメンテーター"],
  weather: ["お天気キャスター", "お天気"],
};

const SPEAKER_PALETTES = {
  caster: {
    hair: "#1e293b",
    hairHighlight: "#334155",
    suit: "#1d4ed8",
    shirt: "#f8fafc",
    accent: "#38bdf8",
    skin: "#fde2c8",
    glasses: false,
  },
  commentator: {
    hair: "#334155",
    hairHighlight: "#475569",
    suit: "#0f766e",
    shirt: "#e2e8f0",
    accent: "#2dd4bf",
    skin: "#f6d5b8",
    glasses: true,
  },
  weather: {
    hair: "#7c2d12",
    hairHighlight: "#9a3412",
    suit: "#ea580c",
    shirt: "#fff7ed",
    accent: "#fbbf24",
    skin: "#fde6cf",
    glasses: false,
  },
};

function probeImage(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = async () => {
      if (typeof img.decode === "function") {
        try {
          await img.decode();
        } catch {
          // decode() can reject on some browsers even when loaded; keep img
        }
      }
      resolve(img);
    };
    img.onerror = () => resolve(null);
    img.src = encodeURI(url);
  });
}

export class CharacterView {
  constructor(slotEl, speakerId) {
    this.slotEl = slotEl;
    this.speakerId = speakerId;
    this.emotion = "neutral";
    this.speakingState = "idle"; // "speaking" | "listening" | "idle"
    this.mouthOpen = false;
    this.forcedMouth = null;
    this.isBlinking = false;
    this.hasRasterAssets = false;

    this.frames = new Map(); // key: `${emotion}:${variant}` or "idle" -> <img>
    this.outfits = new Map(); // outfitName -> <img>
    this.activeOutfit = "default";
    this.activeOutfitEl = null;
    this.idleActions = new Map(); // actionName -> Map<frameNumber, <img>>
    this.activeActionFrameEl = null;
    this.activeActionCssClass = "";
    this.activeFrameEl = null;
    this.blinkTimer = null;
    this.nodTimer = null;
    this.softTransitionTimer = null;
    this.paused = false;
    this._blinkGen = 0;

    this._buildDom();
    this._scheduleNextBlink();
  }

  _buildDom() {
    this.slotEl.innerHTML = "";

    const breathe = document.createElement("div");
    breathe.className = "char-motion-breathe";

    const sway = document.createElement("div");
    sway.className = "char-motion-sway";

    this.voiceLayer = document.createElement("div");
    this.voiceLayer.className = "char-voice-layer";

    this.outfitLayer = document.createElement("div");
    this.outfitLayer.className = "char-outfit-layer hidden";

    this.rasterLayer = document.createElement("div");
    this.rasterLayer.className = "char-raster-layer hidden";

    this.svgLayer = document.createElement("div");
    this.svgLayer.className = "char-svg-layer";
    this.svgLayer.innerHTML = this._createFallbackSvg();

    this.mouthClosedEl = this.svgLayer.querySelector(".svg-mouth-closed");
    this.mouthOpenEl = this.svgLayer.querySelector(".svg-mouth-open");
    this.eyesOpenEl = this.svgLayer.querySelector(".svg-eyes-open");
    this.eyesClosedEl = this.svgLayer.querySelector(".svg-eyes-closed");
    this.browsNeutralEl = this.svgLayer.querySelector(".svg-brows-neutral");
    this.browsHappyEl = this.svgLayer.querySelector(".svg-brows-happy");
    this.browsSeriousEl = this.svgLayer.querySelector(".svg-brows-serious");

    this.voiceLayer.appendChild(this.outfitLayer);
    this.voiceLayer.appendChild(this.rasterLayer);
    this.voiceLayer.appendChild(this.svgLayer);
    sway.appendChild(this.voiceLayer);
    breathe.appendChild(sway);
    this.slotEl.appendChild(breathe);
  }

  _createFallbackSvg() {
    const p = SPEAKER_PALETTES[this.speakerId] || SPEAKER_PALETTES.caster;
    const glassesMarkup = p.glasses
      ? `<g stroke="#1e293b" stroke-width="2.6" fill="none">
           <rect x="94" y="106" width="24" height="16" rx="4" />
           <rect x="128" y="106" width="24" height="16" rx="4" />
           <line x1="118" y1="114" x2="128" y2="114" />
         </g>`
      : "";
    const hairBack =
      this.speakerId === "commentator"
        ? `<path d="M74 125 C72 68 174 68 172 125 L166 138 L80 138 Z" fill="${p.hair}" />`
        : `<path d="M68 148 C64 62 182 62 178 148 L172 198 L74 198 Z" fill="${p.hair}" />`;

    return `
      <svg viewBox="0 0 246 320" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <!-- Shoulders & Suit -->
        <path d="M36 320 C42 232 76 206 123 206 C170 206 204 232 210 320 Z" fill="${p.suit}" />
        <path d="M96 208 L123 258 L150 208 Z" fill="${p.shirt}" />
        <path d="M116 226 L123 262 L130 226 Z" fill="${p.accent}" />
        <!-- Neck -->
        <rect x="108" y="168" width="30" height="44" rx="12" fill="${p.skin}" />
        <!-- Back Hair -->
        ${hairBack}
        <!-- Face -->
        <ellipse cx="123" cy="122" rx="44" ry="52" fill="${p.skin}" />
        <!-- Bangs -->
        <path d="M78 112 C82 72 164 72 168 112 C152 94 134 92 123 102 C110 92 92 94 78 112 Z" fill="${p.hairHighlight}" />
        <!-- Brows -->
        <g class="svg-brows-neutral" stroke="${p.hair}" stroke-width="3.2" stroke-linecap="round">
          <path d="M96 100 Q106 96 116 100" fill="none" />
          <path d="M130 100 Q140 96 150 100" fill="none" />
        </g>
        <g class="svg-brows-happy hidden" stroke="${p.hair}" stroke-width="3.2" stroke-linecap="round">
          <path d="M96 96 Q106 90 116 96" fill="none" />
          <path d="M130 96 Q140 90 150 96" fill="none" />
        </g>
        <g class="svg-brows-serious hidden" stroke="${p.hair}" stroke-width="3.4" stroke-linecap="round">
          <path d="M96 97 L116 103" fill="none" />
          <path d="M150 97 L130 103" fill="none" />
        </g>
        <!-- Eyes Open -->
        <g class="svg-eyes-open">
          <ellipse cx="106" cy="115" rx="6" ry="7.2" fill="#0f172a" />
          <circle cx="108" cy="112" r="2" fill="#ffffff" />
          <ellipse cx="140" cy="115" rx="6" ry="7.2" fill="#0f172a" />
          <circle cx="142" cy="112" r="2" fill="#ffffff" />
        </g>
        <!-- Eyes Closed -->
        <g class="svg-eyes-closed hidden" stroke="#0f172a" stroke-width="3" stroke-linecap="round" fill="none">
          <path d="M99 116 Q106 121 113 116" />
          <path d="M133 116 Q140 121 147 116" />
        </g>
        ${glassesMarkup}
        <!-- Mouth Closed -->
        <path class="svg-mouth-closed" d="M112 146 Q123 151 134 146" stroke="#b91c1c" stroke-width="3.2" stroke-linecap="round" fill="none" />
        <!-- Mouth Open -->
        <ellipse class="svg-mouth-open hidden" cx="123" cy="148" rx="10" ry="7.5" fill="#991b1b" stroke="#7f1d1d" stroke-width="2" />
      </svg>
    `;
  }

  async _findFirstAsset(stem) {
    for (const ext of EXTENSIONS) {
      const img = await probeImage(`img/${stem}.${ext}`);
      if (img) return img;
    }
    return null;
  }

  async preload() {
    const tasks = [];

    if (this.speakerId === "caster") {
      tasks.push(
        this._findFirstAsset("idle").then((img) => {
          if (img) this._registerFrame("idle", img);
        })
      );
    }

    for (const emotion of EMOTIONS) {
      for (const variant of VARIANTS) {
        const suffix = variant === "base" ? "" : `_${variant}`;
        const stem = `${this.speakerId}_${emotion}${suffix}`;
        tasks.push(
          this._findFirstAsset(stem).then((img) => {
            if (img) this._registerFrame(`${emotion}:${variant}`, img);
          })
        );
      }
    }

    const jpNames = SPEAKER_JP_NAMES[this.speakerId] || [];
    for (const jpName of jpNames) {
      for (const variant of VARIANTS) {
        const suffix = variant === "base" ? "" : `_${variant}`;
        const jpStem = `${jpName}${suffix}`;
        tasks.push(
          this._findFirstAsset(jpStem).then((img) => {
            if (img && !this.frames.has(`neutral:${variant}`)) {
              this._registerFrame(`neutral:${variant}`, img);
            }
          })
        );
      }

      for (const emotion of EMOTIONS) {
        tasks.push(
          this._findFirstAsset(`${jpName}_${emotion}`).then(async (baseImg) => {
            if (!baseImg) return;
            if (!this.frames.has(`${emotion}:base`)) {
              this._registerFrame(`${emotion}:base`, baseImg);
            }
            await Promise.all(
              VARIANTS.filter((v) => v !== "base").map(async (variant) => {
                const img = await this._findFirstAsset(`${jpName}_${emotion}_${variant}`);
                if (img && !this.frames.has(`${emotion}:${variant}`)) {
                  this._registerFrame(`${emotion}:${variant}`, img);
                }
              })
            );
          })
        );
      }
    }

    await Promise.all(tasks);
    await Promise.all([this._preloadIdleActions(jpNames), this._preloadOutfits(jpNames)]);
    this._render();
  }

  async _preloadOutfits(jpNames) {
    if (this.speakerId !== "weather") return;
    await Promise.all(
      OUTFIT_NAMES.map(async (outfitName) => {
        const stems = [
          ...jpNames.map((jp) => `${jp}_outfit_${outfitName}`),
          `${this.speakerId}_outfit_${outfitName}`,
        ];
        for (const stem of stems) {
          const img = await this._findFirstAsset(stem);
          if (img) {
            img.className = "char-outfit-img";
            img.alt = `${this.speakerId} outfit ${outfitName}`;
            this.outfitLayer.appendChild(img);
            this.outfits.set(outfitName, img);
            break;
          }
        }
      })
    );
  }

  getAvailableOutfits() {
    return ["default", ...this.outfits.keys()];
  }

  setOutfit(outfitName) {
    if (this.activeOutfitEl) {
      this.activeOutfitEl.classList.remove("active");
      this.activeOutfitEl = null;
    }
    if (!outfitName || outfitName === "default" || !this.outfits.has(outfitName)) {
      this.activeOutfit = "default";
      this.outfitLayer.classList.add("hidden");
      this.slotEl.classList.remove("has-outfit");
      return "default";
    }
    const nextImg = this.outfits.get(outfitName);
    nextImg.classList.add("active");
    this.activeOutfitEl = nextImg;
    this.activeOutfit = outfitName;
    this.outfitLayer.classList.remove("hidden");
    this.slotEl.classList.add("has-outfit");
    return outfitName;
  }

  cycleOutfit() {
    const list = this.getAvailableOutfits();
    const idx = list.indexOf(this.activeOutfit);
    const next = list[(idx + 1) % list.length];
    return this.setOutfit(next);
  }

  async _preloadIdleActions(jpNames) {
    const stemsFor = (action, idx) => {
      const list = [`${this.speakerId}_idle_${action}_${idx}`];
      for (const jpName of jpNames) {
        list.push(`${jpName}_idle_${action}_${idx}`);
      }
      return list;
    };

    const findActionFrame = async (action, idx) => {
      for (const stem of stemsFor(action, idx)) {
        const img = await this._findFirstAsset(stem);
        if (img) return img;
      }
      return null;
    };

    await Promise.all(
      IDLE_ACTION_NAMES.map(async (action) => {
        const firstImg = await findActionFrame(action, 1);
        if (!firstImg) return;
        const map = new Map();
        this._mountActionFrame(map, action, 1, firstImg);

        const rest = [];
        for (let idx = 2; idx <= IDLE_ACTION_MAX_FRAMES; idx++) {
          rest.push(
            findActionFrame(action, idx).then((img) => {
              if (img) this._mountActionFrame(map, action, idx, img);
            })
          );
        }
        await Promise.all(rest);
        this.idleActions.set(action, map);
      })
    );
  }

  _mountActionFrame(map, action, idx, img) {
    img.className = "char-frame";
    img.alt = `${this.speakerId} idle ${action} ${idx}`;
    this.rasterLayer.appendChild(img);
    map.set(idx, img);
    this.hasRasterAssets = true;
    this.rasterLayer.classList.remove("hidden");
    this.svgLayer.classList.add("hidden");
  }

  hasIdleAction(actionName) {
    const map = this.idleActions.get(actionName);
    return Boolean(map && map.size > 0);
  }

  getAvailableIdleActions() {
    return Array.from(this.idleActions.keys());
  }

  _triggerSoftTransition(ms = 650) {
    this.slotEl.classList.add("is-soft-transition");
    clearTimeout(this.softTransitionTimer);
    this.softTransitionTimer = setTimeout(() => {
      this.slotEl.classList.remove("is-soft-transition");
    }, ms);
  }

  setIdleActionFrame(actionName, frameNumber, cssClass = "", { soft = false } = {}) {
    const map = this.idleActions.get(actionName);
    if (!map) return false;
    const img = map.get(frameNumber);
    if (!img) return false;

    if (soft || !this.activeActionFrameEl) {
      this._triggerSoftTransition(650);
    }

    if (this.activeActionCssClass) {
      this.slotEl.classList.remove(this.activeActionCssClass);
      this.activeActionCssClass = "";
    }
    if (cssClass) {
      this.slotEl.classList.add(cssClass);
      this.activeActionCssClass = cssClass;
    }

    this.activeActionFrameEl = img;
    this._render();
    return true;
  }

  clearIdleAction({ soft = true } = {}) {
    if (this.activeActionCssClass) {
      this.slotEl.classList.remove(this.activeActionCssClass);
      this.activeActionCssClass = "";
    }
    if (this.activeActionFrameEl) {
      if (soft) {
        this._triggerSoftTransition(650);
      } else {
        clearTimeout(this.softTransitionTimer);
        this.slotEl.classList.remove("is-soft-transition");
      }
      this.activeActionFrameEl = null;
      this._render();
    }
  }

  _registerFrame(key, img) {
    img.className = "char-frame";
    img.alt = `${this.speakerId} ${key}`;
    this.rasterLayer.appendChild(img);
    this.frames.set(key, img);
    this.hasRasterAssets = true;
    this.rasterLayer.classList.remove("hidden");
    this.svgLayer.classList.add("hidden");
  }

  _resolveRasterFrame() {
    if (!this.hasRasterAssets) return null;
    if (this.speakingState === "idle" && this.frames.has("idle")) {
      return this.frames.get("idle");
    }

    const mouth = this.forcedMouth !== null ? this.forcedMouth : this.mouthOpen;
    const blink = this.isBlinking;

    const variantOrder =
      blink && mouth
        ? ["blink_talk", "blink", "talk", "base"]
        : blink
          ? ["blink", "base"]
          : mouth
            ? ["talk", "base"]
            : ["base"];

    const emotionOrder = this.emotion === "neutral" ? ["neutral"] : [this.emotion, "neutral"];

    for (const emo of emotionOrder) {
      for (const v of variantOrder) {
        const hit = this.frames.get(`${emo}:${v}`);
        if (hit) return hit;
      }
    }

    // Fallback to any loaded frame for this speaker
    return this.frames.values().next().value || null;
  }

  _render() {
    this.slotEl.classList.remove("emotion-neutral", "emotion-happy", "emotion-serious");
    this.slotEl.classList.add(`emotion-${this.emotion}`);

    if (this.hasRasterAssets) {
      const nextFrame = this.activeActionFrameEl || this._resolveRasterFrame();
      if (this.activeFrameEl && this.activeFrameEl !== nextFrame) {
        this.activeFrameEl.classList.remove("active");
      }
      if (nextFrame) {
        nextFrame.classList.add("active");
        this.activeFrameEl = nextFrame;
      }
      return;
    }

    // SVG Fallback update
    const mouth = this.forcedMouth !== null ? this.forcedMouth : this.mouthOpen;
    this.mouthClosedEl.classList.toggle("hidden", mouth);
    this.mouthOpenEl.classList.toggle("hidden", !mouth);
    this.eyesOpenEl.classList.toggle("hidden", this.isBlinking);
    this.eyesClosedEl.classList.toggle("hidden", !this.isBlinking);

    this.browsNeutralEl.classList.toggle("hidden", this.emotion !== "neutral");
    this.browsHappyEl.classList.toggle("hidden", this.emotion !== "happy");
    this.browsSeriousEl.classList.toggle("hidden", this.emotion !== "serious");
  }

  _scheduleNextBlink() {
    if (this.paused) return;
    if (this.blinkTimer !== null) {
      clearTimeout(this.blinkTimer);
      this.blinkTimer = null;
    }
    const gen = this._blinkGen;
    const delay = 2800 + Math.random() * 2700;
    this.blinkTimer = setTimeout(() => {
      this.blinkTimer = null;
      if (this.paused || gen !== this._blinkGen) return;
      this.triggerBlink(Math.random() < 0.15);
      this._scheduleNextBlink();
    }, delay);
  }

  triggerBlink(doubleBlink = false) {
    if (this.paused) return;
    const gen = this._blinkGen;
    this.isBlinking = true;
    this._render();
    setTimeout(() => {
      if (gen !== this._blinkGen) return;
      this.isBlinking = false;
      this._render();
      if (doubleBlink && !this.paused) {
        setTimeout(() => {
          if (this.paused || gen !== this._blinkGen) return;
          this.isBlinking = true;
          this._render();
          setTimeout(() => {
            if (gen !== this._blinkGen) return;
            this.isBlinking = false;
            this._render();
          }, 115);
        }, 110);
      }
    }, 130);
  }

  setPaused(paused) {
    const next = Boolean(paused);
    if (this.paused === next) return;
    this.paused = next;
    this._blinkGen++;
    if (next) {
      if (this.blinkTimer !== null) {
        clearTimeout(this.blinkTimer);
        this.blinkTimer = null;
      }
      if (this.isBlinking) {
        this.isBlinking = false;
        this._render();
      }
    } else {
      this._scheduleNextBlink();
    }
  }

  triggerNod() {
    this.slotEl.classList.remove("is-nodding");
    void this.slotEl.offsetWidth;
    this.slotEl.classList.add("is-nodding");
    clearTimeout(this.nodTimer);
    this.nodTimer = setTimeout(() => {
      this.slotEl.classList.remove("is-nodding");
    }, 340);
  }

  setVisible(visible) {
    this.slotEl.classList.toggle("is-visible", visible);
  }

  setEmotion(emotion) {
    this.emotion = EMOTIONS.includes(emotion) ? emotion : "neutral";
    this._render();
  }

  setSpeakingState(state) {
    const prev = this.speakingState;
    this.speakingState = state;
    this.slotEl.classList.toggle("is-speaking", state === "speaking");
    this.slotEl.classList.toggle("is-listening", state === "listening");
    if (state === "speaking" && prev !== "speaking") {
      this.triggerNod();
    }
    if (state !== "speaking") {
      this.setVoiceFrame({ mouthOpen: false, level: 0 });
    }
    this._render();
  }

  setVoiceFrame({ mouthOpen, level }) {
    this.mouthOpen = Boolean(mouthOpen);
    this.voiceLayer.style.setProperty("--voice-level", Number(level || 0).toFixed(3));
    this._render();
  }

  setForcedMouth(stateOrNull) {
    this.forcedMouth = stateOrNull;
    this._render();
  }
}
