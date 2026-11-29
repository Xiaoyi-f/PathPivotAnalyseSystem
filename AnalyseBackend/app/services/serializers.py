from datetime import datetime


# 统一时间输出格式 与前端表格展示一致
def dt_str(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M:%S")
