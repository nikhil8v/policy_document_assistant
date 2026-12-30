# Project brief

**User:** a person, or a bank or service-centre worker helping them, who needs to know who qualifies
for a scheme, what it covers and how to claim.

**Problem:** the rules sit in long PDFs, and a confident wrong answer can cost someone a claim.

**What it does:** answers one English question at a time from a fixed set of public documents. Every
answer cites a document and page. If the documents do not cover the question, it says so.

**Not in scope:** deployment, user accounts, chat history, uploads, other languages, scanned PDFs, and
advice on which policy to buy.

## Rules the app must keep

1. No answer without a citation that code has checked.
2. Answers come from the current version of a document, never a replaced one.
3. Question text is not stored.
4. It runs on a laptop without an API key, using recorded answers.
5. Published numbers are measured, and measured on questions that were not used for tuning.
