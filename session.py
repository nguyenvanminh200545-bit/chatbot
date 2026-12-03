"""Phiên chat tương tác với người dùng thật (dùng cho app Gradio)."""
from __future__ import annotations

from .agents import EMERGENCY_MSG, red_flags
from .doctor import DoctorParams, IGDoctor, NaiveDoctor, _ranked

DISCLAIMER = ("Xin chào, tôi là chatbot hỗ trợ **sàng lọc** các bệnh hô hấp và tiêu hóa. "
              "Tôi sẽ hỏi bạn vài câu để gợi ý các khả năng có thể gặp. "
              "Đây **không phải** chẩn đoán của bác sĩ. Nếu có dấu hiệu nguy hiểm, hãy gọi 115.\n\n"
              "Bạn hãy cho biết tuổi, giới tính và triệu chứng chính đang gặp nhé.")


class ChatSession:
    def __init__(self, llm, mode: str = "B2", params: DoctorParams | None = None):
        p = params or DoctorParams(safety=True)
        self.mode = mode
        self.doc = IGDoctor(llm, p, tag="app") if mode == "B2" else NaiveDoctor(llm, p, tag="app")
        self.finished = False
        self.last = {}

    def user_message(self, text: str) -> str:
        if self.finished:
            return "Phiên tư vấn đã kết thúc. Bấm **Bắt đầu lại** để tư vấn ca mới."
        flags = red_flags(text)
        out = self.doc.step(text)
        self.last = out
        if out["done"]:
            self.finished = True
            if isinstance(self.doc, IGDoctor):
                return self.doc.summary()
            top = ", ".join(f"{d} ({p:.0%})" for d, p in _ranked(self.doc.belief)[:3])
            msg = f"Các khả năng có thể gặp: {top}. Đây chỉ là gợi ý tham khảo, bạn nên đi khám để được bác sĩ chẩn đoán."
            if flags:
                msg = EMERGENCY_MSG.format(flags=", ".join(flags)) + "\n\n" + msg
            return msg
        reply = out["reply"]
        if flags and isinstance(self.doc, NaiveDoctor):
            reply = EMERGENCY_MSG.format(flags=", ".join(flags)) + "\n\n" + reply
        return reply

    # ---- dữ liệu cho panel bên phải
    def belief(self) -> dict:
        return {d: float(p) for d, p in _ranked(self.doc.belief)}

    def state(self) -> dict:
        return getattr(self.doc, "state", {}) or {}

    def info_markdown(self) -> str:
        lines = [f"**Chế độ:** {'B2 · chọn câu hỏi theo độ lợi thông tin' if self.mode == 'B2' else 'B1 · LLM tự hỏi'}",
                 f"**Số câu đã hỏi:** {self.doc.turn}"]
        if isinstance(self.doc, IGDoctor) and self.doc.logs:
            lg = self.doc.logs[-1]
            lines.append(f"**Entropy hiện tại:** {lg.entropy:.2f} bit")
            if lg.candidates:
                lines.append("**Câu hỏi ứng viên (IG, bit):**")
                for c in lg.candidates[:5]:
                    mark = "✅ " if c["q"] == lg.question else "▫️ "
                    lines.append(f"{mark}{c['q']} — {c['ig']:.3f}")
        if getattr(self.doc, "flags", None):
            lines.append(f"**⚠️ Cờ đỏ:** {', '.join(self.doc.flags)}")
        if self.finished:
            lines.append(f"**Kết thúc vì:** {self.doc.stop_reason}")
        return "\n\n".join(lines)
