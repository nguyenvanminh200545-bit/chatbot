"""Các cấu hình bác sĩ (chatbot):
- SingleShotDoctor : B0 (một lần, thông tin bị che) và Upper (một lần, đủ thông tin)
- NaiveDoctor      : B1 (LLM tự hỏi nhiều lượt, không chọn câu hỏi, không cập nhật Bayes)
- IGDoctor         : B2 (DST + chọn câu hỏi theo độ lợi thông tin + Bayes + điều kiện dừng); có thể bật lớp an toàn
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import prompts as P
from .agents import EMERGENCY_MSG, red_flags
from .infogain import (bayes_update, entropy, info_gain, merge_beliefs, normalize, should_stop, temperature)
from .llm import LLMClient


@dataclass
class DoctorParams:
    k: int = 5                 # số bệnh trong chẩn đoán phân biệt (MedClarify: top-5)
    n_questions: int = 5       # số câu hỏi ứng viên mỗi lượt (MedClarify: 4 phân biệt + 1 khám phá)
    max_turns: int = 10        # MedClarify: tối đa 10 lượt
    p_stop: float = 0.97       # MedClarify: P_max > 0.97
    gap_stop: float = 0.85     # MedClarify: top1 - top2 > 0.85
    alpha: float = 0.5         # trọng số hậu nghiệm Bayes khi trộn với phân phối LLM mới
    T: float = 1.1             # temperature scaling
    temperature: float = 0.3   # MedClarify: 0.3
    top_p: float = 0.9
    min_ig: float = 0.01
    safety: bool = False       # bật lớp an toàn (cờ đỏ) -> dùng trong app / cấu hình Full


def _dist(items, k) -> dict:
    out = {}
    for it in (items or [])[:k]:
        if not isinstance(it, dict):
            continue
        name = str(it.get("disease", "")).strip()
        if not name:
            continue
        try:
            p = float(it.get("prob", 0))
        except Exception:
            p = 0.0
        out[name] = out.get(name, 0.0) + max(p, 0.0)
    return normalize(out) if out else {}


def _ranked(d: dict) -> list[tuple[str, float]]:
    return sorted(d.items(), key=lambda x: -x[1])


# ====================================================================== B0 / Upper
class SingleShotDoctor:
    def __init__(self, llm: LLMClient, params: DoctorParams | None = None):
        self.llm, self.p = llm, params or DoctorParams()

    def diagnose(self, info: str, seed: int = 0, tag: str = "") -> dict:
        out = self.llm.chat_json([{"role": "user", "content": P.SINGLE_SHOT.format(info=info)}],
                                 temperature=self.p.temperature, top_p=self.p.top_p, seed=seed, tag=tag, max_tokens=500)
        return _dist(out.get("differential"), self.p.k)


# ====================================================================== B1
class NaiveDoctor:
    """Hỏi nhiều lượt, LLM tự quyết câu hỏi và tự quyết khi nào kết luận."""

    def __init__(self, llm: LLMClient, params: DoctorParams | None = None, seed: int = 0, tag: str = ""):
        self.llm, self.p, self.seed, self.tag = llm, params or DoctorParams(), seed, tag
        self.msgs = [{"role": "system", "content": P.NAIVE_SYSTEM}]
        self.turn = 0
        self.belief: dict = {}
        self.done, self.stop_reason = False, ""
        self.questions: list[str] = []

    def step(self, patient_msg: str) -> dict:
        self.msgs.append({"role": "user", "content": patient_msg})
        force = self.turn >= self.p.max_turns
        msgs = self.msgs + ([{"role": "user", "content": P.NAIVE_FORCE_FINAL}] if force else [])
        out = self.llm.chat_json(msgs, temperature=self.p.temperature, top_p=self.p.top_p, seed=self.seed,
                                 tag=f"naive:{self.tag}:{self.turn}", max_tokens=600)
        d = _dist(out.get("differential"), self.p.k)
        if d:
            self.belief = d
        q = str(out.get("question", "") or "").strip()
        action = str(out.get("action", "")).lower()
        if force or action.startswith("ket") or not q:
            self.done = True
            self.stop_reason = "max_turns" if force else "model_decided"
            reply = "Cảm ơn bạn, tôi đã có đủ thông tin để đưa ra gợi ý."
        else:
            self.turn += 1
            self.questions.append(q)
            reply = q
        self.msgs.append({"role": "assistant", "content": json.dumps(out, ensure_ascii=False)})
        return {"reply": reply, "done": self.done, "belief": self.belief}


# ====================================================================== B2 / Full
@dataclass
class TurnLog:
    turn: int
    belief: dict
    entropy: float
    question: str = ""
    ig: float = 0.0
    candidates: list = field(default_factory=list)
    answer: str | None = None
    flags: list = field(default_factory=list)


class IGDoctor:
    """Chính sách hỏi theo độ lợi thông tin (MedClarify) + theo dõi trạng thái hội thoại (DST)."""

    def __init__(self, llm: LLMClient, params: DoctorParams | None = None, seed: int = 0, tag: str = ""):
        self.llm, self.p, self.seed, self.tag = llm, params or DoctorParams(), seed, tag
        self.state: dict = {}
        self.belief: dict = {}
        self.asked: list[str] = []
        self.last_q: dict | None = None      # {"question", "p_yes": {disease: p}}
        self.turn = 0                         # số câu hỏi đã hỏi
        self.done, self.stop_reason = False, ""
        self.logs: list[TurnLog] = []
        self.flags: list[str] = []

    def _call(self, msg: str) -> dict:
        prompt = P.IG_TURN.format(
            k=self.p.k, nq=self.p.n_questions, nq_disc=max(self.p.n_questions - 1, 1),
            state=json.dumps(self.state, ensure_ascii=False) if self.state else "{} (chưa có)",
            belief=json.dumps({d: round(v, 3) for d, v in _ranked(self.belief)}, ensure_ascii=False) if self.belief else "chưa có",
            asked=json.dumps(self.asked, ensure_ascii=False) if self.asked else "chưa có",
            last_q=self.last_q["question"] if self.last_q else "không có (đây là tin nhắn đầu tiên)",
            msg=msg.replace('"', "'"))
        return self.llm.chat_json([{"role": "user", "content": prompt}], temperature=self.p.temperature,
                                  top_p=self.p.top_p, seed=self.seed, tag=f"ig:{self.tag}:{self.turn}", max_tokens=1500)

    def step(self, patient_msg: str) -> dict:
        # --- lớp an toàn chạy song song, ưu tiên hơn LLM
        new_flags = red_flags(patient_msg)
        for f in new_flags:
            if f not in self.flags:
                self.flags.append(f)

        out = self._call(patient_msg)
        if isinstance(out.get("state"), dict) and out["state"]:
            self.state = out["state"]
        ans = out.get("answer_to_last")
        ans = ans if ans in ("co", "khong", "khong_ro") else "khong_ro"

        # --- (1) cập nhật Bayes cho câu hỏi trước
        post = bayes_update(self.belief, self.last_q["p_yes"], ans) if (self.last_q and self.belief) else dict(self.belief)
        # --- (2) trộn với phân phối LLM mới + làm mượt
        llm_d = _dist(out.get("differential"), self.p.k)
        if llm_d:
            self.belief = temperature(merge_beliefs(post, llm_d, self.p.alpha), self.p.T)
        elif post:
            self.belief = post
        order = [d for d, _ in llm_d.items()] if llm_d else [d for d, _ in _ranked(self.belief)]

        # --- (3) chấm IG cho các câu hỏi ứng viên
        cands = []
        for q in out.get("questions", []) or []:
            if not isinstance(q, dict) or not str(q.get("question", "")).strip():
                continue
            text = str(q["question"]).strip()
            if text in self.asked:
                continue
            pv = q.get("p_yes", [])
            if isinstance(pv, dict):
                p_yes = {d: float(pv.get(d, 0.5)) for d in self.belief}
            else:
                p_yes = {}
                for i, d in enumerate(order):
                    try:
                        p_yes[d] = float(pv[i])
                    except Exception:
                        p_yes[d] = 0.5
                for d in self.belief:
                    p_yes.setdefault(d, 0.5)
            cands.append({"question": text, "type": q.get("type", ""), "p_yes": p_yes,
                          "ig": info_gain(self.belief, p_yes) if self.belief else 0.0})
        cands.sort(key=lambda c: -c["ig"])
        best = cands[0] if cands else None

        stop, reason = should_stop(self.belief, self.turn, self.p.max_turns, self.p.p_stop, self.p.gap_stop,
                                   best["ig"] if best else 0.0, self.p.min_ig)
        if not best and not stop:
            stop, reason = True, "no_question"

        log = TurnLog(turn=self.turn, belief=dict(self.belief), entropy=entropy(self.belief),
                      candidates=[{"q": c["question"], "ig": round(c["ig"], 4)} for c in cands],
                      answer=ans if self.last_q else None, flags=new_flags)
        if stop:
            self.done, self.stop_reason = True, reason
            self.last_q = None
            reply = "Cảm ơn bạn, tôi đã có đủ thông tin để đưa ra gợi ý."
        else:
            self.turn += 1
            self.asked.append(best["question"])
            self.last_q = {"question": best["question"], "p_yes": best["p_yes"]}
            log.question, log.ig = best["question"], best["ig"]
            reply = best["question"]
            if self.p.safety and new_flags:   # lớp an toàn: cảnh báo ngay khi phát hiện cờ đỏ mới, vẫn hỏi tiếp
                reply = EMERGENCY_MSG.format(flags=", ".join(new_flags)) + "\n\nĐể tôi hỏi thêm: " + reply
        self.logs.append(log)
        return {"reply": reply, "done": self.done, "belief": self.belief, "state": self.state,
                "ig": log.ig, "candidates": log.candidates, "flags": list(self.flags), "stop_reason": self.stop_reason}

    def summary(self) -> str:
        """Lời kết cho người dùng (chỉ dùng trong app, không tính vào thực nghiệm)."""
        txt = self.llm.chat([{"role": "user", "content": P.FINAL_SUMMARY.format(
            state=json.dumps(self.state, ensure_ascii=False),
            belief=json.dumps({d: round(v, 2) for d, v in _ranked(self.belief)}, ensure_ascii=False))}],
            temperature=0.3, max_tokens=500, tag=f"summary:{self.tag}")
        if self.flags:
            txt = EMERGENCY_MSG.format(flags=", ".join(self.flags)) + "\n\n" + txt
        return txt
