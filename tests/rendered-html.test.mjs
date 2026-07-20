import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);

  return worker.fetch(
    new Request("http://localhost/", { headers: { accept: "text/html" } }),
    { ASSETS: { fetch: async () => new Response("Not found", { status: 404 }) } },
    { waitUntil() {}, passThroughOnException() {} },
  );
}

test("server-renders the credit bond dashboard", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type") ?? "", /^text\/html\b/i);

  const html = await response.text();
  assert.match(html, /<title>信用债投资中枢<\/title>/i);
  assert.match(html, /投资监控与机会看板/);
  assert.match(html, /债券持仓市值/);
  assert.match(html, /风险预警中心/);
  assert.match(html, /组合风险仪表盘/);
  assert.match(html, /组合压力测试/);
  assert.match(html, /有额度且有 OFR 的高收益候选 Top 5/);
  assert.match(html, /OFR-估值利差/);
  assert.match(html, /已批复主体覆盖与额度使用/);
  assert.match(html, /符合准入要求的高收益主体候选/);
  assert.match(html, /数据更新入口/);
  assert.match(html, /DM \+ 批复真实匹配/);
  assert.doesNotMatch(html, /演示行情|估算模型|待接入/);
  assert.match(html, /DM 数据服务运行时段/);
  assert.match(html, /主要活跃券与持仓 OFR/);
});

test("keeps real data and demo market data clearly separated", async () => {
  const [page, layout, source, backend, css] = await Promise.all([
    readFile(new URL("../app/page.tsx", import.meta.url), "utf8"),
    readFile(new URL("../app/layout.tsx", import.meta.url), "utf8"),
    readFile(new URL("../backend/source_snapshot.json", import.meta.url), "utf8"),
    readFile(new URL("../backend/dm_service.py", import.meta.url), "utf8"),
    readFile(new URL("../app/globals.css", import.meta.url), "utf8"),
  ]);

  assert.match(page, /^"use client";/);
  assert.match(page, /本地预览：选择文件但不上传服务器/);
  assert.match(page, /AI 结果不替代信评和投资审批/);
  assert.match(page, /api\/settings\/schedule/);
  assert.match(page, /允许外部 AI 处理看板汇总数据/);
  assert.match(page, /查看详情（/);
  assert.match(page, /公募债投资覆盖/);
  assert.match(page, /私募债子额度覆盖/);
  assert.match(page, /不在有效批复库及失效库/);
  assert.doesNotMatch(page, /查看债券明细|查看主体使用明细|查看剩余额度明细|查看到期明细/);
  assert.match(page, /accept="\.xlsx,\.xls,\.csv,\.pdf,\.jpg,\.jpeg,\.png"/);
  assert.match(layout, /title:\s*"信用债投资中枢"/);
  assert.match(source, /"unique_bonds": 539/);
  assert.match(source, /"total_market_value_yi": 111\.525/);
  assert.match(backend, /yield_curve_spreads/);
  assert.match(backend, /opportunity_candidates/);
  assert.match(backend, /enrich_portfolio_regions/);
  assert.match(backend, /build_risk_and_stress/);
  assert.doesNotMatch(page, /演示行情|估算模型|待接入/);
  assert.doesNotMatch(page, /国开利差/);
  assert.match(css, /@media \(max-width: 640px\)/);
  assert.match(css, /prefers-reduced-motion/);
});
