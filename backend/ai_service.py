from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
DEEPSEEK_KEY_FILE = ROOT / "deep seek.txt"
POLICY_RULES_FILE = ROOT / "backend" / "policy_rules.local.txt"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-v4-flash"


def load_deepseek_key() -> str:
    if not DEEPSEEK_KEY_FILE.exists():
        return ""
    lines = [line.strip() for line in DEEPSEEK_KEY_FILE.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not lines:
        return ""
    value = lines[0]
    for delimiter in ("：", ":", "="):
        if delimiter in value:
            value = value.split(delimiter, 1)[1].strip()
            break
    return value


def load_policy_rules() -> str:
    if POLICY_RULES_FILE.exists():
        return POLICY_RULES_FILE.read_text(encoding="utf-8-sig").strip()
    return (
        "本地尚未配置投资准入规则。所有候选只能作为待尽调线索；"
        "缺失的评级、财务、区域、主体类型等条件必须列入checks_required，不得判定为已满足准入要求。"
    )


class DeepSeekService:
    @staticmethod
    def configured() -> bool:
        return bool(load_deepseek_key())

    @classmethod
    def _repair_payload(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {key: cls._repair_payload(item) for key, item in value.items()}
        if isinstance(value, list):
            return [cls._repair_payload(item) for item in value]
        if not isinstance(value, str) or any("\u4e00" <= char <= "\u9fff" for char in value):
            return value
        try:
            repaired = value.encode("latin1").decode("gb18030")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return value
        return repaired if sum("\u4e00" <= char <= "\u9fff" for char in repaired) >= 2 else value

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    def _chat_json(self, system_prompt: str, user_payload: dict[str, Any], max_tokens: int = 2400) -> dict[str, Any]:
        key = load_deepseek_key()
        if not key:
            raise RuntimeError("DeepSeek API Key 未配置")
        body = json.dumps(
            {
                "model": DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, separators=(",", ":"))},
                ],
                "thinking": {"type": "disabled"},
                "response_format": {"type": "json_object"},
                "max_tokens": max_tokens,
                "stream": False,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            DEEPSEEK_URL,
            data=body,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise RuntimeError(f"DeepSeek API 返回 HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("DeepSeek API 网络连接失败") from exc
        content = payload["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0]
        return self._repair_payload(json.loads(content))

    def analyze_market(self, dashboard: dict[str, Any]) -> dict[str, Any]:
        spreads = {
            name: rows[-12:]
            for name, rows in (dashboard.get("spread_series") or {}).items()
        }
        sentiment = (dashboard.get("sentiment") or [])[-3:]
        opportunities = (dashboard.get("opportunities") or [])[:10]
        portfolio = dashboard.get("portfolio") or {}
        risk = dashboard.get("risk") or {}
        stress = dashboard.get("stress") or {}
        result = self._chat_json(
            """你是中国信用债投资组合经理。仅根据输入的真实数据做判断，不得编造行情、主体事实或政策。
输出严格 JSON：headline 为一句总判断；verdicts 为数组，每项包含 market、verdict（关注/等待/回避）、reason、signals（字符串数组）；
opportunity_summary 为两句话，解释当前 Top 候选是否值得进一步询价；portfolio_risk_summary 为两句话，指出最重要的集中度或压力风险；disclaimer 固定说明结果不替代信评和审批。""",
            {
                "as_of": datetime.now().isoformat(timespec="minutes"),
                "spread_series": spreads,
                "institution_sentiment": sentiment,
                "top_opportunities": opportunities,
                "portfolio_summary": portfolio.get("summary"),
                "concentration": portfolio.get("concentration"),
                "risk": risk,
                "stress": stress,
            },
        )
        return {**result, "provider": "DeepSeek", "model": DEEPSEEK_MODEL, "updated_at": datetime.now().isoformat(timespec="seconds")}

    @staticmethod
    def _search_one(issuer: str) -> dict[str, Any]:
        after = (date.today() - timedelta(days=2)).isoformat()
        query = f'"{issuer}" (负面 OR 下调 OR 违约 OR 诉讼 OR 被执行 OR 担保 OR 保证人) after:{after}'
        url = "https://www.bing.com/search?" + urlencode({"q": query, "format": "rss", "setlang": "zh-cn", "cc": "cn"})
        request = Request(url, headers={"User-Agent": "Mozilla/5.0 CreditBondRiskMonitor/1.0"})
        try:
            with urlopen(request, timeout=15) as response:
                root = ElementTree.fromstring(response.read())
        except (HTTPError, URLError, TimeoutError, ElementTree.ParseError):
            return {"issuer": issuer, "results": []}
        results = []
        for item in root.findall("./channel/item")[:3]:
            results.append({
                "title": item.findtext("title") or "",
                "link": item.findtext("link") or "",
                "published": item.findtext("pubDate") or "",
                "summary": (item.findtext("description") or "")[:500],
            })
        return {"issuer": issuer, "results": results}

    def analyze_public_news(self, dashboard: dict[str, Any]) -> dict[str, Any]:
        holdings = (dashboard.get("portfolio") or {}).get("holdings") or []
        issuer_values: dict[str, float] = {}
        for row in holdings:
            issuer = str(row.get("issuer") or "")
            if issuer:
                issuer_values[issuer] = issuer_values.get(issuer, 0) + float(row.get("market_value_yi") or 0)
        issuers = [item[0] for item in sorted(issuer_values.items(), key=lambda item: item[1], reverse=True)[:20]]
        with ThreadPoolExecutor(max_workers=4) as executor:
            search_results = list(executor.map(self._search_one, issuers))
        result = self._chat_json(
            """你是中国信用债负面舆情审核员。只能依据给定搜索结果识别与指定发行人直接相关的信息，不能补充模型记忆中的新闻。
过滤同名、招聘、行情营销和无关结果。输出严格 JSON：summary；alerts 数组，每项包含 issuer、category（负面公告/评级变化/担保变化/诉讼执行/其他）、title、published、link、impact、confidence（高/中/低）；
若无可靠线索 alerts 返回空数组。另返回 scanned_issuers 和 evidence_count。""",
            {"search_date": date.today().isoformat(), "issuer_search_results": search_results},
        )
        evidence_count = sum(len(item["results"]) for item in search_results)
        return {
            **result,
            "scanned_issuers": len(issuers),
            "evidence_count": evidence_count,
            "provider": "Bing RSS + DeepSeek",
            "model": DEEPSEEK_MODEL,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }

    @staticmethod
    def _search_query(query: str) -> dict[str, Any]:
        url = "https://news.google.com/rss/search?" + urlencode({"q": query, "hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"})
        request = Request(url, headers={"User-Agent": "Mozilla/5.0 CreditBondIssuerDiscovery/1.0"})
        try:
            with urlopen(request, timeout=20) as response:
                root = ElementTree.fromstring(response.read())
        except (HTTPError, URLError, TimeoutError, ElementTree.ParseError):
            return {"query": query, "results": []}
        results = []
        for item in root.findall("./channel/item")[:8]:
            results.append({
                "title": item.findtext("title") or "",
                "link": item.findtext("link") or "",
                "published": item.findtext("pubDate") or "",
                "summary": (item.findtext("description") or "")[:700],
            })
        return {"query": query, "results": results}

    @staticmethod
    def _issuer_key(value: Any) -> str:
        return "".join(str(value or "").strip().replace("（", "(").replace("）", ")").split()).lower()

    def analyze_outside_issuers(self, dashboard: dict[str, Any]) -> dict[str, Any]:
        portfolio = dashboard.get("portfolio") or {}
        approval_rows = [row for row in (portfolio.get("approval_usage") or []) if row.get("eligible")]
        invalid_names = [str(name) for name in (portfolio.get("invalid_issuers") or []) if name]
        approval_names = [str(row.get("issuer")) for row in approval_rows if row.get("issuer")]
        excluded = {self._issuer_key(name) for name in approval_names + invalid_names}
        approval_examples = sorted(
            approval_rows,
            key=lambda row: (float(row.get("invested_yi") or 0), float(row.get("limit_yi") or 0)),
            reverse=True,
        )[:60]
        queries = [
            "2026 主体评级 AA+ 中期票据 发行 利率",
            "2026 城投集团 中期票据 完成发行 利率",
            "2026 城投公司 公司债 成功发行 利率",
            "2026 国有企业 中期票据 发行 AA+",
            "2026 私募公司债 发行 城投 AA+",
            "2026 产业集团 公司债 发行 AA+",
        ]
        with ThreadPoolExecutor(max_workers=4) as executor:
            search_results = list(executor.map(self._search_query, queries))
        evidence_count = sum(len(item["results"]) for item in search_results)
        system_prompt = (
            "你是中国信用债投资准入初筛员。只能依据输入的公开搜索结果识别尚未在内部有效批复库或失效库中的潜在高收益发行主体，"
            "不得使用模型记忆补充新闻、评级、财务数字或收益率，不得把债券名称、项目名称、政府部门误作发行人。"
            f"本机构投资准入规则如下：\n{load_policy_rules()}\n"
            "候选是待尽调线索，不是已经准入的结论：只要搜索结果能明确识别发行人并证明近期发行信用债，即可纳入候选；"
            "评级、财务指标、城投属性或收益率缺失时必须写入checks_required，并将fit_score限制在70分以下，不得仅因信息缺失而丢弃。"
            "只有明确违反评级门槛、主体名称无法确认、不是信用债发行或没有来源链接时才排除。政策条件未被公开证据覆盖时不能视为已满足。"
            "输出严格JSON：summary；candidates数组最多50项，每项包含issuer、province、issuer_type、rating、fit_score、yield_signal、"
            "fit_reasons、checks_required、evidence_title、evidence_link、evidence_published。只保留有明确发行人名称且至少有一个直接来源链接的主体；证据不足则返回空数组。"
        )
        result = self._chat_json(
            system_prompt,
            {
                "search_date": date.today().isoformat(),
                "approval_style_examples": [
                    {
                        "issuer": row.get("issuer"),
                        "province": row.get("province"),
                        "rating": row.get("rating"),
                        "category": row.get("category"),
                        "limit_yi": row.get("limit_yi"),
                    }
                    for row in approval_examples
                ],
                "excluded_valid_issuer_count": len(approval_names),
                "excluded_invalid_issuer_count": len(invalid_names),
                "public_search_results": search_results,
            },
            max_tokens=6000,
        )
        candidates = []
        for item in result.get("candidates") or []:
            issuer = str(item.get("issuer") or "").strip()
            link = str(item.get("evidence_link") or "").strip()
            if not issuer or not link or self._issuer_key(issuer) in excluded:
                continue
            candidates.append({
                **item,
                "issuer": issuer,
                "fit_reasons": self._string_list(item.get("fit_reasons")),
                "checks_required": self._string_list(item.get("checks_required")),
                "rank": len(candidates) + 1,
                "not_in_library": True,
            })
            if len(candidates) >= 50:
                break
        return {
            **result,
            "candidates": candidates,
            "evidence_count": evidence_count,
            "searched_queries": len(queries),
            "excluded_library_issuers": len(excluded),
            "provider": "Google News RSS + DeepSeek",
            "model": DEEPSEEK_MODEL,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
