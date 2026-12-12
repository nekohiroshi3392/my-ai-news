const ACTION_SCRIPTS = {
  panic: [
    { frame: 2, ms: 750 },
    { frame: 3, ms: 420 },
    { frame: 4, ms: 380 },
    { frame: 5, ms: 380 },
    { frame: 4, ms: 360 },
    { frame: 5, ms: 420 },
    { frame: 6, ms: 1150, cssClass: "idle-shake" },
    { frame: 1, ms: 950 },
  ],
};

export class IdleDirector {
  constructor(stage) {
    this.stage = stage;
    this.enabled = false;
    this.scheduleTimer = null;
    this.stepTimer = null;
    this.activeRunId = 0;
    this.playing = false;
  }

  isActionPlaying() {
    return this.playing;
  }

  _nextDelayMs() {
    const now = new Date();
    const minutes = now.getHours() * 60 + now.getMinutes();
    // 05:00 - 06:39: Pre-broadcast prep (more frequent)
    if (minutes >= 300 && minutes < 400) {
      return 25000 + Math.random() * 20000;
    }
    // 06:40 - 18:59: Daytime
    if (minutes >= 400 && minutes < 1140) {
      return 45000 + Math.random() * 45000;
    }
    // Night
    return 75000 + Math.random() * 55000;
  }

  _pickAvailableAction(speaker = "caster") {
    const charView = this.stage.characters[speaker];
    if (!charView) return null;
    const available = charView
      .getAvailableIdleActions()
      .filter((name) => Boolean(ACTION_SCRIPTS[name]));
    if (available.length === 0) return null;
    return available[Math.floor(Math.random() * available.length)];
  }

  _scheduleNext() {
    clearTimeout(this.scheduleTimer);
    if (!this.enabled) return;

    this.scheduleTimer = setTimeout(() => {
      if (!this.enabled || this.playing) return;
      const action = this._pickAvailableAction("caster");
      if (action) {
        this.playAction("caster", action);
      } else {
        this._scheduleNext();
      }
    }, this._nextDelayMs());
  }

  start() {
    this.enabled = true;
    if (!this.playing) {
      this._scheduleNext();
    }
  }

  stop() {
    this.enabled = false;
    this.activeRunId++;
    this.playing = false;
    clearTimeout(this.scheduleTimer);
    clearTimeout(this.stepTimer);
    this.scheduleTimer = null;
    this.stepTimer = null;
    for (const charView of Object.values(this.stage.characters)) {
      charView.clearIdleAction({ soft: false });
    }
  }

  playAction(speaker = "caster", actionName = "panic") {
    const charView = this.stage.characters[speaker];
    const script = ACTION_SCRIPTS[actionName];
    if (!charView || !script || !charView.hasIdleAction(actionName)) {
      return false;
    }

    // Cancel any overlapping run without disabling future scheduling
    this.activeRunId++;
    clearTimeout(this.stepTimer);
    clearTimeout(this.scheduleTimer);
    const runId = this.activeRunId;
    this.playing = true;

    let stepIdx = 0;
    const runStep = () => {
      if (runId !== this.activeRunId) return;
      if (stepIdx >= script.length) {
        charView.clearIdleAction({ soft: true });
        this.playing = false;
        if (this.enabled) this._scheduleNext();
        return;
      }
      const step = script[stepIdx++];
      charView.setIdleActionFrame(actionName, step.frame, step.cssClass || "");
      this.stepTimer = setTimeout(runStep, step.ms);
    };

    runStep();
    return true;
  }
}
