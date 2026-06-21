"""fetcher/codes.py — 获取科创板50ETF期权合约代码清单，写入 option_codes 表

数据源：
- SSE yunhq.sse.com.cn — 标准合约代码 + 行权价（HTTP 开放接口）
- Sina hq.sinajs.cn — 新浪内部ID（用于后续获取日线数据）

匹配策略：两个数据源都按行权价升序排列，按位置一一对应。

支持两个期权标的：588000（华夏）、588080（易方达）。
"""

import re
import requests

from core.config import DB_PATH, FETCH_DELAY, UNDERLYING_CONFIG
from core.database import get_connection


SINA_HEADERS = {
    "Referer": "https://stock.finance.sina.com.cn/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}


def _parse_contract_code(code: str) -> dict:
    """
    解析上交所标准期权合约代码（17位）。

    例：588000C2606M01300
    - 588000: 标的ETF (6位)
    - C/P: 看涨/看跌 (1位)
    - 2606: 到期年月 YYMM (4位)
    - M: 分隔符 (1位)
    - 01300: 行权价×1000 (5位)
    """
    try:
        underlying = code[:6]
        call_put = "C" if code[6] == "C" else "P"
        expiry_ym = code[7:11]
        expiry_month = f"20{expiry_ym[:2]}-{expiry_ym[2:]}"
        m_pos = code.find("M")
        strike = int(code[m_pos + 1:]) / 1000.0 if m_pos > 0 else 0.0
        return {
            "underlying": underlying,
            "call_put": call_put,
            "expiry_month": expiry_month,
            "strike_price": strike,
        }
    except Exception:
        return {}


def _get_sina_ids_by_direction(underlying: str, expiry_month: str, direction: str) -> list:
    """
    获取指定标的+到期月份+C/P方向的新浪内部ID列表（按行权价升序）。

    Args:
        underlying: 标的代码 "588000" 或 "588080"
        expiry_month: YYYY-MM 格式
        direction: 'UP' (看涨) 或 'DOWN' (看跌)

    Returns:
        ["10011391", "10010431", ...]
    """
    parts = expiry_month.split("-")
    ym = parts[0][2:] + parts[1]  # "2026-06" → "2606"

    url = f"https://hq.sinajs.cn/list=OP_{direction}_{underlying}{ym}"
    try:
        r = requests.get(url, headers=SINA_HEADERS, timeout=10)
        text = r.text
        # 格式: var hq_str_OP_UP_5880002606="CON_OP_10011391,CON_OP_10010431,...";
        match = re.search(r'"([^"]*)"', text)
        if match:
            ids = [i.replace("CON_OP_", "") for i in match.group(1).split(",")
                   if i.startswith("CON_OP_")]
            return ids
        return []
    except Exception as e:
        print(f"[codes] 警告：获取 Sina {direction} IDs 失败: {e}")
        return []


def _fetch_one_underlying(conn, underlying: str, config: dict) -> int:
    """
    获取单个标的的期权合约清单，写入 option_codes 表。

    Returns: 新增合约数
    """
    import akshare as ak

    # 1. 获取到期月份列表
    months = ak.option_sse_list_sina(symbol=config["sina_cate"], exchange="null")
    print(f"[codes] {underlying} ({config['name']}) 到期月份: {months}")

    total_inserted = 0

    for expiry_ym in months:
        expiry_month = f"{expiry_ym[:4]}-{expiry_ym[4:]}"
        mm = expiry_ym[4:]  # "06" for SSE yunhq

        print(f"[codes]   处理 {expiry_month}...", end=" ")

        # 2a. 从 SSE yunhq 获取合约列表
        sse_url = f"http://yunhq.sse.com.cn:32041/v1/sho/list/tstyle/{underlying}_{mm}"
        r_sse = requests.get(
            sse_url,
            params={"select": "contractid,last,presetpx,exepx"},
            timeout=10,
        )
        sse_data = r_sse.json()
        sse_contracts = sse_data.get("list", [])

        if not sse_contracts:
            print("无合约")
            continue

        # 解析标准代码，按 C/P 分组，按行权价排序
        calls = []
        puts = []
        for c in sse_contracts:
            contract_id = str(c[0])
            info = _parse_contract_code(contract_id)
            if not info:
                continue
            if info["call_put"] == "C":
                calls.append((contract_id, info["strike_price"]))
            else:
                puts.append((contract_id, info["strike_price"]))

        calls.sort(key=lambda x: x[1])
        puts.sort(key=lambda x: x[1])

        # 2b. 从 Sina 获取内部ID（也按行权价升序）
        sina_calls = _get_sina_ids_by_direction(underlying, expiry_month, "UP")
        sina_puts = _get_sina_ids_by_direction(underlying, expiry_month, "DOWN")

        # 2c. 按位置匹配
        inserted = 0
        for i, (contract_id, strike) in enumerate(calls):
            sina_id = sina_calls[i] if i < len(sina_calls) else ""
            conn.execute("""
                INSERT OR IGNORE INTO option_codes
                    (option_code, sina_id, underlying, call_put,
                     strike_price, expiry_month)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (contract_id, sina_id, underlying, "C", strike, expiry_month))
            if conn.execute("SELECT changes()").fetchone()[0] > 0:
                inserted += 1

        for i, (contract_id, strike) in enumerate(puts):
            sina_id = sina_puts[i] if i < len(sina_puts) else ""
            conn.execute("""
                INSERT OR IGNORE INTO option_codes
                    (option_code, sina_id, underlying, call_put,
                     strike_price, expiry_month)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (contract_id, sina_id, underlying, "P", strike, expiry_month))
            if conn.execute("SELECT changes()").fetchone()[0] > 0:
                inserted += 1

        total_inserted += inserted
        print(f"C={len(calls)} P={len(puts)} 新增={inserted}")

    return total_inserted


def fetch_option_codes(db_path: str = DB_PATH):
    """获取所有科创板50ETF期权合约清单（两个标的），写入 option_codes 表。"""
    conn = get_connection(db_path)
    print("[codes] 开始获取期权合约清单...")

    try:
        grand_total = 0
        for underlying, cfg in UNDERLYING_CONFIG.items():
            n = _fetch_one_underlying(conn, underlying, cfg)
            grand_total += n
            print(f"[codes] {underlying} 合计: {n} 条\n")

        conn.commit()
        print(f"[codes] 全部完成：两个标的共新增 {grand_total} 条合约")

    except Exception as e:
        conn.rollback()
        print(f"[codes] 错误：{e}")
        raise
    finally:
        conn.close()


def get_codes_count(db_path: str = DB_PATH) -> int:
    """查询已入库的合约代码数量"""
    conn = get_connection(db_path)
    count = conn.execute("SELECT COUNT(*) FROM option_codes").fetchone()[0]
    conn.close()
    return count


if __name__ == "__main__":
    fetch_option_codes()
    print(f"合约总数: {get_codes_count()}")
