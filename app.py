"""App chat tương tác (Gradio).

Chạy trên Colab:
    !python app.py --backend ollama --model qwen2.5:7b --share
hoặc với Gemini:
    !python app.py --backend gemini --api_key YOUR_KEY --share
"""
import argparse
import os

import gradio as gr

from medchat.doctor import DoctorParams
from medchat.llm import BackendConfig, LLMClient
from medchat.session import DISCLAIMER, ChatSession


def build(llm, max_turns: int, p_stop: float):
    params = lambda: DoctorParams(safety=True, max_turns=max_turns, p_stop=p_stop, gap_stop=0.6)

    with gr.Blocks(title="Chatbot sàng lọc bệnh hô hấp & tiêu hóa") as demo:
        gr.Markdown("## 🩺 Chatbot hỗ trợ sàng lọc bệnh qua hội thoại đa lượt\n"
                    "Phạm vi: bệnh hô hấp và tiêu hóa thường gặp. *Chỉ mang tính tham khảo, không thay thế bác sĩ.*")
        sess = gr.State(None)
        with gr.Row():
            with gr.Column(scale=3):
                try:   # Gradio 5 cần type="messages"; Gradio 6 đã bỏ tham số này
                    chat = gr.Chatbot(value=[{"role": "assistant", "content": DISCLAIMER}], type="messages",
                                      height=520, label="Hội thoại")
                except TypeError:
                    chat = gr.Chatbot(value=[{"role": "assistant", "content": DISCLAIMER}], height=520, label="Hội thoại")
                with gr.Row():
                    box = gr.Textbox(placeholder="Nhập triệu chứng hoặc câu trả lời…", scale=5, show_label=False)
                    send = gr.Button("Gửi", variant="primary", scale=1)
                with gr.Row():
                    mode = gr.Radio(["B2", "B1"], value="B2", label="Chiến lược hỏi",
                                    info="B2: chọn câu hỏi theo độ lợi thông tin · B1: LLM tự hỏi")
                    reset = gr.Button("Bắt đầu lại")
            with gr.Column(scale=2):
                belief = gr.Label(label="Các bệnh khả nghi (xác suất)", num_top_classes=5)
                info = gr.Markdown()
                with gr.Accordion("Hồ sơ bệnh án (dialogue state)", open=False):
                    state = gr.JSON()

        def on_send(msg, history, s, m):
            msg = (msg or "").strip()
            if not msg:
                return gr.update(), history, s, gr.update(), gr.update(), gr.update()
            if s is None:
                s = ChatSession(llm, mode=m, params=params())
            history = history + [{"role": "user", "content": msg}]
            try:
                reply = s.user_message(msg)
            except Exception as e:
                reply = f"(Lỗi khi gọi mô hình: {e}. Hãy thử gửi lại.)"
            history = history + [{"role": "assistant", "content": reply}]
            return "", history, s, s.belief(), s.info_markdown(), s.state()

        def on_reset():
            return [{"role": "assistant", "content": DISCLAIMER}], None, {}, "", {}

        send.click(on_send, [box, chat, sess, mode], [box, chat, sess, belief, info, state])
        box.submit(on_send, [box, chat, sess, mode], [box, chat, sess, belief, info, state])
        reset.click(on_reset, None, [chat, sess, belief, info, state])
        mode.change(on_reset, None, [chat, sess, belief, info, state])
    return demo


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="ollama", choices=["ollama", "gemini", "openai"])
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--api_key", default=os.environ.get("GEMINI_API_KEY"))
    ap.add_argument("--base_url", default=None)
    ap.add_argument("--max_turns", type=int, default=8)
    ap.add_argument("--p_stop", type=float, default=0.85)
    ap.add_argument("--share", action="store_true")
    a = ap.parse_args()
    if a.backend == "ollama":
        cfg = BackendConfig.ollama(a.model)
    elif a.backend == "gemini":
        cfg = BackendConfig.gemini(a.api_key, a.model if a.model.startswith("gemini") else "gemini-2.5-flash-lite")
    else:
        cfg = BackendConfig(base_url=a.base_url, model=a.model, api_key=a.api_key or "none")
    build(LLMClient(cfg, cache_path=None), a.max_turns, a.p_stop).launch(share=a.share)
