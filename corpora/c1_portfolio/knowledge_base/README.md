# C1 — knowledge base

The index of C1 held two copies of the site's content:

1. **These seven Markdown files**: the `README.md` of each project in the portfolio's source,
   commit [`8039119`](https://github.com/follen99/ranauro.giuliano/tree/803911969f5221ddb312d6a1cdfc1087f6c2bdc6),
   copied unchanged from `projects/<project>/README.md` and named as in the crawler coverage
   test reported in the first author's thesis, where they were the *oracle*
   (`rag-chatbot.md` is `projects/rag-chatbot-pipeline/README.md`). The file names used in the
   index were not recorded; their chunks carry an empty `url` and a title taken from the first
   heading. Every line of every chunk of these files that a generator received appears in them.
2. **The output of RAG-Maker's crawler** (step 1) on the portfolio served from that commit: one
   Markdown file per page, with the page URL in the front matter. The crawler also followed a
   link to a second site of the first author, `https://follen99.github.io/deepbase` (two pages,
   59 of the retrieved contexts), which is not part of the portfolio's repository. This output
   was not preserved; running step 1 regenerates it, though not necessarily byte for byte, and
   the DeepBase site may have changed since.

Both went through the same extraction (step 2: boilerplate cleaning and semantic chunking) and
embedding (step 3). Every chunk a generator received is in `data/answers/c1_portfolio.jsonl`
(`retrieved_contexts`: text, score, title, url). Of the 2,799 retrieved contexts, 1,304 come from
these files and 1,495 from crawled pages.
