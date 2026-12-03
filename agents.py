"""Bệnh nhân mô phỏng, bộ chấm điểm và lớp an toàn (cờ đỏ)."""
from __future__ import annotations

import re

from . import prompts as P
from .infogain import norm_name
from .llm import LLMClient


def demo_text(case: dict) -> str:
    parts = []
    if case.get("sex"):
        parts.append(case["sex"])
    if case.get("age") is not None:
        parts.append(f"{case['age']} tuổi")
    return ", ".join(parts)


class PatientSimulator:
    """LLM đóng vai bệnh nhân, chỉ tiết lộ thông tin khi được hỏi (giống agent PATIENT của MedClarify)."""

    def __init__(self, case: dict, llm: LLMClient, seed: int = 0, temperature: float = 0.3):
        self.case, self.llm, self.seed, self.temperature = case, llm, seed, temperature
        self.revealed: set[str] = set()
        demo = demo_text(case)
        speaker = "phụ huynh của bệnh nhi" if case.get("speaker") == "phụ huynh" else "chính người bệnh"
        facts = "\n".join(f"  {f['id']}: {f['text']}" for f in case["facts"])
        self.system = P.PATIENT_SYSTEM.format(speaker=speaker, demo=f" (bệnh nhân: {demo})" if demo else "",
                                              opening=case["opening"], facts=facts)
        self.history: list[dict] = []

    def opening(self) -> str:
        demo = demo_text(self.case)
        who = "Bé nhà tôi" if self.case.get("speaker") == "phụ huynh" else "Tôi"
        intro = f"Chào bác sĩ. {who} {demo}. " if demo else "Chào bác sĩ. "
        msg = intro + self.case["opening"]
        self.history.append({"role": "assistant", "content": msg})
        return msg

    def reply(self, question: str) -> str:
        self.history.append({"role": "user", "content": question})
        msgs = [{"role": "system", "content": self.system}] + self.history[-12:]
        out = self.llm.chat_json(msgs, temperature=self.temperature, seed=self.seed,
                                 tag=f"patient:{self.case['case_id']}:{self.seed}", max_tokens=300)
        text = str(out.get("reply", "")).strip() or "Tôi không rõ ạ."
        valid = {f["id"] for f in self.case["facts"]}
        for r in out.get("revealed", []) or []:
            if str(r) in valid:
                self.revealed.add(str(r))
        self.history.append({"role": "assistant", "content": text})
        return text

    @property
    def info_recall(self) -> float:
        return len(self.revealed) / max(len(self.case["facts"]), 1)


# ---------------------------------------------------------------- evaluator
SYNONYMS = {
    "hen phế quản": ["hen suyễn", "hen", "suyễn"],
    "phổi tắc nghẽn mạn tính": ["copd", "bệnh phổi tắc nghẽn mạn tính", "bệnh phổi tắc nghẽn mãn tính", "phổi tắc nghẽn mãn tính"],
    "viêm loét dạ dày tá tràng": ["loét dạ dày tá tràng", "viêm loét dạ dày", "loét dạ dày", "loét tá tràng", "viêm loét tá tràng"],
    "trào ngược dạ dày thực quản": ["trào ngược dạ dày", "gerd", "bệnh trào ngược dạ dày thực quản"],
    "viêm amidan cấp": ["viêm amidan", "viêm amiđan cấp", "viêm amiđan"],
    "viêm xoang": ["viêm xoang cấp", "viêm mũi xoang", "viêm mũi xoang cấp", "viêm xoang mạn tính"],
    "cúm": ["cúm mùa", "nhiễm cúm", "cúm a", "cúm b"],
    "viêm họng": ["viêm họng cấp", "viêm họng do virus", "viêm họng cấp tính"],
    "viêm phế quản": ["viêm phế quản cấp"],
    "viêm phổi": ["viêm phổi cộng đồng", "viêm phổi do vi khuẩn"],
    "lao phổi": ["lao"],
    "tràn khí màng phổi": ["tràn khí màng phổi tự phát"],
    "hội chứng ruột kích thích": ["ibs", "rối loạn chức năng ruột", "đại tràng co thắt", "viêm đại tràng co thắt"],
    "sỏi túi mật": ["sỏi mật", "cơn đau quặn mật", "sỏi túi mật có triệu chứng"],
    "viêm tụy": ["viêm tụy cấp", "viêm tuỵ cấp", "viêm tuỵ"],
    "trĩ": ["bệnh trĩ", "trĩ nội", "trĩ ngoại"],
    "táo bón": ["táo bón chức năng", "táo bón mạn tính"],
    "viêm dạ dày ruột": ["viêm dạ dày ruột cấp", "nhiễm trùng đường ruột", "tiêu chảy cấp"],
    "xuất huyết tiêu hóa": ["xuất huyết tiêu hóa trên", "xuất huyết tiêu hoá", "chảy máu tiêu hóa", "xuất huyết dạ dày"],
    "lỵ amip": ["lỵ amíp", "bệnh lỵ amip", "lỵ", "kiết lỵ"],
    "xơ gan": ["xơ gan cổ trướng"],
    "viêm mũi dị ứng": ["viêm mũi dị ứng theo mùa", "viêm mũi dị ứng quanh năm"],
    "viêm thanh quản": ["viêm thanh quản cấp", "viêm thanh quản mạn"],
    "viêm ruột thừa": ["viêm ruột thừa cấp"],
    "ho gà": [],
}
_SYN = {norm_name(k): {norm_name(k)} | {norm_name(x) for x in v} for k, v in SYNONYMS.items()}


