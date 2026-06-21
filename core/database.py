"""core/database.py — 数据库建表 + 连接管理"""

import sqlite3


def init_database(db_path: str):
    """创建所有表（IF NOT EXISTS），开启 WAL 模式 + foreign_keys"""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    conn.executescript("""
        -- 期权合约清单
        CREATE TABLE IF NOT EXISTS option_codes (
            option_code     TEXT PRIMARY KEY,
            sina_id         TEXT,
            underlying      TEXT    NOT NULL,
            call_put        TEXT    NOT NULL CHECK(call_put IN ('C', 'P')),
            strike_price    REAL    NOT NULL,
            expiry_month    TEXT    NOT NULL,
            listed_date     TEXT,
            last_trade_date TEXT,
            created_at      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        -- 期权每日价格
        CREATE TABLE IF NOT EXISTS option_prices (
            option_code     TEXT    NOT NULL,
            trade_date      TEXT    NOT NULL,
            open            REAL,
            high            REAL,
            low             REAL,
            close           REAL,
            volume          INTEGER,
            open_interest   INTEGER,
            settlement      REAL,
            PRIMARY KEY (option_code, trade_date),
            FOREIGN KEY (option_code) REFERENCES option_codes(option_code)
        );

        -- 标的ETF每日价格
        CREATE TABLE IF NOT EXISTS underlying_prices (
            underlying      TEXT    NOT NULL,
            trade_date      TEXT    NOT NULL,
            close           REAL,
            open            REAL,
            high            REAL,
            low             REAL,
            volume          INTEGER,
            PRIMARY KEY (underlying, trade_date)
        );

        -- 交易日历（序号→日期，用于图表x轴等距排列）
        CREATE TABLE IF NOT EXISTS trading_calendar (
            seq_id          INTEGER PRIMARY KEY,
            trade_date      TEXT    NOT NULL UNIQUE
        );

        -- 索引
        CREATE INDEX IF NOT EXISTS idx_option_prices_date ON option_prices(trade_date);
        CREATE INDEX IF NOT EXISTS idx_option_codes_expiry ON option_codes(expiry_month);
        CREATE INDEX IF NOT EXISTS idx_option_codes_cp ON option_codes(call_put);
        CREATE INDEX IF NOT EXISTS idx_underlying_date ON underlying_prices(trade_date);
    """)

    conn.commit()

    # === 兼容旧表迁移 ===

    # 1. option_codes 缺少 sina_id 列
    try:
        conn.execute("ALTER TABLE option_codes ADD COLUMN sina_id TEXT")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    # 2. underlying_prices 旧表主键是 trade_date，需要重建
    try:
        # 检查是否有 underlying 列
        cols = [r[1] for r in conn.execute("PRAGMA table_info(underlying_prices)").fetchall()]
        if "underlying" not in cols:
            # 旧表结构 → 新表结构：备份→删旧表→建新表→恢复数据
            conn.execute("ALTER TABLE underlying_prices RENAME TO underlying_prices_old")
            conn.executescript("""
                CREATE TABLE underlying_prices (
                    underlying      TEXT    NOT NULL,
                    trade_date      TEXT    NOT NULL,
                    close           REAL,
                    open            REAL,
                    high            REAL,
                    low             REAL,
                    volume          INTEGER,
                    PRIMARY KEY (underlying, trade_date)
                );
            """)
            # 尝试恢复旧数据（默认标记为 588000）
            try:
                conn.execute("""
                    INSERT INTO underlying_prices
                        (underlying, trade_date, close, open, high, low, volume)
                    SELECT '588000', trade_date, close, open, high, low, volume
                    FROM underlying_prices_old
                """)
            except sqlite3.OperationalError:
                pass
            conn.execute("DROP TABLE underlying_prices_old")
            conn.commit()
    except sqlite3.OperationalError:
        pass

    # 3. 补充索引
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_option_codes_sina ON option_codes(sina_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_underlying_date ON underlying_prices(trade_date)")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    conn.close()


def rebuild_trading_calendar(db_path: str):
    """从 option_prices 最小日期开始，取 underlying_prices 的交易日，按升序分配 seq_id"""
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM trading_calendar")
    conn.execute("""
        INSERT INTO trading_calendar (trade_date)
        SELECT DISTINCT trade_date FROM underlying_prices
        WHERE trade_date >= (SELECT MIN(trade_date) FROM option_prices)
        ORDER BY trade_date
    """)
    # 重新分配 seq_id（从0开始）
    conn.execute("""
        UPDATE trading_calendar
        SET seq_id = (SELECT COUNT(*) FROM trading_calendar t2
                      WHERE t2.trade_date <= trading_calendar.trade_date) - 1
    """)
    conn.commit()
    count = conn.execute("SELECT COUNT(*) FROM trading_calendar").fetchone()[0]
    conn.close()
    return count


def get_connection(db_path: str) -> sqlite3.Connection:
    """获取数据库连接，配置 row_factory + WAL + foreign_keys"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn
