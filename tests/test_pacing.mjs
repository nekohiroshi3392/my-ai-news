import test from "node:test";
import assert from "node:assert/strict";

import { LINE_PAUSE_MS, getLinePauseMs } from "../public/js/pacing.js";

test("getLinePauseMs returns 0 for missing lines", () => {
  assert.equal(getLinePauseMs(null, { scene: "studio" }), 0);
  assert.equal(getLinePauseMs({ scene: "studio" }, null), 0);
  assert.equal(getLinePauseMs(undefined, undefined), 0);
});

test("getLinePauseMs inserts clear pause between sports articles", () => {
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "sports", sports_index: 0 },
      { speaker: "caster", scene: "sports", sports_index: 1 }
    ),
    LINE_PAUSE_MS.sportsArticle
  );
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "sports", sports_index: 1 },
      { speaker: "commentator", scene: "sports", sports_index: 2 }
    ),
    LINE_PAUSE_MS.sportsArticle
  );
  // Fallback when sports_index is omitted but speaker switches
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "sports" },
      { speaker: "commentator", scene: "sports" }
    ),
    LINE_PAUSE_MS.sportsArticle
  );
  // Multi-line within the same sports article uses short intra-item breath
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "sports", sports_index: 0 },
      { speaker: "caster", scene: "sports", sports_index: 0 }
    ),
    LINE_PAUSE_MS.intraItem
  );
});

test("getLinePauseMs handles general news, economy articles, and corner transitions", () => {
  // Greeting -> 1st headline in studio
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "studio" },
      { speaker: "caster", scene: "studio" }
    ),
    LINE_PAUSE_MS.studioBreak
  );

  // Studio headline -> discussion
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "studio" },
      { speaker: "commentator", scene: "discussion" }
    ),
    LINE_PAUSE_MS.toDiscussion
  );

  // Discussion -> next general news headline
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "discussion" },
      { speaker: "caster", scene: "studio" }
    ),
    LINE_PAUSE_MS.newsArticle
  );

  // Economy article boundary vs intra-article discussion
  assert.equal(
    getLinePauseMs(
      { speaker: "commentator", scene: "economy", economy_index: 0 },
      { speaker: "caster", scene: "economy", economy_index: 1 }
    ),
    LINE_PAUSE_MS.newsArticle
  );
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "economy", economy_index: 0 },
      { speaker: "commentator", scene: "economy", economy_index: 0 }
    ),
    LINE_PAUSE_MS.intraItem
  );

  // Corner changes
  assert.equal(
    getLinePauseMs(
      { speaker: "caster", scene: "discussion" },
      { speaker: "caster", scene: "economy", economy_index: 0 }
    ),
    LINE_PAUSE_MS.cornerChange
  );
  assert.equal(
    getLinePauseMs(
      { speaker: "commentator", scene: "sports", sports_index: 2 },
      { speaker: "weather", scene: "weather_map" }
    ),
    LINE_PAUSE_MS.cornerChange
  );
  assert.equal(
    getLinePauseMs(
      { speaker: "weather", scene: "weather_map" },
      { speaker: "caster", scene: "sns_trend" }
    ),
    LINE_PAUSE_MS.cornerChange
  );
});
