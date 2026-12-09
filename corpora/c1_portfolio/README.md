# C1 — portfolio site

The first author's personal portfolio site, with heterogeneous content: software projects,
academic work and personal information. It is public and served by GitHub Pages:

- site: <https://follen99.github.io/ranauro.giuliano/>
- source: <https://github.com/follen99/ranauro.giuliano>
- version used in the experiments: commit
  [`8039119`](https://github.com/follen99/ranauro.giuliano/tree/803911969f5221ddb312d6a1cdfc1087f6c2bdc6)
  (2026-03-26), the last commit before the C1 runs (2026-07-24/27); no commit was made in
  between.

The site has changed since. The exact chunks the generators saw are in
`data/answers/c1_portfolio.jsonl` (`retrieved_contexts`).

The index was built from the projects' Markdown sources, copied in `knowledge_base/`, **and**
from the crawler's output on the **published** site (`https://follen99.github.io/ranauro.giuliano/`,
the URLs of the crawled chunks), which also reached two pages of a second site
(`https://follen99.github.io/deepbase`): see [`knowledge_base/README.md`](knowledge_base/README.md).
The date of the crawl was not recorded. To rebuild the crawled part today, serve commit
`8039119` locally (it is a static site: `python -m http.server 8002` from a checkout) and crawl that address: the content is that
of the commit, but the URLs differ from the original ones.
