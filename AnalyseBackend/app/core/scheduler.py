import asyncio
from datetime import datetime, timedelta

from app.core.config import SCHEDULER_ENABLED, SCHEDULER_INTERVAL_MINUTES
from app.core.exception import BusinessException
from app.core.log import get_logger
from app.core.redis_client import get_redis
from app.db.session import new_session
from app.services import agent as agent_service
from app.services import pipeline as pipeline_service
from app.services.serializers import dt_str

logger = get_logger("scheduler")

# 批跑累计次数 存 Redis 后端重启不清零 前端算法页"批次"读这里
RUNS_KEY = "counter:pipeline:runs"

_runs: int | None = None  # None 表示尚未从 Redis 加载


def _ensure_runs() -> int:
    global _runs
    if _runs is None:
        try:
            _runs = int(get_redis().get(RUNS_KEY) or 0)
        except Exception:
            _runs = 0
    return _runs


def _bump_runs() -> int:
    global _runs
    _ensure_runs()
    _runs += 1
    try:
        get_redis().set(RUNS_KEY, _runs)
    except Exception as exc:
        logger.warning(f"批跑计数写 Redis 失败 仅保留内存计数 {exc}")
    return _runs


# 执行状态 前端算法页轮询 /analyse/schedule 读取进度与运行态
_state: dict = {
    "enabled": bool(SCHEDULER_ENABLED),
    "intervalMinutes": int(SCHEDULER_INTERVAL_MINUTES),
    "running": False,
    "kind": "",  # pipeline / rebuild / probe / scheduler
    "currentStep": "待命",
    "progress": 0,
    "lastRunAt": None,
    "lastTrigger": "",
    "lastElapsedMs": 0,
    "lastError": "",
    "lastResult": None,
    "nextRunAt": None,
}

# 单一后台任务闸门 分析链路与大模型探活共用 任一在跑其余触发被拒
_busy = asyncio.Lock()
_loop_task: asyncio.Task | None = None
_worker: asyncio.Task | None = None


def _report(step: str, progress: int) -> None:
    _state["currentStep"] = step
    _state["progress"] = int(progress)


def _clear_analysis_cache() -> None:
    # 分析完成后让概览与趋势缓存失效 避免前端 60 秒内读到旧指标
    try:
        client = get_redis()
        for name in ("overview", "trend"):
            client.delete(f"cache:analyse:{name}")
    except Exception as exc:
        logger.warning(f"缓存清理失败 {exc}")


def describe() -> dict:
    enabled = _state["enabled"]
    if _state["running"]:
        hint = f"{_state['currentStep']} {_state['progress']}%"
    elif enabled:
        hint = f"定时分析每 {_state['intervalMinutes']} 分钟自动运行 也可手动触发"
    else:
        hint = "定时调度未开启 算法在手动点击立即跑一次或重建后再跑时后台执行"
    return {
        "enabled": enabled,
        "intervalMinutes": _state["intervalMinutes"],
        "running": _state["running"],
        "kind": _state["kind"],
        "currentStep": _state["currentStep"],
        "progress": _state["progress"],
        "runs": _ensure_runs(),
        "lastRunAt": dt_str(_state["lastRunAt"]) if _state["lastRunAt"] else "",
        "lastTrigger": _state["lastTrigger"],
        "lastElapsedMs": _state["lastElapsedMs"],
        "lastError": _state["lastError"],
        "lastResult": _state["lastResult"],
        "nextRunAt": dt_str(_state["nextRunAt"]) if _state["nextRunAt"] else "",
        "hint": hint,
    }


