from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from .ai_service import DeepSeekService
from .dm_service import DMDataService, repair_payload


ROOT = Path(__file__).resolve().parents[1]
SETTINGS_FILE = ROOT / "backend" / "runtime_settings.json"
CACHE_FILE = ROOT / "backend" / "dm_cache.json"
AI_CACHE_FILE = ROOT / "backend" / "ai_cache.json"
TIMEZONE = ZoneInfo("Asia/Shanghai")
DEFAULT_SETTINGS = {
    "enabled": True,
    "start_time": "09:00",
    "end_time": "17:30",
    "interval_minutes": 10,
    "weekdays": [0, 1, 2, 3, 4],
    "spread_ai_enabled": True,
    "spread_ai_times": ["10:00", "14:30"],
    "news_ai_enabled": True,
    "news_ai_time": "20:30",
    "ai_external_data_consent": False,
}


class ScheduleSettings(BaseModel):
    enabled: bool = True
    start_time: str = "09:00"
    end_time: str = "17:30"
    interval_minutes: int = Field(default=10, ge=5, le=60)
    weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    spread_ai_enabled: bool = True
    spread_ai_times: list[str] = Field(default_factory=lambda: ["10:00", "14:30"])
    news_ai_enabled: bool = True
    news_ai_time: str = "20:30"
    ai_external_data_consent: bool = False

    @field_validator("start_time", "end_time", "news_ai_time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        time.fromisoformat(value)
        return value

    @field_validator("spread_ai_times")
    @classmethod
    def validate_spread_ai_times(cls, value: list[str]) -> list[str]:
        if len(value) != 2:
            raise ValueError("spread_ai_times 必须包含两个时间")
        return [time.fromisoformat(item).strftime("%H:%M") for item in value]

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int]) -> list[int]:
        if not value or any(day < 0 or day > 6 for day in value):
            raise ValueError("weekdays 必须包含 0 至 6")
        return sorted(set(value))


def load_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback


def save_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


settings = ScheduleSettings.model_validate(load_json(SETTINGS_FILE, DEFAULT_SETTINGS))
raw_cache: dict[str, Any] = load_json(CACHE_FILE, {})
cache: dict[str, Any] = repair_payload(raw_cache)
if cache != raw_cache:
    save_json(CACHE_FILE, cache)
raw_ai_cache: dict[str, Any] = load_json(AI_CACHE_FILE, {})
ai_cache: dict[str, Any] = DeepSeekService._repair_payload(raw_ai_cache)
for candidate in (ai_cache.get("discovery") or {}).get("candidates") or []:
    candidate["fit_reasons"] = DeepSeekService._string_list(candidate.get("fit_reasons"))
    candidate["checks_required"] = DeepSeekService._string_list(candidate.get("checks_required"))
if ai_cache != raw_ai_cache:
    save_json(AI_CACHE_FILE, ai_cache)
refresh_lock = asyncio.Lock()
ai_lock = asyncio.Lock()
last_error: str | None = None
ai_last_error: str | None = None
next_refresh_at: str | None = None


def now_local() -> datetime:
    return datetime.now(TIMEZONE)


def in_run_window(moment: datetime | None = None) -> bool:
    moment = moment or now_local()
    if not settings.enabled or moment.weekday() not in settings.weekdays:
        return False
    start = time.fromisoformat(settings.start_time)
    end = time.fromisoformat(settings.end_time)
    return start <= moment.time().replace(tzinfo=None) <= end


def service_status() -> dict[str, Any]:
    return {
        "connected": bool(cache),
        "in_run_window": in_run_window(),
        "last_refresh_at": cache.get("refreshed_at"),
        "next_refresh_at": next_refresh_at,
        "last_error": last_error,
        "ai_last_error": ai_last_error,
        "timezone": "Asia/Shanghai",
        "ai_provider": "DeepSeek",
        "ai_provider_configured": DeepSeekService.configured(),
        "ai_external_data_consent": settings.ai_external_data_consent,
        "last_spread_ai_at": (ai_cache.get("market") or {}).get("updated_at"),
        "last_news_ai_at": (ai_cache.get("news") or {}).get("updated_at"),
        "last_discovery_ai_at": (ai_cache.get("discovery") or {}).get("updated_at"),
    }


async def refresh_data(force: bool = False) -> dict[str, Any]:
    global cache, last_error
    if not force and not in_run_window():
        raise HTTPException(status_code=409, detail="当前不在设定运行时段内，已停止调用 DM")
    async with refresh_lock:
        try:
            payload = await asyncio.to_thread(DMDataService().collect, cache, force or not bool(cache))
            cache = {**payload, "refreshed_at": now_local().isoformat(timespec="seconds")}
            save_json(CACHE_FILE, cache)
            last_error = None
            return cache
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            raise HTTPException(status_code=502, detail="DM 数据刷新失败，请查看本地服务日志") from exc


async def dm_scheduler() -> None:
    global next_refresh_at
    while True:
        try:
            if in_run_window():
                await refresh_data()
                next_time = now_local() + timedelta(minutes=settings.interval_minutes)
                next_refresh_at = next_time.isoformat(timespec="seconds")
                await asyncio.sleep(settings.interval_minutes * 60)
            else:
                next_refresh_at = None
                await asyncio.sleep(30)
        except HTTPException:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            raise


