"""fetcher/prices.py — 获取期权合约每日价格数据，写入 option_prices 表

数据源：新浪财经（通过 AKShare option_sse_daily_sina），不依赖 EastMoney。

使用 option_codes 表中的 sina_id 调用日线接口。
"""

import time
import akshare as ak

from core.config import DB_PATH, FETCH_DELAY
from core.database import get_connection
from core.utils import safe_float, safe_int


def _get_contracts(db_path: str) -> list:
    """从数据库获取所有有 sina_id 的期权合约"""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT option_code, sina_id, expiry_month FROM option_codes "
        "WHERE sina_id IS NOT NULL AND sina_id != '' "
        "ORDER BY expiry_month, strike_price"
    ).fetchall()
    conn.close()
    return [{"option_code": r["option_code"], "sina_id": r["sina_id"],
             "expiry_month": r["expiry_month"]} for r in rows]


def fetch_option_daily(option_code: str, sina_id: str, db_path: str = DB_PATH):
    """
    获取单个期权合约的日线数据，写入 option_prices 表。

    Args:
        option_code: 标准合约代码（17位，如 588000C2606M01300）
        sina_id: 新浪内部ID（如 10011391）
        db_path: 数据库路径
    """
    conn = get_connection(db_path)

    try:
        df = ak.option_sse_daily_sina(symbol=sina_id)

        if df is None or df.empty:
            return 0

        inserted = 0
        for _, row in df.iterrows():
            try:
                trade_date = str(row.get("日期", ""))
                if not trade_date:
                    continue

                conn.execute("""
                    INSERT OR IGNORE INTO option_prices
                        (option_code, trade_date, open, high, low, close, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    option_code,
                    trade_date,
                    safe_float(row.get("开盘")),
                    safe_float(row.get("最高")),
                    safe_float(row.get("最低")),
                    safe_float(row.get("收盘")),
                    safe_int(row.get("成交量")),
                ))

                if conn.execute("SELECT changes()").fetchone()[0] > 0:
                    inserted += 1

            except Exception:
                continue

        conn.commit()
        return inserted

    except Exception as e:
        print(f"[prices] 错误：获取 {option_code}({sina_id}) 日线失败: {e}")
        return 0
    finally:
        conn.close()


def fetch_all_option_prices(db_path: str = DB_PATH):
    """
    获取所有期权合约的日线数据。

    遍历 option_codes 表中所有有 sina_id 的合约，逐个拉取日线。
    """
    contracts = _get_contracts(db_path)
    print(f"[prices] 共 {len(contracts)} 个合约待拉取")

    total = 0
    success = 0

    for i, c in enumerate(contracts):
        print(f"[prices] ({i+1}/{len(contracts)}) {c['option_code']} "
              f"(sina:{c['sina_id']}, {c['expiry_month']})...", end=" ")

        n = fetch_option_daily(c["option_code"], c["sina_id"], db_path)
        total += 1

        if n > 0:
            success += 1
            print(f"{n} 条")
        else:
            print("无新数据")

        time.sleep(FETCH_DELAY)

    print(f"[prices] 完成：{success}/{total} 个合约有数据")


def get_prices_count(db_path: str = DB_PATH) -> int:
    """查询已入库的期权价格记录数"""
    conn = get_connection(db_path)
    count = conn.execute("SELECT COUNT(*) FROM option_prices").fetchone()[0]
    conn.close()
    return count


if __name__ == "__main__":
    fetch_all_option_prices()
    print(f"价格记录总数: {get_prices_count()}")
