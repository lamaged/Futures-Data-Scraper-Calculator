"""core/config.py — 项目全局路径常量"""

import os
import sys


def _get_base_dir():
    """项目根目录：开发环境 = .py 所在目录，打包后 = exe 所在目录"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE_DIR = _get_base_dir()
DATA_DIR = os.path.join(BASE_DIR, "Data")
DB_PATH = os.path.join(DATA_DIR, "50etf.db")

# 确保必要目录存在
os.makedirs(DATA_DIR, exist_ok=True)

# 请求间隔（秒），避免被限流
FETCH_DELAY = 0.5

# 分批处理大小
BATCH_SIZE = 50

# 科创板50ETF 期权标的（两个）
# 588000 — 华夏科创50ETF（规模最大，流动性最好）
# 588080 — 易方达科创50ETF
UNDERLYING_CONFIG = {
    "588000": {
        "name": "华夏科创50ETF",
        "sina_cate": "科创50",       # Sina getStockName 的 cate 参数
        "tx_symbol": "sh588000",      # 腾讯数据源格式
    },
    "588080": {
        "name": "易方达科创50ETF",
        "sina_cate": "科创板50",
        "tx_symbol": "sh588080",
    },
}

# 默认标的列表
UNDERLYING_CODES = list(UNDERLYING_CONFIG.keys())
