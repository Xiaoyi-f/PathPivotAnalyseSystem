from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import GROWTH_GATE, TREND_WEEKS
from app.core.log import get_logger
from app.models.community import CommunitySkill
from app.models.emerging import EmergingJob
from app.models.jd import JDSkill
from app.models.run import TrendSignal
from app.services.serializers import dt_str

logger = get_logger("trend")

# 领域映射 技能归属方向 用于动能指数
DOMAIN_SKILLS: dict[str, tuple[str, ...]] = {
    "大模型落地": (
        "LangChain",
        "LangGraph",
        "RAG",
        "LLM",
        "大模型",
        "Prompt Engineering",
        "向量数据库",
    ),
    "数据工程": ("Spark", "Hadoop", "Hive", "Flink", "ETL", "数据分析", "数据挖掘"),
    "知识图谱": ("知识图谱", "Neo4j", "Cypher"),
    "前端智能化": ("Vue", "React", "TypeScript", "JavaScript", "HTML", "CSS"),
    "云原生运维": ("Kubernetes", "Docker", "Linux", "Nginx"),
    "Java 后端": ("Java", "Spring", "SpringBoot", "SpringCloud", "MyBatis"),
    "Python 后端": ("Python", "FastAPI", "Django", "Flask"),
    "数据存储": ("MySQL", "Redis", "MongoDB", "PostgreSQL", "SQL"),
}


def _week_key(moment: datetime) -> str:
    year, week, _ = moment.isocalendar()
    return f"{year}-W{week:02d}"


def _week_labels(weeks: int) -> list[tuple[str, str]]:
    now = datetime.now()
    labels: list[tuple[str, str]] = []
    for offset in range(weeks - 1, -1, -1):
        moment = now - timedelta(weeks=offset)
        year, week, _ = moment.isocalendar()
        labels.append((_week_key(moment), f"W-{offset}" if offset > 0 else "本周"))
    return labels


async def _skill_counts(session: AsyncSession, since: datetime, until: datetime | None = None) -> dict[str, int]:
    statement = select(JDSkill.skill, func.count(JDSkill.id)).where(JDSkill.crawled_at >= since)
    if until is not None:
        statement = statement.where(JDSkill.crawled_at < until)
    statement = statement.group_by(JDSkill.skill)
    rows = (await session.execute(statement)).all()
    return {str(row[0]): int(row[1]) for row in rows}


# 抓取批次按天聚合 只有批次层才有可比性 绝对量受批次大小影响
async def _daily_counts(session: AsyncSession) -> dict[str, dict[str, int]]:
    rows = (
        await session.execute(
            select(
                func.date(JDSkill.crawled_at),
                JDSkill.skill,
                func.count(JDSkill.id),
            ).group_by(func.date(JDSkill.crawled_at), JDSkill.skill)
        )
    ).all()
    daily: dict[str, dict[str, int]] = defaultdict(dict)
    for day, skill, count in rows:
        daily[str(day)][str(skill)] = int(count)
    return daily


def _day_totals(daily: dict[str, dict[str, int]]) -> dict[str, int]:
    return {day: max(sum(counts.values()), 1) for day, counts in daily.items()}


def _share(counts: dict[str, int], total: int, skill: str) -> float:
    return counts.get(skill, 0) / total


# 最新抓取日与历史日均份额对比 得到份额变化率
def _drift(
    daily: dict[str, dict[str, int]],
    base_days: list[str],
    latest_day: str,
    members: tuple[str, ...] | None = None,
) -> dict[str, dict]:
    totals = _day_totals(daily)
    latest_total = totals[latest_day]
    base_total = sum(totals[day] for day in base_days) or 1
    skills: set[str] = set()
    for day in [latest_day, *base_days]:
        for skill in daily.get(day, {}):
            if members is None or skill in members:
                skills.add(skill)

    result: dict[str, dict] = {}
    for skill in skills:
        recent_hits = int(daily.get(latest_day, {}).get(skill, 0))
        base_hits = sum(int(daily.get(day, {}).get(skill, 0)) for day in base_days)
        recent_share = _share(daily.get(latest_day, {}), latest_total, skill)
        base_shares = [_share(daily.get(day, {}), totals[day], skill) for day in base_days]
        base_share = sum(base_shares) / max(len(base_shares), 1)
        if base_share > 0:
            delta = (recent_share - base_share) / base_share
        else:
            delta = 1.0 if recent_share > 0 else 0.0
        result[skill] = {
            "recent": recent_hits,
            "base": base_hits,
            "recentShare": round(recent_share, 5),
            "baseShare": round(base_share, 5),
            # 上限 200% 极端小样本不会给出天文数字
            "delta": round(min(delta, 2.0), 4),
            "lost": round((base_share - recent_share) * base_total, 1),
        }
    return result


