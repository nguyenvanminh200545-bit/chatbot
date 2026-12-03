"""LLM giả lập để kiểm thử pipeline khi không có mạng/GPU. KHÔNG dùng để lấy số liệu báo cáo."""
from __future__ import annotations

import json
import random
import re

DISEASES = ["Viêm họng", "Cúm", "Viêm phế quản", "Viêm phổi", "Trào ngược dạ dày thực quản", "Viêm ruột thừa",
            "Sỏi túi mật", "Hen phế quản", "Viêm xoang", "Trĩ"]


class MockClient:
    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)
        self.n_calls = 0
        self.n_cached = 0

    def chat(self, messages, **kw) -> str:
        self.n_calls += 1
        return json.dumps(self._respond(messages), ensure_ascii=False)

    def chat_json(self, messages, **kw) -> dict:
        self.n_calls += 1
        return self._respond(messages)

    def _diff(self, text):
        ds = DISEASES[:]
        self.rng.shuffle(ds)
        if "dưới bên phải" in text:
            ds.remove("Viêm ruột thừa"); ds.insert(0, "Viêm ruột thừa")
        ps = [0.4, 0.25, 0.15, 0.12, 0.08]
        return [{"disease": d, "prob": p} for d, p in zip(ds[:5], ps)]

    def _respond(self, messages):
        sys = messages[0]["content"]
        last = messages[-1]["content"]
        if sys.startswith("Bạn đóng vai một người bệnh"):
            facts = re.findall(r"(F\d+): (.+)", sys)
            f = self.rng.choice(facts)
            return {"reply": f[1], "revealed": [f[0]]}
        if "Chẩn đoán đúng (gold)" in last:
            return {"match_rank": self.rng.choice([0, 1, 2]), "reason": "mock"}
        if "quy trình có cấu trúc" in last:
            d = self._diff(last)
            qs = [{"question": f"Bạn có bị triệu chứng số {self.rng.randint(1, 999)} không?", "type": "phan_biet",
                   "p_yes": [round(self.rng.uniform(0.05, 0.95), 2) for _ in d]} for _ in range(5)]
            return {"state": {"ly_do_kham": "mock", "trieu_chung": []}, "answer_to_last": self.rng.choice(["co", "khong"]),
                    "differential": d, "questions": qs}
        if sys.startswith("Bạn là chatbot") and "từng câu một" in sys:
            n_user = sum(1 for m in messages if m["role"] == "user")
            if n_user > 4 or "hết số lượt" in last:
                return {"action": "ket_luan", "question": "", "differential": self._diff(last)}
            return {"action": "hoi", "question": f"Câu hỏi naive {n_user}?", "differential": self._diff(last)}
        if "chẩn đoán phân biệt ngay" in last:
            return {"differential": self._diff(last)}
        return {"text": "Đây là lời kết mô phỏng."}
