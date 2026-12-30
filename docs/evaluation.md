# Evaluation

## The questions

There are two separate sets. They were written before any search or prompt code existed, so they are not
shaped to fit the app.

| Set | Used for | Answerable | Not covered |
|---|---|---|---|
| `evals/dev_questions.yaml` | Tuning search, the refusal threshold and the prompt | 10 | 5 |
| `evals/test_questions.yaml` | Scoring only | 35 | 15 |

- **Checked by hand:** The owner checked all 65 questions against the PDFs and
  confirmed all 65 as correct on 31 December 2026, with no corrections.
- **Quotes:** every answerable question has a supporting quote. A test confirms that each quote is on its
  stated page.
- **Older versions:** three test questions have a different answer in the replaced 2018 crop guidelines.
- **Required facts:** a correct answer must contain one accepted wording of every listed fact. This is a
  simple check that can be wrong in both directions, so live answers are also marked by hand.

### Corrections to test questions

None yet. If a test question is found to be wrong, the change and the reason are recorded here.

## Search comparison (development questions)

Measured on 31 December 2026 with `make compare-search`, on the 10 answerable development questions. The
top 5 passages are kept.

| Method | Right page in the top 5 | Exact supporting quote in the top 5 |
|---|---|---|
| Vectors only | 9 of 10 | 8 of 10 |
| Words only | 9 of 10 | 6 of 10 |
| **Both, merged** | **9 of 10** | **7 of 10** |

**How to read this.** Ten questions are too few to prove one method better. The result does not show that
merging wins. Both are kept because they fail in different ways: words find exact names and numbers, and
vectors find a different wording of the same idea.

The page measure is generous, because several documents have only 3 to 6 pages. The quote measure is
stricter, and sometimes too strict: another passage may support the same answer in other words. For
example, the 50-year age limit for PMJJBY is stated in four places.

**Requiring every word finds nothing.** With Postgres's usual `websearch_to_tsquery`, the two natural
questions tried (dev-02 and dev-10) matched 0 passages. The app joins the words with OR.

**Table lookups.** The rows of the pension contribution table look almost the same to search. This was
tested with 226 generated questions that ask for one row by age. At first 10 were missed, and all 10 were
about age 18, the first row. That row was stored in the same passage as the table's introduction, which
hid it. Table rows and paragraphs are now kept in separate passages, and none of the 226 is missed. An
average would have hidden this: 96% looked fine, while one age failed every time.

### Tuning

Two things were changed: word rank is adjusted for passage length, and table rows are kept apart from
paragraphs. Several others were tried (more
candidates, a different merge constant, extra weight for headings and rare words). They moved one or two
questions, which is not enough evidence with ten questions, so the usual defaults stayed.

### Development questions that search still misses

- **dev-10**, "The insurance company is late paying my crop claim. Do I get anything extra for the
  delay?" The rule is on page 59 of the 2023 guidelines, but its passage ranks 76th by meaning and 88th by
  words. The question says "late" and "extra", while the document says "beyond stipulated timelines" and
  "penal interest". The rule also sits in the middle of a long passage about subsidy dates, which blurs its
  meaning. The likely fix is to have a model rewrite the question in official wording before searching. That
  costs one more model call per question, so it is listed as a next step.
- **Exact quotes.** For two more questions the right page is found, but not the exact quote. Other
  passages on those pages can still support the answer.

## Answers to the development questions

Run live with `gemini-3.5-flash-lite` on 31 December 2026. These questions were used for tuning, so this is
**not** an accuracy score.

- 14 of 15 were handled correctly. dev-10 was refused, because search does not find its rule. That is a safe
  failure: the app said it did not know.
- **Refusal threshold:** unrelated questions had a best similarity of 0.612 or less, and the weakest
  answerable question had 0.684. The threshold is 0.62. Closer calls are left to the model.
- **Evidence before verdict.** dev-03 was sometimes refused, although its rule was in the passages. The model
  had to write `status` first, before it had looked for a quote. The structure now asks for citations first
  and `status` last. dev-03 was then answered 8 times out of 8, and the five uncovered questions were
  refused in both runs. One prompt sentence was also added: applying a stated rule, such as an age limit,
  to the person's details counts as answering.

## Answer results

Not measured yet.
