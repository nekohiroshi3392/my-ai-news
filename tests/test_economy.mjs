import test from "node:test";
import assert from "node:assert/strict";

import {
  normalizeEconomyArticles,
  resolveEconomyArticleIndex,
} from "../public/js/economy.js";
import { buildTickerText } from "../public/js/sports.js";

test("normalizeEconomyArticles handles valid, partial, and invalid payloads", () => {
  assert.deepEqual(normalizeEconomyArticles(null), []);
  assert.deepEqual(normalizeEconomyArticles(undefined), []);

  const articles = normalizeEconomyArticles([
    null,
    { title: "   " },
    {
      category: "",
      title: "  音楽生成AI発表  ",
      summary: "  部分編集に対応。  ",
      source: "",
    },
    {
      category: "ロボット",
      title: "自律ドローン開発",
      summary: "AI連携制御。",
      source: "CNET Japan",
    },
  ]);

  assert.deepEqual(articles, [
    {
      category: "AI・テック",
      title: "音楽生成AI発表",
      summary: "部分編集に対応。",
      source: "テック経済ニュース",
    },
    {
      category: "ロボット",
      title: "自律ドローン開発",
      summary: "AI連携制御。",
      source: "CNET Japan",
    },
  ]);
});

test("resolveEconomyArticleIndex resolves explicit indices and fallbacks", () => {
  const articles = [
    { category: "生成AI", title: "記事1", summary: "要約1", source: "ITmedia AI+" },
    { category: "ロボット", title: "記事2", summary: "要約2", source: "CNET Japan" },
    { category: "ガジェット", title: "記事3", summary: "要約3", source: "PC Watch" },
  ];

  assert.equal(resolveEconomyArticleIndex([], { economy_index: 0 }), -1);
  assert.equal(resolveEconomyArticleIndex(articles, { economy_index: 2 }, 0), 2);
  assert.equal(resolveEconomyArticleIndex(articles, { economy_index: 99 }, 1), 1);
  assert.equal(resolveEconomyArticleIndex(articles, { economy_index: -1 }, 99), 0);
  assert.equal(resolveEconomyArticleIndex(articles, {}, 1), 1);
});

test("buildTickerText orders general headlines, economy titles, and sports titles", () => {
  const economy = [
    { category: "生成AI", title: "Lyria 4発表", summary: "要約1", source: "ITmedia AI+" },
  ];
  const sports = [
    { category: "サッカー", title: "Jリーグ開幕", summary: "要約1", presenter: "caster", source: "NHK スポーツ" },
  ];

  assert.equal(
    buildTickerText(["総合1"], sports, economy),
    "総合1  ｜  [経済・テック] Lyria 4発表  ｜  [スポーツ] Jリーグ開幕"
  );
  assert.equal(
    buildTickerText(["総合1"], [], economy),
    "総合1  ｜  [経済・テック] Lyria 4発表"
  );
  assert.equal(
    buildTickerText(["総合1"], sports),
    "総合1  ｜  [スポーツ] Jリーグ開幕"
  );
});
