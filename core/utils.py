"""core/utils.py — 通用工具函数"""

from typing import Any


def safe_float(value: Any, default: float = 0.0) -> float:
    """安全转换为 float，失败返回 default"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    """安全转换为 int，失败返回 default"""
    if value is None:
        return default
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


def chunk_list(lst: list, n: int) -> list:
    """将列表按每批 n 个元素分组"""
    return [lst[i:i + n] for i in range(0, len(lst), n)]


def date_to_ymd(date_str: str) -> str:
    """YYYY-MM-DD → YYYYMMDD"""
    return date_str.replace("-", "")


def ymd_to_date(ymd: str) -> str:
    """YYYYMMDD → YYYY-MM-DD"""
    if len(ymd) == 8:
        return f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
    return ymd
