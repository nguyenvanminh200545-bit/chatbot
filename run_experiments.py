"""Chạy thực nghiệm P2 từ dòng lệnh.

Ví dụ (Ollama + Qwen2.5-7B trên Colab, không cần API key):
    python run_experiments.py --backend ollama --model qwen2.5:7b --n_cases 50 --seeds 0 --workers 4

Ví dụ (Gemini API key miễn phí):
    python run_experiments.py --backend gemini --api_key $GEMINI_API_KEY --model gemini-2.5-flash-lite --rpm 12 --workers 2

Bệnh nhân mô phỏng và bộ chấm có thể dùng backend khác bác sĩ (khuyến nghị dùng mô hình mạnh hơn):
    python run_experiments.py --backend ollama --patient_backend gemini --api_key ...

Kiểm thử pipeline không cần mạng:
    python run_experiments.py --backend mock --n_cases 5 --out results_mock
"""
import argparse
import json
import os

from medchat import metrics
from medchat.doctor import DoctorParams
from medchat.llm import BackendConfig, LLMClient
from medchat.runner import run_experiment


def make_client(kind, args, cache):
    if kind == "mock":
        from medchat.mock_llm import MockClient
        return MockClient(0)
    if kind == "ollama":
        cfg = BackendConfig.ollama(args.model, args.ollama_host)
    elif kind == "gemini":
        cfg = BackendConfig.gemini(args.api_key or os.environ.get("GEMINI_API_KEY", ""), args.gemini_model or args.model, args.rpm)
    elif kind == "openai":   # bất kỳ endpoint tương thích OpenAI (Groq, OpenRouter, vLLM...)
        cfg = BackendConfig(base_url=args.base_url, model=args.model, api_key=args.api_key or "none", rpm=args.rpm)
    else:
        raise ValueError(kind)
    return LLMClient(cfg, cache_path=cache)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="ollama", choices=["ollama", "gemini", "openai", "mock"])
    ap.add_argument("--patient_backend", default=None, choices=[None, "ollama", "gemini", "openai", "mock"])
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--gemini_model", default=None, help="model Gemini khi chỉ bệnh nhân/bộ chấm dùng Gemini")
    ap.add_argument("--api_key", default=None)
    ap.add_argument("--base_url", default=None)
    ap.add_argument("--ollama_host", default="http://localhost:11434")
    ap.add_argument("--rpm", type=int, default=0)
    ap.add_argument("--cases", default="data/test_cases.json")
    ap.add_argument("--n_cases", type=int, default=50)
    ap.add_argument("--configs", default="B0,B1,B2,Upper")
    ap.add_argument("--seeds", default="0")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max_turns", type=int, default=10)
    ap.add_argument("--p_stop", type=float, default=0.97)
    ap.add_argument("--gap_stop", type=float, default=0.85)
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    cases = json.load(open(args.cases, encoding="utf-8"))[: args.n_cases]
    cache = os.path.join(args.out, "llm_cache.sqlite")
    doctor = make_client(args.backend, args, cache)
    patient = make_client(args.patient_backend, args, cache) if args.patient_backend else doctor
    params = DoctorParams(max_turns=args.max_turns, p_stop=args.p_stop, gap_stop=args.gap_stop)
    rec = os.path.join(args.out, "records.jsonl")
    run_experiment(cases, args.configs.split(","), [int(s) for s in args.seeds.split(",")], doctor, patient, patient,
                   out_path=rec, params=params, workers=args.workers)
    res = metrics.report(rec, args.out)
    if res:
        print("\n=== KẾT QUẢ ===")
        print(res["summary"].to_string(index=False))
        print("\nKiểm định McNemar (Top-1):")
        print(res["mcnemar"].to_string(index=False))
    with open(os.path.join(args.out, "run_config.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in vars(args).items() if k != "api_key"} | {"params": params.__dict__}, f,
                  ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