async def run_ai_job(job: str) -> dict[str, Any]:
    global ai_cache, ai_last_error
    if not DeepSeekService.configured():
        raise HTTPException(status_code=409, detail="DeepSeek API Key 未配置")
    if not settings.ai_external_data_consent:
        raise HTTPException(status_code=409, detail="尚未授权向外部 AI 服务发送看板汇总数据")
    if not cache:
        raise HTTPException(status_code=409, detail="DM 数据尚未载入")
    async with ai_lock:
        try:
            service = DeepSeekService()
            if job == "market":
                result = await asyncio.to_thread(service.analyze_market, cache)
            elif job == "news":
                result = await asyncio.to_thread(service.analyze_public_news, cache)
            elif job == "discovery":
                result = await asyncio.to_thread(service.analyze_outside_issuers, cache)
            else:
                raise HTTPException(status_code=404, detail="未知 AI 任务")
            ai_cache = {**ai_cache, job: result}
            save_json(AI_CACHE_FILE, ai_cache)
            ai_last_error = None
            return result
        except HTTPException:
            raise
        except Exception as exc:
            ai_last_error = f"{type(exc).__name__}: {exc}"
            raise HTTPException(status_code=502, detail=f"{job} AI 任务执行失败") from exc


async def ai_scheduler() -> None:
    last_runs: dict[str, str] = {}
    while True:
        try:
            moment = now_local()
            today = moment.date().isoformat()
            clock = moment.strftime("%H:%M")
            if settings.spread_ai_enabled and moment.weekday() in settings.weekdays and clock in settings.spread_ai_times:
                run_key = f"market:{today}:{clock}"
                if run_key not in last_runs:
                    await run_ai_job("market")
                    last_runs[run_key] = moment.isoformat(timespec="seconds")
            if settings.news_ai_enabled and clock == settings.news_ai_time:
                run_key = f"news:{today}:{clock}"
                if run_key not in last_runs:
                    await run_ai_job("news")
                    last_runs[run_key] = moment.isoformat(timespec="seconds")
                discovery_key = f"discovery:{today}:{clock}"
                if discovery_key not in last_runs:
                    await run_ai_job("discovery")
                    last_runs[discovery_key] = moment.isoformat(timespec="seconds")
            await asyncio.sleep(20)
        except HTTPException:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            raise


def sync_local_portfolio() -> None:
    global cache
    portfolio = DMDataService().enrich_portfolio_regions()
    cache = {**cache, "portfolio": portfolio}
    if not cache.get("issuer_candidates") and cache.get("opportunities"):
        issuer_candidates = []
        seen: set[str] = set()
        for row in cache["opportunities"]:
            issuer = str(row.get("issuer") or "")
            if not issuer or issuer in seen:
                continue
            seen.add(issuer)
            issuer_candidates.append({
                "rank": len(issuer_candidates) + 1,
                "issuer": issuer,
                "rating": row.get("rating"),
                "best_bond": row.get("bond"),
                "best_bond_code": row.get("code"),
                "best_ofr_yield": row.get("ofr_yield"),
                "best_spread_bp": row.get("spread_bp"),
                "remaining_limit_yi": row.get("remaining_limit_yi"),
                "private_remaining_yi": row.get("private_remaining_yi"),
                "approval_expiry": row.get("approval_expiry"),
                "ofr_bond_count": 1,
            })
        cache["issuer_candidates"] = issuer_candidates
    save_json(CACHE_FILE, cache)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(sync_local_portfolio)
    tasks = [asyncio.create_task(dm_scheduler()), asyncio.create_task(ai_scheduler())]
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="信用债投资数据服务", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4173", "http://127.0.0.1:4173"],
    allow_methods=["GET", "PUT", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "status": service_status()}


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    return {"status": service_status(), "schedule": settings.model_dump(), "data": {**cache, "ai": ai_cache}}


@app.get("/api/settings/schedule")
def get_schedule() -> dict[str, Any]:
    return {"schedule": settings.model_dump(), "status": service_status()}


@app.put("/api/settings/schedule")
def update_schedule(value: ScheduleSettings) -> dict[str, Any]:
    global settings
    settings = value
    save_json(SETTINGS_FILE, settings.model_dump())
    return {"schedule": settings.model_dump(), "status": service_status()}


@app.post("/api/refresh")
async def manual_refresh(force: bool = False) -> dict[str, Any]:
    data = await refresh_data(force=force)
    return {"status": service_status(), "data": data}


@app.post("/api/opportunities/rebuild")
async def rebuild_opportunities() -> dict[str, Any]:
    global cache
    async with refresh_lock:
        opportunities = await asyncio.to_thread(
            DMDataService().cached_opportunity_candidates,
            cache.get("quotes") or [],
            cache.get("opportunities") or [],
        )
        coverage = {
            **(cache.get("opportunity_coverage") or {}),
            "ofr_candidates": len(opportunities),
            "displayed_candidates": len(opportunities),
            "using_cached_quotes": True,
        }
        cache = {**cache, "opportunities": opportunities, "opportunity_coverage": coverage}
        save_json(CACHE_FILE, cache)
    return {"status": service_status(), "opportunities": opportunities, "opportunity_coverage": coverage}


@app.post("/api/ai/run/{job}")
async def manual_ai(job: str) -> dict[str, Any]:
    result = await run_ai_job(job)
    return {"status": service_status(), "result": result}
