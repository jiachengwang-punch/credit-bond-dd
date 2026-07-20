from __future__ import annotations

import json
import math
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DIR = Path(os.getenv("CREDIT_BOND_REFERENCE_DIR", ROOT / "参考资料"))
HOLDINGS_FILE = Path(os.getenv("CREDIT_BOND_HOLDINGS_FILE", REFERENCE_DIR / "holdings.xlsx"))
APPROVAL_FILE = Path(os.getenv("CREDIT_BOND_APPROVAL_FILE", REFERENCE_DIR / "approval_universe.xlsx"))
OUTPUT_FILE = ROOT / "backend" / "source_snapshot.json"
AS_OF = pd.Timestamp(os.getenv("CREDIT_BOND_AS_OF", date.today().isoformat()))


def clean(value: Any) -> Any:
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if hasattr(value, "item"):
        return clean(value.item())
    return value


def number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0)


def first_value(series: pd.Series) -> Any:
    values = series.dropna()
    return values.iloc[0] if not values.empty else None


def concentration(rows: list[dict[str, Any]], key: str, total: float, limit: int = 8) -> list[dict[str, Any]]:
    grouped: dict[str, float] = {}
    for row in rows:
        label = str(row.get(key) or "未分类")
        grouped[label] = grouped.get(label, 0) + float(row["market_value_yi"])
    return [
        {"label": label, "market_value_yi": round(value, 4), "share_pct": round(value / total * 100, 2) if total else 0}
        for label, value in sorted(grouped.items(), key=lambda item: item[1], reverse=True)[:limit]
    ]


holdings = pd.read_excel(HOLDINGS_FILE, sheet_name="转型")
holdings = holdings[
    holdings["资产/负债二级类别"].eq("债券")
    & holdings["标识代码(清洗后)"].astype(str).str.contains(r"\.(?:IB|SH|SZ)$", regex=True, na=False)
].copy()
holdings["资产价值(全价)"] = number(holdings["资产价值(全价)"])
holdings["数量"] = number(holdings["数量"])

grouped = holdings.groupby("标识代码(清洗后)", dropna=False).agg(
    name=("标识名称(清洗后)", first_value),
    issuer=("发行人", first_value),
    society_code=("统一社会信用代码", first_value),
    asset_type=("资产类型", first_value),
    maturity=("报表口径到期日", first_value),
    rating=("上报评级", first_value),
    issuer_rating=("主体评级", first_value),
    perpetual=("永续债", first_value),
    industry=("行业", first_value),
    is_city_investment=("是否城投", first_value),
    quantity=("数量", "sum"),
    market_value=("资产价值(全价)", "sum"),
).reset_index().rename(columns={"标识代码(清洗后)": "code"})

valid = pd.read_excel(APPROVAL_FILE, sheet_name="01-有效主体（债券库批复汇总）")
valid["limit_yi"] = number(valid["资管部可投金额（亿元）"])
valid["invested_yi"] = number(valid["当前投资金额（截至2026年6月末）"])
valid["private_invested_yi"] = number(valid["其中：私募债投资余额-亿元-截至2026年6月末"])
valid["private_limit_yi"] = number(valid["私募债理论可投额度"])
valid["private_remaining_yi"] = number(valid["私募债剩余可投资额度（负数时要去看批复有无相关私募债投资限额要求）"]).clip(lower=0)
valid["public_invested_yi"] = (valid["invested_yi"] - valid["private_invested_yi"]).clip(lower=0)
valid["approval_date"] = pd.to_datetime(valid["批复时间"], errors="coerce")
valid["expiry_date"] = pd.to_datetime(valid["到期日（注意到期日）"], errors="coerce")
requirement = valid["资管部内部管理要求汇总（更新）"].fillna("").astype(str)
valid["eligible"] = (
    valid["是否到期"].fillna("").astype(str).ne("已到期")
    & valid["expiry_date"].fillna(pd.Timestamp.max).ge(AS_OF)
    & valid["limit_yi"].gt(0)
    & ~requirement.str.contains("暂缓|暂不|不可投|否决|不投资", regex=True)
)
valid["remaining_limit_yi"] = (valid["limit_yi"] - valid["invested_yi"]).clip(lower=0)
valid = valid.sort_values(["统一社会信用代码", "approval_date"], na_position="first").drop_duplicates("统一社会信用代码", keep="last")

