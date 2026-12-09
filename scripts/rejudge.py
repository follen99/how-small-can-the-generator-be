#!/usr/bin/env python3
"""Re-judge the published answers with the study's LLM judge (replication level L2).

Usage:
    python scripts/rejudge.py --dry-run [--show N]
    python scripts/rejudge.py [--model M] [--corpus C] [--generator G] [--limit N] [--out FILE]
    python scripts/rejudge.py --compare FILE

--dry-run   builds the 1,400 judge prompts without calling any API, checks that the prompt
            template is the one RagTester used in the study (hash below) and prints counts;
            --show N also prints the N-th prompt (0-based, in file order).
(default)   sends each prompt to the Google Gemini API and appends the scores to FILE
            (default: results/rejudge-<model>.jsonl). The API key is read from the environment
            variable GOOGLE_API_KEY. The run is resumable: answers already in FILE are skipped.
--compare   prints, for each corpus and generator, the mean quality given by the original judge
            and by the re-judgement, and the mean absolute difference per answer.

Standard library only.

The judge call reproduces RagTester at tag `paper1-tkde` (app/services/evaluator.py and
app/services/llm_client.py):

- prompt: prompts/judge_prompt.txt with {query}, {expected_answer}, {generated_answer},
  {contexts} and {context_note} filled in one pass. {contexts} joins with a blank line, for each
  retrieved chunk in order, its text, title and URL, skipping empty strings: RagTester passed
  the judge every string field of the chunk as RAG-Maker returned it (keys in alphabetical
  order: score, text, title, url; the numeric score is skipped). {context_note} is empty: every
  chunk in this study carries its text.
- model `gemini-3.1-flash-lite-preview`, temperature 0.2, at most 2,048 output tokens; a reply
  that is not valid JSON is retried up to three times (the second and third time with 1,024 and
  2,048 output tokens), then scored -1 on all four metrics, as RagTester did;
- scores: integers 0-100, coerced as RagTester did (a value written on a 0-1 scale is rescaled);
- a reply with the same value, 0 or 1, on all four metrics is suspicious: the answer is judged a
  second time and, if the second judgement differs, the second one is kept.

The judge is a preview model and may be withdrawn by Google; `--model` accepts another one, but
the result then measures a different judge.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ["c1_portfolio", "c2_synthetic_site"]
METRICS = ["answer_correctness", "context_relevance", "faithfulness", "answer_relevance"]
DEFAULT_MODEL = "gemini-3.1-flash-lite-preview"
TEMPERATURE = 0.2
# sha256 (first 12 hex digits) of RagTester's _EVAL_PROMPT, identical in every commit from
# de2b545 (2026-05-12) to the tag paper1-tkde (64aebf7).
RAGTESTER_PROMPT_HASH = "f753d91c2da1"
PLACEHOLDERS = ("query", "expected_answer", "generated_answer", "contexts", "context_note")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_MAX_OUTPUT_TOKENS = {1: 2048, 2: 1024, 3: 2048}


# ---- Prompt ------------------------------------------------------------------------------------

def load_template():
    template = (ROOT / "prompts" / "judge_prompt.txt").read_text(encoding="utf-8")
    # Back to the str.format source RagTester hashed: escape every brace, then restore the
    # five placeholders.
    source = template.replace("{", "{{").replace("}", "}}")
    for p in PLACEHOLDERS:
        source = source.replace("{{" + p + "}}", "{" + p + "}")
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]
    return template, digest


def contexts_text(contexts):
    parts = []
    for c in contexts:
        for key in ("text", "title", "url"):
            v = c.get(key)
            if isinstance(v, str) and v.strip():
                parts.append(v)
    return "\n\n".join(parts) if parts else "No contexts retrieved"


def build_prompt(template, row):
    if not any((c.get("text") or "").strip() for c in row["retrieved_contexts"]):
        sys.exit(f"{row['corpus']} {row['generator']} {row['id']}: a chunk without text; "
                 "this study has none, so the data file is not the published one")
    values = {
        "query": row["question"],
        "expected_answer": row["reference_answer"],
        "generated_answer": row["answer"] or "",
        "contexts": contexts_text(row["retrieved_contexts"]),
        "context_note": "",
    }
    pattern = r"\{(" + "|".join(PLACEHOLDERS) + r")\}"
    return re.sub(pattern, lambda m: values[m.group(1)], template)


def load_answers(corpus=None, generator=None):
    rows = []
    for c in CORPORA:
        if corpus and c != corpus:
            continue
        path = ROOT / "data" / "answers" / f"{c}.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if generator is None or r["generator"] == generator:
                    rows.append(r)
    return rows


def key(r):
    return (r["corpus"], r["generator"], str(r["id"]))


# ---- Judge call --------------------------------------------------------------------------------

def call_gemini(model, api_key, prompt, max_output_tokens):
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": TEMPERATURE, "maxOutputTokens": max_output_tokens},
    }).encode("utf-8")
    req = urllib.request.Request(API.format(model=model), data=body, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": api_key})
    for wait in (0, 10, 30, 60, 120, 300):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                sys.exit(f"Gemini API error {e.code}: {e.read().decode('utf-8', 'replace')[:500]}")
            print(f"  HTTP {e.code}, retrying", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"  {e}, retrying", file=sys.stderr)
    else:
        sys.exit("Gemini API unreachable after several retries")
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    answer = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    thought = "".join(p.get("text", "") for p in parts if p.get("thought"))
    return (answer.strip() or thought.strip())


def extract_json(text):
    text = text.strip()
    candidates = [text]
    cleaned = re.sub(r"\s*```\s*$", "", re.sub(r"^```(?:json)?\s*", "", text)).strip()
    candidates.append(cleaned)
    candidates += re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", cleaned, re.DOTALL)
    for c in candidates:
        try:
            value = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def coerce_score(value):
    try:
        if value is None:
            return 0
        f = float(value)
        if isinstance(value, float) and 0.0 <= f <= 1.0:
            return int(round(f * 100))
        if isinstance(value, str) and "." in value and 0.0 <= f <= 1.0:
            return int(round(f * 100))
        return max(0, min(100, int(f)))
    except (TypeError, ValueError):
        return 0


def judge_once(model, api_key, prompt):
    parse_error_seen = False
    for attempt in (1, 2, 3):
        budget = RETRY_MAX_OUTPUT_TOKENS[attempt] if parse_error_seen else 2048
        parsed = extract_json(call_gemini(model, api_key, prompt, budget))
        if parsed:
            return {m: max(0, min(100, coerce_score(parsed.get(m, 0)))) for m in METRICS}
        parse_error_seen = True
    return {m: -1 for m in METRICS}


def judge(model, api_key, prompt):
    scores = judge_once(model, api_key, prompt)
    values = [scores[m] for m in METRICS]
    if all(v == -1 for v in values):          # failed: RagTester recorded it, no second round
        return scores
    if len(set(values)) == 1 and values[0] in (0, 1):   # suspicious: ask a second judgement
        return judge_once(model, api_key, prompt)
    return scores


# ---- Commands ----------------------------------------------------------------------------------

def dry_run(show):
    template, digest = load_template()
    ok = digest == RAGTESTER_PROMPT_HASH
    print(f"judge prompt hash {digest}: "
          + ("matches RagTester" if ok else f"DIFFERS from RagTester ({RAGTESTER_PROMPT_HASH})"))
    rows = load_answers()
    prompts = [build_prompt(template, r) for r in rows]
    lengths = [len(p) for p in prompts]
    per_corpus = defaultdict(int)
    for r in rows:
        per_corpus[r["corpus"]] += 1
    print(f"{len(prompts)} prompts ({dict(per_corpus)}); length {min(lengths)}-{max(lengths)} "
          f"characters, mean {mean(lengths):.0f}")
    if show is not None:
        r = rows[show]
        print(f"\n--- prompt {show}: {r['corpus']} / {r['generator']} / question {r['id']} ---\n")
        print(prompts[show])
    return 0 if ok else 1


def run(args):
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        sys.exit("Set GOOGLE_API_KEY to a Google AI Studio key")
    template, digest = load_template()
    if digest != RAGTESTER_PROMPT_HASH:
        sys.exit(f"prompts/judge_prompt.txt differs from RagTester's prompt ({digest})")
    out = Path(args.out or ROOT / "results" / f"rejudge-{args.model.replace('/', '_')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {key(json.loads(l)) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()}
    todo = [r for r in load_answers(args.corpus, args.generator) if key(r) not in done]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(done)} answers already judged in {out}; {len(todo)} to judge with {args.model}")
    with out.open("a", encoding="utf-8", newline="\n") as f:
        for i, r in enumerate(todo, 1):
            scores = judge(args.model, api_key, build_prompt(template, r))
            f.write(json.dumps({"corpus": r["corpus"], "generator": r["generator"], "id": r["id"],
                                "judge": {"model": args.model, **scores}}) + "\n")
            f.flush()
            if i % 25 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)}")
            time.sleep(args.sleep)
    return 0


def quality(scores):
    values = [scores[m] for m in METRICS]
    return None if all(v == -1 for v in values) else mean(values)


def compare(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    new = {key(r): quality(r["judge"]) for r in (json.loads(l) for l in lines if l.strip())}
    groups = defaultdict(list)
    for r in load_answers():
        if key(r) in new:
            groups[(r["corpus"], r["generator"])].append((quality(r["judge"]), new[key(r)]))
    print(f"{'corpus':<18} {'generator':<50} {'n':>4} {'Q orig':>7} {'Q new':>7} {'diff':>6} {'|d| per answer':>15}")
    for (corpus, gen), pairs in sorted(groups.items()):
        both = [(a, b) for a, b in pairs if a is not None and b is not None]
        if not both:
            continue
        qa, qb = mean(a for a, _ in both), mean(b for _, b in both)
        mad = mean(abs(a - b) for a, b in both)
        print(f"{corpus:<18} {gen:<50} {len(both):>4} {qa:>7.1f} {qb:>7.1f} {qb - qa:>+6.1f} {mad:>15.1f}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--show", type=int)
    ap.add_argument("--compare")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--corpus", choices=CORPORA)
    ap.add_argument("--generator")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds between calls")
    ap.add_argument("--out")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # answers and chunks contain emoji
    if args.dry_run:
        return dry_run(args.show)
    if args.compare:
        return compare(args.compare)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
