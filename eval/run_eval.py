"""Measure retrieval and verdict accuracy against hand-labelled controls.

    python eval/run_eval.py                      # retrieval only, no LLM, fast
    python eval/run_eval.py --llm ollama         # also run the verdict step (uses OLLAMA_MODEL)

Writes docs/EVAL_<llm>.md. Gold labels live in eval/gold_northbridge.json -- edit them if you disagree.
"""
import argparse
import asyncio
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.models.domain import Control  # noqa: E402
from app.services.retrieval.parser import chunk_text  # noqa: E402
from app.services.retrieval.retriever import EmbeddingRetriever, HybridRetriever, TfidfRetriever  # noqa: E402

PROMPT_CHARS, PROMPT_CHUNKS = 800, 2  # what ControlEvaluator actually shows the model
norm = lambda s: " ".join(re.sub(r"[^\w\s]", "", s.lower()).split())  # noqa: E731


def load():
    gold = json.load(open(os.path.join(ROOT, "eval", "gold_northbridge.json"), encoding="utf-8"))
    controls = {}
    for fw in ("iso27001", "dpdp"):
        for c in json.load(open(os.path.join(ROOT, "data", f"{fw}_controls.json"), encoding="utf-8"))["controls"]:
            controls[c["id"]] = Control(**{**c, "framework": fw})
    text = open(os.path.join(ROOT, gold["policy"]), encoding="utf-8").read()
    return gold, controls, chunk_text(text)


query = lambda c: f"{c.name}. {c.description}"  # noqa: E731  same query the evaluator sends


def retrieval(gold, controls, chunks):
    out = {}
    for name, R in (("tfidf", TfidfRetriever), ("embeddings", EmbeddingRetriever), ("hybrid", HybridRetriever)):
        r = R(); r.index_chunks(chunks)
        hits = Counter(); n = 0
        for it in gold["items"]:
            if not it["marker"]:
                continue
            n += 1
            got = r.get_relevant_chunks(query(controls[it["control"]]), top_k=3)
            for k in (1, 2, 3):
                hits[f"@{k}"] += any(norm(it["marker"]) in norm(c) for c in got[:k])
            hits["visible"] += any(norm(it["marker"]) in norm(c[:PROMPT_CHARS]) for c in got[:PROMPT_CHUNKS])
        out[name] = (n, hits)
    return out


async def verdicts(gold, controls, chunks, provider):
    from app.services.compliance.evaluator import ControlEvaluator
    ev = ControlEvaluator(provider=provider)
    r = HybridRetriever(); r.index_chunks(chunks)
    rows = []
    for it in gold["items"]:
        got = r.get_relevant_chunks(query(controls[it["control"]]), top_k=3)
        res = await ev.evaluate_control(controls[it["control"]], got, controls[it["control"]].framework)
        seen = bool(it["marker"]) and any(norm(it["marker"]) in norm(c[:PROMPT_CHARS]) for c in got[:PROMPT_CHUNKS])
        rows.append((it["control"], it["label"], res.verdict, seen, "forced to Missing" in res.reasoning or "defaulted to Missing" in res.reasoning))
        print(rows[-1], flush=True)
    return rows


def report(gold, ret, rows, model):
    n_pos = ret["tfidf"][0]
    L = ["# Accuracy evaluation", "",
         f"Policy: `{gold['policy']}` (deliberately paraphrased, little keyword overlap with the controls). {len(gold['items'])} labelled controls ({n_pos} supported, {len(gold['items']) - n_pos} absent).",
         f"> Labels: {gold['labelled_by']}. {gold['note']}", "",
         "## 1. Retrieval: does the supporting sentence reach the model?", "",
         f"`visible` = the sentence is inside what the evaluator really prompts with (top {PROMPT_CHUNKS} chunks, first {PROMPT_CHARS} chars each).", "",
         "| Retriever | hit@1 | hit@2 | hit@3 | visible to model |", "|---|---|---|---|---|"]
    for name, (n, h) in ret.items():
        L.append(f"| {name} | {h['@1']}/{n} | {h['@2']}/{n} | {h['@3']}/{n} | {h['visible']}/{n} |")
    if rows:
        labels = ["Met", "Partially Met", "Missing"]
        acc = sum(g == p for _, g, p, *_ in rows) / len(rows)
        conf = Counter((g, p) for _, g, p, *_ in rows)
        miss_gold = [x for x in rows if x[1] == "Missing"]
        false_credit = sum(p != "Missing" for _, _, p, *_ in miss_gold)
        sup = [x for x in rows if x[1] != "Missing"]
        missed = sum(x[2] == "Missing" for x in sup)
        L += ["", f"## 2. Verdicts ({model}, hybrid retrieval)", "", f"Exact agreement with labels: **{acc:.0%}** ({sum(g == p for _, g, p, *_ in rows)}/{len(rows)}).",
              f"- Gave credit to a control the policy does not cover: **{false_credit}/{len(miss_gold)}** (the dangerous error for an auditor).",
              f"- Missed a control the policy does cover: **{missed}/{len(sup)}**.",
              f"- Of those misses, the supporting sentence was in the prompt for **{sum(r[3] for r in rows if r[1] != 'Missing' and r[2] == 'Missing')}** (the model failed to read it) and absent for {sum(not r[3] for r in rows if r[1] != 'Missing' and r[2] == 'Missing')} (retrieval failed).",
              f"- Verdicts overridden by the quote guardrail: {sum(r[-1] for r in rows)}.", "",
              "| gold \\ predicted | Met | Partially Met | Missing |", "|---|---|---|---|"]
        L += [f"| {g} | " + " | ".join(str(conf[(g, p)]) for p in labels) + " |" for g in labels]
        L += ["", "Disagreements:", ""] + [f"- {c}: gold **{g}**, model **{p}**" for c, g, p, *_ in rows if g != p]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--llm", default=None); a = ap.parse_args()
    gold, controls, chunks = load()
    ret = retrieval(gold, controls, chunks)
    rows = asyncio.run(verdicts(gold, controls, chunks, a.llm)) if a.llm else None
    from app.core.config import settings
    out = report(gold, ret, rows, {"ollama": settings.OLLAMA_MODEL, "groq": settings.GROQ_MODEL}.get(a.llm, a.llm))
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    open(os.path.join(ROOT, "docs", f"EVAL_{a.llm or 'retrieval'}.md"), "w", encoding="utf-8").write(out)
    print(out)
