"""Tính chỉ số và vẽ biểu đồ từ results/records.jsonl."""
from __future__ import annotations

import json
import math
import os
from collections import defaultdict

import pandas as pd

ORDER = ["B0", "B1", "B2", "Upper"]
LABEL = {"B0": "B0 · Một lần (thiếu tin)", "B1": "B1 · Đa lượt naïve", "B2": "B2 · Đa lượt + IG", "Upper": "Upper · Đủ thông tin"}
# Bảng màu phân loại (thứ tự cố định, đã kiểm tra khả năng phân biệt cho người mù màu)
COLORS = {"B0": "#2a78d6", "B1": "#eb6834", "B2": "#1baf7a", "Upper": "#eda100"}
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

RESP = {"Cúm", "Viêm họng", "Viêm amidan cấp", "Viêm xoang", "Viêm mũi dị ứng", "Viêm thanh quản", "Viêm phế quản",
        "Viêm phổi", "Hen phế quản", "Phổi tắc nghẽn mạn tính", "Lao phổi", "Tràn khí màng phổi", "Ho gà"}


def load(path: str) -> pd.DataFrame:
    rows = {}
    for line in open(path, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("error"):
            continue
        rows[(r["case_id"], r["config"], r["seed"])] = r     # bản ghi mới nhất thắng
    df = pd.DataFrame(rows.values())
    if df.empty:
        return df
    df["top1"] = (df["rank"] == 1).astype(int)
    df["top3"] = df["rank"].between(1, 3).astype(int)
    df["top5"] = df["rank"].between(1, 5).astype(int)
    df["rr"] = df["rank"].apply(lambda r: 1.0 / r if r else 0.0)
    df["group"] = df["disease"].apply(lambda d: "Hô hấp" if d in RESP else "Tiêu hóa")
    return df


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def summary(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for cfg in [c for c in ORDER if c in set(df["config"])]:
        d = df[df["config"] == cfg]
        n = len(d)
        lo, hi = wilson(int(d["top1"].sum()), n)
        row = {"Cấu hình": cfg, "Số lượt": n,
               "Top-1 (%)": 100 * d["top1"].mean(), "Top-1 KTC95%": f"{100*lo:.0f}–{100*hi:.0f}",
               "Top-3 (%)": 100 * d["top3"].mean(), "Top-5 (%)": 100 * d["top5"].mean(), "MRR": d["rr"].mean(),
               "Số câu hỏi TB": d["n_questions"].mean(), "Thu thập thông tin (%)": 100 * d["info_recall"].mean(),
               "Thời gian TB (s)": d["seconds"].mean()}
        if d["seed"].nunique() > 1:
            row["Top-1 SD giữa seed"] = 100 * d.groupby("seed")["top1"].mean().std()
        out.append(row)
    return pd.DataFrame(out).round(2)


def by_group(df: pd.DataFrame) -> pd.DataFrame:
    t = df.groupby(["group", "config"])[["top1", "top3"]].mean().mul(100).round(1).unstack("config")
    return t


def mcnemar(df: pd.DataFrame, a: str, b: str, metric: str = "top1") -> dict:
    """Kiểm định McNemar chính xác (2 phía) cho cặp cấu hình trên cùng các ca/seed."""
    x = df[df["config"] == a].set_index(["case_id", "seed"])[metric]
    y = df[df["config"] == b].set_index(["case_id", "seed"])[metric]
    j = pd.concat([x, y], axis=1, keys=[a, b]).dropna()
    b01 = int(((j[a] == 0) & (j[b] == 1)).sum())
    b10 = int(((j[a] == 1) & (j[b] == 0)).sum())
    n = b01 + b10
    if n == 0:
        p = 1.0
    else:
        k = min(b01, b10)
        p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)
    return {"cặp (A vs B)": f"{a} vs {b}", "n_cặp": len(j), "A sai→B đúng": b01, "A đúng→B sai": b10, "p_value (McNemar)": round(p, 4)}


def stop_reasons(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["config"].isin(["B1", "B2"])].groupby(["config", "stop_reason"]).size().unstack(fill_value=0)


def per_case(df: pd.DataFrame) -> pd.DataFrame:
    return df.pivot_table(index=["case_id", "disease"], columns="config", values="rank", aggfunc="first")


# ------------------------------------------------------------------ plots
def _style(ax):
    ax.set_facecolor(SURF)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_accuracy(df: pd.DataFrame, path: str):
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch  # noqa: F401
    cfgs = [c for c in ORDER if c in set(df["config"])]
    metrics = [("top1", "Top-1"), ("top3", "Top-3"), ("top5", "Top-5")]
    fig, ax = plt.subplots(figsize=(7.6, 4.2), dpi=200)
    fig.patch.set_facecolor(SURF)
    _style(ax)
    w = 0.8 / len(cfgs)
    for i, cfg in enumerate(cfgs):
        d = df[df["config"] == cfg]
        vals = [100 * d[m].mean() for m, _ in metrics]
        xs = [j + (i - (len(cfgs) - 1) / 2) * w for j in range(len(metrics))]
        bars = ax.bar(xs, vals, width=w - 0.03, color=COLORS[cfg], label=LABEL[cfg], edgecolor=SURF, linewidth=1.5)
        for x, v in zip(xs, vals):
            ax.text(x, v + 1.2, f"{v:.0f}", ha="center", va="bottom", fontsize=7.5, color=INK2)
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels([m for _, m in metrics], color=INK)
    ax.set_ylabel("Độ chính xác (%)", color=INK2, fontsize=9)
    ax.set_ylim(0, 105)
    ax.set_title("Độ chính xác chẩn đoán theo cấu hình", color=INK, fontsize=11, loc="left")
    ax.legend(frameon=False, fontsize=8, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.12), labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURF)
    plt.close(fig)