approval_usage = []
for _, row in valid.sort_values("invested_yi", ascending=False).iterrows():
    approval_usage.append({
        "issuer": clean(row["发行人"]),
        "society_code": clean(row["统一社会信用代码"]),
        "province": clean(row["主体所在省份"]),
        "rating": clean(row["主体评级"]),
        "category": clean(row["类别"]),
        "limit_yi": round(float(row["limit_yi"]), 4),
        "invested_yi": round(float(row["invested_yi"]), 4),
        "public_invested_yi": round(float(row["public_invested_yi"]), 4),
        "remaining_limit_yi": round(float(row["remaining_limit_yi"]), 4),
        "private_limit_yi": round(float(row["private_limit_yi"]), 4),
        "private_invested_yi": round(float(row["private_invested_yi"]), 4),
        "private_remaining_yi": round(float(row["private_remaining_yi"]), 4),
        "eligible": bool(row["eligible"]),
        "approval_expiry": clean(row["expiry_date"]),
    })

invalid = pd.read_excel(APPROVAL_FILE, sheet_name="02-失效主体（否决、未续期）+被动超限主体")
invalid_issuers = set(invalid["发行人全称"].dropna().astype(str).str.strip())
approval_by_code = {str(row["统一社会信用代码"]).strip(): row for _, row in valid.dropna(subset=["统一社会信用代码"]).iterrows()}
approval_by_issuer = {str(row["发行人"]).strip(): row for _, row in valid.dropna(subset=["发行人"]).iterrows()}

holding_rows: list[dict[str, Any]] = []
for _, row in grouped.iterrows():
    society_code = str(row["society_code"]).strip() if clean(row["society_code"]) else ""
    issuer = str(row["issuer"]).strip() if clean(row["issuer"]) else ""
    approval = approval_by_code.get(society_code)
    if approval is None:
        approval = approval_by_issuer.get(issuer)
    is_invalid = issuer in invalid_issuers
    if approval is not None and bool(approval["eligible"]):
        approval_status = "当前可投"
    elif is_invalid:
        approval_status = "失效主体"
    elif approval is not None:
        approval_status = "到期或受限"
    else:
        approval_status = "未匹配"
    maturity = pd.to_datetime(row["maturity"], errors="coerce")
    remaining_years = max(0, (maturity - AS_OF).days / 365.25) if pd.notna(maturity) else None
    holding_rows.append({
        "code": clean(row["code"]),
        "name": clean(row["name"]),
        "issuer": issuer or None,
        "society_code": society_code or None,
        "asset_type": clean(row["asset_type"]),
        "maturity": clean(maturity),
        "remaining_years": round(remaining_years, 4) if remaining_years is not None else None,
        "rating": clean(row["rating"]) or clean(row["issuer_rating"]) or "未评级",
        "issuer_rating": clean(row["issuer_rating"]),
        "perpetual": clean(row["perpetual"]),
        "industry": clean(row["industry"]) or "未分类",
        "region": (clean(approval["主体所在省份"]) if approval is not None and clean(approval["主体所在省份"]) not in (0, "0") else None) or "未匹配",
        "is_city_investment": clean(row["is_city_investment"]),
        "quantity": round(float(row["quantity"]), 2),
        "market_value_yi": round(float(row["market_value"]) / 100_000_000, 6),
        "approval_status": approval_status,
        "remaining_limit_yi": round(float(approval["remaining_limit_yi"]), 4) if approval is not None else 0,
        "private_remaining_yi": round(float(approval["private_remaining_yi"]), 4) if approval is not None else 0,
        "tenor_limit_years": clean(approval["投资有效期-债券剩余期限（年）"]) if approval is not None else None,
        "requirement": clean(approval["资管部内部管理要求汇总（更新）"]) if approval is not None else None,
        "approval_expiry": clean(approval["expiry_date"]) if approval is not None else None,
    })

total_market_value = sum(row["market_value_yi"] for row in holding_rows)
approved_value = sum(row["market_value_yi"] for row in holding_rows if row["approval_status"] == "当前可投")
restricted_value = sum(row["market_value_yi"] for row in holding_rows if row["approval_status"] == "到期或受限")
invalid_value = sum(row["market_value_yi"] for row in holding_rows if row["approval_status"] == "失效主体")
approved_total_limit = sum(row["limit_yi"] for row in approval_usage if row["eligible"])
approved_invested_amount = sum(row["invested_yi"] for row in approval_usage if row["eligible"])
approved_remaining_limit = sum(row["remaining_limit_yi"] for row in approval_usage if row["eligible"])
approved_public_invested = sum(row["public_invested_yi"] for row in approval_usage if row["eligible"])
approved_private_limit = sum(row["private_limit_yi"] for row in approval_usage if row["eligible"])
approved_private_invested = sum(row["private_invested_yi"] for row in approval_usage if row["eligible"])
approved_private_remaining = sum(row["private_remaining_yi"] for row in approval_usage if row["eligible"])

def maturity_bucket(row: dict[str, Any]) -> str:
    years = row.get("remaining_years")
    if years is None:
        return "未知"
    if years <= 1:
        return "1年以内"
    if years <= 3:
        return "1-3年"
    if years <= 5:
        return "3-5年"
    return "5年以上"