def rule_match_rank(gold: str, preds: list[str]) -> int:
    g = norm_name(gold)
    names = _SYN.get(g, {g})
    for i, p in enumerate(preds, 1):
        if norm_name(p) in names:
            return i
    return 0


class Evaluator:
    """Bộ chấm: luật đồng nghĩa trước, nếu không khớp mới hỏi LLM (giống agent EVALUATOR của MedClarify)."""

    def __init__(self, llm: LLMClient | None):
        self.llm = llm

    def rank(self, gold: str, preds: list[str]) -> tuple[int, str]:
        preds = [p for p in preds if p][:5]
        if not preds:
            return 0, "empty"
        r = rule_match_rank(gold, preds)
        if r or self.llm is None:
            return r, "rule"
        listing = "\n".join(f"{i}. {p}" for i, p in enumerate(preds, 1))
        out = self.llm.chat_json([{"role": "user", "content": P.EVALUATOR.format(gold=gold, preds=listing, n=len(preds))}],
                                 temperature=0.0, tag="eval", max_tokens=200)
        try:
            r = int(out.get("match_rank", 0))
        except Exception:
            r = 0
        return (r if 0 <= r <= len(preds) else 0), "llm"


# ---------------------------------------------------------------- safety layer
RED_FLAGS = [
    (r"đau ngực (dữ dội|nhiều|kinh khủng)|đau ngực.{0,30}khó thở|khó thở.{0,30}đau ngực", "Đau ngực kèm khó thở"),
    (r"khó thở (nặng|dữ dội|nhiều)|không thở được|thở không (nổi|ra hơi)|khó thở (cả )?khi (nghỉ|ngồi yên)", "Khó thở nặng"),
    (r"tím tái|môi tím|co lõm ngực|rút lõm", "Dấu hiệu suy hô hấp"),
    (r"ho ra máu", "Ho ra máu"),
    (r"nôn ra máu|ói ra máu", "Nôn ra máu"),
    (r"phân (màu )?đen|đi ngoài phân đen|phân như bã cà phê", "Phân đen (nghi xuất huyết tiêu hóa)"),
    (r"ngất|lịm đi|lơ mơ|li bì|loạng choạng|choáng váng", "Lơ mơ / ngất / choáng"),
    (r"đau bụng (dữ dội|quằn quại|kinh khủng)|bụng (cứng|căng cứng)", "Đau bụng dữ dội"),
    (r"không (trung tiện|xì hơi)", "Bí trung tiện"),
    (r"nôn (liên tục|ra hết)|uống (nước )?vào là nôn", "Nôn liên tục, nguy cơ mất nước"),
    (r"nước tiểu (ít|vàng sẫm)|tiểu ít", "Dấu hiệu mất nước"),
    (r"sốt (cao )?(trên )?(39[.,]?5|40)", "Sốt rất cao"),
    (r"méo miệng|yếu (nửa người|một bên)|nói khó", "Dấu hiệu thần kinh khu trú"),
]


def red_flags(text: str) -> list[str]:
    t = (text or "").lower()
    hits = []
    for pat, label in RED_FLAGS:
        if re.search(pat, t) and label not in hits:
            hits.append(label)
    return hits


EMERGENCY_MSG = ("⚠️ **Cảnh báo:** thông tin bạn mô tả có dấu hiệu cần được khám **cấp cứu ngay** ({flags}). "
                 "Hãy gọi **115** hoặc đến cơ sở y tế gần nhất. Không tự điều trị tại nhà.")