async def build_trend(session: AsyncSession) -> dict:
    now = datetime.now()
    total_counts = await _skill_counts(session, datetime(1970, 1, 1))
    daily = await _daily_counts(session)
    days = sorted(daily)
    base_days = days[:-1]
    latest_day = days[-1] if days else now.strftime("%Y-%m-%d")
    totals = _day_totals(daily)

    rising: list[dict] = []
    fading: list[dict] = []
    if len(days) >= 2:
        drift = _drift(daily, base_days, latest_day)
        for skill, stat in drift.items():
            volume = total_counts.get(skill, 0)
            item = {
                "name": skill,
                "delta": stat["delta"],
                "volume": volume,
                "recent": stat["recent"],
                "base": stat["base"],
                "lost": stat["lost"],
            }
            if stat["recent"] >= 3 and stat["delta"] >= GROWTH_GATE:
                rising.append(item)
            elif stat["base"] >= 3 and stat["delta"] <= -GROWTH_GATE:
                fading.append(item)
    else:
        # 只有一个抓取批次时没有对比基准 只给出存量清单不做升降判断
        for skill, volume in total_counts.items():
            rising.append({"name": skill, "delta": 0.0, "volume": volume, "recent": volume, "base": 0, "lost": 0.0})

    # 增速高且近期实际提及量大的排前面 避免三条样本的技能冲榜
    rising.sort(key=lambda item: (min(item["delta"], 2.0) * item["recent"], item["volume"]), reverse=True)
    fading.sort(key=lambda item: (item["lost"], abs(item["delta"])), reverse=True)

    # 领域动能 份额与增速各占一半
    max_volume = max(total_counts.values(), default=1) or 1
    domain_drift = _drift(daily, base_days, latest_day) if len(days) >= 2 else {}
    domains: list[dict] = []
    for domain, skills in DOMAIN_SKILLS.items():
        volume = sum(total_counts.get(skill, 0) for skill in skills)
        if len(days) >= 2:
            recent_share = sum(domain_drift.get(skill, {}).get("recentShare", 0.0) for skill in skills)
            base_share = sum(domain_drift.get(skill, {}).get("baseShare", 0.0) for skill in skills)
            growth = (recent_share - base_share) / base_share if base_share > 0 else (1.0 if recent_share > 0 else 0.0)
        else:
            growth = 0.0
        score = round(min(volume / max_volume * 60 + min(max(growth, 0), 1) * 40, 100), 1)
        domains.append(
            {
                "domain": domain,
                "score": int(round(score)),
                "jobs": len([skill for skill in skills if total_counts.get(skill, 0) > 0]),
                "growth": round(growth, 4),
            }
        )
    domains.sort(key=lambda item: item["score"], reverse=True)

    # 周时间线 新兴岗位按创建周 社区按当周活跃技能数
    community_rows = (
        await session.execute(
            select(CommunitySkill.community_id, CommunitySkill.skill_name)
        )
    ).all()
    community_members: dict[str, set[str]] = defaultdict(set)
    for community_id, skill_name in community_rows:
        community_members[str(community_id)].add(str(skill_name))

    skill_weeks = (
        await session.execute(
            select(JDSkill.skill, JDSkill.crawled_at).where(
                JDSkill.crawled_at >= now - timedelta(weeks=TREND_WEEKS)
            )
        )
    ).all()
    week_skills: dict[str, set[str]] = defaultdict(set)
    for skill, crawled_at in skill_weeks:
        week_skills[_week_key(crawled_at)].add(str(skill))

    emerging_rows = (
        await session.execute(select(EmergingJob.created_at, EmergingJob.status))
    ).all()
    emerging_week: dict[str, int] = defaultdict(int)
    confirmed_week: dict[str, int] = defaultdict(int)
    for created_at, status in emerging_rows:
        key = _week_key(created_at)
        emerging_week[key] += 1
        if status in ("confirmed", "published"):
            confirmed_week[key] += 1

    timeline: list[dict] = []
    for key, label in _week_labels(TREND_WEEKS):
        active = week_skills.get(key, set())
        active_communities = sum(
            1 for members in community_members.values() if members & active
        )
        timeline.append(
            {
                "month": label,
                "emerging": emerging_week.get(key, 0),
                "confirmed": confirmed_week.get(key, 0),
                "communities": active_communities,
            }
        )

    signals = _build_signals(rising, fading, domains, emerging_rows)
    return {
        "horizon": f"近 {TREND_WEEKS} 周",
        "window": {
            "mode": "day",
            "latestDay": latest_day,
            "baseDays": base_days,
            "latestSamples": totals.get(latest_day, 0),
            "baseSamples": sum(totals.get(day, 0) for day in base_days),
            "risingGate": GROWTH_GATE,
            "hint": (
                "淘汰与上升技能按抓取日份额对比得出 最新抓取日份额相对历史各日均份额的变化率"
                " 用份额而非绝对量 抓取批次大小不影响结果"
            ),
        },
        "timeline": timeline,
        "domains": [{"domain": item["domain"], "score": item["score"], "jobs": item["jobs"]} for item in domains],
        "risingSkills": rising[:8],
        "fadingSkills": fading[:6],
        "signals": signals,
    }


