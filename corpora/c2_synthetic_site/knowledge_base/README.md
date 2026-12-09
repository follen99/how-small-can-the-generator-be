# C2 — knowledge base

The index of C2 held two copies of the site's content:

1. **These eight Markdown files**, written by hand by the first author from the site's source:
   the complete text of each HTML page, including what the dynamic elements (accordions, tabs,
   lazy loading, modals) hide from a crawler. They were also the *oracle* of the crawler
   coverage test reported in the first author's thesis. Source: RAG-Maker, commit `1e64174`,
   `tests/website/oracle/` (removed from that repository in commit `7b86a6d`). They have no
   front matter, so their chunks carry an empty `url`, and their chunk ids start with the file
   name (`api.md__chunk_0000`).
2. **The output of RAG-Maker's crawler** (step 1) on the site served at
   `http://localhost:8001/`: one Markdown file per page (`http___localhost_8001_….md`, with the
   page URL in the front matter) and the PDF documents the crawler downloaded. This output was
   not preserved; running step 1 on the served site regenerates it, though not necessarily
   byte for byte.

Both went through the same extraction (step 2: boilerplate cleaning and semantic chunking) and
embedding (step 3). Every chunk a generator received is in `data/answers/c2_synthetic_site.jsonl`
(`retrieved_contexts`: text, score, title, url). Of the 2,800 retrieved contexts, 1,575 come from
these files, 1,176 from crawled pages and 49 from `docs/whitepaper-ai-2024.pdf`.

The retrieved chunks of these files match them exactly, except for the lines that step 2
removes as boilerplate (for instance the repeated `**Metriche:**` and code fences).
