export class AudioLipSyncEngine {
  constructor() {
    this.audio = new Audio();
    this.audio.preload = "auto";
    this.audioCtx = null;
    this.analyser = null;
    this.source = null;
    this.timeData = null;
    this.graphFailed = false;

    this.rafId = null;
    this.demoTimerId = null;
    this.chimeTimerId = null;
    this.chimeNodes = [];
    this.chimeCleanup = null;
    this.activeRejector = null;
    this.activeCleanup = null;

    // EMA + hysteresis tuning for natural Japanese speech cadence
    this.smoothedRms = 0;
    this.mouthOpen = false;
    this.lastToggleTime = 0;
    this.openThreshold = 0.045;
    this.closeThreshold = 0.025;
    this.minHoldMs = 65;
  }

  _ensureAudioGraph() {
    if (this.analyser || this.graphFailed) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) {
        this.graphFailed = true;
        return;
      }
      this.audioCtx = new Ctx();
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 256;
      this.analyser.smoothingTimeConstant = 0.25;
      this.source = this.audioCtx.createMediaElementSource(this.audio);
      this.source.connect(this.analyser);
      this.analyser.connect(this.audioCtx.destination);
      this.timeData = new Uint8Array(this.analyser.fftSize);
    } catch (err) {
      console.warn("Web Audio API init failed; falling back to timer lip-sync:", err);
      this.graphFailed = true;
    }
  }

  _resetEnvelope() {
    this.smoothedRms = 0;
    this.mouthOpen = false;
    this.lastToggleTime = 0;
  }

  _sampleRms() {
    if (!this.analyser || !this.timeData) return null;
    this.analyser.getByteTimeDomainData(this.timeData);
    let sumSq = 0;
    for (let i = 0; i < this.timeData.length; i++) {
      const norm = (this.timeData[i] - 128) / 128;
      sumSq += norm * norm;
    }
    return Math.sqrt(sumSq / this.timeData.length);
  }

  _updateMouthFromRms(rms, now) {
    const alpha = rms > this.smoothedRms ? 0.45 : 0.25;
    this.smoothedRms = this.smoothedRms * (1 - alpha) + rms * alpha;

    const elapsed = now - this.lastToggleTime;
    if (elapsed >= this.minHoldMs) {
      if (!this.mouthOpen && this.smoothedRms >= this.openThreshold) {
        this.mouthOpen = true;
        this.lastToggleTime = now;
      } else if (this.mouthOpen && this.smoothedRms <= this.closeThreshold) {
        this.mouthOpen = false;
        this.lastToggleTime = now;
      }
    }
    const level = Math.min(1, Math.max(0, (this.smoothedRms - 0.01) / 0.16));
    return { mouthOpen: this.mouthOpen, level };
  }

  stop() {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    if (this.demoTimerId !== null) {
      clearTimeout(this.demoTimerId);
      this.demoTimerId = null;
    }
    if (this.chimeTimerId !== null) {
      clearTimeout(this.chimeTimerId);
      this.chimeTimerId = null;
    }
    if (this.chimeNodes.length > 0) {
      for (const node of this.chimeNodes) {
        try {
          if (typeof node.stop === "function") node.stop();
          if (typeof node.disconnect === "function") node.disconnect();
        } catch {
          // ignore already-stopped oscillator
        }
      }
      this.chimeNodes = [];
    }
    if (this.chimeCleanup) {
      const cleanup = this.chimeCleanup;
      this.chimeCleanup = null;
      cleanup("stopped");
    }
    if (this.activeCleanup) {
      const cleanup = this.activeCleanup;
      this.activeCleanup = null;
      cleanup("stopped");
    }
    try {
      this.audio.pause();
      this.audio.currentTime = 0;
    } catch {
      // ignore
    }
    this._resetEnvelope();
  }

  async playChime() {
    this.stop();
    this._ensureAudioGraph();
    if (!this.audioCtx || this.graphFailed) {
      return "skipped";
    }

    if (this.audioCtx.state === "suspended") {
      try {
        await Promise.race([
          this.audioCtx.resume(),
          new Promise((resolve) => setTimeout(resolve, 250)),
        ]);
      } catch {
        // Ignore resume rejection; state check below handles it
      }
      if (this.audioCtx.state !== "running") {
        return "blocked";
      }
    }

    return new Promise((resolve) => {
      let settled = false;
      const finish = (status) => {
        if (settled) return;
        settled = true;
        if (this.chimeTimerId !== null) {
          clearTimeout(this.chimeTimerId);
          this.chimeTimerId = null;
        }
        for (const node of this.chimeNodes) {
          try {
            if (typeof node.stop === "function") node.stop();
            if (typeof node.disconnect === "function") node.disconnect();
          } catch {
            // ignore
          }
        }
        this.chimeNodes = [];
        this.chimeCleanup = null;
        resolve(status);
      };

      this.chimeCleanup = finish;

      try {
        const ctx = this.audioCtx;
        const now = ctx.currentTime;
        const notes = [
          { freq: 587.33, start: now + 0.02, duration: 0.34 }, // D5
          { freq: 880.0, start: now + 0.26, duration: 0.62 },  // A5
        ];

        for (const note of notes) {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = "sine";
          osc.frequency.setValueAtTime(note.freq, note.start);

          gain.gain.setValueAtTime(0.0001, note.start);
          gain.gain.exponentialRampToValueAtTime(0.16, note.start + 0.018);
          gain.gain.exponentialRampToValueAtTime(0.0008, note.start + note.duration);

          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(note.start);
          osc.stop(note.start + note.duration + 0.02);
          this.chimeNodes.push(osc, gain);
        }

        this.chimeTimerId = setTimeout(() => finish("ok"), 920);
      } catch {
        finish("skipped");
      }
    });
  }

  async playAudio(url, onFrame) {
    this.stop();
    this._ensureAudioGraph();
    this._resetEnvelope();

    if (this.audioCtx && this.audioCtx.state === "suspended") {
      try {
        await this.audioCtx.resume();
      } catch {
        // play() below will report NotAllowedError if still blocked
      }
    }

    return new Promise((resolve) => {
      let settled = false;
      const finish = (status) => {
        if (settled) return;
        settled = true;
        if (this.rafId !== null) {
          cancelAnimationFrame(this.rafId);
          this.rafId = null;
        }
        this.audio.onended = null;
        this.audio.onerror = null;
        this.activeCleanup = null;
        onFrame({ mouthOpen: false, level: 0 });
        resolve(status);
      };

      this.activeCleanup = finish;

      const startMeterLoop = () => {
        const startTime = performance.now();
        const tick = (now) => {
          if (settled) return;
          const rms = this._sampleRms();
          if (rms !== null) {
            onFrame(this._updateMouthFromRms(rms, now));
          } else {
            // Fallback syllabic pulse if AudioContext could not be created
            const t = (now - startTime) / 1000;
            const wave = Math.max(0, Math.sin(t * 17) * 0.6 + Math.sin(t * 7.3) * 0.4);
            onFrame({ mouthOpen: wave > 0.28, level: wave * 0.7 });
          }
          this.rafId = requestAnimationFrame(tick);
        };
        this.rafId = requestAnimationFrame(tick);
      };

      this.audio.onended = () => finish("ok");
      this.audio.onerror = () => finish("error");

      const sep = url.includes("?") ? "&" : "?";
      this.audio.src = `${url}${sep}t=${Date.now()}`;

      this.audio
        .play()
        .then(() => {
          if (!settled) startMeterLoop();
        })
        .catch((err) => {
          if (err && err.name === "NotAllowedError") {
            finish("blocked");
          } else {
            finish("error");
          }
        });
    });
  }

  playDemoSpeech(durationMs, onFrame) {
    this.stop();
    this._resetEnvelope();

    return new Promise((resolve) => {
      let settled = false;
      const startTime = performance.now();

      const finish = (status) => {
        if (settled) return;
        settled = true;
        if (this.rafId !== null) {
          cancelAnimationFrame(this.rafId);
          this.rafId = null;
        }
        if (this.demoTimerId !== null) {
          clearTimeout(this.demoTimerId);
          this.demoTimerId = null;
        }
        this.activeCleanup = null;
        onFrame({ mouthOpen: false, level: 0 });
        resolve(status);
      };

      this.activeCleanup = finish;

      const tick = (now) => {
        if (settled) return;
        const elapsed = now - startTime;
        if (elapsed >= durationMs) {
          finish("ok");
          return;
        }
        const t = elapsed / 1000;
        // Simulate natural Japanese phrase + short breath pauses
        const phrasePause = (t % 1.85) > 1.58 ? 0 : 1;
        const pseudoRms =
          phrasePause *
          (0.055 + 0.045 * Math.abs(Math.sin(t * 14.5)) * Math.abs(Math.cos(t * 5.2)));
        onFrame(this._updateMouthFromRms(pseudoRms, now));
        this.rafId = requestAnimationFrame(tick);
      };

      this.rafId = requestAnimationFrame(tick);
      this.demoTimerId = setTimeout(() => finish("ok"), durationMs + 50);
    });
  }
}
