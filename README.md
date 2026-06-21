# 50etf — 科创板50ETF期权价格比值分析系统

获取科创板50ETF期权全年合约代码和每日价格，计算平值/虚值期权价格比值关系。

## 功能

- 📋 **合约代码拉取** — 从上交所 SSE + 新浪双源获取全年期权合约清单，按行权价匹配
- 📊 **标的价格拉取** — 从腾讯财经获取 588000（华夏）、588080（易方达）两只科创50ETF 日线
- 💹 **期权价格拉取** — 从新浪获取所有合约的日线 OHLCV 数据
- 🧮 **比值计算** (Phase 2) — 每日平值(ATM)与虚值(OTM)期权价格比值

## 技术栈

Python 3 + SQLite + [AKShare](https://github.com/akfamily/akshare)

## 数据源

| 数据源 | 用途 | 权限 |
|--------|------|------|
| [SSE 上交所](http://yunhq.sse.com.cn) | 期权合约代码 + 行权价 | 开放 |
| [新浪财经](https://hq.sinajs.cn) | 期权内部ID + 日线OHLCV | 开放 |
| [腾讯财经](https://web.ifzq.gtimg.cn) | 标的ETF日线 | 开放 |

## 快速开始

### 安装

```bash
git clone https://github.com/lamaged/Futures-Data-Scraper-Calculator.git
cd Futures-Data-Scraper-Calculator
pip install akshare
```

### 使用

```bash
# 初始化数据库（建表）
python -m app.cli init

# 拉取期权合约代码（SSE+Sina，约30秒）
python -m app.cli fetch-codes

# 拉取标的ETF日线
python -m app.cli fetch-underlying --start 20250101 --end 20251231

# 拉取期权每日价格（约80秒）
python -m app.cli fetch-prices

# 一键全量拉取
python -m app.cli fetch-all --start 20250101 --end 20251231

# 增量更新（最近30天）
python -m app.cli update

# 查看统计
python -m app.cli stats
```

各模块也可独立运行调试：

```bash
python fetcher/codes.py
python fetcher/underlying.py
python fetcher/prices.py
```

## 项目结构

```
50etf/
├── app/
│   ├── cli.py          # 命令行入口，串联全流程
│   └── gui.py          # tkinter GUI 界面
├── core/
│   ├── config.py       # 路径常量、ETF代码、请求间隔
│   ├── database.py     # 建表 + 连接管理 + 交易日历
│   └── utils.py        # safe_float/int、分批工具
├── fetcher/
│   ├── codes.py        # 合约代码 (SSE yunhq + Sina hq)
│   ├── prices.py       # 期权日线 (Sina → option_prices)
│   └── underlying.py   # ETF日线   (腾讯 → underlying_prices)
├── calculator/
│   └── ratios.py       # Phase 2: 平值/虚值比值计算
├── Data/               # 数据库目录 (gitignored)
│   └── 50etf.db
├── main.py             # 打包入口
├── 50etf.spec          # PyInstaller 打包配置
└── 50etf.ico           # 应用图标
```

## 数据流

```
SSE yunhq ──→ codes.py ──→ option_codes (标准合约代码)
Sina hq   ──→ codes.py ──→ option_codes.sina_id (内部ID)
              ↑ 按行权价排序位置匹配 ↑

Sina       ──→ prices.py ──→ option_prices (通过 sina_id)
腾讯       ──→ underlying.py ──→ underlying_prices
                                       │
                calculator/ratios.py ──→ ratio_results (Phase 2)
```

## 数据库

三张核心表：

| 表名 | 主键 | 说明 |
|------|------|------|
| `option_codes` | `option_code` | 期权合约清单（17位标准代码、行权价、到期月） |
| `option_prices` | `(option_code, trade_date)` | 期权每日 OHLCV |
| `underlying_prices` | `(underlying, trade_date)` | 标的ETF每日 OHLCV |

另有 `trading_calendar` 表（序号→日期映射，用于图表 x 轴等距排列）。

所有写入使用 `INSERT OR IGNORE` 实现幂等。

### 合约代码解析

17位上交所标准格式：`588000C2606M01300`

- `588000` — 标的ETF (6位)
- `C` — 看涨/看跌 (C/P)
- `2606` — 到期年月 YYMM
- `M` — 分隔符
- `01300` — 行权价 × 1000

## 网络环境

如果本机有代理软件（Clash/V2Ray），需要确保以下域名走 DIRECT 直连：

- `yunhq.sse.com.cn` — SSE 上交所行情
- `hq.sinajs.cn` — 新浪财经行情
- `stock.finance.sina.com.cn` — 新浪财经接口
- `web.ifzq.gtimg.cn` — 腾讯财经接口

## 标的ETF

| 代码 | 名称 | 说明 |
|------|------|------|
| 588000 | 华夏科创50ETF | 规模最大，流动性最好 |
| 588080 | 易方达科创50ETF | — |

## License

MIT
