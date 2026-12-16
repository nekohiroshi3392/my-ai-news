import { normalizeEconomyArticles } from "./economy.js";

export function normalizeSportsArticles(rawSports) {
  if (!Array.isArray(rawSports)) return [];
  const articles = [];
  for (const item of rawSports) {
    if (!item || typeof item !== "object") continue;
    const title = String(item.title ?? "").trim();
    if (!title) continue;
    const category = String(item.category ?? "").trim() || "スポーツ";
    const summary = String(item.summary ?? "").trim();
    const presenter = item.presenter === "commentator" ? "commentator" : "caster";
    const source = String(item.source ?? "").trim() || "NHK スポーツ";
    articles.push({
      category,
      title,
      summary,
      presenter,
      source,
    });
  }
  return articles;
}

export function resolveSportsArticleIndex(articles, line, fallbackIndex = 0) {
  if (!Array.isArray(articles) || articles.length === 0) {
    return -1;
  }

  const rawIndex = line?.sports_index;
  if (Number.isInteger(rawIndex) && rawIndex >= 0 && rawIndex < articles.length) {
    return rawIndex;
  }

  if (line?.speaker === "commentator") {
    const pickIdx = articles.findIndex((article) => article.presenter === "commentator");
    return pickIdx >= 0 ? pickIdx : articles.length - 1;
  }

  if (Number.isInteger(fallbackIndex) && fallbackIndex >= 0 && fallbackIndex < articles.length) {
    return fallbackIndex;
  }
  return 0;
}

export function buildTickerText(headlines, sportsArticles, economyArticles = []) {
  const parts = [];
  if (Array.isArray(headlines)) {
    for (const h of headlines) {
      const text = String(h ?? "").trim();
      if (text) parts.push(text);
    }
  }
  for (const article of normalizeEconomyArticles(economyArticles)) {
    parts.push(`[経済・テック] ${article.title}`);
  }
  for (const article of normalizeSportsArticles(sportsArticles)) {
    parts.push(`[スポーツ] ${article.title}`);
  }
  return parts.join("  ｜  ");
}
