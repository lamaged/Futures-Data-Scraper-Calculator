"""app/cli.py — 命令行入口，串联全流程"""

import sys
import os
import argparse

# 确保项目根目录在 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import DB_PATH
from core.database import init_database


def cmd_init(args):
    """初始化数据库"""
    init_database(DB_PATH)
    from core.database import rebuild_trading_calendar
    rebuild_trading_calendar(DB_PATH)
    print(f"[cli] 数据库已初始化: {DB_PATH}")


def cmd_rebuild_calendar(args):
    """从 underlying_prices 重建交易日历表"""
    from core.database import rebuild_trading_calendar
    n = rebuild_trading_calendar(DB_PATH)
    print(f"[cli] 交易日历已重建: {n} 条")


def cmd_fetch_codes(args):
    """拉取期权合约代码 (SSE + Sina 数据源)"""
    from fetcher.codes import fetch_option_codes, get_codes_count
    fetch_option_codes()
    print(f"[cli] 合约代码总数: {get_codes_count()}")


def cmd_fetch_underlying(args):
    """拉取标的ETF日线数据 (腾讯数据源)"""
    from fetcher.underlying import fetch_underlying_prices
    from core.database import rebuild_trading_calendar
    start = args.start or "20250101"
    end = args.end or "20251231"
    fetch_underlying_prices(start_date=start, end_date=end)
    rebuild_trading_calendar(DB_PATH)


def cmd_fetch_prices(args):
    """拉取期权每日价格 (新浪数据源)"""
    from fetcher.prices import fetch_all_option_prices
    fetch_all_option_prices()


def cmd_fetch_all(args):
    """一键全量拉取：合约代码 → ETF现价 → 期权价格"""
    print("[cli] ===== 第一步：初始化数据库 =====")
    cmd_init(args)

    print("\n[cli] ===== 第二步：拉取合约代码 =====")
    cmd_fetch_codes(args)

    print("\n[cli] ===== 第三步：拉取ETF现价 =====")
    cmd_fetch_underlying(args)

    print("\n[cli] ===== 第四步：拉取期权价格 =====")
    cmd_fetch_prices(args)

    print("\n[cli] ===== 全部完成 =====")
    _print_stats()


def cmd_update(args):
    """增量更新（只拉取最新数据）"""
    print("[cli] ===== 增量更新 =====")
    cmd_fetch_codes(args)
    # 增量模式：只拉最近30天
    import datetime
    today = datetime.date.today()
    start = (today - datetime.timedelta(days=30)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")
    from fetcher.underlying import fetch_underlying_prices
    from fetcher.prices import fetch_all_option_prices
    fetch_underlying_prices(start_date=start, end_date=end)
    fetch_all_option_prices()
    print("\n[cli] ===== 增量更新完成 =====")
    _print_stats()


def cmd_stats(args):
    """查看数据统计"""
    _print_stats()


def _print_stats():
    """输出各表数据统计"""
    from core.database import get_connection
    conn = get_connection(DB_PATH)
    codes = conn.execute("SELECT COUNT(*) FROM option_codes").fetchone()[0]
    call_count = conn.execute(
        "SELECT COUNT(*) FROM option_codes WHERE call_put='C'"
    ).fetchone()[0]
    put_count = conn.execute(
        "SELECT COUNT(*) FROM option_codes WHERE call_put='P'"
    ).fetchone()[0]
    prices = conn.execute("SELECT COUNT(*) FROM option_prices").fetchone()[0]
    prices_dates = conn.execute(
        "SELECT COUNT(DISTINCT trade_date) FROM option_prices"
    ).fetchone()[0]
    underlying = conn.execute("SELECT COUNT(*) FROM underlying_prices").fetchone()[0]
    conn.close()

    print(f"""
    ╔══════════════════════════╗
    ║     数据库统计           ║
    ╠══════════════════════════╣
    ║  合约代码: {codes:>6} 条       ║
    ║    - 看涨(C): {call_count:>4} 条      ║
    ║    - 看跌(P): {put_count:>4} 条      ║
    ║  期权价格: {prices:>6} 条       ║
    ║    - 交易日: {prices_dates:>5} 天      ║
    ║  ETF现价: {underlying:>7} 条       ║
    ╚══════════════════════════╝
    """)


def main():
    parser = argparse.ArgumentParser(
        description="50etf — 科创板50ETF期权价格比值分析系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m app.cli init                 初始化数据库
  python -m app.cli fetch-codes          拉取期权合约代码
  python -m app.cli fetch-underlying     拉取ETF现价
  python -m app.cli fetch-prices         拉取期权日线
  python -m app.cli fetch-all            一键全量拉取
  python -m app.cli update               增量更新
  python -m app.cli stats                查看统计
        """,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # init
    subparsers.add_parser("init", help="初始化数据库")

    # fetch-codes
    subparsers.add_parser("fetch-codes", help="拉取期权合约代码 (SSE+Sina)")

    # fetch-underlying
    p_ul = subparsers.add_parser("fetch-underlying", help="拉取标的ETF日线 (腾讯)")
    p_ul.add_argument("--start", help="起始日期 YYYYMMDD")
    p_ul.add_argument("--end", help="截止日期 YYYYMMDD")

    # fetch-prices
    subparsers.add_parser("fetch-prices", help="拉取期权每日价格 (新浪)")

    # fetch-all
    p_all = subparsers.add_parser("fetch-all", help="一键全量拉取")
    p_all.add_argument("--start", default="20250101", help="起始日期 YYYYMMDD")
    p_all.add_argument("--end", default="20251231", help="截止日期 YYYYMMDD")

    # update
    subparsers.add_parser("update", help="增量更新（最近30天）")

    # rebuild-calendar
    subparsers.add_parser("rebuild-calendar", help="重建交易日历表")

    # stats
    subparsers.add_parser("stats", help="查看数据统计")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return

    commands = {
        "init": cmd_init,
        "rebuild-calendar": cmd_rebuild_calendar,
        "fetch-codes": cmd_fetch_codes,
        "fetch-underlying": cmd_fetch_underlying,
        "fetch-prices": cmd_fetch_prices,
        "fetch-all": cmd_fetch_all,
        "update": cmd_update,
        "stats": cmd_stats,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
