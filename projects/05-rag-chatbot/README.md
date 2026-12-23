# 5 · RAG chatbot

```powershell
python make_docs.py              # 12 synthetic SOP / policy documents (docs/)
python rag.py ingest             # 40 section-level chunks -> site/data/rag_chunks.json
python rag.py ask "How many days credit does a new party get?"
python rag.py eval               # hit@1 / hit@3 / refusal -> site/data/rag_eval.json
```
Retrieval is BM25 (the browser demo ports the same tokenizer, stemmer and scoring). If the best score is under the threshold the bot refuses instead of guessing.

Optional generation: `pip install anthropic`, set `ANTHROPIC_API_KEY`, then `python rag.py ask --llm "..."` sends only the retrieved chunks to Claude with an instruction to answer from them and cite `[n]`. **That path was not run for this demo.**

Results on the bundled eval set: hit@1 95%, hit@3 100%, 5/5 out-of-scope questions refused. The threshold was tuned on this same set, so treat the numbers as optimistic. A real deployment needs held-out questions collected from users, and an embedding or hybrid retriever once the document set grows past a few hundred pages.
