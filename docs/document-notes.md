# Document notes (Phase 0)

Checked on 31 December 2026. Status: **complete.** The owner chose the document list, with link-only files downloaded during setup.

## Findings

| Document | Pages | Text and tables | Current? | Reuse terms | Copy in public repo? |
|---|---|---|---|---|---|
| PMJJBY rules, effective 1 June 2022 | 3 | Clean; table extracts correctly | No newer rules found | None found on the pages checked; the ministry department's own site asks for permission by email | No, link only |
| PMSBY rules, effective 1 June 2022 | 3 | Clean; table extracts correctly | No newer rules found | As above | No, link only |
| Atal Pension Yojana details, file dated 30 November 2023 | 4 | Clean; 17-column contribution table extracts correctly, headings span two rows | No newer version found; the scheme was reported extended in January 2026 | As above | No, link only |
| PM-JAY questions and answers, 70 and over | not checked | Site refused the automated download (HTTP 503) | Not checked | Site refused the request | Unknown |
| PM-JAY 70 and over, Health Ministry guidelines, 2024 | 18 | Readable; section order is jumbled on some pages; pages 1 and 18 have almost no text | Not confirmed | The policy page did not display its text to a script; needs a browser check | No, until checked |
| PMFBY guidelines, 2018 | 99 | Clean | **Replaced** by the 2020 version | Portal terms ask for permission by email | No, link only |
| PMFBY guidelines, 2020 | 157 | Clean; some table cells split across columns | **Replaced** by the 2023 version | As above | No, link only |
| PMFBY guidelines, 2023 | 213 | Readable; some sub-headings join the previous line | Current, with the gap described below | As above | No, link only |
| Press Information Bureau: PMFBY explainer, 29 August 2026 | 10 | Clean | Yes, at that date | Free to reproduce, no approval needed, source must be acknowledged | Yes |
| Press Information Bureau: Vay Vandana card, 17 November 2024 | 6 | Clean | A dated news note, not scheme rules | As above | Yes |

"Clean" means the text was extracted without empty pages, unreadable characters or the missing-letter
fault ("Effecve") in a pattern search and in the samples read. Not every page was read.

## Things that matter

**The starting list had an out-of-date document.** It treated the 2020 crop insurance guidelines as
the latest. The PMFBY site also links to 2023 guidelines, marked "Effective from Kharif 2023". A May 2026 ministry
advisory says the 2023 terms still apply for the 2026-27 seasons. So the chain is 2018 → 2020 → 2023.

**The 2023 crop guidelines have a known gap.** Secondary sources report changes to wild animal and paddy
inundation cover from Kharif 2026. The May 2026 advisory also says later ministry communications apply. The app must
not present the 2023 text as complete on these two topics. A new version of the scheme was also awaiting approval in May
2026; no approved replacement was found.

**Versions give different answers.** For example, the 2018 guidelines make cover compulsory for farmers
with crop loans, while the 2020 and 2023 guidelines let them opt out. This supports the "older version"
test questions.

**Copyright.** "Free to download" is not "free to republish". Only the Press Information Bureau
documents clearly allow a copy without asking first. This is a reading of the published terms, not legal advice.

## Sources

