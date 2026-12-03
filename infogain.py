"""Độ lợi thông tin (information gain) và cập nhật Bayes cho chính sách hỏi.

Theo MedClarify (Wong et al., 2026): chọn câu hỏi có độ lợi thông tin kỳ vọng cao nhất,
IG(q) = H(D) - [P(có) H(D|có) + P(không) H(D|không)], cập nhật niềm tin bằng Bayes,
làm mượt bằng temperature scaling (T = 1.1).
"""
from __future__ import annotations

import math
import re
import unicodedata

EPS = 1e-9


def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFC", (s or "").strip().lower())
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize(d: dict) -> dict:
    tot = sum(max(v, 0.0) for v in d.values())
    if tot <= 0:
        n = len(d) or 1
        return {k: 1.0 / n for k in d}
    return {k: max(v, 0.0) / tot for k, v in d.items()}


def temperature(d: dict, T: float = 1.1) -> dict:
    return normalize({k: (v + EPS) ** (1.0 / T) for k, v in d.items()})


def entropy(d: dict) -> float:
    return -sum(p * math.log2(p) for p in d.values() if p > 0)


def bayes_update(prior: dict, p_yes: dict, answer: str) -> dict:
    """answer in {'co','khong','khong_ro'}; p_yes[d] = P(trả lời 'có' | bệnh d)."""
    if answer not in ("co", "khong"):
        return dict(prior)
    post = {}
    for d, p in prior.items():
        py = min(max(p_yes.get(d, 0.5), 0.02), 0.98)
        post[d] = p * (py if answer == "co" else 1.0 - py)
    return normalize(post)


def info_gain(belief: dict, p_yes: dict) -> float:
    p_y = sum(belief[d] * min(max(p_yes.get(d, 0.5), 0.02), 0.98) for d in belief)
    p_n = 1.0 - p_y
    h_y = entropy(bayes_update(belief, p_yes, "co"))
    h_n = entropy(bayes_update(belief, p_yes, "khong"))
    return entropy(belief) - (p_y * h_y + p_n * h_n)


def merge_beliefs(bayes_post: dict, llm_dist: dict, alpha: float = 0.5) -> dict:
    """Kết hợp hậu nghiệm Bayes (từ lượt trước) với phân phối LLM mới đề xuất.
    Ghép tên bệnh theo dạng chuẩn hóa; bệnh mới chỉ có phần của LLM."""
    if not bayes_post:
        return normalize(llm_dist)
    bmap = {norm_name(k): v for k, v in bayes_post.items()}
    out = {}
    for d, q in llm_dist.items():
        b = bmap.get(norm_name(d), 0.0)
        out[d] = alpha * b + (1 - alpha) * q
    return normalize(out)


def should_stop(belief: dict, turn: int, max_turns: int, p_stop: float, gap_stop: float,
                best_ig: float | None = None, min_ig: float = 0.01, min_turns: int = 1):
    """Trả về (stop: bool, reason: str)."""
    ps = sorted(belief.values(), reverse=True) + [0.0, 0.0]
    if turn >= max_turns:
        return True, "max_turns"
    if turn >= min_turns and ps[0] >= p_stop:
        return True, "confident"
    if turn >= min_turns and ps[0] - ps[1] >= gap_stop:
        return True, "gap"
    if best_ig is not None and turn >= min_turns and best_ig < min_ig:
        return True, "no_info_gain"
    return False, ""
