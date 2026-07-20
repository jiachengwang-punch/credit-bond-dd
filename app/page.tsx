"use client";

import { ChangeEvent, ReactNode, useEffect, useState } from "react";

type SpreadType = "信用债" | "二级资本债" | "利率债";
type UploadKey = "universe" | "holdings" | "policy";
type RiskDimension = "industry" | "region" | "rating" | "maturity";
type StressScenario = "轻度" | "中度" | "重度";
type DetailView = "holdings" | "approval-usage" | "remaining-limits" | "maturity" | "opportunities" | "issuer-candidates";

type ScheduleSettings = {
  enabled: boolean;
  start_time: string;
  end_time: string;
  interval_minutes: number;
  weekdays: number[];
  spread_ai_enabled: boolean;
  spread_ai_times: string[];
  news_ai_enabled: boolean;
  news_ai_time: string;
  ai_external_data_consent: boolean;
};

type DMQuote = {
  security_id?: string;
  sec_short_name?: string;
  issue_date?: string | number;
  remaining_tenor?: string;
  issuer_full_name?: string;
  issuer_name?: string;
  broker_issue_time?: string;
  broker_bid_yield?: number;
  broker_bid_volume_value?: number;
  broker_ofr_yield?: number;
  broker_ofr_volume_value?: number;
  yield?: number;
  avg_yield?: number;
  trading_num?: number;
};

type ActiveRateBond = {
  bond_code?: string;
  bond_short_name?: string;
  bond_filter_type?: number;
  key_tenor?: number;
  trade_date?: string | number;
};

type ServiceStatus = {
  connected: boolean;
  in_run_window: boolean;
  last_refresh_at?: string;
  next_refresh_at?: string;
  last_error?: string;
  ai_provider_configured?: boolean;
  ai_external_data_consent?: boolean;
  ai_provider?: string;
  ai_last_error?: string;
  last_spread_ai_at?: string;
  last_news_ai_at?: string;
  last_discovery_ai_at?: string;
};

type ConcentrationItem = { label: string; market_value_yi: number; share_pct: number };
type PortfolioHolding = { code: string; name?: string; issuer?: string; market_value_yi: number; maturity?: string; remaining_years?: number; rating?: string; approval_status: string; asset_type?: string; industry?: string; region?: string; remaining_limit_yi?: number; private_remaining_yi?: number };
type EligibleIssuer = { issuer: string; rating?: string; province?: string | number; category?: string; remaining_limit_yi: number; private_remaining_yi: number; tenor_limit_years?: number; approval_expiry?: string };
type ApprovalUsage = { issuer: string; society_code?: string; province?: string | number; rating?: string; category?: string; limit_yi: number; invested_yi: number; public_invested_yi: number; remaining_limit_yi: number; private_limit_yi: number; private_invested_yi: number; private_remaining_yi: number; eligible: boolean; approval_expiry?: string };
type PortfolioSnapshot = {
  as_of: string;
  approval_as_of: string;
  summary: { total_market_value_yi: number; unique_bonds: number; unique_issuers: number; approved_market_value_pct: number; approved_issuer_count: number; approved_invested_issuer_count: number; approved_remaining_issuer_count: number; approved_total_limit_yi: number; approved_invested_amount_yi: number; approved_remaining_limit_yi: number; approved_limit_usage_pct: number; approved_issuer_coverage_pct: number; approved_public_invested_issuer_count: number; approved_public_invested_yi: number; approved_public_usage_pct: number; approved_private_limit_issuer_count: number; approved_private_invested_issuer_count: number; approved_private_total_limit_yi: number; approved_private_invested_yi: number; approved_private_remaining_yi: number; approved_private_usage_pct: number; restricted_market_value_yi: number; invalid_market_value_yi: number; maturity_within_one_year_yi: number };
  source_counts: { valid_rows: number; invalid_rows: number; bond_rows: number; unique_bonds: number };
  holdings: PortfolioHolding[];
  approval_usage: ApprovalUsage[];
  eligible_issuers: EligibleIssuer[];
  concentration: Record<string, ConcentrationItem[]>;
  region_coverage_pct?: number;
  region_unmatched_bonds?: number;
  region_data_source?: string;
};
type SpreadPoint = { date: string | number; spread_bp: number; curve_yield: number; benchmark_yield: number };
type Opportunity = { rank: number; bond: string; code: string; issuer: string; rating: string; remaining_tenor?: string; ofr_yield: number; ofr_volume_value?: number; valuation_yield?: number; valuation_source?: string; valuation_spread_bp?: number; remaining_limit_yi: number; private_remaining_yi: number; approval_expiry?: string };
type DiscoveryCandidate = { rank: number; issuer: string; province?: string; issuer_type?: string; rating?: string; fit_score?: number; yield_signal?: string; fit_reasons?: string[] | string; checks_required?: string[] | string; evidence_title?: string; evidence_link?: string; evidence_published?: string; not_in_library?: boolean };
type RiskData = { negative_outlooks: Array<Record<string, unknown>>; valuation_anomalies: Array<Record<string, unknown>>; default_rate_alerts: Array<Record<string, unknown>>; maturity_within_one_year_yi: number; low_liquidity_value_yi: number; announcement_source_configured: boolean; guarantee_source_configured: boolean };
type StressResult = { rate_bp: number; spread_bp: number; migration_pct: number; rate_loss_yi: number; spread_loss_yi: number; migration_loss_yi: number; liquidity_loss_yi: number; total_loss_yi: number };
type StressData = { weighted_duration: number; duration_covered_value_yi: number; duration_coverage_pct: number; scenarios: Record<StressScenario, StressResult> };
type MarketAI = { headline?: string; verdicts?: Array<{ market: string; verdict: string; reason: string; signals?: string[] }>; opportunity_summary?: string; portfolio_risk_summary?: string; updated_at?: string; provider?: string };
type NewsAlert = { issuer: string; category: string; title: string; published?: string; link?: string; impact: string; confidence: string };
type NewsAI = { summary?: string; alerts?: NewsAlert[]; scanned_issuers?: number; evidence_count?: number; updated_at?: string; provider?: string };
type DiscoveryAI = { summary?: string; candidates?: DiscoveryCandidate[]; evidence_count?: number; searched_queries?: number; excluded_library_issuers?: number; updated_at?: string; provider?: string };
type AIData = { market?: MarketAI; news?: NewsAI; discovery?: DiscoveryAI };

const API_BASE = "http://127.0.0.1:8000";
const defaultSchedule: ScheduleSettings = { enabled: true, start_time: "09:00", end_time: "17:30", interval_minutes: 10, weekdays: [0, 1, 2, 3, 4], spread_ai_enabled: true, spread_ai_times: ["10:00", "14:30"], news_ai_enabled: true, news_ai_time: "20:30", ai_external_data_consent: false };

const formatYi = (value: number) => `${value.toFixed(2)} 亿`;
const asStringList = (value: unknown): string[] => Array.isArray(value)
  ? value.map(String).filter(Boolean)
  : typeof value === "string" && value.trim() ? [value.trim()] : [];