| Document | Address | SHA-256 |
|---|---|---|
| PMJJBY | https://jansuraksha.gov.in/Files/PMJJBY/ENGLISH/Rules.pdf | `a184cbee3339abe0483e8d10a56f71f5d9e6eda6415660844940349e3d216745` |
| PMSBY | https://jansuraksha.gov.in/Files/PMSBY/ENGLISH/Rules.pdf | `195a99298e85821bd84174c4973ad8f8be2ecf24cfb97f865799c702cae7feb5` |
| APY | https://jansuraksha.gov.in/Files/APY/ENGLISH/APY.pdf | `3b7291f47c9e17dc3378745e0fb45100b3119deb699d9cf5cfc353b6390ef939` |
| PM-JAY questions and answers | https://www.nha.gov.in/img/resources/English_FAQs_related_to_the_benefits_for_senior_citizens.pdf | not downloaded |
| PM-JAY 70 and over guidelines | https://cdnbbsr.s3waas.gov.in/s3169779d3852b32ce8b1a1724dbf5217d/uploads/2024/11/20241104222942183.pdf | `e5174f4717b6d616d63403d2d910e03c23c3c53506c37c8086ff3896998c8574` |
| PMFBY 2018 | https://pmfby.gov.in/pdf/Revised_Operational_Guidelines.pdf | `3c663bae70fa3a02bc4b8549a436ea5df2b0b55fc17d9efe3965fdde58b18685` |
| PMFBY 2020 | https://pmfby.gov.in/pdf/Revamped%20Operational%20Guidelines_17th%20August%202020.pdf | `fc57c66ee9a275309bdcf84a81398376075bdd8657d026c673ef363a3a7616f8` |
| PMFBY 2023 | https://pmfby.amnex.co.in/pmfby/pdf/operational_guidelines_pmfby.pdf (linked from the PMFBY site) | `5252ce3a62b66a448e083d87405c7ab8f8d50a360a8b5df6f97dfbfe9008c875` |
| PIB, PMFBY | https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/aug/doc_9735_20260829_18493301.pdf | `fbea6acacc46d5864d6408dac2b23a7bf85361b5fc8b72ea42c5819a329ed33f` |
| PIB, Vay Vandana | https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/nov/doc20241118436001.pdf | `b859ea492335b4d6941bbd112281566acfdc7871c1a3e28c510dd1f325fe00d0` |

Terms and supporting pages:

- [Department of Financial Services copyright policy](https://financialservices.gov.in/node/140)
- [Press Information Bureau copyright policy](https://pib.gov.in/Content/102_2_Copyright-Policy.aspx)
- [PMFBY portal terms](https://pmfby.gov.in/termsCondition)
- [May 2026 crop insurance advisory](https://agriculture.hp.gov.in/wp-content/uploads/2026/06/PMFBY26-27_merged.pdf), pages 4 and 5
- [Reported changes to crop cover from Kharif 2026](https://visionias.in/current-affairs/news-today/2025-11-19/schemes-in-news/government-introduces-new-modalities-under-pmfby-to-strengthen-farmer-protection) (secondary source)

## Model

- `gemini-3.5-flash-lite` is listed in Google's documentation and has a free tier. The paid price is
  $0.30 per million input tokens and $2.50 per million output tokens ([pricing](https://ai.google.dev/gemini-api/docs/pricing)).
- Google may use free-tier content to improve its products and human reviewers may read it
  ([terms](https://ai.google.dev/gemini-api/terms)).
- Limits apply per project, and the daily count resets at midnight Pacific time
  ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)).
- `scripts/phase0_model_check.py` makes the two required calls with `google-genai` 3.12.0.
- **Result on 31 December 2026: both calls returned valid structured output.** The covered question was
  answered with an exact quote (174 input and 88 output tokens). The uncovered question returned
  `not_covered` (174 input and 25 output tokens).
- The first attempt returned a temporary 503 "high demand" error, so the app needs retries.

## Known limits of the extracted text

Found by reading chunks beside their pages:

- The 2020 crop guidelines store "ti" as an invisible character ("Effec·ve"). Extraction repairs it.
- A few complex tables in the crop guidelines, mainly the risk-sharing tables on pages 18 to 20 of the
  2023 version, come out with words split between columns. They are about insurers, not farmers.
- Some section headings in the 2018 guidelines are missed, so a chunk can carry the heading before it.
  Its text and page number are still right.
- Numbers inside charts in the press note lose their labels.

## A server that sends an incomplete certificate chain

Found while testing a fresh clone. `jansuraksha.gov.in` does not send the certificate that links its own one to
a trusted root. Browsers find the missing one themselves, but Python stops with `CERTIFICATE_VERIFY_FAILED`, so
three PDFs could not be downloaded. Certificate checks were not turned off. The missing certificate, published
by GlobalSign at `http://secure.globalsign.com/cacert/gsgccr3evtlsca2025.crt`, is kept in `data/certs/`. It expires on
16 July 2027. The site's own certificate expires on 2 January 2027, and its replacement may need a different
one. If the download fails, `make setup` says which file to save from a browser.
