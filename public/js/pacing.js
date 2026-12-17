export const LINE_PAUSE_MS = Object.freeze({
  sportsArticle: 1300,
  newsArticle: 1200,
  cornerChange: 1200,
  studioBreak: 900,
  toDiscussion: 350,
  intraItem: 300,
});

export function getLinePauseMs(prevLine, nextLine) {
  if (!prevLine || !nextLine) return 0;

  const prevScene = prevLine.scene || "studio";
  const nextScene = nextLine.scene || "studio";

  if (prevScene === "discussion" && nextScene === "studio") {
    return LINE_PAUSE_MS.newsArticle;
  }

  if (prevScene === "studio" && nextScene === "discussion") {
    return LINE_PAUSE_MS.toDiscussion;
  }

  if (prevScene !== nextScene) {
    return LINE_PAUSE_MS.cornerChange;
  }

  if (nextScene === "sports") {
    const prevIdx = prevLine.sports_index;
    const nextIdx = nextLine.sports_index;
    if (
      Number.isInteger(prevIdx) &&
      Number.isInteger(nextIdx) &&
      prevIdx !== nextIdx
    ) {
      return LINE_PAUSE_MS.sportsArticle;
    }
    const prevSpeaker = prevLine.speaker || "caster";
    const nextSpeaker = nextLine.speaker || "caster";
    if (prevSpeaker !== nextSpeaker) {
      return LINE_PAUSE_MS.sportsArticle;
    }
    return LINE_PAUSE_MS.intraItem;
  }

  if (nextScene === "economy") {
    const prevIdx = prevLine.economy_index;
    const nextIdx = nextLine.economy_index;
    if (
      Number.isInteger(prevIdx) &&
      Number.isInteger(nextIdx) &&
      prevIdx !== nextIdx
    ) {
      return LINE_PAUSE_MS.newsArticle;
    }
    return LINE_PAUSE_MS.intraItem;
  }

  if (nextScene === "studio") {
    return LINE_PAUSE_MS.studioBreak;
  }

  return LINE_PAUSE_MS.intraItem;
}
