# Decisions

| # | Choice | Reason | Trade-off |
|---|---|---|---|
| 1 | Postgres with pgvector, not a separate vector database | Text, vectors, word search and version rules sit in one place. One SQL query can search and skip replaced documents. | A specialised database would handle millions of passages better. This project has 1,981. |
| 2 | Search by meaning and by words, not vectors alone | Words find exact names and numbers. Vectors find the same idea in other words. | On 10 development questions, all three methods found the right page equally often, so merging is a reasoned choice, not a proven win. |
| 3 | Embeddings made on this computer | Free, private, no key, and the same in CI. | Slower to prepare documents, and larger paid models may search better. |
| 4 | No LangChain or LlamaIndex | Each step is short code that can be read, tested and explained. | Retries, pacing and prompts had to be written by hand. |
| 5 | A passage never crosses a page | The cited page is always exact. | A rule that continues on the next page is split in two. |
| 6 | Quotes are checked in code | Whether text appears in a passage is a fact that code can settle. A second model could also be wrong. | It proves that the quote is real, not that the answer follows from it. |
| 7 | Tests and the demo use recorded answers | No key, no cost and the same result every time. A fingerprint stops an outdated answer from being replayed. | Recordings must be made again after a change to the prompt, model or passages. |
| 8 | Not deployed | A public site would need a paid key or shared free limits, protection from misuse, and upkeep as rules change. | You need to run it yourself, or judge it from the README. |

## Smaller choices

- **No approximate vector index.** Comparing a question with every passage is fast at this size and never misses the
  best one.
- **The merge uses positions, not scores.** The two searches score on different scales. Reciprocal rank fusion
  gives each passage `1 / (60 + position)` from each list and adds them up.
- **Words are joined with OR.** Postgres's usual query needs every word to match, and it found nothing for natural
  questions.
- **The questions and passages are sent as JSON.** Text in a passage cannot pretend to be an instruction. The prompt
  also says to ignore instructions found there. This lowers the risk but cannot remove it. The quote check is
  the second defence.
