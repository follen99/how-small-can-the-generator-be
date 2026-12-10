<!-- DA COMPLETARE: riferimento bibliografico e DOI del paper una volta accettato. -->

# How Small Can the Generator Be? — replication package

[![DOI](https://zenodo.org/badge/github/1470434056.svg)](https://doi.org/10.5281/zenodo.25018025)

Replication package of the paper *How Small Can the Generator Be? An Empirical Study of Small
Language Models in Local Retrieval-Augmented Generation* (G. Ranauro, D. A. Tamburri, University
of Sannio; under review at IEEE Transactions on Knowledge and Data Engineering).

The study holds a RAG pipeline constant (retrieval, prompt, golden dataset and judge) and varies
only the generator: six local models from 0.87B to 4.7B parameters, a control model with its
safety layers removed, and a 31B cloud reference, on two Italian corpora with 100 questions
each. Every question is answerable by construction, except the negation ones, whose correct
answer is to abstain.

This package contains everything the study produced and used: the golden datasets, the 1,400
judged answers with the exact chunks each generator received, the prompts, the configuration,
the corpora and the knowledge-base sources, and the scripts that recompute the paper's results.
It supports three levels of replication.

## Three levels of replication

| Level | What it repeats | What you need | What it guarantees |
|---|---|---|---|
| **L1 — reanalysis** | every table, figure and number of the paper, from the published answers | Python 3.9+, nothing else | exact: `280/280 checks passed` |
| **L2 — re-judgement** | the LLM judge on the published answers | Python 3.9+, a Google AI Studio API key | the same prompts, byte for byte; scores close to the published ones, not identical (the judge samples at temperature 0.2) |
| **L3 — full replication** | the whole experiment: index, 14 runs, judgement | the two tools at the tagged versions, Ollama, a 6 GiB GPU, a Google API key | results within a few points of the paper's (one run per configuration at temperature 0.6; see *Known limitations*) |

L1 and L2 use the standard library only and need no installation.

## L1 — Reanalysis

```bash
python scripts/reproduce_paper.py            # tables, then the check summary
python scripts/reproduce_paper.py --quiet    # only the check summary
```

Expected output, last line: `280/280 checks passed` (exit status 0). The script reads
`data/answers/*.jsonl` and recomputes, for each corpus and generator, the four judge metrics,
the mean quality, latency, throughput and efficiency, the quality per question category, the
abstentions, the empty quality corridor of Fig. 1, the constancy of retrieval, the duplicate
content in the index, the single questions quoted in the text and the change between corpora;
each value is compared with the one printed in the paper. The conventions (how an answer that
the judge did not score is treated, what counts as an abstention, rounding) are in the script's
docstring.

## L2 — Re-judgement

```bash
python scripts/rejudge.py --dry-run                      # no API call: builds and checks the prompts
python scripts/rejudge.py --dry-run --show 0             # also prints the first prompt
export GOOGLE_API_KEY=...                                # a Google AI Studio key
python scripts/rejudge.py                                # judges all 1,400 answers
python scripts/rejudge.py --compare results/rejudge-gemini-3.1-flash-lite-preview.jsonl
```

`--dry-run` checks that `prompts/judge_prompt.txt` is the prompt RagTester used in the study
(its hash, `f753d91c2da1`, must match) and builds the 1,400 prompts. They are identical, byte for
byte, to those RagTester built in the study: the script fills the same template with the same
question, reference answer, generated answer and retrieved chunks (text, title and URL of each,
in order). The call reproduces RagTester's: model `gemini-3.1-flash-lite-preview`, temperature
0.2, the same JSON parsing, retries and second judgement on uniform scores (details in the
script's docstring).

The run appends one line per answer to `results/` and can be interrupted and resumed;
`--corpus`, `--generator` and `--limit` restrict it, `--sleep` spaces the calls to respect the
free tier's rate limits. `--compare` prints, for each corpus and generator, the mean quality from
the original judgement and from yours, and the mean absolute difference per answer.

The judge is a *preview* model and may be withdrawn by Google. `--model` accepts another one,
but the result then measures a different judge.

## L3 — Full replication

The study was run with two tools by the authors, both under the GNU AGPL v3.0:
[RAG-Maker](https://github.com/follen99/RAG-Maker) builds the RAG system (crawl, extraction,
chunking, embedding, retrieval, chatbot), and [RagTester](https://github.com/follen99/RagTester)
holds the golden datasets, sends the questions and runs the judge. Use the tagged versions: the
default branch of RAG-Maker is **not** the one used in the study.

### 1. Prerequisites

- Python 3.10+ and `git`.
- [Ollama](https://ollama.com) v0.20.7 (the version used), with the embedding model and the six
  local generators:

  ```bash
  ollama pull qwen3-embedding:0.6b-q8_0
  ollama pull qwen3.5:4b-q4_K_M
  ollama pull phi3.5:3.8b
  ollama pull llama3.2:3b
  ollama pull llama3.2:1b
  ollama pull qwen3.5:0.8b-q8_0
  ollama pull tripolskypetr/gemma4-uncensored-aggressive:latest
  ```

- A GPU with at least 6 GiB of memory (the study used an RTX 2060 Mobile; see `config.md`).
- A Google AI Studio API key, for the cloud reference generator `gemma-4-31b-it` and for the
  judge.

### 2. Get the tools at the tagged versions

```bash
git clone https://github.com/follen99/RAG-Maker.git
cd RAG-Maker && git checkout paper1-tkde && cd ..
git clone https://github.com/follen99/RagTester.git
cd RagTester && git checkout paper1-tkde && cd ..
```

Install each one's dependencies as its README explains (`rag_pipeline/requirements.txt` for
RAG-Maker, which also needs a Playwright browser for the crawler; `requirements.txt` for
RagTester). The four C2 runs of May 2026 used RAG-Maker at tag `paper1-tkde-may`; the code that
matters here (retrieval, prompt, generation parameters, history) is the same at both tags.

### 3. Build the two knowledge bases

The index of each corpus held **two copies** of the content: the hand-written Markdown sources
in `corpora/*/knowledge_base/` and the output of RAG-Maker's crawler on the site. Both are
needed to rebuild it as it was. RAG-Maker reads the Markdown of a site from
`rag_pipeline/data/raw/<site>/`, where `<site>` is the host of the URL given on the command line
with `:` replaced by `_`; the crawler (step 1) writes there too.

The commands below assume one folder that contains this package (`how-small-can-the-generator-be`),
`RAG-Maker` and `RagTester`, and are run from it. The `README.md` inside each `knowledge_base/`
describes the sources and is not part of the index, so it is not copied.

**C2** (served locally on port 8001):

```bash
(cd how-small-can-the-generator-be/corpora/c2_synthetic_site && python server.py) &   # http://localhost:8001/
(cd RAG-Maker/rag_pipeline && python main.py http://localhost:8001 --steps 1)          # crawl: pages and PDFs
for f in how-small-can-the-generator-be/corpora/c2_synthetic_site/knowledge_base/*.md; do
  [ "$(basename "$f")" = README.md ] || cp "$f" RAG-Maker/rag_pipeline/data/raw/localhost_8001/
done
(cd RAG-Maker/rag_pipeline && python main.py http://localhost:8001 --steps 2,3)        # extraction, chunking, embedding
```

**C1**: the original crawl read the published site, which has changed since; serve the commit
used instead (see `corpora/c1_portfolio/README.md`):

```bash
git clone https://github.com/follen99/ranauro.giuliano.git portfolio
git -C portfolio checkout 803911969f5221ddb312d6a1cdfc1087f6c2bdc6
(cd portfolio && python -m http.server 8002) &
(cd RAG-Maker/rag_pipeline && python main.py http://localhost:8002 --steps 1)
for f in how-small-can-the-generator-be/corpora/c1_portfolio/knowledge_base/*.md; do
  [ "$(basename "$f")" = README.md ] || cp "$f" RAG-Maker/rag_pipeline/data/raw/localhost_8002/
done
(cd RAG-Maker/rag_pipeline && python main.py http://localhost:8002 --steps 2,3)
```

The original crawl of C1 also reached two pages of `https://follen99.github.io/deepbase`; a
local crawl will not.

The index is stored by Qdrant in local mode under `rag_pipeline/data/vectorstore/`; no server
is needed. Every parameter of chunking, embedding and retrieval is a default of
`rag_pipeline/config.py` at the tag (summary in `config.md`); do not set the corresponding
environment variables.

### 4. Start the RAG system

For each corpus in turn:

```bash
cd RAG-Maker/rag_pipeline
python main.py http://localhost:8001 --steps 4     # backend on port 5000 (then an interactive prompt: leave it open)
python app.py http://localhost:8001 --port 8080    # in a second terminal: web interface, port 8080
```

(Use `http://localhost:8002` for C1.)

Choose the generator from the interface's settings: the change restarts the chatbot, which also
empties its conversation history. For the cloud reference set the provider to Google with
`GOOGLE_API_KEY` and the model `gemma-4-31b-it`.

### 5. Run the questions and the judge with RagTester

1. Configure RagTester: copy `.env.example` to `.env` and set `PORT=5050` (port 5000 is taken by
   RAG-Maker's backend), `LLM_PROVIDER=google`, `GOOGLE_API_KEY` and
   `GOOGLE_MODEL=models/gemini-3.1-flash-lite-preview`; then `python run.py`.
2. Create a project whose endpoint is **RAG-Maker's interface**, `http://localhost:8080`, not
   the backend. RagTester first tries the stateless `/v1/chat/completions` and falls back to
   `/api/chat`; only the interface lacks the former, so only through it do the calls go through
   `/api/chat` with its three-exchange conversation history, as in the study.
3. Import the golden dataset of the corpus. RagTester expects `query` and `expected_answer`:

   ```bash
   python -c "import json,sys; print(json.dumps({'mode': 'replace', 'items': [{'query': r['question'], 'expected_answer': r['reference_answer'], 'category': r['category']} for r in map(json.loads, open(sys.argv[1], encoding='utf-8'))]}))" how-small-can-the-generator-be/data/golden/c2_synthetic_site.jsonl > import.json
   curl -X POST -H "Content-Type: application/json" --data @import.json http://localhost:5050/api/projects/<id>/dataset/import
   ```

   `<id>` is the project's number in RagTester (`GET http://localhost:5050/api/projects/`).

4. For each generator: select it in RAG-Maker (step 4), create a run in RagTester with top-K 4
   and the generator's name, execute it, then *Evaluate* it (judge temperature 0.2, RagTester's
   default).
5. From RagTester's *Compare* view, export the comparison of the seven runs of each corpus as
   JSON, then rebuild the data and compare with the paper:

   ```bash
   python scripts/build_from_exports.py <C1 export.json> <C2 export.json>   # overwrites data/
   python scripts/reproduce_paper.py                                       # mismatches = differences from the paper
   ```

   Work on a copy of this repository: `build_from_exports.py` overwrites `data/`.

### What to expect

The generators sample at temperature 0.6 and each configuration was run once, so a new run will
not reproduce the published answers. Expect mean qualities within a few points of the paper's
and the same qualitative results: the empty corridor between the 3–4.7B generators and those
below 2B, the ranking, and the systematic refusals of `llama3.2:1b`. Two parts of the index
cannot be rebuilt byte for byte: the crawler's output (the crawler and the sites may behave
differently today) and, for C1, the two DeepBase pages. The exact chunks every generator
received are in `data/answers/*.jsonl` for comparison.

## Contents

| Path | What it is |
|---|---|
| `data/golden/` | the two golden datasets: 100 questions each, with reference answer and category |
| `data/answers/` | the 1,400 generated answers (7 generators × 2 corpora × 100), with latency, output tokens, the retrieved chunks and their similarity scores, and the judge's four scores |
| `data/runs.csv` | one row per run: generator, timestamp, embedding model, top-K, judge, hardware |
| `prompts/` | the exact generator and judge prompts |
| `config.md` | pipeline parameters, generators, code versions, conversation history |
| `corpora/c1_portfolio/` | the first corpus (the first author's public portfolio site): pointer to the exact commit |
| `corpora/c2_synthetic_site/` | the second corpus: a synthetic site about a fictional company, with its local server |
| `corpora/*/knowledge_base/` | the hand-written Markdown sources indexed for each corpus, and how the index was built |
| `scripts/reproduce_paper.py` | L1: recomputes every table, figure and number of the paper and checks it against the paper |
| `scripts/rejudge.py` | L2: re-judges the published answers with the study's judge and prompts |
| `scripts/build_from_exports.py` | rebuilds `data/` from RagTester's exports (L3) |
| `CITATION.cff` | citation metadata |
| `LICENSE-DATA`, `LICENSE-CODE` | licenses (CC BY-SA 4.0, GNU AGPL v3.0) |

All questions, reference answers and generated answers are in Italian.

## Data format

`data/golden/<corpus>.jsonl`, one question per line:

```json
{"id": "...", "category": "standard | factual | reformulation | multi_hop | negation",
 "question": "...", "reference_answer": "..."}
```

`data/answers/<corpus>.jsonl`, one answer per line:

```json
{"corpus": "c1_portfolio", "generator": "llama3.2:3b", "id": "...", "category": "...",
 "question": "...", "reference_answer": "...", "answer": "...",
 "latency_sec": 0.0, "output_tokens": 0,
 "retrieved_contexts": [{"text": "...", "score": 0.0, "title": "...", "url": "..."}],
 "judge": {"model": "gemini-3.1-flash-lite-preview", "answer_correctness": 0,
           "faithfulness": 0, "context_relevance": 0, "answer_relevance": 0}}
```

`retrieved_contexts` lists the chunks the generator received, in order, as RAG-Maker returned
them: `title` is the document title or the chunk id; `url` is empty for the hand-written
sources in `corpora/*/knowledge_base/` and holds the page address for the crawler's output. The
judge received text, title and URL of each chunk.

Judge scores are integers from 0 to 100; an answer the judge could not score has -1 on all four
(5 answers, all on C2). How they are aggregated into the quality measure reported in the paper
is described there and in `scripts/reproduce_paper.py`.

## Known limitations

- **One run per configuration**, at generation temperature 0.6: sampling variability was not
  measured.
- **Conversation history**: the generator calls of a run were not independent; from the fourth
  question on, the prompt also held the three previous exchanges (`config.md`).
- **Duplicate content in the index**: the hand-written sources and the crawler's output overlap;
  for 98 (C1) and 97 (C2) of the 100 questions the four retrieved chunks include two copies of
  the same page (`corpora/*/knowledge_base/README.md`).
- **Golden datasets**: generated by an external frontier LLM, not among the generators under
  study; the exact model was not recorded.
- **Judge**: a single LLM judge (`gemini-3.1-flash-lite-preview`, a preview model), without
  human annotation.
- **Code versions**: the four C2 runs of May 2026 used RAG-Maker at commit `84fe65f` or a later
  one; the exact commit was not recorded (`config.md`).
- **C1 retrieval exception**: the `gemma4-uncensored` run on C1 received different chunks on 31
  questions (`config.md`); every other run of a corpus received the same context per question.

## License

- Data, prompts, corpora and documentation: [CC BY-SA 4.0](LICENSE-DATA).
- Code in `scripts/`: [GNU AGPL v3.0](LICENSE-CODE).
- RAG-Maker and RagTester are released under the GNU AGPL v3.0 as well.

The C1 corpus is the first author's public portfolio site; its content, including the personal
information it contains, is published here with the author's consent.

## How to cite

Cite the paper (reference to be completed on acceptance) and this package, archived on Zenodo:

- all versions, always resolving to the latest:
  [10.5281/zenodo.25018025](https://doi.org/10.5281/zenodo.25018025);
- version 1.0.2 is the one described in the paper (its own DOI is listed on the Zenodo page
  reached through the DOI above).

Earlier versions: 1.0.0 (10.5281/zenodo.25018026) lacks the knowledge-base sources, the
re-judgement script and the replication guide; 1.0.1 (10.5281/zenodo.25018100) lacks the
reanalysis checks on refusals after a refusal (276 checks instead of 280). Use 1.0.2 or later.
The metadata are in [`CITATION.cff`](CITATION.cff).
