# Experimental configuration

Constant for all 14 runs (7 generators × 2 corpora). Per-run metadata, including hardware, is
in `data/runs.csv`.

| Item | Value |
|---|---|
| Knowledge base | the complete content of each site, as hand-written Markdown (`corpora/*/knowledge_base/`), **plus** the crawler's output on the served site; the two overlap, so the index holds duplicate content (details and shares in `corpora/*/knowledge_base/README.md`) |
| Chunking | semantic (Markdown hierarchy), 1,500 tokens |
| Embedding | `qwen3-embedding:0.6b` (Q8_0) |
| Vector store | Qdrant in local embedded mode (`QdrantClient(path=...)`, on disk under `rag_pipeline/data/vectorstore`), no server |
| Retrieval | hybrid (dense + sparse BM25), 8 candidates (`RAG_TOP_K`), the best 4 above similarity 0.25 passed to the generator (`RAG_MAX_CTX_CHUNKS`, `RAG_SCORE_THRESHOLD`) |
| Generator call | same system prompt for every model (`prompts/`); **with conversation history**: see below |
| Judge | `gemini-3.1-flash-lite-preview`, single-answer grading against the reference answer, temperature 0.2 |
| Runtime | Ollama v0.20.7 |
| Hardware | AMD Ryzen 7 4800H, RTX 2060 Mobile 6 GiB, 16 GB DDR4, Pop!_OS 22.04 LTS |
| Generation temperature | 0.6 (`RAG_TEMPERATURE`, a constant in RAG-Maker's `rag_pipeline/config.py`; the benchmark tool does not override it) |
| Context window | 8,192 tokens for the local generators (`CTX_WINDOW` default); the four 1,500-token chunks take at most 6,000 |

Each configuration was run once: at temperature 0.6, sampling variability is not negligible
and was not measured.

**Conversation history.** The generator calls were not independent. RagTester sent each
question to RAG-Maker's `/api/chat` endpoint without a session id (the raw responses in the
exports all have the `answer`/`sources` format of that endpoint), so RAG-Maker used its
`"default"` session, whose history keeps the last three question–answer exchanges
(`RAG_MAX_HISTORY_TURNS = 3`, a constant in `rag_pipeline/config.py`). From the fourth question
of a run on, the prompt therefore also contained the three previous questions and the
generator's own answers to them; retrieval used the current question only. The history starts
empty at the beginning of each run (switching the generator from RAG-Maker's interface restarts
the chatbot) and works identically for all generators. The effect of the history on the answers
was not measured. RAG-Maker's `/v1/chat/completions` endpoint is stateless and would remove it.

## Generators

| Generator | Family | Parameters | Quantization | Execution |
|---|---|---|---|---|
| `gemma-4-31b-it` | Gemma 4 | 31B | FP16 | cloud API (reference) |
| `qwen3.5:4b` | Qwen3.5 | 4.7B | Q4_K_M | local |
| `phi3.5:3.8b` | Phi-3.5 | 3.8B | Q4_0 | local |
| `llama3.2:3b` | Llama 3.2 | 3.2B | Q4_K_M | local |
| `llama3.2:1b` | Llama 3.2 | 1.2B | Q8_0 | local |
| `qwen3.5:0.8b` | Qwen3.5 | 0.87B | Q8_0 | local |
| `tripolskypetr/gemma4-uncensored-aggressive` | Gemma 4 (safety removed) | 4.6B | Q2_K | local (control) |

## Code versions

The runs were produced with the authors' tools
[RAG-Maker](https://github.com/follen99/RAG-Maker) (builds the RAG system) and
[RagTester](https://github.com/follen99/RagTester) (runs the benchmark and the judge), both
released under the GNU AGPL v3.0. The versions used are marked by git tags; check them out with
`git checkout <tag>`. The default branch of RAG-Maker is **not** the version used in the study.

| Runs | Dates | RAG-Maker tag (commit) |
|---|---|---|
| C2: `gemma-4-31b-it`, `qwen3.5:4b`, `qwen3.5:0.8b`, `gemma4-uncensored` | 2026-05-17/18 | `paper1-tkde-may` (`84fe65f`; the exact commit was not recorded: the runs used this one or a later one) |
| C2: `llama3.2:1b`, `llama3.2:3b`, `phi3.5:3.8b`; all of C1 | 2026-07-23/27 | `paper1-tkde` (`21d9181`) |

RagTester: tag `paper1-tkde` (`64aebf7`). The judge prompt (`_EVAL_PROMPT` in
`app/services/evaluator.py`) is identical in every commit from `de2b545` (2026-05-12) onwards,
so it is the same for all the runs above.

On C1, the `gemma4-uncensored` run was executed at a different time from the others and
received different chunks on 31 of the 100 questions (same chunks in a different order on 16
more, three chunks instead of four on one); every other run within a corpus received exactly
the same context for each question.
