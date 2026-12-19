import test from "node:test";
import assert from "node:assert/strict";

import {
  DEFAULT_TOPIC_HEADING,
  resolveTopicHeading,
} from "../public/js/headlines.js";

test("resolveTopicHeading returns slot-specific titles", () => {
  assert.equal(resolveTopicHeading("morning"), "今朝の主なニュース");
  assert.equal(resolveTopicHeading("noon"), "お昼の主なニュース");
  assert.equal(resolveTopicHeading("night"), "今夜の主なニュース");
  assert.equal(resolveTopicHeading("midnight"), "深夜の主なニュース");
});

test("resolveTopicHeading normalizes whitespace and casing", () => {
  assert.equal(resolveTopicHeading(" Noon "), "お昼の主なニュース");
  assert.equal(resolveTopicHeading("NIGHT"), "今夜の主なニュース");
  assert.equal(resolveTopicHeading("  Morning\t"), "今朝の主なニュース");
  assert.equal(resolveTopicHeading("MidNight"), "深夜の主なニュース");
});

test("resolveTopicHeading falls back to default for missing or unknown values", () => {
  assert.equal(resolveTopicHeading(null), DEFAULT_TOPIC_HEADING);
  assert.equal(resolveTopicHeading(undefined), DEFAULT_TOPIC_HEADING);
  assert.equal(resolveTopicHeading(""), DEFAULT_TOPIC_HEADING);
  assert.equal(resolveTopicHeading("   "), DEFAULT_TOPIC_HEADING);
  assert.equal(resolveTopicHeading("evening"), DEFAULT_TOPIC_HEADING);
  assert.equal(resolveTopicHeading(123), DEFAULT_TOPIC_HEADING);
});
