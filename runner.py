"""Chạy thực nghiệm: mỗi (ca, cấu hình, seed) -> một bản ghi JSON, có checkpoint để chạy tiếp."""
from __future__ import annotations

import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from .agents import Evaluator, PatientSimulator, demo_text, red_flags
from .doctor import DoctorParams, IGDoctor, NaiveDoctor, SingleShotDoctor, _ranked
from .infogain import entropy
from .llm import LLMClient

CONFIGS = {
    "B0": "Một lần, thông tin bị che (chỉ tuổi, giới, lý do khám)",
    "B1": "Đa lượt naïve: LLM tự hỏi, không chọn câu hỏi, không Bayes",
    "B2": "Đa lượt có DST + chọn câu hỏi theo IG + Bayes + điều kiện dừng",
    "Upper": "Một lần, đủ thông tin (cận trên)",
}


def full_info(case: dict) -> str:
    demo = demo_text(case)
    lines = [f"Bệnh nhân: {demo}" if demo else "Bệnh nhân: không rõ tuổi/giới",
             f"Lý do khám: {case['opening']}", "Các thông tin khai thác được:"]
    lines += [f"- {f['text']}" for f in case["facts"]]
    return "\n".join(lines)


def run_one(case: dict, config: str, seed: int, doctor_llm: LLMClient, patient_llm: LLMClient,
            evaluator: Evaluator, params: DoctorParams) -> dict:
    t0 = time.time()
    rec = {"case_id": case["case_id"], "disease": case["disease"], "config": config, "seed": seed}
    patient = PatientSimulator(case, patient_llm, seed=seed)
    opening = patient.opening()
    transcript = [{"role": "patient", "text": opening}]
    tag = f"{case['case_id']}:{config}:{seed}"

    if config in ("B0", "Upper"):
        info = (f"Bệnh nhân: {demo_text(case) or 'không rõ'}\nLời kể ban đầu: {opening}") if config == "B0" else full_info(case)
        belief = SingleShotDoctor(doctor_llm, params).diagnose(info, seed=seed, tag=tag)
        rec.update(n_questions=0, info_recall=(1.0 if config == "Upper" else 0.0), stop_reason="single_shot",
                   entropy_trace=[entropy(belief)] if belief else [])
    else:
        doc = NaiveDoctor(doctor_llm, params, seed, tag) if config == "B1" else IGDoctor(doctor_llm, params, seed, tag)
        msg = opening
        ent = []
        while True:
            out = doc.step(msg)
            if out.get("belief"):
                ent.append(entropy(out["belief"]))
            if out["done"]:
                break
            transcript.append({"role": "doctor", "text": out["reply"]})
            msg = patient.reply(out["reply"])
            transcript.append({"role": "patient", "text": msg})
        belief = doc.belief
        rec.update(n_questions=doc.turn, info_recall=round(patient.info_recall, 4), stop_reason=doc.stop_reason,
                   entropy_trace=[round(e, 4) for e in ent])
        if isinstance(doc, IGDoctor):
            rec["ig_trace"] = [round(l.ig, 4) for l in doc.logs if l.question]
            rec["final_state"] = doc.state

    ranked = _ranked(belief)
    preds = [d for d, _ in ranked][:params.k]
    rank, how = evaluator.rank(case["disease"], preds)
    flags = sorted({f for t in transcript if t["role"] == "patient" for f in red_flags(t["text"])})
    rec.update(preds=[[d, round(p, 4)] for d, p in ranked[:params.k]], rank=rank, rank_method=how,
               revealed=sorted(patient.revealed), transcript=transcript, red_flags=flags,
               seconds=round(time.time() - t0, 1), error=None)
    return rec


def run_experiment(cases: list[dict], configs: list[str], seeds: list[int], doctor_llm: LLMClient,
                   patient_llm: LLMClient, eval_llm: LLMClient | None, out_path: str = "results/records.jsonl",
                   params: DoctorParams | None = None, workers: int = 4, verbose: bool = True) -> str:
    params = params or DoctorParams()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path, encoding="utf-8"):
            try:
                r = json.loads(line)
                if not r.get("error"):
                    done.add((r["case_id"], r["config"], r["seed"]))
            except Exception:
                pass
    jobs = [(c, cfg, s) for s in seeds for cfg in configs for c in cases if (c["case_id"], cfg, s) not in done]
    if verbose:
        print(f"Tổng {len(jobs)} lượt cần chạy (đã có {len(done)} trong checkpoint).")
    evaluator = Evaluator(eval_llm)
    lock = threading.Lock()
    n_ok = n_err = 0
    t0 = time.time()

    def work(job):
        c, cfg, s = job
        try:
            return run_one(c, cfg, s, doctor_llm, patient_llm, evaluator, params)
        except Exception as e:  # ghi lỗi để chạy lại sau
            return {"case_id": c["case_id"], "disease": c["disease"], "config": cfg, "seed": s,
                    "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            r = f.result()
            with lock, open(out_path, "a", encoding="utf-8") as fo:
                fo.write(json.dumps(r, ensure_ascii=False) + "\n")
            if r.get("error"):
                n_err += 1
            else:
                n_ok += 1
            if verbose and (i % 5 == 0 or i == len(jobs)):
                el = time.time() - t0
                print(f"[{i}/{len(jobs)}] ok={n_ok} lỗi={n_err} | {el/60:.1f} phút | "
                      f"gọi LLM thật: doctor={doctor_llm.n_calls} patient={patient_llm.n_calls}", flush=True)
    return out_path