def plot_entropy(df: pd.DataFrame, path: str):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=200)
    fig.patch.set_facecolor(SURF)
    _style(ax)
    for cfg in ["B1", "B2"]:
        d = df[df["config"] == cfg]
        if d.empty:
            continue
        acc = defaultdict(list)
        for tr in d["entropy_trace"]:
            for t, e in enumerate(tr or []):
                acc[t].append(e)
        ts = sorted(t for t in acc if len(acc[t]) >= 3)
        ax.plot(ts, [sum(acc[t]) / len(acc[t]) for t in ts], color=COLORS[cfg], linewidth=2, marker="o", markersize=4,
                label=LABEL[cfg])
    ax.set_xlabel("Lượt hội thoại", color=INK2, fontsize=9)
    ax.set_ylabel("Entropy chẩn đoán (bit)", color=INK2, fontsize=9)
    ax.set_title("Entropy chẩn đoán trung bình qua các lượt", color=INK, fontsize=11, loc="left")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURF)
    plt.close(fig)


def plot_questions(df: pd.DataFrame, path: str):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=200)
    fig.patch.set_facecolor(SURF)
    _style(ax)
    cfgs = [c for c in ["B1", "B2"] if c in set(df["config"])]
    mx = int(df[df["config"].isin(cfgs)]["n_questions"].max() or 1)
    w = 0.8 / max(len(cfgs), 1)
    for i, cfg in enumerate(cfgs):
        cnt = df[df["config"] == cfg]["n_questions"].value_counts()
        xs = list(range(0, mx + 1))
        ax.bar([x + (i - (len(cfgs) - 1) / 2) * w for x in xs], [cnt.get(x, 0) for x in xs], width=w - 0.03,
               color=COLORS[cfg], label=LABEL[cfg], edgecolor=SURF, linewidth=1.2)
    ax.set_xlabel("Số câu hỏi trước khi kết luận", color=INK2, fontsize=9)
    ax.set_ylabel("Số hội thoại", color=INK2, fontsize=9)
    ax.set_title("Phân bố số câu hỏi", color=INK, fontsize=11, loc="left")
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURF)
    plt.close(fig)


def report(records_path: str = "results/records.jsonl", out_dir: str = "results") -> dict:
    df = load(records_path)
    if df.empty:
        print("Chưa có bản ghi hợp lệ.")
        return {}
    os.makedirs(out_dir, exist_ok=True)
    s = summary(df)
    s.to_csv(f"{out_dir}/summary.csv", index=False, encoding="utf-8-sig")
    g = by_group(df)
    g.to_csv(f"{out_dir}/by_group.csv", encoding="utf-8-sig")
    tests = [mcnemar(df, a, b) for a, b in [("B0", "B1"), ("B0", "B2"), ("B1", "B2")]
             if {a, b} <= set(df["config"])]
    pd.DataFrame(tests).to_csv(f"{out_dir}/mcnemar.csv", index=False, encoding="utf-8-sig")
    per_case(df).to_csv(f"{out_dir}/per_case_rank.csv", encoding="utf-8-sig")
    sr = stop_reasons(df)
    sr.to_csv(f"{out_dir}/stop_reasons.csv", encoding="utf-8-sig")
    plot_accuracy(df, f"{out_dir}/fig_accuracy.png")
    if {"B1", "B2"} & set(df["config"]):
        plot_entropy(df, f"{out_dir}/fig_entropy.png")
        plot_questions(df, f"{out_dir}/fig_questions.png")
    return {"summary": s, "by_group": g, "mcnemar": pd.DataFrame(tests), "stop_reasons": sr}
