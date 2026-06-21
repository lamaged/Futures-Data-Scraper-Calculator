"""fetcher/underlying.py — 获取科创板50ETF标的现价日线数据，写入 underlying_prices 表

数据源：腾讯财经（通过 AKShare stock_zh_a_hist_tx），不依赖 EastMoney。

支持两个标的：588000（华夏）、588080（易方达）。

腾讯数据源字段: date, open, close, high, low, amount(成交额)
注意：腾讯源没有成交量(volume)，只有成交额(amount)。
"""

import akshare as ak

from core.config import DB_PATH, UNDERLYING_CONFIG
from core.database import get_connection
from core.utils import safe_float, safe_int


def fetch_underlying_prices(
    start_date: str = "20250101",
    end_date: str = "20251231",
    db_path: str = DB_PATH,
):
    """
    获取所有科创板50ETF日线数据，写入 underlying_prices 表。

    Args:
        start_date: 起始日期 YYYYMMDD
        end_date: 截止日期 YYYYMMDD
        db_path: 数据库路径
    """
    conn = get_connection(db_path)

    for underlying, cfg in UNDERLYING_CONFIG.items():
        tx_symbol = cfg["tx_symbol"]
        print(f"[underlying] 获取 {tx_symbol} ({cfg['name']}) "
              f"日线数据 ({start_date} ~ {end_date})...")

        try:
            df = ak.stock_zh_a_hist_tx(
                symbol=tx_symbol,
                start_date=start_date,
                end_date=end_date,
            )

            if df is None or df.empty:
                print(f"[underlying] 警告：未获取到 {tx_symbol} 的数据")
                continue

            print(f"[underlying]   获取到 {len(df)} 条日线记录")

            inserted = 0
            skipped = 0

            for _, row in df.iterrows():
                try:
                    trade_date = str(row.get("date", ""))
                    if not trade_date:
                        continue

                    existing = conn.execute(
                        "SELECT underlying FROM underlying_prices "
                        "WHERE underlying=? AND trade_date=?",
                        (underlying, trade_date)
                    ).fetchone()

                    if existing is None:
                        conn.execute("""
                            INSERT INTO underlying_prices
                                (underlying, trade_date, open, high, low, close, volume)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (
                            underlying,
                            trade_date,
                            safe_float(row.get("open")),
                            safe_float(row.get("high")),
                            safe_float(row.get("low")),
                            safe_float(row.get("close")),
                            safe_int(row.get("amount")),  # 成交额存为 volume
                        ))
                        inserted += 1
                    else:
                        skipped += 1

                except Exception as e:
                    print(f"[underlying] 警告：处理 {trade_date} 失败: {e}")
                    continue

            print(f"[underlying]   {tx_symbol} 完成：新增 {inserted} 条，已存在 {skipped} 条")

        except Exception as e:
            print(f"[underlying] 错误：{type(e).__name__}: {e}")
            continue

    conn.commit()
    conn.close()


if __name__ == "__main__":
    fetch_underlying_prices()
