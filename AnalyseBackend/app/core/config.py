import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 本地开发从项目根目录 .env 读取 生产用容器环境变量覆盖
load_dotenv(BASE_DIR / ".env")

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

MYSQL_URL = os.environ["MYSQL_URL"]
REDIS_URL = os.environ["REDIS_URL"]

NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]

# 大模型统一走 OpenAI 兼容协议 换供应商只改 base_url 与 api_key
LLM_MODEL = os.environ.get("LLM_MODEL", "Deepseek-V4-Pro")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.huyon.cn/v1")
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "120"))
LLM_CONCURRENCY = int(os.environ.get("LLM_CONCURRENCY", "3"))

ALLOW_ORIGINS = os.environ.get("ALLOW_ORIGINS", "http://localhost:5173").split(",")

# 成功码 0 为本项目标准 对接 Geeker 前端时置 200
API_SUCCESS_CODE = int(os.environ.get("API_SUCCESS_CODE", "0"))
API_PREFIX = os.environ.get("API_PREFIX", "/api")

# JD 源表 与爬虫系统同实例 跨库访问
JD_TABLE = os.environ.get("JD_TABLE", "maindb.captured_jd")

COOCCUR_SUPPORT = int(os.environ.get("COOCCUR_SUPPORT", "3"))
CONFIDENCE_GATE = float(os.environ.get("CONFIDENCE_GATE", "0.8"))
SESSION_TTL_SECONDS = int(os.environ.get("SESSION_TTL_SECONDS", "604800"))

# 社区晋升硬门槛 与页面规则种子保持一致
MODULARITY_GATE = 0.32
COHESION_DISCARD_GATE = 0.35
COHESION_PROMOTE_GATE = 0.6
CORE_SKILL_GATE = 3
NICHE_SAMPLE_GATE = 30
GROWTH_GATE = 0.2

# 趋势窗口 近 8 周
TREND_WEEKS = 8

# 定时调度 默认关闭 开启后按间隔整链路重跑
SCHEDULER_ENABLED = os.environ.get("SCHEDULER_ENABLED", "false").strip().lower() in (
    "1",
    "true",
    "yes",
    "on",
)
SCHEDULER_INTERVAL_MINUTES = int(os.environ.get("SCHEDULER_INTERVAL_MINUTES", "30"))
