import test from "node:test";
import assert from "node:assert/strict";

import {
  buildTickerText,
  normalizeSportsArticles,
  resolveSportsArticleIndex,
} from "../public/js/sports.js";

test("normalizeSportsArticles handles valid, partial, and invalid payloads", () => {
  assert.deepEqual(normalizeSportsArticles(null), []);
  assert.deepEqual(normalizeSportsArticles(undefined), []);

  const articles = normalizeSportsArticles([
    null,
    { title: "   " },
    {
      category: "",
      title: "  Jリーグ開幕戦  ",
      summary: "  接戦を制しました。  ",
      presenter: "unknown",
    },
    {
      category: "NBA",
      title: "八村が14得点",
      summary: "延長戦で敗れました。",
      presenter: "commentator",
      source: "NHK SPORTS",
    },
  ]);

  assert.deepEqual(articles, [
    {
      category: "スポーツ",
      title: "Jリーグ開幕戦",
      summary: "接戦を制しました。",
      presenter: "caster",
      source: "NHK スポーツ",
    },
    {
      category: "NBA",
      title: "八村が14得点",
      summary: "延長戦で敗れました。",
      presenter: "commentator",
      source: "NHK SPORTS",
    },
  ]);
});

test("resolveSportsArticleIndex resolves explicit indices, commentator picks, and fallbacks", () => {
  const articles = [
    { category: "サッカー", title: "記事1", summary: "要約1", presenter: "caster", source: "NHK スポーツ" },
    { category: "NBA", title: "記事2", summary: "要約2", presenter: "caster", source: "NHK スポーツ" },
    { category: "スキー", title: "記事3", summary: "要約3", presenter: "commentator", source: "NHK スポーツ" },
  ];

  assert.equal(resolveSportsArticleIndex([], { sports_index: 0 }), -1);
  assert.equal(resolveSportsArticleIndex(articles, { speaker: "caster", sports_index: 1 }, 0), 1);
  assert.equal(resolveSportsArticleIndex(articles, { speaker: "caster", sports_index: 99 }, 1), 1);
  assert.equal(resolveSportsArticleIndex(articles, { speaker: "caster", sports_index: -1 }, 99), 0);
  assert.equal(resolveSportsArticleIndex(articles, { speaker: "commentator" }, 0), 2);
});

test("buildTickerText combines general headlines and sports titles cleanly", () => {
  const sports = [
    { category: "サッカー", title: "Jリーグ開幕", summary: "要約1", presenter: "caster", source: "NHK スポーツ" },
    { category: "スキー", title: "W杯優勝", summary: "要約2", presenter: "commentator", source: "NHK スポーツ" },
  ];

  assert.equal(
    buildTickerText(["総合ニュース1", "総合ニュース2"], []),
    "総合ニュース1  ｜  総合ニュース2"
  );
  assert.equal(
    buildTickerText(["総合ニュース1"], sports),
    "総合ニュース1  ｜  [スポーツ] Jリーグ開幕  ｜  [スポーツ] W杯優勝"
  );
  assert.equal(
    buildTickerText([], sports),
    "[スポーツ] Jリーグ開幕  ｜  [スポーツ] W杯優勝"
  );
});
