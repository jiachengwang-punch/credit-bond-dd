from __future__ import annotations

import math
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from dm_quant_api_client import DMQuantApiClient


ROOT = Path(__file__).resolve().parents[1]
CREDENTIAL_FILE = ROOT / "dmapi.txt"
SOURCE_SNAPSHOT_FILE = ROOT / "backend" / "source_snapshot.json"


def _repair_text(value: str) -> str:
    if any("\u4e00" <= char <= "\u9fff" for char in value):
        return value
    try:
        repaired = value.encode("latin1").decode("gb18030")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
    return repaired if sum("\u4e00" <= char <= "\u9fff" for char in repaired) >= 2 else value


def repair_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: repair_payload(item) for key, item in value.items()}
    if isinstance(value, list):
        return [repair_payload(item) for item in value]
    return _repair_text(value) if isinstance(value, str) else value


def load_credentials() -> tuple[str, str]:
    lines = [line.strip() for line in CREDENTIAL_FILE.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError("dmapi.txt 必须包含 AppKey 和 AppSecret")

    def value(line: str) -> str:
        for delimiter in ("：", ":", "="):
            if delimiter in line:
                return line.split(delimiter, 1)[1].strip()
        return line

    app_key, app_secret = value(lines[0]), value(lines[1])
    if not app_key or not app_secret:
        raise ValueError("DM AppKey 或 AppSecret 为空")
    return app_key, app_secret


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        return _json_value(value.item())
    return _repair_text(value) if isinstance(value, str) else value


def frame_records(frame: Any) -> list[dict[str, Any]]:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return []
    return [{str(key): _json_value(value) for key, value in row.items()} for row in frame.to_dict("records")]


class DMDataService:
    def __init__(self) -> None:
        app_key, app_secret = load_credentials()
        self.client = DMQuantApiClient(app_key=app_key, app_secret=app_secret, pythonic=True, timeout=30)
        self.source = json.loads(SOURCE_SNAPSHOT_FILE.read_text(encoding="utf-8"))

    def _post(self, data: dict[str, Any], api_path: str) -> list[dict[str, Any]]:
        for attempt in range(4):
            try:
                result = self.client.post_data(data=data, api_path=api_path)
                time.sleep(0.15)
                return frame_records(result)
            except Exception as exc:
                if "429" not in str(exc) or attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return []

    def _post_dict(self, data: dict[str, Any], api_path: str) -> dict[str, Any]:
        for attempt in range(4):
            try:
                result = self.client.post_data(data=data, api_path=api_path, return_type="dict")
                time.sleep(0.15)
                return result
            except Exception as exc:
                if "429" not in str(exc) or attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return {}

    def realtime_quotes(self, codes: list[str]) -> list[dict[str, Any]]:
        if not codes:
            return []
        rows: list[dict[str, Any]] = []
        for index in range(0, len(codes), 200):
            rows.extend(self._post(
                {
                    "security_id_list": codes[index : index + 200],
                    "field_names": [
                    "security_id",
                    "sec_short_name",
                    "issue_date",
                    "remaining_tenor",
                    "coupon_rate",
                    "issuer_full_name",
                    "broker_issue_time",
                    "broker_bid_yield",
                    "broker_bid_volume_value",
                    "broker_ofr_yield",
                    "broker_ofr_volume_value",
                    "broker_trade_time",
                    "broker_last_trade_price",
                    "broker_trade_num",
                    ],
                },
                "/dm-quant-func-service/api/v1/bond/market-data/realtime-quote",
            ))
        return rows

    def historical_quotes(self, codes: list[str]) -> list[dict[str, Any]]:
        end_date = date.today() - timedelta(days=1)
        start_date = end_date - timedelta(days=12)
        rows: list[dict[str, Any]] = []
        for index in range(0, len(codes), 5):
            rows.extend(
                self._post(
                    {
                        "securityIdList": codes[index : index + 5],
                        "dataSourceList": [1],
                        "startDate": start_date.isoformat(),
                        "endDate": end_date.isoformat(),
                        "fieldNames": [
                            "security_id",
                            "sec_short_name",
                            "issue_date",
                            "remaining_tenor",
                            "issuer_name",
                            "yield",
                            "avg_yield",
                            "trading_num",
                            "ofr_low_yield_vol",
                            "ofr_avg_yield_vol",
                            "bid_high_yield_vol",
                        ],
                    },
                    "/dm-quant-func-service/api/v1/bond/market-data/date",
                )
            )
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            code = str(row.get("security_id") or "")
            if code and str(row.get("issue_date") or "") >= str(latest.get(code, {}).get("issue_date") or ""):
                latest[code] = row
        return list(latest.values())

    def active_rate_bonds(self) -> list[dict[str, Any]]:
        end_date = date.today()
        start_date = end_date - timedelta(days=12)
        rows: list[dict[str, Any]] = []
        for bond_type, tenors in ((1, [5, 10, 30]), (3, [5, 10])):
            rows.extend(
                self._post(
                    {
                        "sequenceType": 1,
                        "bondFilterType": bond_type,
                        "keyTenor": tenors,
                        "startDate": start_date.isoformat(),
                        "endDate": end_date.isoformat(),
                    },
                    "/dm-quant-func-service/api/v1/bond/market-data/rolling-bonds",
                )
            )
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            key = f"{row.get('bond_filter_type')}:{row.get('key_tenor')}"
            if str(row.get("trade_date") or "") >= str(latest.get(key, {}).get("trade_date") or ""):
                latest[key] = row
        return list(latest.values())

    def institution_sentiment(self) -> list[dict[str, Any]]:
        end_date = date.today()
        start_date = end_date - timedelta(days=6)
        return self._post(
            {
                "data_source": 14,
                "freq_list": [5],
                "start_datetime": start_date.isoformat(),
                "end_datetime": end_date.isoformat(),
            },
            "/dm-quant-func-service/api/v1/bond/analysis/insti-sentiment",
        )

    @staticmethod
    def _concentration(rows: list[dict[str, Any]], key: str, total: float, limit: int = 8) -> list[dict[str, Any]]:
        grouped: dict[str, float] = {}
        for row in rows:
            label = str(row.get(key) or "未分类")
            grouped[label] = grouped.get(label, 0) + float(row.get("market_value_yi") or 0)
        return [
            {"label": label, "market_value_yi": round(value, 4), "share_pct": round(value / total * 100, 2) if total else 0}
            for label, value in sorted(grouped.items(), key=lambda item: item[1], reverse=True)[:limit]
        ]

    @staticmethod
    def _region_from_issuer_name(issuer: str) -> str | None:
        regions = (
            "北京市", "天津市", "上海市", "重庆市", "河北省", "山西省", "辽宁省", "吉林省", "黑龙江省",
            "江苏省", "浙江省", "安徽省", "福建省", "江西省", "山东省", "河南省", "湖北省", "湖南省",
            "广东省", "海南省", "四川省", "贵州省", "云南省", "陕西省", "甘肃省", "青海省", "台湾省",
            "内蒙古自治区", "广西壮族自治区", "西藏自治区", "宁夏回族自治区", "新疆维吾尔自治区",
            "香港特别行政区", "澳门特别行政区",
        )
        aliases = {region: region for region in regions}
        aliases.update({"北京": "北京市", "天津": "天津市", "上海": "上海市", "重庆": "重庆市"})
        for alias, region in aliases.items():
            if issuer.startswith(alias):
                return region
        return None

    @staticmethod
    def _region_from_society_code(society_code: str) -> str | None:
        province_codes = {
            "11": "北京市", "12": "天津市", "13": "河北省", "14": "山西省", "15": "内蒙古自治区",
            "21": "辽宁省", "22": "吉林省", "23": "黑龙江省", "31": "上海市", "32": "江苏省",
            "33": "浙江省", "34": "安徽省", "35": "福建省", "36": "江西省", "37": "山东省",
            "41": "河南省", "42": "湖北省", "43": "湖南省", "44": "广东省", "45": "广西壮族自治区",
            "46": "海南省", "50": "重庆市", "51": "四川省", "52": "贵州省", "53": "云南省",
            "54": "西藏自治区", "61": "陕西省", "62": "甘肃省", "63": "青海省", "64": "宁夏回族自治区",
            "65": "新疆维吾尔自治区", "71": "台湾省", "81": "香港特别行政区", "82": "澳门特别行政区",
        }
        code = society_code.strip().upper()
        return province_codes.get(code[2:4]) if len(code) >= 4 else None

    def enrich_portfolio_regions(self, previous_cache: dict[str, Any] | None = None) -> dict[str, Any]:
        previous = (previous_cache or {}).get("portfolio") or {}
        if (
            previous.get("as_of") == self.source.get("as_of")
            and previous.get("approval_as_of") == self.source.get("approval_as_of")
            and previous.get("region_data_source") == "统一社会信用代码行政区划 + DM工商企业基础信息"
        ):
            self.source = previous
            return previous

        portfolio = json.loads(json.dumps(self.source, ensure_ascii=False))
        region_by_code = {
            str(row.get("society_code")): region
            for row in portfolio["holdings"]
            if row.get("society_code") and (region := self._region_from_society_code(str(row.get("society_code"))))
        }
        missing_codes = list(dict.fromkeys(
            str(row.get("society_code"))
            for row in portfolio["holdings"]
            if row.get("region") in (None, "", "未匹配") and row.get("society_code") and str(row.get("society_code")) not in region_by_code
        ))
        for index in range(0, len(missing_codes), 200):
            try:
                rows = self._post(
                    {
                        "society_code_list": missing_codes[index : index + 200],
                        "field_names": ["society_code", "province_name"],
                    },
                    "/dm-quant-func-service/api/v1/company/basic-info/info",
                )
            except Exception:
                rows = []
            for row in rows:
                code = str(row.get("society_code") or "")
                province = str(row.get("province_name") or "").strip()
                if code and province and province not in {"0", "None", "nan"}:
                    region_by_code[code] = province

        matched = 0
        for row in portfolio["holdings"]:
            current = str(row.get("region") or "")
            if current and current not in {"0", "未匹配"}:
                matched += 1
                continue
            region = region_by_code.get(str(row.get("society_code") or ""))
            if not region:
                region = self._region_from_issuer_name(str(row.get("issuer") or ""))
            row["region"] = region or "未匹配"
            if region:
                matched += 1

        total_value = float(portfolio["summary"]["total_market_value_yi"])
        portfolio["concentration"]["region"] = self._concentration(portfolio["holdings"], "region", total_value)
        portfolio["region_matched_bonds"] = matched
        portfolio["region_unmatched_bonds"] = len(portfolio["holdings"]) - matched
        portfolio["region_coverage_pct"] = round(matched / len(portfolio["holdings"]) * 100, 2) if portfolio["holdings"] else 0
        portfolio["region_data_source"] = "统一社会信用代码行政区划 + DM工商企业基础信息"
        self.source = portfolio
        return portfolio

    def latest_daily_metrics(self, holdings: list[dict[str, Any]], limit: int = 100) -> list[dict[str, Any]]:
        codes = [str(row["code"]) for row in holdings[:limit]]
        end_date = date.today() - timedelta(days=1)
        start_date = end_date - timedelta(days=12)
        rows: list[dict[str, Any]] = []
        for index in range(0, len(codes), 5):
            rows.extend(self._post(
                {
                    "securityIdList": codes[index : index + 5],
                    "dataSourceList": [1],
                    "startDate": start_date.isoformat(),
                    "endDate": end_date.isoformat(),
                },
                "/dm-quant-func-service/api/v1/bond/market-data/date",
            ))
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            code = str(row.get("security_id") or "")
            if code and str(row.get("issue_date") or "") >= str(latest.get(code, {}).get("issue_date") or ""):
                latest[code] = row
        return list(latest.values())

    def latest_valuation_metrics(self, codes: list[str]) -> dict[str, dict[str, Any]]:
        if not codes:
            return {}
        end_date = date.today() - timedelta(days=1)
        start_date = end_date - timedelta(days=12)
        rows: list[dict[str, Any]] = []
        for index in range(0, len(codes), 5):
            rows.extend(self._post(
                {
                    "securityIdList": codes[index : index + 5],
                    "dataSourceList": [1],
                    "startDate": start_date.isoformat(),
                    "endDate": end_date.isoformat(),
                },
                "/dm-quant-func-service/api/v1/bond/market-data/date",
            ))
        latest: dict[str, dict[str, Any]] = {}
        for row in rows:
            code = str(row.get("security_id") or "")
            if code and str(row.get("issue_date") or "") >= str(latest.get(code, {}).get("issue_date") or ""):
                latest[code] = row
        return latest

    @staticmethod
    def _valuation_yield(metric: dict[str, Any]) -> tuple[float | None, str | None]:
        for field, label in (
            ("cb_yte", "中债行权收益率"),
            ("cb_ytm", "中债到期收益率"),
            ("spider_yield", "上清所收益率"),
            ("cs_yte", "中证行权收益率"),
            ("cs_ytm", "中证到期收益率"),
        ):
            value = metric.get(field)
            if value is not None:
                return float(value), label
        return None, None

    def attach_valuation_spreads(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        codes = [str(row.get("code") or "") for row in candidates if row.get("code")]
        try:
            metrics = self.latest_valuation_metrics(codes)
        except Exception:
            metrics = {}
        for row in candidates:
            valuation_yield, valuation_source = self._valuation_yield(metrics.get(str(row.get("code") or ""), {}))
            row["valuation_yield"] = round(valuation_yield, 4) if valuation_yield is not None else None
            row["valuation_source"] = valuation_source
            row["valuation_spread_bp"] = round((float(row["ofr_yield"]) - valuation_yield) * 100, 1) if valuation_yield is not None else None
        return candidates

    def cached_opportunity_candidates(self, quotes: list[dict[str, Any]], existing: list[dict[str, Any]]) -> list[dict[str, Any]]:
        issuer_map = {str(row.get("issuer") or ""): row for row in self.source.get("eligible_issuers", [])}
        candidates_by_code = {str(row.get("code") or ""): dict(row) for row in repair_payload(existing) if row.get("code")}
        for quote in repair_payload(quotes):
            code = str(quote.get("security_id") or "")
            issuer_name = str(quote.get("issuer_full_name") or quote.get("issuer_name") or "")
            issuer = issuer_map.get(issuer_name)
            ofr = quote.get("broker_ofr_yield")
            if not code or issuer is None or ofr is None:
                continue
            tenor = str(quote.get("remaining_tenor") or "")
            try:
                tenor_years = float(tenor.upper().replace("Y", "").split("+")[0])
            except ValueError:
                tenor_years = None
            tenor_limit = issuer.get("tenor_limit_years")
            if tenor_limit and tenor_years is not None and tenor_years > float(tenor_limit):
                continue
            candidates_by_code[code] = {
                "bond": quote.get("sec_short_name") or code,
                "code": code,
                "issuer": issuer_name,
                "rating": issuer.get("rating") or "未评级",
                "remaining_tenor": tenor or None,
                "ofr_yield": round(float(ofr), 4),
                "ofr_volume_value": quote.get("broker_ofr_volume_value"),
                "remaining_limit_yi": issuer.get("remaining_limit_yi"),
                "private_remaining_yi": issuer.get("private_remaining_yi"),
                "approval_expiry": issuer.get("approval_expiry"),
            }
        candidates = self.attach_valuation_spreads(list(candidates_by_code.values()))
        candidates.sort(
            key=lambda row: (
                float(row.get("valuation_spread_bp")) if row.get("valuation_spread_bp") is not None else -100000,
                float(row.get("ofr_yield") or 0),
            ),
            reverse=True,
        )
        for index, row in enumerate(candidates[:50], 1):
            row["rank"] = index
        return candidates[:50]

    def batched_metric(self, codes: list[str], path: str, days: int = 12) -> list[dict[str, Any]]:
        end_date = date.today() - timedelta(days=1)
        start_date = end_date - timedelta(days=days)
        rows: list[dict[str, Any]] = []
        for index in range(0, len(codes), 5):
            rows.extend(self._post(
                {"security_id_list": codes[index : index + 5], "start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
                path,
            ))
        return rows

    def yield_curve_spreads(self) -> dict[str, list[dict[str, Any]]]:
        end_date = date.today() - timedelta(days=1)
        start_date = end_date - timedelta(days=12)
        definitions = {
            "信用债": ("中债企业债收益率曲线(AAA)", 3, "中债国开债收益率曲线", 3),
            "二级资本债": ("中债商业银行二级资本债收益率曲线(AA+)", 5, "中债国开债收益率曲线", 5),
            "利率债": ("中债国开债收益率曲线", 10, "中债国债收益率曲线", 10),
        }
        output: dict[str, list[dict[str, Any]]] = {}
        for label, (curve, term, benchmark, benchmark_term) in definitions.items():
            curve_rows = self._post(
                {"dataSource": "18", "curveName": curve, "curveTermList": [str(term)], "curveType": "1", "startDate": start_date.isoformat(), "endDate": end_date.isoformat()},
                "/dm-quant-func-service/api/v1/bond/yield-curve/data",
            )
            benchmark_rows = self._post(
                {"dataSource": "18", "curveName": benchmark, "curveTermList": [str(benchmark_term)], "curveType": "1", "startDate": start_date.isoformat(), "endDate": end_date.isoformat()},
                "/dm-quant-func-service/api/v1/bond/yield-curve/data",
            )
            benchmark_by_date = {str(row.get("valuation_date")): row for row in benchmark_rows}
            points = []
            for row in curve_rows:
                valuation_date = str(row.get("valuation_date"))
                benchmark_row = benchmark_by_date.get(valuation_date)
                if benchmark_row and row.get("yield") is not None and benchmark_row.get("yield") is not None:
                    points.append({"date": row.get("valuation_date"), "spread_bp": round((float(row["yield"]) - float(benchmark_row["yield"])) * 100, 2), "curve_yield": row["yield"], "benchmark_yield": benchmark_row["yield"]})
            output[label] = points
        return output

    def opportunity_candidates(self, eligible_issuers: list[dict[str, Any]], _benchmark_yield: float | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
        scanned = eligible_issuers[:80]
        bonds: list[dict[str, Any]] = []
        issuer_by_code: dict[str, dict[str, Any]] = {}
        issuers_attempted = 0
        scan_error: str | None = None
        for issuer in scanned:
            issuers_attempted += 1
            try:
                result = self._post_dict(
                    {"society_code": issuer.get("society_code"), "bond_status_list": [2]},
                    "/dm-quant-func-service/api/v1/bond/basic-info/outstanding-bonds",
                )
            except Exception as exc:
                if "429" in str(exc) or "额度已耗尽" in str(exc):
                    scan_error = "DM接口额度已耗尽，保留已完成扫描结果"
                    break
                continue
            for raw in result.get("list", []):
                row = {str(key): _json_value(value) for key, value in raw.items()}
                code = str(row.get("security_id") or "")
                if code:
                    bonds.append(row)
                    issuer_by_code[code] = issuer
        codes = list(dict.fromkeys(str(row["security_id"]) for row in bonds if row.get("security_id")))
        quotes = {str(row.get("security_id")): row for row in self.realtime_quotes(codes)}
        candidates = []
        for bond in bonds:
            code = str(bond.get("security_id") or "")
            quote = quotes.get(code, {})
            ofr = quote.get("broker_ofr_yield")
            issuer = issuer_by_code.get(code)
            if ofr is None or issuer is None:
                continue
            tenor = str(bond.get("remaining_tenor") or quote.get("remaining_tenor") or "")
            try:
                tenor_years = float(tenor.upper().replace("Y", "").split("+")[0])
            except ValueError:
                tenor_years = None
            tenor_limit = issuer.get("tenor_limit_years")
            if tenor_limit and tenor_years is not None and tenor_years > float(tenor_limit):
                continue
            ofr_value = float(ofr)
            candidates.append({
                "bond": bond.get("sec_short_name") or quote.get("sec_short_name") or code,
                "code": code,
                "issuer": issuer.get("issuer"),
                "rating": issuer.get("rating") or "未评级",
                "remaining_tenor": tenor or None,
                "ofr_yield": round(ofr_value, 4),
                "ofr_volume_value": quote.get("broker_ofr_volume_value"),
                "remaining_limit_yi": issuer.get("remaining_limit_yi"),
                "private_remaining_yi": issuer.get("private_remaining_yi"),
                "approval_expiry": issuer.get("approval_expiry"),
            })
        candidates = self.attach_valuation_spreads(candidates)
        candidates.sort(
            key=lambda row: (
                float(row.get("valuation_spread_bp")) if row.get("valuation_spread_bp") is not None else -100000,
                float(row.get("ofr_yield") or 0),
            ),
            reverse=True,
        )
        for index, row in enumerate(candidates[:50], 1):
            row["rank"] = index

        issuer_best: dict[str, dict[str, Any]] = {}
        for row in candidates:
            issuer = str(row.get("issuer") or "")
            if not issuer:
                continue
            current = issuer_best.get(issuer)
            if current is None:
                issuer_best[issuer] = {
                    "issuer": issuer,
                    "rating": row.get("rating"),
                    "province": next((item.get("province") for item in scanned if item.get("issuer") == issuer), None),
                    "category": next((item.get("category") for item in scanned if item.get("issuer") == issuer), None),
                    "best_bond": row.get("bond"),
                    "best_bond_code": row.get("code"),
                    "best_ofr_yield": row.get("ofr_yield"),
                    "best_valuation_yield": row.get("valuation_yield"),
                    "best_valuation_spread_bp": row.get("valuation_spread_bp"),
                    "remaining_limit_yi": row.get("remaining_limit_yi"),
                    "private_remaining_yi": row.get("private_remaining_yi"),
                    "approval_expiry": row.get("approval_expiry"),
                    "ofr_bond_count": 1,
                }
            else:
                current["ofr_bond_count"] += 1
        issuer_candidates = sorted(
            issuer_best.values(),
            key=lambda row: (float(row.get("best_ofr_yield") or 0), float(row.get("remaining_limit_yi") or 0)),
            reverse=True,
        )[:50]
        for index, row in enumerate(issuer_candidates, 1):
            row["rank"] = index
        return candidates[:50], issuer_candidates, {"issuers_scanned": issuers_attempted, "issuer_universe": len(eligible_issuers), "bonds_scanned": len(codes), "ofr_candidates": len(candidates), "issuer_candidates": len(issuer_candidates), "scan_error": scan_error}

    @staticmethod
    def build_risk_and_stress(source: dict[str, Any], daily: list[dict[str, Any]], ratings: list[dict[str, Any]], defaults: list[dict[str, Any]], liquidity: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        holdings_by_code = {str(row["code"]): row for row in source["holdings"]}
        latest_daily = {str(row.get("security_id")): row for row in daily}
        latest_default: dict[str, dict[str, Any]] = {}
        for row in defaults:
            code = str(row.get("security_id") or "")
            if str(row.get("rating_date") or "") >= str(latest_default.get(code, {}).get("rating_date") or ""):
                latest_default[code] = row
        latest_liquidity: dict[str, dict[str, Any]] = {}
        for row in liquidity:
            code = str(row.get("security_id") or "")
            if str(row.get("issue_date") or "") >= str(latest_liquidity.get(code, {}).get("issue_date") or ""):
                latest_liquidity[code] = row

        covered_value = 0.0
        duration_value = 0.0
        valuation_alerts = []
        for code, metric in latest_daily.items():
            holding = holdings_by_code.get(code)
            if not holding:
                continue
            market_value = float(holding["market_value_yi"])
            duration = metric.get("cb_mdtm") or metric.get("cb_mdte") or metric.get("spider_md")
            if duration is not None:
                covered_value += market_value
                duration_value += market_value * float(duration)
            deviation = metric.get("ytm_sub_cb") or metric.get("yte_sub_cb")
            if deviation is not None and abs(float(deviation) * 100) >= 20:
                valuation_alerts.append({"code": code, "bond": holding.get("name"), "issuer": holding.get("issuer"), "deviation_bp": round(float(deviation) * 100, 1)})

        negative_outlooks = []
        rating_by_code: dict[str, list[dict[str, Any]]] = {}
        for row in ratings:
            rating_by_code.setdefault(str(row.get("security_id") or ""), []).append(row)
        for code, rows in rating_by_code.items():
            latest = sorted(rows, key=lambda row: str(row.get("rating_date") or ""), reverse=True)[0]
            outlook = str(latest.get("rating_outlook") or "")
            if outlook and outlook not in ("稳定", "无", "None", "nan"):
                holding = holdings_by_code.get(code, {})
                negative_outlooks.append({"code": code, "bond": holding.get("name") or latest.get("sec_short_name"), "issuer": holding.get("issuer"), "rating": latest.get("rating"), "outlook": outlook, "date": latest.get("rating_date")})

        default_alerts = []
        for code, row in latest_default.items():
            rate = row.get("cb_one_year_implied_default_rate") or row.get("cs_one_year_implied_default_rate") or row.get("yy_default_rate")
            if rate is not None and float(rate) >= 0.5:
                holding = holdings_by_code.get(code, {})
                default_alerts.append({"code": code, "bond": holding.get("name"), "issuer": holding.get("issuer"), "default_rate_pct": round(float(rate), 4)})

        low_liquidity_value = 0.0
        for code, row in latest_liquidity.items():
            score = str(row.get("bond_score") or "").upper()
            if score in {"C", "D", "E"}:
                low_liquidity_value += float(holdings_by_code.get(code, {}).get("market_value_yi") or 0)

        weighted_duration = duration_value / covered_value if covered_value else 0
        aa_plus_value = sum(float(row["market_value_yi"]) for row in source["holdings"] if str(row.get("rating")) == "AA+")
        stress_scenarios = {}
        for label, rate_bp, spread_bp, migration_pct in (("轻度", 10, 15, 5), ("中度", 25, 40, 10), ("重度", 50, 80, 20)):
            rate_loss = covered_value * weighted_duration * rate_bp / 10000
            spread_loss = covered_value * weighted_duration * spread_bp / 10000
            migration_loss = aa_plus_value * migration_pct / 100 * 0.03
            liquidity_loss = low_liquidity_value * 0.02
            stress_scenarios[label] = {"rate_bp": rate_bp, "spread_bp": spread_bp, "migration_pct": migration_pct, "rate_loss_yi": round(rate_loss, 4), "spread_loss_yi": round(spread_loss, 4), "migration_loss_yi": round(migration_loss, 4), "liquidity_loss_yi": round(liquidity_loss, 4), "total_loss_yi": round(rate_loss + spread_loss + migration_loss + liquidity_loss, 4)}

        risk = {
            "negative_outlooks": negative_outlooks,
            "valuation_anomalies": sorted(valuation_alerts, key=lambda row: abs(row["deviation_bp"]), reverse=True),
            "default_rate_alerts": sorted(default_alerts, key=lambda row: row["default_rate_pct"], reverse=True),
            "maturity_within_one_year_yi": source["summary"]["maturity_within_one_year_yi"],
            "low_liquidity_value_yi": round(low_liquidity_value, 4),
            "announcement_source_configured": False,
            "guarantee_source_configured": False,
        }
        stress = {"weighted_duration": round(weighted_duration, 4), "duration_covered_value_yi": round(covered_value, 4), "duration_coverage_pct": round(covered_value / source["summary"]["total_market_value_yi"] * 100, 2), "scenarios": stress_scenarios}
        return risk, stress

    def collect(self, previous_cache: dict[str, Any] | None = None, full_refresh: bool = False) -> dict[str, Any]:
        self.enrich_portfolio_regions(previous_cache)
        holdings = self.source["holdings"]
        holding_codes = [str(row["code"]) for row in holdings]
        active_rows = self.active_rate_bonds()
        active_codes = [str(row.get("bond_code")) for row in active_rows if row.get("bond_code")]
        requested_codes = list(dict.fromkeys(holding_codes + active_codes))
        quotes = self.realtime_quotes(requested_codes)
        quote_mode = "realtime"
        if not quotes:
            quotes = self.historical_quotes(requested_codes[:100])
            quote_mode = "latest_close"

        reusable = previous_cache or {}
        today = date.today().isoformat()
        has_daily_cache = reusable.get("daily_refreshed_date") == today and all(key in reusable for key in ("spread_series", "opportunities", "issuer_candidates", "opportunity_coverage", "risk", "stress"))
        if full_refresh or not has_daily_cache:
            daily = self.latest_daily_metrics(holdings, limit=100)
            risk_codes = holding_codes[:50]
            ratings = self.batched_metric(risk_codes, "/dm-quant-func-service/api/v1/bond/rating/data", days=1824)
            defaults = self.batched_metric(risk_codes, "/dm-quant-func-service/api/v1/bond/default-rate/data")
            liquidity = self.batched_metric(risk_codes, "/dm-quant-func-service/api/v1/bond/analysis/liquidity-score")
            spreads = self.yield_curve_spreads()
            benchmark_points = spreads.get("信用债", [])
            benchmark_yield = float(benchmark_points[-1]["benchmark_yield"]) if benchmark_points else None
            opportunities, issuer_candidates, opportunity_coverage = self.opportunity_candidates(self.source["eligible_issuers"], benchmark_yield)
            if not opportunities and reusable.get("opportunities"):
                opportunities = reusable["opportunities"]
                issuer_candidates = reusable.get("issuer_candidates") or []
                if not issuer_candidates:
                    seen_issuers: set[str] = set()
                    for opportunity in opportunities:
                        issuer = str(opportunity.get("issuer") or "")
                        if not issuer or issuer in seen_issuers:
                            continue
                        seen_issuers.add(issuer)
                        issuer_candidates.append({
                            "rank": len(issuer_candidates) + 1,
                            "issuer": issuer,
                            "rating": opportunity.get("rating"),
                            "best_bond": opportunity.get("bond"),
                            "best_bond_code": opportunity.get("code"),
                            "best_ofr_yield": opportunity.get("ofr_yield"),
                            "best_spread_bp": opportunity.get("spread_bp"),
                            "remaining_limit_yi": opportunity.get("remaining_limit_yi"),
                            "private_remaining_yi": opportunity.get("private_remaining_yi"),
                            "approval_expiry": opportunity.get("approval_expiry"),
                            "ofr_bond_count": 1,
                        })
                opportunity_coverage["using_previous_cache"] = True
            risk, stress = self.build_risk_and_stress(self.source, daily, ratings, defaults, liquidity)
            coverage = {"realtime_codes": len(requested_codes), "daily_metric_codes": len(daily), "risk_metric_codes": len(risk_codes)}
            daily_refreshed_date = today
        else:
            spreads = reusable["spread_series"]
            opportunities = reusable["opportunities"]
            issuer_candidates = reusable["issuer_candidates"]
            opportunity_coverage = reusable["opportunity_coverage"]
            risk = reusable["risk"]
            stress = reusable["stress"]
            coverage = {**reusable.get("coverage", {}), "realtime_codes": len(requested_codes)}
            daily_refreshed_date = reusable["daily_refreshed_date"]

        return {
            "source": "DM API",
            "quote_mode": quote_mode,
            "quotes": quotes,
            "active_rate_bonds": active_rows,
            "sentiment": self.institution_sentiment(),
            "spread_series": spreads,
            "opportunities": opportunities,
            "issuer_candidates": issuer_candidates,
            "opportunity_coverage": opportunity_coverage,
            "risk": risk,
            "stress": stress,
            "portfolio": self.source,
            "coverage": coverage,
            "daily_refreshed_date": daily_refreshed_date,
        }
