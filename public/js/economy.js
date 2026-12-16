export function normalizeEconomyArticles(rawEconomy) {
  if (!Array.isArray(rawEconomy)) return [];
  const articles = [];
  for (const item of rawEconomy) {
    if (!item || typeof item !== "object") continue;
    const title = String(item.title ?? "").trim();
    if (!title) continue;
    const category = String(item.category ?? "").trim() || "AI・テック";
    const summary = String(item.summary ?? "").trim();
    const source = String(item.source ?? "").trim() || "テック経済ニュース";
    articles.push({
      category,
      title,
      summary,
      source,
    });
  }
  return articles;
}

export function resolveEconomyArticleIndex(articles, line, fallbackIndex = 0) {
  if (!Array.isArray(articles) || articles.length === 0) {
    return -1;
  }

  const rawIndex = line?.economy_index;
  if (Number.isInteger(rawIndex) && rawIndex >= 0 && rawIndex < articles.length) {
    return rawIndex;
  }

  if (Number.isInteger(fallbackIndex) && fallbackIndex >= 0 && fallbackIndex < articles.length) {
    return fallbackIndex;
  }
  return 0;
}