function MiniLineChart({ values, labels }: { values: number[]; labels: string[] }) {
  const min = Math.min(...values) - 4;
  const max = Math.max(...values) + 4;
  const points = values
    .map((value, index) => {
      const x = (index / (values.length - 1)) * 640;
      const y = 170 - ((value - min) / (max - min)) * 140;
      return `${x},${y}`;
    })
    .join(" ");

  return (
    <div className="chart-wrap" aria-label="利差走势折线图">
      <div className="chart-scale"><span>{max.toFixed(2)}bp</span><span>{((max + min) / 2).toFixed(2)}bp</span><span>{min.toFixed(2)}bp</span></div>
      <svg viewBox="0 0 640 200" preserveAspectRatio="xMidYMid meet" role="img">
        <defs>
          <linearGradient id="spreadFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#246BFD" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#246BFD" stopOpacity="0" />
          </linearGradient>
        </defs>
        <line x1="0" y1="35" x2="640" y2="35" className="grid-line" />
        <line x1="0" y1="100" x2="640" y2="100" className="grid-line" />
        <line x1="0" y1="165" x2="640" y2="165" className="grid-line" />
        <polygon points={`0,180 ${points} 640,180`} fill="url(#spreadFill)" />
        <polyline points={points} fill="none" stroke="#246BFD" strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {values.map((value, index) => {
          const [x, y] = points.split(" ")[index].split(",");
          return <circle key={`${x}-${value}`} cx={x} cy={y} r="3.5" fill="#fff" stroke="#246BFD" strokeWidth="2" vectorEffect="non-scaling-stroke" />;
        })}
      </svg>
      <div className="chart-labels">{labels.map((label) => <span key={label}>{label}</span>)}</div>
    </div>
  );
}

function UploadCard({
  title,
  description,
  fileName,
  onChange,
}: {
  title: string;
  description: string;
  fileName?: string;
  onChange: (event: ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <label className="upload-card">
      <input type="file" accept=".xlsx,.xls,.csv,.pdf,.jpg,.jpeg,.png" onChange={onChange} />
      <span className="upload-mark">↑</span>
      <span className="upload-copy">
        <strong>{title}</strong>
        <small>{fileName || description}</small>
      </span>
      <span className="secondary-button">选择文件</span>
    </label>
  );
}

function DetailModal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  return (
    <div className="detail-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="detail-modal" role="dialog" aria-modal="true" aria-labelledby="detail-modal-title">
        <div className="detail-modal-header"><div><p className="panel-kicker">DETAILS</p><h2 id="detail-modal-title">{title}</h2></div><button type="button" className="modal-close" onClick={onClose} aria-label="关闭明细">×</button></div>
        <div className="detail-modal-body">{children}</div>
      </section>
    </div>
  );
}

function ConcentrationBars({ items }: { items: Array<{ label: string; marketValueYi: number; sharePct: number }> }) {
  const maxShare = Math.max(...items.map((item) => item.sharePct));
  return (
    <div className="concentration-bars">
      {items.map((item) => (
        <div className="concentration-row" key={item.label}>
          <div><span>{item.label}</span><b>{item.marketValueYi.toFixed(2)} 亿</b></div>
          <div className="concentration-track"><i style={{ width: `${Math.max(3, item.sharePct / maxShare * 100)}%` }} /></div>
          <small>{item.sharePct.toFixed(1)}%</small>
        </div>
      ))}
    </div>
  );
}

