# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# 50etf — 科创板50ETF期权价格比值分析系统

获取科创板50ETF期权全年合约代码和每日价格，计算平值/虚值期权价格比值关系。

## 技术栈

Python 3 + SQLite + AKShare（金融数据接口）

## 数据源

| 数据源 | 用途 | 权限 |
|--------|------|------|
| SSE 上交所 (`yunhq.sse.com.cn`) | 期权合约代码+行权价（HTTP） | 开放 |
| Sina 新浪 (`hq.sinajs.cn`) | 期权合约内部ID+日线OHLCV | 开放 |
| 腾讯财经 (`stock_zh_a_hist_tx`) | 标的ETF日线 | 开放 |
| EastMoney (`push2his.eastmoney.com`) | ❌ 不可用（网络阻断） | — |

## 模块架构

```
                         ┌───────────┐
                         │   app/    │  CLI 入口 + 流程编排
                         │  cli.py   │
                         └─────┬─────┘
              ┌──────────┬─────┴─────┬──────────┐
              ▼          ▼           ▼          ▼
        ┌──────────┐ ┌──────────┐ ┌──────┐ ┌──────────┐
        │  fetcher/ │ │  fetcher/ │ │fetch-│ │calculat- │
        │ codes.py  │ │ prices.py │ │er/un-│ │or/ratios │
        │ SSE+Sina  │ │   Sina    │ │derly-│ │(Phase 2) │
        │           │ │           │ │ing.py│ │          │
        │           │ │           │ │腾讯  │ │          │
        └─────┬─────┘ └─────┬─────┘ └──┬───┘ └────┬─────┘
              │             │          │           │
              └─────────────┴──────────┴───────────┘
                              │
                        ┌─────┴─────┐
                        │   core/   │  数据库、配置、工具函数
                        └───────────┘
```

## 数据流

```
SSE yunhq ──→ fetcher/codes.py ──→ option_codes 表 (标准合约代码)
Sina hq   ──→ fetcher/codes.py ──→ option_codes.sina_id (内部ID)
               ↑ 按行权价排序位置匹配 ↑

Sina       ──→ fetcher/prices.py ──→ option_prices 表 (通过 sina_id)
腾讯       ──→ fetcher/underlying.py ──→ underlying_prices 表
                                          │
                   calculator/ratios.py ──→ ratio_results 表 (Phase 2)
```

## 模块清单

| 模块 | 文件 | 职责 | 数据源 |
|------|------|------|--------|
| **core** | `core/config.py` | 路径常量、ETF代码、请求间隔 | — |
| | `core/database.py` | `init_database()` 建表 + `get_connection()` 连接 | — |
| | `core/utils.py` | `safe_float/int`, `chunk_list` 分批工具 | — |
| **fetcher** | `fetcher/codes.py` | 合约代码清单 → option_codes | SSE + Sina |
| | `fetcher/underlying.py` | ETF日线 → underlying_prices | 腾讯 |
| | `fetcher/prices.py` | 期权日线 → option_prices | 新浪 |
| **calculator** | `calculator/ratios.py` | Phase 2：平值/虚值比值计算 | — |
| **app** | `app/cli.py` | 命令行入口，串联全流程 | — |

## 常用命令

```bash
# 安装依赖
pip install akshare

# 初始化数据库（建表）
python -m app.cli init

# 拉取期权合约代码（SSE+Sina，约30秒）
python -m app.cli fetch-codes

# 拉取标的ETF日线（腾讯源）
python -m app.cli fetch-underlying --start 20250101 --end 20251231

# 拉取期权每日价格（新浪源，158合约×0.5s≈80秒）
python -m app.cli fetch-prices

# 一键全量拉取
python -m app.cli fetch-all --start 20250101 --end 20251231

# 增量更新（最近30天）
python -m app.cli update

# 查看统计
python -m app.cli stats
```

各 fetcher 模块也可独立运行调试：
```bash
python fetcher/codes.py
python fetcher/underlying.py
python fetcher/prices.py
```

## 数据库

三张核心表：

### option_codes — 期权合约清单
| 字段 | 类型 | 说明 |
|------|------|------|
| option_code | TEXT PK | 标准17位代码（如 588000C2606M01300） |
| sina_id | TEXT | 新浪内部ID（用于日线查询） |
| underlying | TEXT | 标的ETF代码（588000） |
| call_put | TEXT | 'C' 看涨 / 'P' 看跌 |
| strike_price | REAL | 行权价 |
| expiry_month | TEXT | 到期月份 (YYYY-MM) |

### option_prices — 期权每日价格
option_code + trade_date 复合PK，OHLCV 字段

### underlying_prices — 标的ETF日线
trade_date PK，OHLCV 字段

所有写入使用 `INSERT OR IGNORE` 实现幂等。

## 关键业务规则

### 合约代码解析（17位上交所格式）

`588000C2606M01300` → 标的=588000, C/P=C, 到期=2026-06, 行权价=1.300

### SSE与新浪ID匹配

两个数据源都按行权价升序排列，按位置一一对应。SSE yunhq 提供标准代码，Sina hq.sinajs.cn 提供内部ID。
匹配条件：同一到期月份 + 同一C/P方向 + 相同排序位置。

### 平值(ATM)判定（Phase 2）
- 每个交易日用 `underlying_prices.close` 作为标的价格 S
- 同日存续合约中，对C/P分别找 |strike - S| 最小的合约

### 虚值(OTM)判定 — 按百分比（Phase 2）
- 看涨虚值：strike > S，取 strike ≈ S × (1 + pct) 的最近合约
- 看跌虚值：strike < S，取 strike ≈ S × (1 - pct) 的最近合约

### 比值 = price(ATM) / price(OTM)

## 网络环境

如果本机有代理软件（Clash/V2Ray），需要确保以下域名走 DIRECT 直连：
- `yunhq.sse.com.cn` — SSE 上交所行情
- `hq.sinajs.cn` — 新浪财经行情
- `stock.finance.sina.com.cn` — 新浪财经接口
- `web.ifzq.gtimg.cn` — 腾讯财经接口（AKShare stock_zh_a_hist_tx 底层）

## 项目边界

- 本项目仅处理科创板50ETF期权数据
- 不得修改 `d:\MyCode\FuturesTools_v2\` 等其他项目的任何文件和数据