for row in holding_rows:
    row["maturity_bucket"] = maturity_bucket(row)

eligible_issuers = []
for _, row in valid[valid["eligible"] & valid["remaining_limit_yi"].gt(0)].sort_values("remaining_limit_yi", ascending=False).iterrows():
    eligible_issuers.append({
        "issuer": clean(row["发行人"]),
        "society_code": clean(row["统一社会信用代码"]),
        "rating": clean(row["主体评级"]),
        "category": clean(row["类别"]),
        "province": clean(row["主体所在省份"]),
        "is_city_investment": clean(row["是否城投"]),
        "remaining_limit_yi": round(float(row["remaining_limit_yi"]), 4),
        "private_remaining_yi": round(float(row["private_remaining_yi"]), 4),
        "tenor_limit_years": clean(row["投资有效期-债券剩余期限（年）"]),
        "requirement": clean(row["资管部内部管理要求汇总（更新）"]),
        "approval_expiry": clean(row["expiry_date"]),
    })

snapshot = {
    "as_of": AS_OF.date().isoformat(),
    "approval_as_of": "2026-07-06",
    "source_files": [HOLDINGS_FILE.name, APPROVAL_FILE.name],
    "summary": {
        "total_market_value_yi": round(total_market_value, 4),
        "unique_bonds": len(holding_rows),
        "unique_issuers": len({row["issuer"] for row in holding_rows if row["issuer"]}),
        "approved_market_value_pct": round(approved_value / total_market_value * 100, 2),
        "approved_issuer_count": sum(row["eligible"] for row in approval_usage),
        "approved_invested_issuer_count": sum(row["eligible"] and row["invested_yi"] > 0 for row in approval_usage),
        "approved_remaining_issuer_count": sum(row["eligible"] and row["remaining_limit_yi"] > 0 for row in approval_usage),
        "approved_total_limit_yi": round(approved_total_limit, 4),
        "approved_invested_amount_yi": round(approved_invested_amount, 4),
        "approved_remaining_limit_yi": round(approved_remaining_limit, 4),
        "approved_limit_usage_pct": round(approved_invested_amount / approved_total_limit * 100, 2) if approved_total_limit else 0,
        "approved_issuer_coverage_pct": round(sum(row["eligible"] and row["invested_yi"] > 0 for row in approval_usage) / sum(row["eligible"] for row in approval_usage) * 100, 2) if any(row["eligible"] for row in approval_usage) else 0,
        "approved_public_invested_issuer_count": sum(row["eligible"] and row["public_invested_yi"] > 0 for row in approval_usage),
        "approved_public_invested_yi": round(approved_public_invested, 4),
        "approved_public_usage_pct": round(approved_public_invested / approved_total_limit * 100, 2) if approved_total_limit else 0,
        "approved_private_limit_issuer_count": sum(row["eligible"] and row["private_limit_yi"] > 0 for row in approval_usage),
        "approved_private_invested_issuer_count": sum(row["eligible"] and row["private_invested_yi"] > 0 for row in approval_usage),
        "approved_private_total_limit_yi": round(approved_private_limit, 4),
        "approved_private_invested_yi": round(approved_private_invested, 4),
        "approved_private_remaining_yi": round(approved_private_remaining, 4),
        "approved_private_usage_pct": round(approved_private_invested / approved_private_limit * 100, 2) if approved_private_limit else 0,
        "restricted_market_value_yi": round(restricted_value, 4),
        "invalid_market_value_yi": round(invalid_value, 4),
        "maturity_within_one_year_yi": round(sum(row["market_value_yi"] for row in holding_rows if row.get("remaining_years") is not None and row["remaining_years"] <= 1), 4),
    },
    "source_counts": {"valid_rows": len(valid), "invalid_rows": len(invalid), "bond_rows": len(holdings), "unique_bonds": len(holding_rows)},
    "holdings": sorted(holding_rows, key=lambda row: row["market_value_yi"], reverse=True),
    "approval_usage": approval_usage,
    "invalid_issuers": sorted(invalid_issuers),
    "eligible_issuers": eligible_issuers,
    "concentration": {
        "industry": concentration(holding_rows, "industry", total_market_value),
        "region": concentration(holding_rows, "region", total_market_value),
        "issuer": concentration(holding_rows, "issuer", total_market_value),
        "rating": concentration(holding_rows, "rating", total_market_value),
        "maturity": concentration(holding_rows, "maturity_bucket", total_market_value),
        "asset_type": concentration(holding_rows, "asset_type", total_market_value),
    },
}

OUTPUT_FILE.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, default=clean), encoding="utf-8")
print(json.dumps({"output": str(OUTPUT_FILE), "holdings": len(holding_rows), "eligible_issuers": len(eligible_issuers), "total_market_value_yi": snapshot["summary"]["total_market_value_yi"]}, ensure_ascii=False))