export default function Home() {
  const [spreadType, setSpreadType] = useState<SpreadType>("信用债");
  const [files, setFiles] = useState<Partial<Record<UploadKey, string>>>({});
  const [riskDimension, setRiskDimension] = useState<RiskDimension>("industry");
  const [stressScenario, setStressScenario] = useState<StressScenario>("中度");
  const [schedule, setSchedule] = useState<ScheduleSettings>(defaultSchedule);
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus>({ connected: false, in_run_window: false });
  const [dmQuotes, setDmQuotes] = useState<DMQuote[]>([]);
  const [activeRateBonds, setActiveRateBonds] = useState<ActiveRateBond[]>([]);
  const [sentimentRows, setSentimentRows] = useState<Record<string, unknown>[]>([]);
  const [quoteMode, setQuoteMode] = useState<string>("");
  const [portfolioData, setPortfolioData] = useState<PortfolioSnapshot | null>(null);
  const [realSpreads, setRealSpreads] = useState<Partial<Record<SpreadType, SpreadPoint[]>>>({});
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [opportunityCoverage, setOpportunityCoverage] = useState({ issuers_scanned: 0, issuer_universe: 0, bonds_scanned: 0, ofr_candidates: 0, scan_error: "", using_previous_cache: false });
  const [riskData, setRiskData] = useState<RiskData | null>(null);
  const [stressData, setStressData] = useState<StressData | null>(null);
  const [aiData, setAiData] = useState<AIData>({});
  const [serviceMessage, setServiceMessage] = useState("正在连接本地 Python 数据服务");
  const [savingSchedule, setSavingSchedule] = useState(false);
  const [detailView, setDetailView] = useState<DetailView | null>(null);

  const loadDashboard = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/dashboard`, { cache: "no-store" });
      if (!response.ok) throw new Error("服务响应异常");
      const payload = await response.json();
      setSchedule(payload.schedule || defaultSchedule);
      setServiceStatus(payload.status || { connected: false, in_run_window: false });
      setDmQuotes(payload.data?.quotes || []);
      setActiveRateBonds(payload.data?.active_rate_bonds || []);
      setSentimentRows(payload.data?.sentiment || []);
      setQuoteMode(payload.data?.quote_mode || "");
      setPortfolioData(payload.data?.portfolio || null);
      setRealSpreads(payload.data?.spread_series || {});
      setOpportunities(payload.data?.opportunities || []);
      setOpportunityCoverage(payload.data?.opportunity_coverage || { issuers_scanned: 0, issuer_universe: 0, bonds_scanned: 0, ofr_candidates: 0, scan_error: "", using_previous_cache: false });
      setRiskData(payload.data?.risk || null);
      setStressData(payload.data?.stress || null);
      setAiData(payload.data?.ai || {});
      setServiceMessage(payload.status?.in_run_window ? "运行时段内，定时刷新已启用" : "当前在停跑时段，展示最后缓存");
    } catch {
      setServiceStatus({ connected: false, in_run_window: false });
      setServiceMessage("Python 数据服务未启动，真实数据暂不可用");
    }
  };

  useEffect(() => {
    loadDashboard();
    const timer = window.setInterval(loadDashboard, 30000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!detailView) return;
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") setDetailView(null); };
    document.addEventListener("keydown", closeOnEscape);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", closeOnEscape); document.body.style.overflow = ""; };
  }, [detailView]);

  const handleFile = (key: UploadKey) => (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) setFiles((current) => ({ ...current, [key]: file.name }));
  };

  const refresh = async () => {
    setServiceMessage("正在从 DM 手动刷新");
    try {
      const response = await fetch(`${API_BASE}/api/refresh?force=true`, { method: "POST" });
      if (!response.ok) throw new Error("刷新失败");
      await loadDashboard();
      setServiceMessage("DM 数据已手动刷新");
    } catch {
      setServiceMessage("手动刷新失败，请确认 Python 数据服务与 DM 网络连接");
    }
  };

  const saveSchedule = async () => {
    setSavingSchedule(true);
    try {
      const response = await fetch(`${API_BASE}/api/settings/schedule`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(schedule),
      });
      if (!response.ok) throw new Error("保存失败");
      await loadDashboard();
      setServiceMessage("运行时段设置已保存");
    } catch {
      setServiceMessage("设置保存失败，请先启动 Python 数据服务");
    } finally {
      setSavingSchedule(false);
    }
  };

  const latestSentiment = sentimentRows[sentimentRows.length - 1];
  const realSentiment = latestSentiment ? [
    { label: "银行", score: Number(latestSentiment.index_bank) },
    { label: "券商", score: Number(latestSentiment.index_securities) },
    { label: "保险", score: Number(latestSentiment.index_insurance) },
    { label: "基金", score: Number(latestSentiment.index_fund) },
  ].filter((item) => Number.isFinite(item.score)).map((item) => ({ ...item, value: Math.max(0, Math.min(100, 50 + item.score / 2)) })) : [];
  const displayedSentiment = realSentiment;
  const sentimentScore = realSentiment.length ? Math.round(realSentiment.reduce((sum, item) => sum + item.score, 0) / realSentiment.length) : 0;
  const activeQuoteRows = activeRateBonds.map((bond) => ({
    bond,
    quote: dmQuotes.find((quote) => quote.security_id === bond.bond_code),
  }));
  const dmOfrRows = dmQuotes.filter((quote) => Number.isFinite(Number(quote.broker_ofr_yield))).sort((a, b) => Number(b.broker_ofr_yield) - Number(a.broker_ofr_yield)).slice(0, 5);
  const lastRefreshLabel = serviceStatus.last_refresh_at ? new Date(serviceStatus.last_refresh_at).toLocaleString("zh-CN", { hour12: false }) : "尚未刷新";
  const aiReady = Boolean(serviceStatus.ai_provider_configured && schedule.ai_external_data_consent);

  const currentSpreadPoints = realSpreads[spreadType] || [];
  const currentSpread = currentSpreadPoints.map((point) => Number(point.spread_bp.toFixed(2)));
  const chartLabels = currentSpreadPoints.filter((_, index) => index === 0 || index === Math.floor((currentSpreadPoints.length - 1) / 2) || index === currentSpreadPoints.length - 1).map((point) => new Date(point.date).toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" }));
  const latestSpread = currentSpread.length ? currentSpread[currentSpread.length - 1] : null;
  const spreadChange = currentSpread.length > 1 ? Number((currentSpread[currentSpread.length - 1] - currentSpread[0]).toFixed(2)) : 0;
  const totalMarketValue = portfolioData?.summary.total_market_value_yi || 0;
  const stress = stressData?.scenarios?.[stressScenario];
  const totalStressLoss = stress?.total_loss_yi || 0;
  const stressLossPct = totalMarketValue ? totalStressLoss / totalMarketValue * 100 : 0;
  const concentrationItems = (portfolioData?.concentration?.[riskDimension] || []).map((item) => ({ label: item.label, marketValueYi: item.market_value_yi, sharePct: item.share_pct }));
  const topIssuerShare = portfolioData?.concentration?.issuer?.[0]?.share_pct || 0;
  const topIndustry = portfolioData?.concentration?.industry?.[0];
  const weightedRemainingYears = portfolioData?.holdings.reduce((sum, row) => sum + (row.remaining_years || 0) * row.market_value_yi, 0) || 0;
  const weightedRemaining = totalMarketValue ? weightedRemainingYears / totalMarketValue : 0;
  const assetTypes = portfolioData?.concentration?.asset_type || [];
  const assetColors = ["#246bfd", "#7c5cfc", "#21a179", "#f2a93b", "#d36a72", "#7c899c"];
  let donutCursor = 0;
  const donutGradient = assetTypes.length ? `conic-gradient(${assetTypes.map((item, index) => { const start = donutCursor; donutCursor += item.share_pct; return `${assetColors[index % assetColors.length]} ${start}% ${donutCursor}%`; }).join(",")})` : "#edf1f5";
  const riskAlertRows = [
    ...(aiData.news?.alerts || []).slice(0, 3).map((item) => ({ type: item.category, severity: item.confidence === "高" ? "high" : "medium", title: item.title, detail: `${item.issuer}：${item.impact}`, source: "互联网 + DeepSeek", link: item.link })),
    ...(riskData?.valuation_anomalies || []).slice(0, 3).map((item) => ({ type: "估值异常", severity: "high", title: String(item.bond || item.code || "持仓债券"), detail: `成交收益率偏离中债估值 ${item.deviation_bp} bp`, source: "DM 日度行情", link: undefined })),
    ...(riskData?.negative_outlooks || []).slice(0, 3).map((item) => ({ type: "评级展望", severity: "medium", title: String(item.bond || item.code || "持仓债券"), detail: `${item.rating || "--"} / ${item.outlook || "非稳定"}`, source: "DM 评级", link: undefined })),
    ...(riskData?.default_rate_alerts || []).slice(0, 3).map((item) => ({ type: "隐含违约率", severity: "medium", title: String(item.bond || item.code || "持仓债券"), detail: `一年期隐含违约率 ${item.default_rate_pct}%`, source: "DM 隐含违约率", link: undefined })),
  ];
  const approvedUsageRows = (portfolioData?.approval_usage || []).filter((row) => row.eligible).slice().sort((a, b) => b.invested_yi - a.invested_yi);
  const discoveryCandidates = aiData.discovery?.candidates || [];
  const remainingLimitRows = approvedUsageRows.filter((row) => row.remaining_limit_yi > 0).slice().sort((a, b) => b.remaining_limit_yi - a.remaining_limit_yi);
  const maturityRows = (portfolioData?.holdings || []).filter((row) => row.remaining_years !== undefined && row.remaining_years <= 1).slice().sort((a, b) => (a.remaining_years || 0) - (b.remaining_years || 0));
  const detailTitles: Record<DetailView, string> = {
    holdings: "债券持仓明细",
    "approval-usage": "已批主体投资使用明细",
    "remaining-limits": "批复剩余可投额度明细",
    maturity: "一年内到期持仓明细",
    opportunities: "有额度且有 OFR 的高收益候选 Top 50",
    "issuer-candidates": "库外高收益主体候选 Top 50",
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">CB</span>
          <span><strong>信用债投资中枢</strong><small>Credit Bond Desk</small></span>
        </div>
        <nav aria-label="主导航">
          <a href="#overview" className="nav-item active"><span>01</span>总览</a>
          <a href="#risk-alerts" className="nav-item"><span>02</span>风险预警</a>
          <a href="#portfolio-risk" className="nav-item"><span>03</span>组合风险</a>
          <a href="#stress-test" className="nav-item"><span>04</span>压力测试</a>
          <a href="#market" className="nav-item"><span>05</span>行情与利差</a>
          <a href="#opportunities" className="nav-item"><span>06</span>机会发现</a>
          <a href="#portfolio" className="nav-item"><span>07</span>持仓与额度</a>
          <a href="#ai-candidates" className="nav-item"><span>08</span>AI 主体筛选</a>
          <a href="#data-center" className="nav-item"><span>09</span>数据更新</a>
        </nav>
        <div className="sidebar-status">
          <div className="status-line"><span className="status-dot online" />持仓与批复：已载入</div>
          <div className="status-line"><span className={`status-dot ${serviceStatus.connected ? "online" : "pending"}`} />DM 行情：{serviceStatus.connected ? "已连接" : "服务未启动"}</div>
          <small>内部使用 · AI 按授权外发汇总</small>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <p className="eyebrow">固定收益投资部 / 信用债</p>
            <h1>投资监控与机会看板</h1>
          </div>
          <div className="topbar-actions">
            <div className="refresh-control">
              <span className={`status-dot ${serviceStatus.connected ? "online" : "pending"}`} />
              <span>{serviceStatus.connected ? `DM 已连接 · ${schedule.interval_minutes} 分钟` : "DM 未连接"}</span>
            </div>
            <button type="button" className="secondary-button" onClick={refresh}>手动刷新</button>
            <a className="primary-button" href="#data-center">更新数据</a>
          </div>
        </header>

        <section className="source-banner" aria-label="数据状态说明">
          <div><strong>数据口径</strong> 持仓截至 {portfolioData?.as_of || "--"}；批复名单截至 {portfolioData?.approval_as_of || "--"}。</div>
          <div><span className={serviceStatus.connected ? "live-badge" : "local-only"}>{serviceStatus.connected ? "DM 真实行情" : "真实数据不可用"}</span> {serviceMessage}。最近刷新 {lastRefreshLabel}</div>
        </section>

        <section className="panel schedule-panel" aria-labelledby="schedule-title">
          <div className="panel-header">
            <div><p className="panel-kicker">DATA SERVICE SCHEDULE</p><h2 id="schedule-title">DM 数据服务运行时段</h2></div>
            <span className={serviceStatus.in_run_window ? "live-badge" : "local-only"}>{serviceStatus.in_run_window ? "正在定时运行" : "当前已停跑"}</span>
          </div>
          <div className="schedule-form">
            <label className="schedule-switch"><input type="checkbox" checked={schedule.enabled} onChange={(event) => setSchedule((current) => ({ ...current, enabled: event.target.checked }))} /><span>启用定时刷新</span></label>
            <label><span>开始时间</span><input type="time" value={schedule.start_time} onChange={(event) => setSchedule((current) => ({ ...current, start_time: event.target.value }))} /></label>
            <label><span>结束时间</span><input type="time" value={schedule.end_time} onChange={(event) => setSchedule((current) => ({ ...current, end_time: event.target.value }))} /></label>
            <label><span>刷新间隔</span><select value={schedule.interval_minutes} onChange={(event) => setSchedule((current) => ({ ...current, interval_minutes: Number(event.target.value) }))}><option value={5}>5 分钟</option><option value={10}>10 分钟</option><option value={15}>15 分钟</option><option value={30}>30 分钟</option></select></label>
            <button type="button" className="primary-button" onClick={saveSchedule} disabled={savingSchedule}>{savingSchedule ? "保存中" : "保存设置"}</button>
          </div>
          <div className="ai-schedule-form">
            <label className="schedule-switch"><input type="checkbox" checked={schedule.spread_ai_enabled} onChange={(event) => setSchedule((current) => ({ ...current, spread_ai_enabled: event.target.checked }))} /><span>利差 AI 分析</span></label>
            <label><span>上午分析</span><input type="time" value={schedule.spread_ai_times[0]} onChange={(event) => setSchedule((current) => ({ ...current, spread_ai_times: [event.target.value, current.spread_ai_times[1]] }))} /></label>
            <label><span>下午分析</span><input type="time" value={schedule.spread_ai_times[1]} onChange={(event) => setSchedule((current) => ({ ...current, spread_ai_times: [current.spread_ai_times[0], event.target.value] }))} /></label>
            <label className="schedule-switch"><input type="checkbox" checked={schedule.news_ai_enabled} onChange={(event) => setSchedule((current) => ({ ...current, news_ai_enabled: event.target.checked }))} /><span>晚间负面信息搜索</span></label>
            <label><span>晚间搜索</span><input type="time" value={schedule.news_ai_time} onChange={(event) => setSchedule((current) => ({ ...current, news_ai_time: event.target.value }))} /></label>
            <label className="schedule-switch consent-switch"><input type="checkbox" checked={schedule.ai_external_data_consent} onChange={(event) => setSchedule((current) => ({ ...current, ai_external_data_consent: event.target.checked }))} /><span>允许外部 AI 处理看板汇总数据</span></label>
          </div>
          <div className="schedule-note">按北京时间运行。AI 服务：{!serviceStatus.ai_provider_configured ? "待配置 DeepSeek API Key" : !schedule.ai_external_data_consent ? "Key 已识别，待授权数据外发" : "DeepSeek 已授权，可执行"}。启用后，利差任务会发送市场指标、组合汇总和候选摘要；晚间任务会向 Bing/DeepSeek 发送重点持仓主体名称及公开搜索结果。</div>
        </section>

        <section id="overview" className="kpi-grid">
          <button type="button" className="kpi-card primary-kpi" onClick={() => setDetailView("holdings")}>
            <div className="kpi-label">债券持仓市值</div>
            <div className="kpi-value">{formatYi(portfolioData?.summary.total_market_value_yi || 0)}</div>
            <div className="kpi-meta">{portfolioData?.summary.unique_bonds || 0} 只券 · {portfolioData?.summary.unique_issuers || 0} 个发行人</div>
          </button>
          <button type="button" className="kpi-card" onClick={() => setDetailView("approval-usage")}>
            <div className="kpi-label">已批主体投资使用</div>
            <div className="kpi-value">{portfolioData?.summary.approved_invested_issuer_count || 0} / {portfolioData?.summary.approved_issuer_count || 0} 家</div>
            <div className="progress"><span style={{ width: `${Math.min(100, portfolioData?.summary.approved_limit_usage_pct || 0)}%` }} /></div>
            <div className="kpi-meta">已投 {formatYi(portfolioData?.summary.approved_invested_amount_yi || 0)} / 批复 {formatYi(portfolioData?.summary.approved_total_limit_yi || 0)}</div>
          </button>
          <button type="button" className="kpi-card success-kpi" onClick={() => setDetailView("remaining-limits")}>
            <div className="kpi-label">批复剩余可投额度</div>
            <div className="kpi-value">{formatYi(portfolioData?.summary.approved_remaining_limit_yi || 0)}</div>
            <div className="kpi-meta">{portfolioData?.summary.approved_remaining_issuer_count || 0} 家主体仍有可用额度</div>
          </button>
          <button type="button" className="kpi-card warning-kpi" onClick={() => setDetailView("maturity")}>
            <div className="kpi-label">一年内到期持仓</div>
            <div className="kpi-value">{formatYi(portfolioData?.summary.maturity_within_one_year_yi || 0)}</div>
            <div className="kpi-meta">用于再投资安排与到期资金预测</div>
          </button>
        </section>

        <section id="risk-alerts" className="panel risk-alert-panel">
          <div className="panel-header">
            <div><p className="panel-kicker">RISK ALERT CENTER</p><h2>风险预警中心</h2></div>
            <div className="risk-header-summary"><span><b>{riskData?.valuation_anomalies.length || 0}</b> 估值异常</span><span><b>{riskData?.negative_outlooks.length || 0}</b> 非稳定展望</span><span><b>{riskData?.default_rate_alerts.length || 0}</b> 违约率预警</span></div>
          </div>
          <div className="ai-job-strip"><span>晚间互联网监测</span><strong>{schedule.news_ai_time}</strong><b className={aiReady ? "ready" : "waiting"}>{aiData.news?.updated_at ? "已生成" : aiReady ? "已启用" : serviceStatus.ai_provider_configured ? "待授权" : "待配置 AI API"}</b><small>{aiData.news?.updated_at ? `最近扫描 ${aiData.news.scanned_issuers || 0} 个重点主体，发现 ${aiData.news.alerts?.length || 0} 条有效线索` : "覆盖重点持仓主体负面公告、评级舆情与担保变化线索"}</small></div>
          <div className="risk-alert-layout">
            <div className="risk-type-grid">
              {[
                ["评级展望", `${riskData?.negative_outlooks.length || 0} 项`, riskData?.negative_outlooks.length ? "high" : "ok"],
                ["估值异常", `${riskData?.valuation_anomalies.length || 0} 项`, riskData?.valuation_anomalies.length ? "high" : "ok"],
                ["隐含违约率", `${riskData?.default_rate_alerts.length || 0} 项`, riskData?.default_rate_alerts.length ? "high" : "ok"],
                ["负面公告/担保", `${aiData.news?.alerts?.length || 0} 项`, aiData.news?.alerts?.length ? "high" : aiData.news?.updated_at ? "ok" : "pending"],
                ["到期压力", `${(riskData?.maturity_within_one_year_yi || 0).toFixed(2)} 亿`, "high"],
              ].map(([label, value, level]) => (
                <div className={`risk-type-card ${level}`} key={label}>
                  <span>{label}</span><strong>{value}</strong><small>{label === "到期压力" ? "一年内到期规模" : label === "负面公告/担保" ? "公开网页检索 + DeepSeek 复核" : "DM 实际监测结果"}</small>
                </div>
              ))}
            </div>
            <div className="alert-list">
              {riskAlertRows.map((alert) => (
                <article className="alert-row" key={alert.title}>
                  <span className={`alert-severity ${alert.severity}`} />
                  <div><div className="alert-title"><span>{alert.type}</span>{alert.link ? <a href={alert.link} target="_blank" rel="noreferrer">{alert.title}</a> : <strong>{alert.title}</strong>}</div><p>{alert.detail}</p></div>
                  <small>{alert.source}</small>
                </article>
              ))}
              {!riskAlertRows.length && <div className="empty-state">当前 DM 覆盖范围内未触发评级、估值或隐含违约率预警</div>}
            </div>
          </div>
        </section>

        <section className="dashboard-grid risk-grid">
          <article id="portfolio-risk" className="panel concentration-panel">
            <div className="panel-header">
              <div><p className="panel-kicker">PORTFOLIO RISK</p><h2>组合风险仪表盘</h2></div>
              <div className="segment-control risk-segments">
                {(["industry", "region", "rating", "maturity"] as RiskDimension[]).map((dimension) => {
                  const labels = { industry: "行业", region: "区域", rating: "评级", maturity: "期限" };
                  return <button key={dimension} type="button" className={riskDimension === dimension ? "active" : ""} onClick={() => setRiskDimension(dimension)}>{labels[dimension]}</button>;
                })}
              </div>
            </div>
            <div className="risk-metrics">
              <div><span>前一大发行人</span><strong>{topIssuerShare.toFixed(2)}%</strong><small>主体集中度</small></div>
              <div><span>加权剩余期限</span><strong>{weightedRemaining.toFixed(2)}</strong><small>年</small></div>
              <div><span>DM 加权久期</span><strong>{(stressData?.weighted_duration || 0).toFixed(2)}</strong><small>年 · 覆盖 {stressData?.duration_coverage_pct || 0}%</small></div>
              <div><span>一年内到期</span><strong>{(portfolioData?.summary.maturity_within_one_year_yi || 0).toFixed(2)}</strong><small>亿元</small></div>
            </div>
            <ConcentrationBars items={concentrationItems} />
            <div className="coverage-note">
              {riskDimension === "region" ? `区域按 DM 工商企业注册省份匹配，当前覆盖 ${portfolioData?.region_coverage_pct || 0}%，未匹配 ${portfolioData?.region_unmatched_bonds || 0} 只。` : "集中度按债券全价市值计算。"}
              {riskDimension === "industry" && topIndustry && ` 当前最大行业为${topIndustry.label}，占比 ${topIndustry.share_pct.toFixed(2)}%。`}
            </div>
            {aiData.market?.portfolio_risk_summary && <div className="ai-note"><strong>DeepSeek 风险摘要</strong>{aiData.market.portfolio_risk_summary}</div>}
          </article>

          <article id="stress-test" className="panel stress-panel">
            <div className="panel-header">
              <div><p className="panel-kicker">STRESS TEST</p><h2>组合压力测试</h2></div>
              <span className={stressData ? "live-badge" : "local-only"}>{stressData ? "DM 逐券久期" : "数据不可用"}</span>
            </div>
            <div className="segment-control stress-segments">
              {(["轻度", "中度", "重度"] as StressScenario[]).map((scenario) => (
                <button key={scenario} type="button" className={stressScenario === scenario ? "active" : ""} onClick={() => setStressScenario(scenario)}>{scenario}</button>
              ))}
            </div>
            <div className="stress-result">
              <span>预计组合市值损失</span>
              <strong>-{totalStressLoss.toFixed(2)}<small> 亿元</small></strong>
              <b>-{stressLossPct.toFixed(2)}%</b>
            </div>
            <div className="stress-assumptions">
              <div><span>利率曲线上移</span><b>+{stress?.rate_bp || 0} bp</b></div>
              <div><span>信用利差扩大</span><b>+{stress?.spread_bp || 0} bp</b></div>
              <div><span>AA+ 评级迁移</span><b>{stress?.migration_pct || 0}%</b></div>
              <div><span>低流动性实际头寸</span><b>{(riskData?.low_liquidity_value_yi || 0).toFixed(2)} 亿</b></div>
            </div>
            <div className="loss-waterfall" aria-label="压力损失分解">
              {[
                ["利率", stress?.rate_loss_yi || 0], ["信用利差", stress?.spread_loss_yi || 0], ["评级迁移", stress?.migration_loss_yi || 0], ["流动性", stress?.liquidity_loss_yi || 0],
              ].map(([label, value]) => (
                <div key={String(label)}><span>{label}</span><i style={{ width: `${totalStressLoss ? Number(value) / totalStressLoss * 100 : 0}%` }} /><b>{Number(value).toFixed(2)} 亿</b></div>
              ))}
            </div>
            <p className="panel-note">基于 DM 逐券中债/上清所修正久期、实际持仓市值及 DM 流动性评分计算；当前久期覆盖市值 {(stressData?.duration_covered_value_yi || 0).toFixed(2)} 亿元，覆盖率 {stressData?.duration_coverage_pct || 0}%；冲击幅度为可切换压力情景假设。</p>
          </article>
        </section>

        <section id="market" className="dashboard-grid market-grid">
          <article className="panel spread-panel">
            <div className="panel-header">
              <div><p className="panel-kicker">MARKET SPREAD</p><h2>收益率与利差监控</h2></div>
              <div className="segment-control">
                {(["信用债", "二级资本债", "利率债"] as SpreadType[]).map((type) => (
                  <button key={type} type="button" className={spreadType === type ? "active" : ""} onClick={() => setSpreadType(type)}>{type}</button>
                ))}
              </div>
            </div>
            <div className="spread-summary">
              <div><small>{spreadType}对标利差</small><strong>{latestSpread === null ? "--" : latestSpread.toFixed(2)}<span> bp</span></strong></div>
              <div className={spreadChange <= 0 ? "change down" : "change up"}>{spreadChange > 0 ? "+" : ""}{spreadChange.toFixed(2)} bp</div>
              <div className="benchmark-note">DM 中债收益率曲线 · 日度真实口径</div>
            </div>
            {currentSpread.length > 1 ? <MiniLineChart values={currentSpread} labels={chartLabels} /> : <div className="empty-state">等待 DM 收益率曲线数据</div>}
            <div className="ai-analysis-card">
              <div><span>AI 利差判断</span><strong>{schedule.spread_ai_times.join(" / ")}</strong></div>
              <p>{aiData.market?.headline || (aiReady ? "将在设定时点综合利差、机构情绪、OFR与流动性，输出关注/等待/回避结论。" : serviceStatus.ai_provider_configured ? "DeepSeek Key 已识别；需在设置中授权处理看板汇总数据。" : "定时任务与分析输入已准备；配置 DeepSeek API Key 后开始生成投资适宜性结论。")}</p>
              <b className={aiReady ? "ready" : "waiting"}>{aiData.market?.updated_at ? "已生成" : aiReady ? "已启用" : serviceStatus.ai_provider_configured ? "待授权" : "待配置"}</b>
            </div>
          </article>

          <article className="panel sentiment-panel">
            <div className="panel-header"><div><p className="panel-kicker">INSTITUTION FLOW</p><h2>机构情绪</h2></div><span className={realSentiment.length ? "live-badge" : "local-only"}>{realSentiment.length ? "DM 真实" : "数据不可用"}</span></div>
            <div className="sentiment-score"><strong>{sentimentScore > 0 ? "+" : ""}{sentimentScore}</strong><span>{sentimentScore >= 15 ? "偏积极" : sentimentScore <= -15 ? "偏谨慎" : "中性"}</span></div>
            <div className="sentiment-bars">
              {displayedSentiment.map((item) => (
                <div className="sentiment-row" key={item.label}>
                  <span>{item.label}</span><div><i style={{ width: `${item.value}%` }} /></div><b>{item.score > 0 ? "+" : ""}{item.score}</b>
                </div>
              ))}
              {!displayedSentiment.length && <div className="empty-state">等待 DM 机构行为数据</div>}
            </div>
            <p className="panel-note">数据来自国利货币 5 分钟买卖力量指数；当前展示最新发布时点的银行、券商、保险与广义基金实际值。</p>
          </article>
        </section>

        <section className="panel live-market-panel">
          <div className="panel-header">
            <div><p className="panel-kicker">DM LIVE MARKET</p><h2>主要活跃券与持仓 OFR</h2></div>
            <div className="header-note"><span className={serviceStatus.connected ? "live-badge" : "local-only"}>{serviceStatus.connected ? (quoteMode === "realtime" ? "实时最新" : "最近收盘") : "等待服务"}</span> 行情由 Python 服务统一缓存</div>
          </div>
          <div className="live-market-grid">
            <div className="table-wrap compact-table">
              <table><thead><tr><th>活跃券</th><th>期限</th><th>买价收益率</th><th>卖价收益率</th></tr></thead><tbody>
                {activeQuoteRows.map(({ bond, quote }) => <tr key={`${bond.bond_filter_type}-${bond.key_tenor}`}><td><strong>{bond.bond_short_name || bond.bond_code}</strong><small>{bond.bond_code} · {bond.bond_filter_type === 1 ? "国债" : "国开债"}</small></td><td>{bond.key_tenor}Y</td><td className="number">{Number.isFinite(Number(quote?.broker_bid_yield)) ? `${Number(quote?.broker_bid_yield).toFixed(3)}%` : "--"}</td><td className="number positive">{Number.isFinite(Number(quote?.broker_ofr_yield)) ? `${Number(quote?.broker_ofr_yield).toFixed(3)}%` : "--"}</td></tr>)}
                {!activeQuoteRows.length && <tr><td colSpan={4} className="empty-cell">启动 Python 服务后显示 DM 活跃券</td></tr>}
              </tbody></table>
            </div>
            <div className="table-wrap compact-table">
              <table><thead><tr><th>持仓券</th><th>剩余期限</th><th>最优 OFR</th><th>OFR 量</th></tr></thead><tbody>
                {dmOfrRows.map((quote) => <tr key={quote.security_id}><td><strong>{quote.sec_short_name || quote.security_id}</strong><small>{quote.security_id} · {quote.issuer_full_name || quote.issuer_name}</small></td><td>{quote.remaining_tenor || "--"}</td><td className="number positive">{Number(quote.broker_ofr_yield).toFixed(3)}%</td><td className="number">{Number.isFinite(Number(quote.broker_ofr_volume_value)) ? `${Number(quote.broker_ofr_volume_value).toFixed(0)} 万` : "--"}</td></tr>)}
                {!dmOfrRows.length && <tr><td colSpan={4} className="empty-cell">当前缓存中暂无有效 OFR</td></tr>}
              </tbody></table>
            </div>
          </div>
        </section>

        <section id="opportunities" className="panel opportunity-panel">
          <div className="panel-header">
            <div><p className="panel-kicker">TOP OPPORTUNITIES</p><h2>有额度且有 OFR 的高收益候选 Top 5</h2></div>
            <div className="header-actions"><div className="header-note"><span className="live-badge">DM + 批复真实匹配</span> 扫描 {opportunityCoverage.issuers_scanned}/{opportunityCoverage.issuer_universe || portfolioData?.summary.approved_remaining_issuer_count || 0} 个有额度主体、{opportunityCoverage.bonds_scanned} 只存续券</div><button type="button" className="secondary-button" onClick={() => setDetailView("opportunities")}>查看详情（{Math.min(50, opportunities.length)}/50）</button></div>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>排名</th><th>候选债券 / 主体</th><th>评级</th><th>OFR 收益率</th><th>估值收益率</th><th>OFR-估值利差</th><th>OFR 量</th><th>剩余额度</th><th>剩余期限</th></tr></thead>
              <tbody>
                {opportunities.slice(0, 5).map((item) => (
                  <tr key={item.rank}>
                    <td><span className="rank">{item.rank}</span></td>
                    <td><strong>{item.bond}</strong><small>{item.code} · {item.issuer}</small></td>
                    <td><span className="rating-tag">{item.rating}</span></td>
                    <td className="number positive">{item.ofr_yield.toFixed(3)}%</td>
                    <td className="number">{item.valuation_yield === undefined || item.valuation_yield === null ? "--" : `${item.valuation_yield.toFixed(3)}%`}</td>
                    <td className="number">{item.valuation_spread_bp === undefined || item.valuation_spread_bp === null ? "--" : `${item.valuation_spread_bp > 0 ? "+" : ""}${item.valuation_spread_bp.toFixed(1)} bp`}</td>
                    <td className="number">{item.ofr_volume_value ? `${Number(item.ofr_volume_value).toFixed(0)}万` : "未带量"}</td>
                    <td className="number">{item.remaining_limit_yi.toFixed(1)} 亿</td>
                    <td><div className="score-cell"><b>{item.remaining_tenor || "--"}</b></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!opportunities.length && <div className="empty-state">当前扫描范围内没有同时满足有效批复、剩余额度、期限和实时 OFR 的债券</div>}
          </div>
          <div className="ai-note"><strong>{aiData.market?.opportunity_summary ? "DeepSeek 机会点评" : "排序口径"}</strong>{aiData.market?.opportunity_summary || `批复有效、剩余额度与期限为硬约束；按 OFR 收益率减逐券估值收益率的利差排序，估值优先使用中债行权收益率，其次为中债到期、上清所及中证估值。当前显示 ${opportunityCoverage.using_previous_cache ? "上一版真实缓存" : "本次实际扫描结果"}${opportunityCoverage.scan_error ? `；${opportunityCoverage.scan_error}` : ""}。`}</div>
        </section>

        <section id="portfolio" className="dashboard-grid portfolio-grid">
          <article className="panel holdings-panel">
            <div className="panel-header">
              <div><p className="panel-kicker">APPROVAL COVERAGE</p><h2>已批复主体覆盖与额度使用</h2></div>
              <button type="button" className="secondary-button" onClick={() => setDetailView("approval-usage")}>主体明细</button>
            </div>
            <div className="approval-overview">
              <div className="approval-stat"><span>有效批复主体</span><strong>{portfolioData?.summary.approved_issuer_count || 0}</strong><small>家</small></div>
              <div className="approval-stat"><span>已有投资主体</span><strong>{portfolioData?.summary.approved_invested_issuer_count || 0}</strong><small>家</small></div>
              <div className="approval-stat"><span>机构覆盖率</span><strong>{(portfolioData?.summary.approved_issuer_coverage_pct || 0).toFixed(1)}</strong><small>%</small></div>
              <div className="approval-stat"><span>总额度使用率</span><strong>{(portfolioData?.summary.approved_limit_usage_pct || 0).toFixed(1)}</strong><small>%</small></div>
            </div>
            <div className="quota-coverage-list">
              <article>
                <div className="quota-head"><div><span>公募债投资覆盖</span><strong>{portfolioData?.summary.approved_public_invested_issuer_count || 0} 家</strong></div><b>{(portfolioData?.summary.approved_public_usage_pct || 0).toFixed(2)}%</b></div>
                <div className="quota-track"><i style={{ width: `${Math.min(100, portfolioData?.summary.approved_public_usage_pct || 0)}%` }} /></div>
                <p>公募已投 {formatYi(portfolioData?.summary.approved_public_invested_yi || 0)}；以 {formatYi(portfolioData?.summary.approved_total_limit_yi || 0)} 主体总额度为分母</p>
              </article>
              <article>
                <div className="quota-head"><div><span>私募债子额度覆盖</span><strong>{portfolioData?.summary.approved_private_invested_issuer_count || 0} / {portfolioData?.summary.approved_private_limit_issuer_count || 0} 家</strong></div><b>{(portfolioData?.summary.approved_private_usage_pct || 0).toFixed(2)}%</b></div>
                <div className="quota-track private"><i style={{ width: `${Math.min(100, portfolioData?.summary.approved_private_usage_pct || 0)}%` }} /></div>
                <p>私募已投 {formatYi(portfolioData?.summary.approved_private_invested_yi || 0)} / 理论限额 {formatYi(portfolioData?.summary.approved_private_total_limit_yi || 0)}；剩余 {formatYi(portfolioData?.summary.approved_private_remaining_yi || 0)}</p>
              </article>
            </div>
          </article>

          <article className="panel allocation-panel">
            <div className="panel-header"><div><p className="panel-kicker">ALLOCATION</p><h2>债券结构</h2></div></div>
            <div className="allocation-content">
              <div className="donut" aria-label="债券结构占比" style={{ background: donutGradient }}><span><strong>{totalMarketValue.toFixed(2)}</strong><small>亿元</small></span></div>
              <div className="legend">
                {assetTypes.map((item, index) => (
                  <div key={item.label}><span className="legend-dot" style={{ background: assetColors[index % assetColors.length] }} /><p><strong>{item.label}</strong><small>{item.market_value_yi.toFixed(2)} 亿</small></p><b>{item.share_pct}%</b></div>
                ))}
              </div>
            </div>
            <div className="issuer-mini-list">
              <h3>前五大发行人持仓</h3>
              {(portfolioData?.concentration.issuer || []).slice(0, 5).map((item) => <div key={item.label}><span>{item.label}</span><b>{item.market_value_yi.toFixed(2)} 亿</b></div>)}
            </div>
          </article>
        </section>

        <section id="ai-candidates" className="panel ai-panel">
          <div className="panel-header">
            <div><p className="panel-kicker">AI ISSUER SCREENING</p><h2>符合准入要求的高收益主体候选</h2></div>
            <div className="header-actions"><span className="policy-version">库外公开信息初筛</span><button type="button" className="secondary-button" onClick={() => setDetailView("issuer-candidates")}>查看详情（{Math.min(50, discoveryCandidates.length)}/50）</button></div>
          </div>
          <div className="candidate-grid">
            {discoveryCandidates.slice(0, 5).map((issuer, index) => (
              <article key={issuer.issuer} className="candidate-card">
                <div className="candidate-head"><span>0{index + 1}</span><span className="rating-tag">{issuer.rating}</span></div>
                <h3>{issuer.issuer}</h3>
                <p>{issuer.province || "地区待核验"} · {issuer.issuer_type || "类型待核验"}</p>
                <dl><div><dt>政策匹配分</dt><dd>{issuer.fit_score ?? "--"}</dd></div><div><dt>收益信号</dt><dd>{issuer.yield_signal || "待核验"}</dd></div><div><dt>库内状态</dt><dd>不在批复库</dd></div></dl>
                <div className="rule-tags">{asStringList(issuer.fit_reasons).slice(0, 3).map((reason) => <span key={reason}>{reason}</span>)}</div>
              </article>
            ))}
            {!discoveryCandidates.length && <div className="empty-state candidate-empty">尚未生成有公开证据支持的库外主体候选</div>}
          </div>
          <p className="panel-note">DeepSeek 根据投资政策、历史批复风格与公开发行信息筛选，并在本地排除有效批复库和失效库主体。结果仅作库外线索，财务指标、评级、收益率与募集用途仍须通过 DM 和信评复核。</p>
        </section>

        <section id="data-center" className="panel data-panel">
          <div className="panel-header">
            <div><p className="panel-kicker">DATA CENTER</p><h2>数据更新入口</h2></div>
            <span className="local-only">本地预览：选择文件但不上传服务器</span>
          </div>
          <div className="upload-grid">
            <UploadCard title="债券库与主体额度" description="支持 Excel / CSV，按主体统一社会信用代码匹配" fileName={files.universe} onChange={handleFile("universe")} />
            <UploadCard title="债券级持仓明细" description="支持 Excel / CSV，按债券代码和发行人匹配" fileName={files.holdings} onChange={handleFile("holdings")} />
            <UploadCard title="投资政策与历史批复" description="支持 PDF / 图片，用于更新规则和批复依据" fileName={files.policy} onChange={handleFile("policy")} />
          </div>
          <div className="data-foot">
            <div><strong>当前已载入</strong><span>{portfolioData?.source_counts.valid_rows || 0} 条有效主体</span><span>{portfolioData?.source_counts.invalid_rows || 0} 条失效/超限记录</span><span>{portfolioData?.source_counts.bond_rows || 0} 条债券持仓记录</span></div>
            <p>下一阶段启用后台入库、字段校验、版本留痕与回滚；上传原文件将使用内部对象存储，不放在浏览器缓存中。</p>
          </div>
        </section>

        {detailView && (
          <DetailModal title={detailTitles[detailView]} onClose={() => setDetailView(null)}>
            {detailView === "holdings" && <div className="table-wrap"><table><thead><tr><th>债券</th><th>发行人</th><th>类型</th><th>评级</th><th>区域</th><th>市值</th></tr></thead><tbody>{(portfolioData?.holdings || []).map((row) => <tr key={row.code}><td><strong>{row.name}</strong><small>{row.code}</small></td><td>{row.issuer || "--"}</td><td>{row.asset_type || "--"}</td><td>{row.rating || "--"}</td><td>{row.region || "--"}</td><td className="number">{row.market_value_yi.toFixed(3)} 亿</td></tr>)}</tbody></table></div>}
            {detailView === "approval-usage" && <div className="table-wrap"><table><thead><tr><th>批复主体</th><th>区域 / 评级</th><th>主体总额度</th><th>公募已投</th><th>私募已投 / 子限额</th><th>总投资</th><th>总剩余</th><th>私募剩余</th><th>到期日</th></tr></thead><tbody>{approvedUsageRows.map((row) => <tr key={`${row.society_code}-${row.issuer}`}><td><strong>{row.issuer}</strong><small>{row.category || "未分类"}</small></td><td>{row.province && row.province !== 0 ? row.province : "--"} / {row.rating || "--"}</td><td className="number">{row.limit_yi.toFixed(2)} 亿</td><td className="number">{row.public_invested_yi.toFixed(2)} 亿</td><td className="number">{row.private_invested_yi.toFixed(2)} / {row.private_limit_yi.toFixed(2)} 亿</td><td className="number">{row.invested_yi.toFixed(2)} 亿</td><td className="number positive">{row.remaining_limit_yi.toFixed(2)} 亿</td><td className="number">{row.private_remaining_yi.toFixed(2)} 亿</td><td>{row.approval_expiry ? new Date(row.approval_expiry).toLocaleDateString("zh-CN") : "--"}</td></tr>)}</tbody></table></div>}
            {detailView === "remaining-limits" && <div className="table-wrap"><table><thead><tr><th>批复主体</th><th>区域 / 评级</th><th>总剩余额度</th><th>私募剩余额度</th><th>已投资</th><th>批复到期日</th></tr></thead><tbody>{remainingLimitRows.map((row) => <tr key={`${row.society_code}-${row.issuer}`}><td><strong>{row.issuer}</strong><small>{row.category || "未分类"}</small></td><td>{row.province && row.province !== 0 ? row.province : "--"} / {row.rating || "--"}</td><td className="number positive">{row.remaining_limit_yi.toFixed(2)} 亿</td><td className="number">{row.private_remaining_yi.toFixed(2)} 亿</td><td className="number">{row.invested_yi.toFixed(2)} 亿</td><td>{row.approval_expiry ? new Date(row.approval_expiry).toLocaleDateString("zh-CN") : "--"}</td></tr>)}</tbody></table></div>}
            {detailView === "maturity" && <div className="table-wrap"><table><thead><tr><th>债券</th><th>发行人</th><th>到期日</th><th>剩余期限</th><th>评级</th><th>市值</th></tr></thead><tbody>{maturityRows.map((row) => <tr key={row.code}><td><strong>{row.name}</strong><small>{row.code}</small></td><td>{row.issuer || "--"}</td><td>{row.maturity ? new Date(row.maturity).toLocaleDateString("zh-CN") : "--"}</td><td className="number">{row.remaining_years?.toFixed(2)} 年</td><td>{row.rating || "--"}</td><td className="number">{row.market_value_yi.toFixed(3)} 亿</td></tr>)}</tbody></table></div>}
            {detailView === "opportunities" && <div className="table-wrap"><table><thead><tr><th>排名</th><th>候选债券 / 主体</th><th>评级</th><th>OFR 收益率</th><th>估值收益率</th><th>估值来源</th><th>OFR-估值利差</th><th>OFR 量</th><th>剩余额度</th><th>剩余期限</th></tr></thead><tbody>{opportunities.slice(0, 50).map((row) => <tr key={row.code}><td><span className="rank">{row.rank}</span></td><td><strong>{row.bond}</strong><small>{row.code} · {row.issuer}</small></td><td>{row.rating}</td><td className="number positive">{row.ofr_yield.toFixed(3)}%</td><td className="number">{row.valuation_yield === undefined || row.valuation_yield === null ? "--" : `${row.valuation_yield.toFixed(3)}%`}</td><td>{row.valuation_source || "--"}</td><td className="number">{row.valuation_spread_bp === undefined || row.valuation_spread_bp === null ? "--" : `${row.valuation_spread_bp > 0 ? "+" : ""}${row.valuation_spread_bp.toFixed(1)} bp`}</td><td className="number">{row.ofr_volume_value ? `${Number(row.ofr_volume_value).toFixed(0)} 万` : "未带量"}</td><td className="number">{row.remaining_limit_yi.toFixed(2)} 亿</td><td>{row.remaining_tenor || "--"}</td></tr>)}</tbody></table>{!opportunities.length && <div className="empty-state">当前没有可展示的真实候选数据</div>}</div>}
            {detailView === "issuer-candidates" && <div className="table-wrap"><table><thead><tr><th>排名</th><th>库外主体</th><th>区域 / 类型</th><th>评级</th><th>匹配分</th><th>收益信号</th><th>符合理由</th><th>待核验项</th><th>公开依据</th></tr></thead><tbody>{discoveryCandidates.slice(0, 50).map((row) => <tr key={row.issuer}><td><span className="rank">{row.rank}</span></td><td><strong>{row.issuer}</strong><small>不在有效批复库及失效库</small></td><td>{row.province || "--"} / {row.issuer_type || "--"}</td><td>{row.rating || "待核验"}</td><td className="number positive">{row.fit_score ?? "--"}</td><td>{row.yield_signal || "待核验"}</td><td><small>{asStringList(row.fit_reasons).join("；") || "--"}</small></td><td><small>{asStringList(row.checks_required).join("；") || "--"}</small></td><td>{row.evidence_link ? <a href={row.evidence_link} target="_blank" rel="noreferrer">{row.evidence_title || "打开来源"}</a> : "--"}</td></tr>)}</tbody></table>{!discoveryCandidates.length && <div className="empty-state">尚未生成有公开证据支持的库外主体候选</div>}</div>}
          </DetailModal>
        )}

        <footer>信用债投资中枢 · 内部决策辅助系统 · AI 结果不替代信评和投资审批</footer>
      </main>
    </div>
  );
}
