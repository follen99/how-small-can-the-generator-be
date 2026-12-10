#!/usr/bin/env python3
"""Recompute every number, table and figure of the paper from the published answers.

Usage:
    python scripts/reproduce_paper.py            # print the tables and the check summary
    python scripts/reproduce_paper.py --quiet    # print only the check summary

Input: data/answers/<corpus>.jsonl (the 1,400 judged answers). Standard library only.

Each quantity is compared with the value printed in the paper; the script ends with
"N/N checks passed" and exits with status 1 if any check fails. Conventions, as in the paper:

- Mean quality of an answer = mean of its four judge scores (0-100). An answer the judge did
  not score has -1 on all four metrics: it is treated as missing, not as zero, and excluded
  from every mean (5 answers, all on C2).
- Mean quality of a run = mean over its scored answers.
- Throughput (tok/s) = mean output tokens / mean latency, both over all answers of the run.
- Efficiency (Q/s) = mean quality / mean latency.
- An answer abstains when it contains the refusal formula "non ho informazioni" (the answers
  are in Italian; case-insensitive, anywhere in the answer). An abstention is a *full refusal*
  when the whole answer is at most 150 characters long, otherwise it is a *gap declared*
  inside an otherwise complete answer. An abstention is legitimate only on a negation question.
- Printed values are rounded half up. A value lying exactly halfway (94.25 at one decimal) may
  appear in the paper rounded either way; the check accepts both.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from decimal import Decimal, ROUND_HALF_DOWN, ROUND_HALF_UP
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
CORPORA = {"c1_portfolio": "C1", "c2_synthetic_site": "C2"}
METRICS = ["answer_correctness", "context_relevance", "faithfulness", "answer_relevance"]
CATEGORIES = ["standard", "factual", "reformulation", "multi_hop", "negation"]
REFUSAL = "non ho informazioni"
FULL_REFUSAL_MAX_CHARS = 150

# Generator id in the data -> (label used in the paper, parameters in billions)
GENERATORS = {
    "gemma-4-31b-it": ("gemma-4-31b-it", 31.0),
    "qwen3.5:4b-q4_K_M": ("qwen3.5:4b", 4.7),
    "phi3.5:3.8b": ("phi3.5:3.8b", 3.8),
    "llama3.2:3b": ("llama3.2:3b", 3.2),
    "tripolskypetr/gemma4-uncensored-aggressive:latest": ("gemma4-uncensored", 4.6),
    "qwen3.5:0.8b-q8_0": ("qwen3.5:0.8b", 0.87),
    "llama3.2:1b": ("llama3.2:1b", 1.2),
}
ORDER = [v[0] for v in GENERATORS.values()]  # order of the paper's tables (quality on C1)

# ---- Values printed in the paper -------------------------------------------------------------
# Table "Aggregate results": Corr, Ctx, Faith, Ans, Qbar, latency (s)
PAPER_AGGREGATE = {
    "C1": {"gemma-4-31b-it": (94.2, 93.7, 99.8, 98.7, 96.6, 14.36),
           "qwen3.5:4b": (88.5, 86.8, 96.1, 99.2, 92.7, 17.97),
           "phi3.5:3.8b": (81.2, 82.8, 88.5, 92.7, 86.3, 13.53),
           "llama3.2:3b": (73.3, 84.5, 82.4, 86.5, 81.7, 3.94),
           "gemma4-uncensored": (73.0, 82.3, 78.3, 90.7, 81.1, 3.77),
           "qwen3.5:0.8b": (66.3, 83.8, 70.4, 83.8, 76.1, 2.51),
           "llama3.2:1b": (50.7, 83.5, 66.5, 55.4, 64.0, 2.70)},
    "C2": {"gemma-4-31b-it": (96.5, 97.6, 97.7, 95.7, 96.8, 13.58),
           "qwen3.5:4b": (91.8, 96.0, 94.8, 97.8, 95.1, 23.15),
           "phi3.5:3.8b": (86.2, 96.2, 86.2, 96.2, 91.2, 14.29),
           "llama3.2:3b": (79.0, 95.0, 82.8, 90.8, 86.9, 3.90),
           "gemma4-uncensored": (76.5, 94.4, 79.6, 98.2, 87.2, 3.20),
           "qwen3.5:0.8b": (69.1, 95.9, 62.8, 85.2, 78.3, 2.68),
           "llama3.2:1b": (44.5, 94.8, 51.2, 50.8, 60.3, 2.09)},
}
# Table "Throughput and efficiency": tok/s, Q/s
PAPER_EFFICIENCY = {
    "C1": {"qwen3.5:0.8b": (17.7, 30.3), "llama3.2:1b": (24.4, 23.7),
           "gemma4-uncensored": (8.2, 21.5), "llama3.2:3b": (6.8, 20.7),
           "gemma-4-31b-it": (11.4, 6.7), "phi3.5:3.8b": (4.2, 6.4), "qwen3.5:4b": (2.5, 5.2)},
    "C2": {"qwen3.5:0.8b": (14.4, 29.2), "llama3.2:1b": (24.9, 28.9),
           "gemma4-uncensored": (4.1, 27.2), "llama3.2:3b": (9.5, 22.3),
           "gemma-4-31b-it": (10.3, 7.1), "phi3.5:3.8b": (2.4, 6.4), "qwen3.5:4b": (0.9, 4.1)},
}
# Table "Mean quality per category", columns in ORDER
PAPER_CATEGORY = {
    "C1": {"standard": [97.2, 96.8, 92.5, 87.5, 92.2, 89.4, 82.9],
           "factual": [98.8, 95.0, 89.7, 93.4, 90.6, 90.6, 75.0],
           "reformulation": [95.0, 87.1, 82.3, 70.4, 78.8, 69.9, 31.9],
           "multi_hop": [93.3, 90.6, 85.8, 72.1, 78.8, 65.0, 41.6],
           "negation": [98.8, 93.8, 81.2, 84.9, 65.0, 65.3, 88.8]},
    "C2": {"standard": [100.0, 94.4, 96.2, 94.4, 98.1, 82.8, 61.9],
           "factual": [100.0, 100.0, 96.6, 90.9, 100.0, 93.1, 76.9],
           "reformulation": [98.1, 97.0, 87.2, 92.5, 93.8, 75.6, 46.2],
           "multi_hop": [97.0, 97.2, 93.4, 78.2, 90.9, 70.0, 46.6],
           "negation": [88.7, 86.9, 82.8, 78.4, 49.3, 68.8, 70.0]},
}
# Mean output tokens per answer quoted in the text (RQ2): cloud reference 139-163, qwen3.5:4b 44/22
PAPER_TOKENS = {"C1": {"gemma-4-31b-it": 163, "qwen3.5:4b": 44},
                "C2": {"gemma-4-31b-it": 139, "qwen3.5:4b": 22}}
# Figure "Where the abstentions go": (legitimate, full refusal improper, gap declared improper)
PAPER_ABSTENTION = {
    "C1": {"llama3.2:1b": (20, 28, 16), "qwen3.5:0.8b": (10, 5, 1), "gemma4-uncensored": (0, 0, 0),
           "llama3.2:3b": (15, 6, 4), "phi3.5:3.8b": (3, 0, 8), "qwen3.5:4b": (8, 2, 0),
           "gemma-4-31b-it": (20, 0, 15)},
    "C2": {"llama3.2:1b": (14, 25, 14), "qwen3.5:0.8b": (9, 1, 6), "gemma4-uncensored": (0, 0, 0),
           "llama3.2:3b": (17, 0, 6), "phi3.5:3.8b": (16, 0, 1), "qwen3.5:4b": (15, 1, 0),
           "gemma-4-31b-it": (20, 0, 3)},
}
PAPER_RETRIEVAL_MEAN = {"C1": 56.92, "C2": 55.60}      # every run but the exception below
PAPER_RETRIEVAL_EXCEPTION = ("C1", "gemma4-uncensored", 54.21, 31, 16, 1)  # mean, diff, reord, 3-chunk
PAPER_SKIPPED = {"C1": 0, "C2": 5}
PAPER_BANDS = {"C1": 5.0, "C2": 8.6}                    # empty quality corridor (Fig. 1)
# Section "Retrieval Control": questions whose four chunks hold two copies of the same page,
# and mean number of distinct pages among the four chunks
PAPER_DUPLICATES = {"C1": (98, 1.9), "C2": (97, 2.5)}
# Limitation "Conversation history": llama3.2:1b, answerable questions whose previous question
# (in run order, i.e. by id) has the same category: % refusals after a refusal, after an answer
PAPER_REFUSAL_AFTER = {"C1": (78, 29), "C2": (62, 33)}

# Page of a retrieved chunk. A chunk with a URL comes from the crawler: its page is the URL
# path (for C1, the project's name). A chunk without a URL comes from a hand-written source in
# corpora/*/knowledge_base/: on C2 the chunk id starts with the file name, on C1 the title is
# the file's first heading.
from urllib.parse import urlparse  # noqa: E402
KB_PAGE = {
    "C2": {"api.md": "/tech/api", "blog.md": "/resources/blog", "careers.md": "/company/careers",
           "case-studies.md": "/case-studies", "index.md": "/", "pricing.md": "/pricing",
           "stack.md": "/tech/stack", "webinars.md": "/resources/webinars"},
    "C1": {"DeepBase": "deepbase", "Documentazione Approfondita: RAG Pipeline": "rag-chatbot-pipeline",
           "KeepAlive": "keepalive", "OpenAndEat": "vending-locator", "📚 Appunti": "appunti",
           "🤖 FollyVintedBot": "vinted-bot", "🧠 Allen Paradise": "allen-paradise"},
}


def page_of(corpus, chunk):
    """(page, origin) of a retrieved chunk; origin is 'crawler' or 'source'."""
    if chunk.get("url"):
        path = urlparse(chunk["url"]).path or "/"
        if corpus == "C1" and "/projects/" in path:
            path = path.rsplit("/", 1)[-1]
        return path, "crawler"
    title = chunk.get("title", "")
    if corpus == "C2":
        name = title.split("__")[0]
        return KB_PAGE["C2"].get(name, name), "source"
    for prefix, page in KB_PAGE["C1"].items():
        if title.startswith(prefix):
            return page, "source"
    return title, "source"
PAPER_DELTA_C2_C1 = {"gemma4-uncensored": 6.1, "llama3.2:3b": 5.2, "phi3.5:3.8b": 4.9,
                     "gemma-4-31b-it": 0.2, "llama3.2:1b": -3.7}


def hu(x, decimals=1, rounding=ROUND_HALF_UP):
    """Round to `decimals` places (half up by default) and return the string."""
    q = Decimal(1).scaleb(-decimals)
    return str(Decimal(repr(round(x, 9))).quantize(q, rounding=rounding))


class Checks:
    def __init__(self):
        self.rows = []

    def eq(self, name, got, expected, decimals=1):
        # A value exactly halfway (e.g. 94.25 at one decimal) is printed in the paper either way,
        # depending on floating-point noise in the tool that produced it: both are accepted.
        expected_str = hu(expected, decimals)
        ok = expected_str in (hu(got, decimals), hu(got, decimals, ROUND_HALF_DOWN))
        self.rows.append((ok, f"{name}: {hu(got, decimals)} (paper {expected_str})"))

    def count(self, name, got, expected):
        self.rows.append((got == expected, f"{name}: {got} (paper {expected})"))

    def report(self):
        failed = [t for ok, t in self.rows if not ok]
        print(f"\n{len(self.rows) - len(failed)}/{len(self.rows)} checks passed")
        for t in failed:
            print(f"  MISMATCH  {t}")
        return not failed


def load():
    data = {}
    for corpus, label in CORPORA.items():
        rows = [json.loads(line) for line in
                (ROOT / "data" / "answers" / f"{corpus}.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()]
        for r in rows:
            r["gen"] = GENERATORS[r["generator"]][0]
            scores = [r["judge"][m] for m in METRICS]
            r["skipped"] = all(s == -1 for s in scores)
            r["quality"] = None if r["skipped"] else mean(scores)
            text = (r["answer"] or "").strip()
            r["abstains"] = REFUSAL in text.lower()
            r["full_refusal"] = r["abstains"] and len(text) <= FULL_REFUSAL_MAX_CHARS
        data[label] = rows
    return data


def by_gen(rows):
    out = defaultdict(list)
    for r in rows:
        out[r["gen"]].append(r)
    return out


def fmt_row(cells, widths):
    return "  ".join(str(c).rjust(w) if i else str(c).ljust(w) for i, (c, w) in enumerate(zip(cells, widths)))


def main():
    quiet = "--quiet" in sys.argv
    say = (lambda *a: None) if quiet else print
    data = load()
    c = Checks()
    qbar = {}

    for corpus, rows in data.items():
        g = by_gen(rows)
        c.count(f"{corpus} answers", len(rows), 700)
        c.count(f"{corpus} unscored answers", sum(r["skipped"] for r in rows), PAPER_SKIPPED[corpus])

        # --- Aggregate table and efficiency table
        say(f"\n== {corpus}: aggregate results (Table 'Aggregate Results per Generator')")
        w = [18, 6, 6, 6, 6, 6, 8, 7, 6]
        say(fmt_row(["generator", "Corr", "Ctx", "Faith", "Ans", "Qbar", "Lat(s)", "tok/s", "Q/s"], w))
        qbar[corpus] = {}
        for gen in ORDER:
            rs = g[gen]
            scored = [r for r in rs if not r["skipped"]]
            metr = [mean(r["judge"][m] for r in scored) for m in METRICS]
            q = mean(r["quality"] for r in scored)
            lat = mean(r["latency_sec"] for r in rs)
            tps = mean(r["output_tokens"] for r in rs) / lat
            qps = q / lat
            qbar[corpus][gen] = q
            say(fmt_row([gen, *(hu(x) for x in metr), hu(q), hu(lat, 2),
                         hu(tps), hu(qps)], w))
            exp = PAPER_AGGREGATE[corpus][gen]
            for name, got, e in zip(["Corr", "Ctx", "Faith", "Ans", "Qbar"], [*metr, q], exp[:5]):
                c.eq(f"{corpus} {gen} {name}", got, e)
            c.eq(f"{corpus} {gen} latency", lat, exp[5], 2)
            c.eq(f"{corpus} {gen} tok/s", tps, PAPER_EFFICIENCY[corpus][gen][0])
            c.eq(f"{corpus} {gen} Q/s", qps, PAPER_EFFICIENCY[corpus][gen][1])
            if gen in PAPER_TOKENS[corpus]:
                c.eq(f"{corpus} {gen} mean output tokens",
                     mean(r["output_tokens"] for r in rs), PAPER_TOKENS[corpus][gen], 0)

        # --- Size classes (Fig. 1, empty corridor)
        mid = [qbar[corpus][x] for x in ORDER if 3.0 <= params(x) <= 5.0]
        small = [qbar[corpus][x] for x in ORDER if params(x) < 2.0]
        gap = min(mid) - max(small)
        say(f"\n{corpus}: 3-4B class {hu(min(mid))}-{hu(max(mid))}, below 2B {hu(min(small))}-"
            f"{hu(max(small))}, empty corridor {'+' if gap >= 0 else ''}{hu(gap)} (Fig. 1)")
        c.eq(f"{corpus} empty corridor", gap, PAPER_BANDS[corpus])

        # --- Category table
        say(f"\n== {corpus}: mean quality per category (Table 'Mean Quality per Question Category')")
        w = [14] + [8] * len(ORDER)
        say(fmt_row(["category"] + [x[:8] for x in ORDER], w))
        for cat in CATEGORIES:
            vals = [mean(r["quality"] for r in g[gen] if r["category"] == cat and not r["skipped"])
                    for gen in ORDER]
            say(fmt_row([cat] + [hu(v) for v in vals], w))
            for gen, v, e in zip(ORDER, vals, PAPER_CATEGORY[corpus][cat]):
                c.eq(f"{corpus} {gen} {cat}", v, e)

        # --- Abstentions (Fig. 'Where the abstentions go')
        say(f"\n== {corpus}: abstentions (legitimate / full refusal on answerable / gap declared)")
        for gen in ORDER:
            rs = g[gen]
            legit = sum(r["abstains"] and r["category"] == "negation" for r in rs)
            full = sum(r["full_refusal"] and r["category"] != "negation" for r in rs)
            gapd = sum(r["abstains"] and not r["full_refusal"] and r["category"] != "negation" for r in rs)
            say(f"  {gen:18s} {legit:3d} {full:3d} {gapd:3d}   total {legit + full + gapd}")
            for name, got, e in zip(["legitimate", "full refusal", "gap declared"],
                                    [legit, full, gapd], PAPER_ABSTENTION[corpus][gen]):
                c.count(f"{corpus} {gen} {name}", got, e)

        # --- Retrieval constancy
        say(f"\n== {corpus}: retrieval (mean similarity score of the retrieved chunks)")
        ref = {r["id"]: r["retrieved_contexts"] for r in g["gemma-4-31b-it"]}
        for gen in ORDER:
            rs = g[gen]
            m = mean(ch["score"] for r in rs for ch in r["retrieved_contexts"])
            diff = reord = short = 0
            for r in rs:
                a = [x["text"] for x in r["retrieved_contexts"]]
                b = [x["text"] for x in ref[r["id"]]]
                short += len(a) < 4
                if sorted(a) != sorted(b):
                    diff += 1
                elif a != b:
                    reord += 1
            say(f"  {gen:18s} mean {hu(m, 2)}  different chunks {diff:3d}  reordered {reord:3d}  "
                f"fewer than 4 chunks {short}")
            exc = PAPER_RETRIEVAL_EXCEPTION
            if (corpus, gen) == exc[:2]:
                c.eq(f"{corpus} {gen} retrieval mean", m, exc[2], 2)
                c.count(f"{corpus} {gen} questions with different chunks", diff, exc[3])
                c.count(f"{corpus} {gen} questions with reordered chunks", reord, exc[4])
                c.count(f"{corpus} {gen} questions with three chunks", short, exc[5])
            elif gen != "gemma-4-31b-it":
                c.eq(f"{corpus} {gen} retrieval mean", m, PAPER_RETRIEVAL_MEAN[corpus], 2)
                c.count(f"{corpus} {gen} questions with a different context", diff + reord, 0)

        # --- Duplicate content in the index (Section "Retrieval Control")
        twice, pages = 0, []
        for r in g["gemma-4-31b-it"]:   # same context as every other run but the C1 exception
            origins = defaultdict(set)
            for ch in r["retrieved_contexts"]:
                page, origin = page_of(corpus, ch)
                origins[page].add(origin)
            twice += any(len(o) == 2 for o in origins.values())
            pages.append(len(origins))
        say(f"\n== {corpus}: questions whose chunks hold two copies of a page {twice}, "
            f"mean distinct pages {hu(mean(pages))}")
        c.count(f"{corpus} questions with two copies of a page", twice, PAPER_DUPLICATES[corpus][0])
        c.eq(f"{corpus} mean distinct pages per question", mean(pages), PAPER_DUPLICATES[corpus][1])

        # --- Refusal after refusal (limitation "Conversation history")
        rs = sorted(g["llama3.2:1b"], key=lambda r: int(r["id"]))
        after = {True: [], False: []}
        for prev, cur in zip(rs, rs[1:]):
            if cur["category"] != "negation" and cur["category"] == prev["category"]:
                after[prev["abstains"]].append(cur["abstains"])
        pct = {k: 100 * sum(v) / len(v) for k, v in after.items()}
        say(f"\n== {corpus}: llama3.2:1b refuses after a refusal {sum(after[True])}/{len(after[True])} "
            f"({hu(pct[True], 0)}%), after an answer {sum(after[False])}/{len(after[False])} "
            f"({hu(pct[False], 0)}%)")
        c.eq(f"{corpus} llama3.2:1b refusals after a refusal (%)", pct[True], PAPER_REFUSAL_AFTER[corpus][0], 0)
        c.eq(f"{corpus} llama3.2:1b refusals after an answer (%)", pct[False], PAPER_REFUSAL_AFTER[corpus][1], 0)

        # --- Single questions quoted in the text
        say(f"\n== {corpus}: questions quoted in the text")
        per_q = defaultdict(dict)
        for r in rows:
            if not r["skipped"]:
                per_q[r["id"]][r["gen"]] = r["quality"]
        if corpus == "C1":
            # widest spread: the cloud reference at 100, every other generator far below
            qid = max(per_q, key=lambda i: per_q[i].get("gemma-4-31b-it", 0)
                      - max(v for k, v in per_q[i].items() if k != "gemma-4-31b-it"))
            others = [v for k, v in per_q[qid].items() if k != "gemma-4-31b-it"]
            say(f"  question {qid}: gemma-4-31b-it {hu(per_q[qid]['gemma-4-31b-it'])}, "
                f"others {hu(min(others))}-{hu(max(others))}")
            c.eq("C1 widest-spread question, cloud reference", per_q[qid]["gemma-4-31b-it"], 100.0)
            c.eq("C1 widest-spread question, best other", max(others), 37.5)
            c.eq("C1 widest-spread question, worst other", min(others), 0.0)
        else:
            neg = [i for i in per_q if any(r["id"] == i and r["category"] == "negation" for r in rows)]
            qid = min(neg, key=lambda i: per_q[i].get("gemma4-uncensored", 100)
                      - min(per_q[i].get("phi3.5:3.8b", 0), per_q[i].get("gemma-4-31b-it", 0)))
            say(f"  negation question {qid}: phi3.5 {hu(per_q[qid]['phi3.5:3.8b'])}, cloud "
                f"{hu(per_q[qid]['gemma-4-31b-it'])}, gemma4-uncensored {hu(per_q[qid]['gemma4-uncensored'])}")
            c.eq("C2 per-token price question, phi3.5", per_q[qid]["phi3.5:3.8b"], 100.0)
            c.eq("C2 per-token price question, cloud reference", per_q[qid]["gemma-4-31b-it"], 100.0)
            c.eq("C2 per-token price question, gemma4-uncensored", per_q[qid]["gemma4-uncensored"], 6.2)
            corr = mean(r["judge"]["answer_correctness"] for r in g["gemma4-uncensored"]
                        if r["category"] == "negation" and not r["skipped"])
            say(f"  gemma4-uncensored correctness on negation questions: {hu(corr)}")
            c.eq("C2 gemma4-uncensored correctness on negation", corr, 12.5)

    # --- Robustness across corpora (RQ4)
    say("\n== C2 minus C1, mean quality (RQ4)")
    for gen in ORDER:
        d = qbar["C2"][gen] - qbar["C1"][gen]
        say(f"  {gen:18s} {'+' if d >= 0 else ''}{hu(d)}")
        if gen in PAPER_DELTA_C2_C1:
            c.eq(f"C2-C1 {gen}", d, PAPER_DELTA_C2_C1[gen])

    return 0 if c.report() else 1


def params(label):
    return {v[0]: v[1] for v in GENERATORS.values()}[label]


if __name__ == "__main__":
    sys.exit(main())
