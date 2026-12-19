export const DEFAULT_TOPIC_HEADING = "本日の主なニュース";

export const TOPIC_HEADINGS_BY_SLOT = Object.freeze({
  morning: "今朝の主なニュース",
  noon: "お昼の主なニュース",
  night: "今夜の主なニュース",
  midnight: "深夜の主なニュース",
});

export function resolveTopicHeading(slot) {
  if (typeof slot !== "string") {
    return DEFAULT_TOPIC_HEADING;
  }
  const normalized = slot.trim().toLowerCase();
  return TOPIC_HEADINGS_BY_SLOT[normalized] || DEFAULT_TOPIC_HEADING;
}
