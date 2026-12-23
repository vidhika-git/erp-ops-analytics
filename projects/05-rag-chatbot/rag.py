#!/usr/bin/env python3
"""RAG over company SOPs: chunk -> BM25 retrieve -> answer WITH citations, or refuse.

  python make_docs.py          # write the synthetic knowledge base
  python rag.py ingest         # chunk docs, write site/data/rag_chunks.json
  python rag.py ask "How many days credit does a new party get?"
  python rag.py eval           # retrieval hit-rate + refusal check -> site/data/rag_eval.json

Retrieval is lexical BM25 on purpose: SOP questions share vocabulary with the SOPs, it needs no
embedding service, it is explainable, and it is the same algorithm the browser demo runs
(site/demos/05-rag.html), so the numbers below are reproducible there.

Generation: if ANTHROPIC_API_KEY is set and the `anthropic` package is installed, `ask --llm`
sends ONLY the retrieved chunks to Claude with an instruction to answer from them and cite [n].
(That path needs your own key and is not exercised by the offline demo.)
"""
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE / "docs"
SITE_DATA = HERE / ".." / ".." / "site" / "data"
K1, B = 1.5, 0.75
THRESH = 6.0               # below this top score we say "I don't know" (tuned with `eval`, see output)
STOP = set("a an and are as at be but by can do does for from has have how i if in into is it its me my of on or our so than that the their then there these they this to was we what when where which who whom why will with you your should would could any also about after before per".split())


def stem(w):
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def tokens(text):
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]


def chunk_docs():
    chunks = []
    for p in sorted(DOCS.glob("*.md")):
        title, heading, buf = "", "", []

        def flush():
            body = " ".join(buf).strip()
            if body:
                chunks.append({"id": len(chunks), "doc": p.stem, "title": title, "heading": heading, "text": body})

        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                flush(); buf = []; heading = line[3:].strip()
            elif line.strip():
                buf.append(line.strip())
        flush()
    return chunks


class BM25:
    def __init__(self, chunks):
        self.chunks = chunks
        self.docs = [Counter(tokens(f"{c['title']} {c['heading']} {c['heading']} {c['text']}")) for c in chunks]
        self.len = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.len) / len(self.len)
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query, k=3):
        q = tokens(query)
        out = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in q:
                if t in d:
                    tf = d[t]
                    s += self.idf[t] * tf * (K1 + 1) / (tf + K1 * (1 - B + B * self.len[i] / self.avg))
            if s > 0:
                out.append((s, i))
        out.sort(reverse=True)
        return [(round(s, 2), self.chunks[i]) for s, i in out[:k]]


def best_sentences(query, text, n=2):
    qs = set(tokens(query))
    sents = re.split(r"(?<=[.!?])\s+", text)
    scored = sorted(((len(qs & set(tokens(s))), -i, s) for i, s in enumerate(sents)), reverse=True)
    keep = sorted(scored[:n], key=lambda x: -x[1])
    return " ".join(s for _, _, s in keep)


def answer(bm, query, use_llm=False):
    hits = bm.search(query, 3)
    if not hits or hits[0][0] < THRESH:
        return {"answer": "I could not find this in the company documents, so I won't guess. Please ask the team lead.", "sources": [], "top_score": hits[0][0] if hits else 0}
    sources = [{"n": i + 1, "doc": c["title"], "section": c["heading"], "score": s} for i, (s, c) in enumerate(hits)]
    if use_llm and os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic                                         # pip install anthropic
        ctx = "\n\n".join(f"[{i + 1}] {c['title']} - {c['heading']}: {c['text']}" for i, (_, c) in enumerate(hits))
        msg = anthropic.Anthropic().messages.create(
            model="claude-sonnet-5-5", max_tokens=400,
            system="Answer ONLY from the numbered context. Cite sources like [1]. If the context does not contain the answer, say you cannot find it.",
            messages=[{"role": "user", "content": f"Context:\n{ctx}\n\nQuestion: {query}"}])
        return {"answer": msg.content[0].text, "sources": sources, "top_score": hits[0][0]}
    text = best_sentences(query, hits[0][1]["text"]) + " [1]"
    return {"answer": text, "sources": sources, "top_score": hits[0][0]}


