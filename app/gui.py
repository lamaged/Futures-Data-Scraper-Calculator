"""app/gui.py — 期权比值分析 GUI

tkinter + matplotlib 实现。
x轴：交易日历序号（等距排列），标签为实际日期。
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tkinter as tk
from tkinter import ttk
import datetime

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Rectangle
import pandas as pd

# 中文字体
for _font_name in ["Microsoft YaHei", "SimHei", "SimSun", "Arial Unicode MS"]:
    try:
        fm.findfont(_font_name, fallback_to_default=False)
        plt.rcParams["font.family"] = _font_name
        break
    except Exception:
        continue
plt.rcParams["axes.unicode_minus"] = False

from core.config import DB_PATH
from core.database import get_connection


# ============================================================
#  交易日历
# ============================================================

def get_trading_calendar():
    """从 trading_calendar 表获取交易日历：[(seq_id, date_str), ...]"""
    conn = get_connection(DB_PATH)
    rows = conn.execute(
        "SELECT seq_id, trade_date FROM trading_calendar ORDER BY seq_id"
    ).fetchall()
    conn.close()
    return [(r["seq_id"], r["trade_date"]) for r in rows]


def get_calendar_for_month(year: int, month: int):
    """获取指定月份的交易日历范围 (min_seq, max_seq, dates_in_month)"""
    cal = get_trading_calendar()
    dates = [(seq, d) for seq, d in cal
             if d.startswith(f"{year}-{month:02d}")]
    if not dates:
        return None, None, []
    return dates[0][0], dates[-1][0], dates


# ============================================================
#  数据库查询
# ============================================================

def get_underlyings():
    conn = get_connection(DB_PATH)
    rows = conn.execute(
        "SELECT DISTINCT underlying FROM option_codes ORDER BY underlying"
    ).fetchall()
    conn.close()
    return [r["underlying"] for r in rows]


def get_expiry_months(underlying):
    conn = get_connection(DB_PATH)
    rows = conn.execute(
        "SELECT DISTINCT expiry_month FROM option_codes "
        "WHERE underlying=? ORDER BY expiry_month",
        (underlying,)
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        em = r["expiry_month"]
        y, m = em.split("-")
        label = f"{int(m)}月 ({y}年)"
        result.append((em, label))
    return result


def get_contracts(underlying, expiry_month):
    conn = get_connection(DB_PATH)
    rows = conn.execute(
        "SELECT option_code, call_put, strike_price "
        "FROM option_codes "
        "WHERE underlying=? AND expiry_month=? "
        "ORDER BY call_put, strike_price",
        (underlying, expiry_month)
    ).fetchall()
    conn.close()
    return rows


def get_underlying_data(underlying, start_date=None, end_date=None):
    conn = get_connection(DB_PATH)
    if start_date and end_date:
        rows = conn.execute(
            "SELECT trade_date, open, high, low, close FROM underlying_prices "
            "WHERE underlying=? AND trade_date BETWEEN ? AND ? "
            "ORDER BY trade_date",
            (underlying, start_date, end_date)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT trade_date, open, high, low, close FROM underlying_prices "
            "WHERE underlying=? ORDER BY trade_date",
            (underlying,)
        ).fetchall()
    conn.close()
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["trade_date", "open", "high", "low", "close"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df.set_index("trade_date", inplace=True)
    return df


def get_option_data(option_code, start_date=None, end_date=None):
    conn = get_connection(DB_PATH)
    if start_date and end_date:
        rows = conn.execute(
            "SELECT trade_date, open, high, low, close FROM option_prices "
            "WHERE option_code=? AND trade_date BETWEEN ? AND ? "
            "ORDER BY trade_date",
            (option_code, start_date, end_date)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT trade_date, open, high, low, close FROM option_prices "
            "WHERE option_code=? ORDER BY trade_date",
            (option_code,)
        ).fetchall()
    conn.close()
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["trade_date", "open", "high", "low", "close"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df.set_index("trade_date", inplace=True)
    return df


# ============================================================
#  图表绘制 — 使用 seq_id 作 x 轴，等距排列
# ============================================================

def _build_seq_map(cal):
    """构建 {date_str: seq_id} 映射"""
    return {d: s for s, d in cal}


def _seq_labels(cal_subset):
    """从日历子集提取 x 轴刻度 (seq_id, label)"""
    return [s for s, d in cal_subset], [d[-5:] for s, d in cal_subset]  # MM-DD 标签


def draw_candlestick(ax, df, seq_map, cal_subset, title, show_xlabel=True):
    """
    在 ax 上绘制蜡烛图。

    x 轴使用 seq_id（等距），标签为日期。
    df 的 index 是日期，通过 seq_map 映射到 seq_id。
    """
    ax.clear()

    if df is None or len(df) == 0:
        ax.set_title(title, fontsize=9)
        ax.text(0.5, 0.5, "无数据", transform=ax.transAxes,
                ha="center", va="center", color="gray")
        return

    body_w = 0.6
    n = len(df)

    for i in range(n):
        d = df.index[i]
        date_str = d.strftime("%Y-%m-%d")
        seq = seq_map.get(date_str)
        if seq is None:
            continue

        o, h, l, c = (float(df.iloc[i]["open"]), float(df.iloc[i]["high"]),
                       float(df.iloc[i]["low"]), float(df.iloc[i]["close"]))

        color = "#ff3333" if c >= o else "#33aa33"

        # 影线
        ax.plot([seq, seq], [l, h], color="black", linewidth=0.5)
        # 实体
        if abs(c - o) < 1e-9:
            ax.plot([seq - body_w / 2, seq + body_w / 2],
                    [c, c], color=color, linewidth=1)
        else:
            bottom = min(o, c)
            height = abs(c - o)
            rect = Rectangle((seq - body_w / 2, bottom),
                             body_w, height,
                             facecolor=color, edgecolor="black", linewidth=0.3)
            ax.add_patch(rect)

    ax.set_title(title, fontsize=9)

    # x轴刻度
    if cal_subset:
        ticks, labels = _seq_labels(cal_subset)
        # 标签降级：超过40天每2天、超过80天每3天
        step = 1
        if len(ticks) > 80:
            step = 3
        elif len(ticks) > 40:
            step = 2
        ax.set_xticks(ticks[::step])
        ax.set_xticklabels(labels[::step], rotation=45, fontsize=6)

    ax.set_xlim(cal_subset[0][0] - 0.8, cal_subset[-1][0] + 0.8) if cal_subset else None

    if show_xlabel:
        ax.set_xlabel("交易日", fontsize=8)
    else:
        ax.set_xticklabels([])

    ax.grid(True, alpha=0.3)


def draw_ratio(ax, df_num, df_den, seq_map, cal_subset, title, show_xlabel=True):
    """绘制比值折线图。x轴 seq_id，price = (high+low)/2"""
    ax.clear()

    if df_num is None or df_den is None or len(df_num) == 0 or len(df_den) == 0:
        ax.set_title(title, fontsize=9)
        ax.text(0.5, 0.5, "无数据", transform=ax.transAxes,
                ha="center", va="center", color="gray")
        return

    num_price = (df_num["high"] + df_num["low"]) / 2
    den_price = (df_den["high"] + df_den["low"]) / 2
    common = num_price.index.intersection(den_price.index)

    if len(common) == 0:
        ax.set_title(title, fontsize=9)
        ax.text(0.5, 0.5, "无共同日期", transform=ax.transAxes,
                ha="center", va="center", color="gray")
        return

    ratio = num_price[common] / den_price[common]

    # 映射到 seq_id
    seqs, vals = [], []
    for d in common:
        date_str = d.strftime("%Y-%m-%d")
        s = seq_map.get(date_str)
        if s is not None:
            seqs.append(s)
            vals.append(ratio[d])

    if not seqs:
        ax.set_title(title, fontsize=9)
        ax.text(0.5, 0.5, "无数据", transform=ax.transAxes,
                ha="center", va="center", color="gray")
        return

    ax.plot(seqs, vals, color="#3366cc", linewidth=1, marker=".", markersize=2)
    ax.axhline(y=1.0, color="gray", linestyle="--", linewidth=0.5, alpha=0.5)

    ax.set_title(title, fontsize=9)
    ax.set_ylabel("比值", fontsize=8)

    if cal_subset:
        ticks, labels = _seq_labels(cal_subset)
        step = 1
        if len(ticks) > 80:
            step = 3
        elif len(ticks) > 40:
            step = 2
        ax.set_xticks(ticks[::step])
        ax.set_xticklabels(labels[::step], rotation=45, fontsize=6)

    ax.set_xlim(cal_subset[0][0] - 0.8, cal_subset[-1][0] + 0.8) if cal_subset else None

    if show_xlabel:
        ax.set_xlabel("交易日", fontsize=8)
    else:
        ax.set_xticklabels([])

    ax.grid(True, alpha=0.3)

    if vals:
        ax.annotate(f"{vals[-1]:.4f}", xy=(seqs[-1], vals[-1]),
                     fontsize=8, color="#3366cc",
                     xytext=(5, 5), textcoords="offset points")


# ============================================================
#  GUI 主窗口
# ============================================================

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("50ETF 期权比值分析")
        self.root.geometry("1280x900")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # 当前选中值
        self.current_underlying = tk.StringVar()
        self.current_expiry = tk.StringVar()       # 内部: YYYY-MM
        self.current_den_code = tk.StringVar()
        self.current_num_code = tk.StringVar()
        self.current_time_year = tk.StringVar()
        self.current_time_month = tk.StringVar()
        self.time_mode = tk.StringVar(value="all")

        self._expiry_months = {}

        # 交易日历缓存
        self._calendar = []            # [(seq_id, date_str), ...]
        self._seq_map = {}             # {date_str: seq_id}

        self._build_ui()
        self._init_data()

    def _on_close(self):
        plt.close("all")
        self.root.quit()
        self.root.destroy()

    # ----- 界面 -----

    def _build_ui(self):
        left = ttk.Frame(self.root, width=300)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=5)
        left.pack_propagate(False)

        right = ttk.Frame(self.root)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        self._build_left_panel(left)
        self._build_right_panel(right)

    def _build_left_panel(self, parent):
        # 标的
        ttk.Label(parent, text="标的合约:", font=("", 10, "bold")).pack(
            anchor=tk.W, pady=(10, 2))
        self.cb_underlying = ttk.Combobox(
            parent, textvariable=self.current_underlying,
            state="readonly", width=30)
        self.cb_underlying.pack(fill=tk.X)
        self.cb_underlying.bind("<<ComboboxSelected>>", self._on_underlying_change)

        # 到期月
        ttk.Label(parent, text="合约到期月份:", font=("", 10, "bold")).pack(
            anchor=tk.W, pady=(10, 2))
        self.cb_expiry = ttk.Combobox(
            parent, textvariable=self.current_expiry,
            state="readonly", width=30)
        self.cb_expiry.pack(fill=tk.X)
        self.cb_expiry.bind("<<ComboboxSelected>>", self._on_expiry_change)

        # 除数
        ttk.Label(parent, text="除数（分母合约）:", font=("", 10, "bold")).pack(
            anchor=tk.W, pady=(10, 2))
        self.cb_den = ttk.Combobox(
            parent, textvariable=self.current_den_code,
            state="readonly", width=30)
        self.cb_den.pack(fill=tk.X)
        self.cb_den.bind("<<ComboboxSelected>>", self._on_contract_change)
        self.lbl_den_info = ttk.Label(parent, text="", foreground="gray")
        self.lbl_den_info.pack(anchor=tk.W)

        # 被除数
        ttk.Label(parent, text="被除数（分子合约）:", font=("", 10, "bold")).pack(
            anchor=tk.W, pady=(10, 2))
        self.cb_num = ttk.Combobox(
            parent, textvariable=self.current_num_code,
            state="readonly", width=30)
        self.cb_num.pack(fill=tk.X)
        self.cb_num.bind("<<ComboboxSelected>>", self._on_contract_change)
        self.lbl_num_info = ttk.Label(parent, text="", foreground="gray")
        self.lbl_num_info.pack(anchor=tk.W)

        # 时间
        ttk.Label(parent, text="时间范围:", font=("", 10, "bold")).pack(
            anchor=tk.W, pady=(15, 2))

        time_frame = ttk.Frame(parent)
        time_frame.pack(fill=tk.X)

        self.btn_all = ttk.Button(time_frame, text="▶ 全部",
                                  command=lambda: self._set_time_mode("all"))
        self.btn_all.pack(side=tk.LEFT, padx=(0, 3))

        self.btn_month = ttk.Button(time_frame, text="  月",
                                    command=lambda: self._set_time_mode("month"))
        self.btn_month.pack(side=tk.LEFT, padx=(0, 3))

        self.cb_year = ttk.Combobox(
            time_frame, textvariable=self.current_time_year,
            state="readonly", width=6)
        self.cb_year.pack(side=tk.LEFT, padx=(0, 3))

        self.cb_month = ttk.Combobox(
            time_frame, textvariable=self.current_time_month,
            state="readonly", width=4)
        self.cb_month.pack(side=tk.LEFT)

        self.cb_year.bind("<<ComboboxSelected>>", self._on_time_change)
        self.cb_month.bind("<<ComboboxSelected>>", self._on_time_change)

        # 统计
        self.lbl_stats = ttk.Label(
            parent, text="", foreground="gray", font=("", 8))
        self.lbl_stats.pack(anchor=tk.W, pady=(15, 0))

    def _build_right_panel(self, parent):
        self.fig, (self.ax1, self.ax2, self.ax3, self.ax4) = plt.subplots(
            4, 1, figsize=(12, 8), dpi=100,
            gridspec_kw={"hspace": 0.35, "top": 0.97, "bottom": 0.04,
                         "left": 0.08, "right": 0.98})

        self.canvas = FigureCanvasTkAgg(self.fig, master=parent)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    # ----- 初始化 -----

    def _load_calendar(self):
        self._calendar = get_trading_calendar()
        self._seq_map = {d: s for s, d in self._calendar}

    def _init_data(self):
        self._load_calendar()

        underlyings = get_underlyings()
        self.cb_underlying["values"] = underlyings
        if underlyings:
            self.current_underlying.set(underlyings[0])
            self._populate_expiry_months()
            self._on_underlying_change()

        # 年份
        years = sorted(set(d[:4] for _, d in self._calendar)) if self._calendar else ["2026"]
        self.cb_year["values"] = years
        if years:
            self.current_time_year.set(years[-1])

        # 月份
        self.cb_month["values"] = [f"{i:02d}" for i in range(1, 13)]

        self._update_time_button_style()

        # 启动后台自动更新数据
        self._updating = False
        self._auto_update()

    def _auto_update(self):
        """后台增量更新数据（合约代码+ETF+期权日线），完成后刷新界面"""
        import threading

        if self._updating:
            return
        self._updating = True

        def _run():
            try:
                self.root.after(0, lambda: self.lbl_stats.config(text="正在更新数据..."))

                # 1. 更新合约代码
                from fetcher.codes import fetch_option_codes
                fetch_option_codes()

                # 2. 更新ETF现价（最近30天）
                import datetime
                today = datetime.date.today()
                start = (today - datetime.timedelta(days=30)).strftime("%Y%m%d")
                end = today.strftime("%Y%m%d")
                from fetcher.underlying import fetch_underlying_prices
                fetch_underlying_prices(start_date=start, end_date=end)

                # 3. 更新期权日线（全部合约，幂等增量）
                from fetcher.prices import fetch_all_option_prices
                fetch_all_option_prices()

                # 4. 重建交易日历
                from core.database import rebuild_trading_calendar
                rebuild_trading_calendar(DB_PATH)

                # 5. 回到主线程刷新界面
                self.root.after(0, self._on_update_done)

            except Exception as e:
                self.root.after(0, lambda: self.lbl_stats.config(
                    text=f"更新失败: {e}"))
                self._updating = False

        threading.Thread(target=_run, daemon=True).start()

    def _on_update_done(self):
        """数据更新完成后刷新日历和图表（不重置用户选择）"""
        self._updating = False
        self._load_calendar()
        # 刷新到期月列表（可能有新月份）
        self._populate_expiry_months()
        # 刷新年份列表
        years = sorted(set(d[:4] for _, d in self._calendar))
        self.cb_year["values"] = years
        self.lbl_stats.config(text="数据更新完成")
        self.refresh_charts()

    def _populate_expiry_months(self):
        underlying = self.current_underlying.get()
        if not underlying:
            return
        months = get_expiry_months(underlying)
        self._expiry_months[underlying] = months
        self.cb_expiry["values"] = [m[1] for m in months]

    # ----- 事件 -----

    def _on_underlying_change(self, event=None):
        underlying = self.current_underlying.get()
        if not underlying:
            return
        self._populate_expiry_months()
        months = self._expiry_months.get(underlying, [])
        if months:
            self.current_expiry.set(months[0][1])
            self._on_expiry_change()
        else:
            self.current_expiry.set("")
            self.cb_den["values"] = []
            self.cb_num["values"] = []

    def _get_selected_expiry_ym(self):
        label = self.current_expiry.get()
        underlying = self.current_underlying.get()
        for em, lbl in self._expiry_months.get(underlying, []):
            if lbl == label:
                return em
        return None

    def _on_expiry_change(self, event=None):
        underlying = self.current_underlying.get()
        expiry = self._get_selected_expiry_ym()
        if not underlying or not expiry:
            return

        contracts = get_contracts(underlying, expiry)
        display = [f"{r['call_put']}  K={r['strike_price']:.3f}" for r in contracts]
        codes = [r["option_code"] for r in contracts]
        combined = [f"{d}  |  {c}" for d, c in zip(display, codes)]

        self.cb_den["values"] = combined
        self.cb_num["values"] = combined

        if combined:
            self.current_den_code.set(combined[0])
            self.current_num_code.set(combined[-1] if len(combined) > 1 else combined[0])
            self._on_contract_change()
        else:
            self.current_den_code.set("")
            self.current_num_code.set("")

    def _on_contract_change(self, event=None):
        den_full = self.current_den_code.get()
        num_full = self.current_num_code.get()
        if den_full:
            self.lbl_den_info.config(text=f"  → {den_full.split('|')[-1].strip()}")
        if num_full:
            self.lbl_num_info.config(text=f"  → {num_full.split('|')[-1].strip()}")
        self.refresh_charts()

    def _on_time_change(self, event=None):
        if self.time_mode.get() == "month":
            self.refresh_charts()

    def _set_time_mode(self, mode):
        self.time_mode.set(mode)
        self._update_time_button_style()
        self.refresh_charts()

    def _update_time_button_style(self):
        if self.time_mode.get() == "all":
            self.btn_all.configure(text="▶ 全部")
            self.btn_month.configure(text="  月")
        else:
            self.btn_all.configure(text="  全部")
            self.btn_month.configure(text="▶ 月")

    # ----- 日期范围 → 日历子集 -----

    def _get_cal_subset(self):
        """
        返回当前时间模式下的日历子集 [(seq_id, date_str), ...]。
        「全部」: 完整日历
        「月」:  指定日历月内的交易日
        """
        self._load_calendar()
        mode = self.time_mode.get()
        if mode == "all":
            return self._calendar

        year = self.current_time_year.get()
        month = self.current_time_month.get()
        if not year or not month:
            return self._calendar

        y, m = int(year), int(month)
        prefix = f"{y}-{m:02d}"
        return [(s, d) for s, d in self._calendar if d.startswith(prefix)]

    # ----- 刷新图表 -----

    def refresh_charts(self):
        den_full = self.current_den_code.get()
        num_full = self.current_num_code.get()
        underlying = self.current_underlying.get()

        if not den_full or not num_full or not underlying:
            for ax in [self.ax1, self.ax2, self.ax3, self.ax4]:
                ax.clear()
                ax.set_title("请选择合约")
            self.canvas.draw()
            return

        den_code = den_full.split("|")[-1].strip()
        num_code = num_full.split("|")[-1].strip()

        # 日历子集
        cal_subset = self._get_cal_subset()
        if not cal_subset:
            for ax in [self.ax1, self.ax2, self.ax3, self.ax4]:
                ax.clear()
                ax.set_title("该月份无交易日")
            self.canvas.draw()
            self.lbl_stats.config(text="该月份无交易日")
            return

        # 日期范围
        start_date = cal_subset[0][1]
        end_date = cal_subset[-1][1]

        # 数据
        df_ul = get_underlying_data(underlying, start_date, end_date)
        df_den = get_option_data(den_code, start_date, end_date)
        df_num = get_option_data(num_code, start_date, end_date)


        den_display = den_full.split("|")[0].strip() if "|" in den_full else den_code
        num_display = num_full.split("|")[0].strip() if "|" in num_full else num_code

        draw_candlestick(self.ax1, df_ul, self._seq_map, cal_subset,
                         f"标的ETF ({underlying})", show_xlabel=False)
        draw_candlestick(self.ax2, df_den, self._seq_map, cal_subset,
                         f"除数: {den_display}", show_xlabel=False)
        draw_candlestick(self.ax3, df_num, self._seq_map, cal_subset,
                         f"被除数: {num_display}", show_xlabel=False)
        draw_ratio(self.ax4, df_num, df_den, self._seq_map, cal_subset,
                   f"比值: 被除数/除数", show_xlabel=True)

        self.canvas.draw()
        self._update_stats(df_num, df_den)

    def _update_stats(self, df_num, df_den):
        if df_num is None or df_den is None or len(df_num) == 0 or len(df_den) == 0:
            self.lbl_stats.config(text="")
            return
        num_price = (df_num["high"] + df_num["low"]) / 2
        den_price = (df_den["high"] + df_den["low"]) / 2
        common = num_price.index.intersection(den_price.index)
        if len(common) == 0:
            self.lbl_stats.config(text="无共同交易日")
            return
        ratio = num_price[common] / den_price[common]
        self.lbl_stats.config(
            text=f"比值统计 ({len(common)}天):\n"
                 f"  最高: {ratio.max():.4f}\n"
                 f"  最低: {ratio.min():.4f}\n"
                 f"  最新: {ratio.values[-1]:.4f}\n"
                 f"  均值: {ratio.mean():.4f}"
        )


def main():
    root = tk.Tk()
    app = App(root)
    try:
        root.mainloop()
    finally:
        plt.close("all")


if __name__ == "__main__":
    main()