def _build_signals(
    rising: list[dict],
    fading: list[dict],
    domains: list[dict],
    emerging_rows: list,
) -> list[dict]:
    signals: list[dict] = []
    now = datetime.now()

    if rising:
        top = rising[0]
        signals.append(
            {
                "id": f"sig_rise_{top['name']}",
                "title": f"{top['name']} 份额上升 {round(top['delta'] * 100)}%",
                "level": "hot",
                "at": dt_str(now),
                "detail": (
                    f"最新抓取日提及 {top['recent']} 次 份额提升 {round(top['delta'] * 100)}% "
                    f"累计 {top['volume']} 条 JD"
                ),
            }
        )
    if domains:
        best = domains[0]
        signals.append(
            {
                "id": f"sig_domain_{best['domain']}",
                "title": f"{best['domain']} 方向动能 {best['score']}",
                "level": "info",
                "at": dt_str(now),
                "detail": f"关联 {best['jobs']} 个技能方向 增速 {round(best['growth'] * 100)}%",
            }
        )
    pending = sum(1 for item in emerging_rows if item[1] == "needs_review")
    if pending:
        signals.append(
            {
                "id": "sig_review_pending",
                "title": f"{pending} 个候选岗位等待人工复核",
                "level": "warn",
                "at": dt_str(now),
                "detail": "低置信条目已进入复核队列 未复核前不得对外发布",
            }
        )
    if fading:
        worst = fading[0]
        signals.append(
            {
                "id": f"sig_fade_{worst['name']}",
                "title": f"{worst['name']} 提及下降 {abs(round(worst['delta'] * 100))}%",
                "level": "info",
                "at": dt_str(now),
                "detail": f"累计 {worst['volume']} 条 JD 建议从课程推荐中降权",
            }
        )
    return signals


# 信号落库 供审计与历史回看
async def refresh_signals(session: AsyncSession, signals: list[dict]) -> None:
    await session.execute(delete(TrendSignal))
    for item in signals:
        session.add(
            TrendSignal(
                id=item["id"],
                title=item["title"],
                level=item["level"],
                detail=item["detail"],
                at=datetime.now(),
            )
        )
    await session.commit()
    logger.info(f"趋势信号更新 {len(signals)} 条")