EVAL = [  # (question, acceptable docs)
    ("How many days credit does a new party get?", {"credit-and-collections-policy", "new-party-onboarding"}),
    ("Who approves a purchase order of 5 lakh?", {"purchase-order-approval"}),
    ("What is the return window for defective garments?", {"sale-return-policy"}),
    ("When is a dispatch put on hold?", {"dispatch-sop", "credit-and-collections-policy"}),
    ("How do I convert a challan into a bill in the ERP?", {"howto-challan-to-bill"}),
    ("The accounts voucher amount is different from the bill, what do I do?", {"accounts-voucher-fixes"}),
    ("How often is a full physical stock verification done?", {"stock-audit-sop"}),
    ("What documents are needed for a new customer?", {"new-party-onboarding"}),
    ("When is a supplier considered late?", {"supplier-quality-and-penalty"}),
    ("How long to issue a credit note after a return is approved?", {"sale-return-policy"}),
    ("Which discount needs sales head approval?", {"billing-and-invoicing"}),
    ("When is an e-way bill generated?", {"transport-and-eway-bill"}),
    ("What happens if stock is short for an order?", {"dispatch-sop"}),
    ("When should collections call a party after the due date?", {"credit-and-collections-policy"}),
    ("How do I change an approved sale order?", {"howto-create-sale-order"}),
    ("What defect percentage rejects a supplier lot?", {"supplier-quality-and-penalty"}),
    ("How are receipts matched to bills?", {"credit-and-collections-policy"}),
    ("What insurance is needed for large consignments?", {"transport-and-eway-bill"}),
    ("How soon must a wrong bill be corrected?", {"billing-and-invoicing"}),
    ("How often is a cycle count done?", {"stock-audit-sop"}),
]
OUT_OF_SCOPE = ["What is the capital of France?", "Who won the cricket world cup?", "What is the employee leave policy?",
                "How do I bake a chocolate cake?", "What is the director's salary?"]


def run_eval(bm):
    h1 = h3 = 0
    rows, in_scores = [], []
    for q, ok in EVAL:
        hits = bm.search(q, 3)
        top = hits[0][1]["doc"] if hits else None
        in_scores.append(hits[0][0] if hits else 0)
        a = top in ok
        b = any(c["doc"] in ok for _, c in hits)
        h1 += a; h3 += b
        rows.append({"q": q, "expected": sorted(ok), "top": top, "score": hits[0][0] if hits else 0, "hit1": a, "hit3": b})
    out_scores = [(bm.search(q, 1) or [(0, None)])[0][0] for q in OUT_OF_SCOPE]
    refused = sum(1 for s in out_scores if s < THRESH)
    answered_in = sum(1 for s in in_scores if s >= THRESH)
    res = {"n_chunks": len(bm.chunks), "n_docs": len({c["doc"] for c in bm.chunks}), "n_questions": len(EVAL),
           "hit_at_1": round(100 * h1 / len(EVAL)), "hit_at_3": round(100 * h3 / len(EVAL)),
           "threshold": THRESH, "in_scope_answered_pct": round(100 * answered_in / len(EVAL)),
           "oos_refused": f"{refused}/{len(OUT_OF_SCOPE)}", "oos_scores": out_scores, "min_in_scope_score": min(in_scores),
           "rows": rows, "oos": [{"q": q, "score": s, "refused": s < THRESH} for q, s in zip(OUT_OF_SCOPE, out_scores)]}
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "eval"
    chunks = chunk_docs()
    bm = BM25(chunks)
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    if cmd == "ingest":
        (SITE_DATA / "rag_chunks.json").write_text(json.dumps({"threshold": THRESH, "k1": K1, "b": B, "chunks": chunks}, ensure_ascii=False), encoding="utf-8")
        print(f"{len(chunks)} chunks from {len({c['doc'] for c in chunks})} documents -> rag_chunks.json")
    elif cmd == "ask":
        r = answer(bm, " ".join(a for a in sys.argv[2:] if a != "--llm"), "--llm" in sys.argv)
        print(r["answer"]); [print(f"  [{s['n']}] {s['doc']} > {s['section']} (score {s['score']})") for s in r["sources"]]
    elif cmd == "eval":
        r = run_eval(bm)
        (SITE_DATA / "rag_eval.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"hit@1 {r['hit_at_1']}%  hit@3 {r['hit_at_3']}%  | in-scope answered {r['in_scope_answered_pct']}% (min score {r['min_in_scope_score']}) | out-of-scope refused {r['oos_refused']} (scores {r['oos_scores']})")
        for row in r["rows"]:
            if not row["hit1"]:
                print("  MISS@1:", row["q"], "->", row["top"], row["score"])