async def _run_pipeline(rebuild: bool, trigger: str) -> dict:
    started = datetime.now()
    try:
        async with new_session() as session:
            result = await pipeline_service.run_pipeline(
                session, trigger=trigger, rebuild=rebuild, progress_cb=_report
            )
        _state["lastRunAt"] = started
        _state["lastTrigger"] = trigger
        _state["lastElapsedMs"] = int(result.get("elapsedMs") or 0)
        _state["lastError"] = ""
        _state["lastResult"] = result
        _bump_runs()
        _state["currentStep"] = "完成"
        _state["progress"] = 100
        _clear_analysis_cache()
        logger.info(f"分析完成 trigger={trigger} batch={result.get('batch')} elapsed={result.get('elapsedMs')}ms")
        return result
    except Exception as exc:
        _state["lastRunAt"] = started
        _state["lastTrigger"] = trigger
        _state["lastError"] = str(exc)[:300]
        _state["lastResult"] = {"error": str(exc)[:300]}
        _state["currentStep"] = "失败"
        _clear_analysis_cache()
        logger.warning(f"分析失败 trigger={trigger} {exc}")
        raise
    finally:
        _state["running"] = False


async def _run_probe() -> dict:
    started = datetime.now()
    try:
        result = await agent_service.ping_llm()
        _state["lastRunAt"] = started
        _state["lastTrigger"] = "probe"
        _state["lastElapsedMs"] = int(result.get("latencyMs") or 0)
        _state["lastError"] = "" if result.get("ok") else (result.get("error") or "大模型不可用")
        _state["lastResult"] = result
        _state["currentStep"] = "完成"
        _state["progress"] = 100
        return result
    except Exception as exc:
        _state["lastError"] = str(exc)[:300]
        _state["lastResult"] = {"ok": False, "error": str(exc)[:300]}
        _state["currentStep"] = "失败"
        raise
    finally:
        _state["running"] = False


def _mark_running(kind: str, step: str) -> None:
    _state["running"] = True
    _state["kind"] = kind
    _state["currentStep"] = step
    _state["progress"] = 0
    _state["lastError"] = ""


async def submit_manual(rebuild: bool) -> dict:
    global _worker
    async with _busy:
        if _state["running"]:
            raise BusinessException(40009, f"已有任务在运行 当前{_state['currentStep']} 请等待完成")
        # 分布式锁兜底 跨进程或启动自检期间的并发分析在此直接拦下
        try:
            if get_redis().exists(pipeline_service.LOCK_KEY):
                raise BusinessException(40009, "分析任务正在执行 请稍后重试")
        except BusinessException:
            raise
        except Exception:
            pass  # redis 抖动时仍放行 由 pipeline 内部锁兜底
        _mark_running("rebuild" if rebuild else "pipeline", "重建数据" if rebuild else "准备分析")
        _worker = asyncio.create_task(_run_pipeline(rebuild, "manual"))
    return describe()


async def submit_probe() -> dict:
    global _worker
    async with _busy:
        if _state["running"]:
            raise BusinessException(40009, f"已有任务在运行 当前{_state['currentStep']} 请等待完成")
        _mark_running("probe", "探测大模型连通性")
        _worker = asyncio.create_task(_run_probe())
    return describe()


async def run_once(trigger: str = "scheduler") -> dict:
    async with _busy:
        if _state["running"]:
            logger.info("已有任务在运行 跳过本轮调度")
            return {}
        _mark_running(trigger, "准备分析")
    try:
        return await _run_pipeline(False, trigger)
    except Exception:
        # 单次失败不终止调度 下一轮继续
        return {}


async def _loop() -> None:
    interval = max(int(_state["intervalMinutes"]), 1)
    while True:
        _state["nextRunAt"] = datetime.now() + timedelta(minutes=interval)
        await asyncio.sleep(interval * 60)
        await run_once("scheduler")


def start() -> None:
    global _loop_task
    if not _state["enabled"] or _loop_task is not None:
        return
    _loop_task = asyncio.create_task(_loop())
    logger.info(f"分析调度已启动 间隔 {_state['intervalMinutes']} 分钟")


def stop() -> None:
    global _loop_task
    if _loop_task is not None:
        _loop_task.cancel()
        _loop_task = None
        _state["nextRunAt"] = None
        logger.info("分析调度已停止")
