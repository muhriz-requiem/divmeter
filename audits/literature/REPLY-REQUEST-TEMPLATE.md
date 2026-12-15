# Right-of-reply request — template

**Status:** draft. Nothing has been sent. The protocol commits to a 14-day author response before any public finding (`literature-audit-plan.md` §8.1). This template is neutral by design: it asks for missing metadata, not for a defence.

## Subject

Request for three metadata details in *[paper title]* ([arXiv ID] / [DOI])

## Body

Dear [author],

I am a high-school researcher building a point-in-time audit of LLM equity research. I have read *[paper title]* ([version, date]) and written a short boundary reconstruction: what a reader can and cannot rebuild from the published text. I am not making a leakage finding about your paper, and I will not publish one without a rebuilt context.

Three details would let me classify the paper accurately rather than conservatively:

1. **Decision instant.** [Paper-specific: the exact monthly day / the intraday time at which the information set closes / the fill price.] If the answer is "the close of the decision day", that is enough.
2. **Publication-time rule.** For filings, do you use EDGAR's acceptance time or the period date? For news/transcripts, is there a timestamp filter, or is the date the event date?
3. **Model and cost.** Which exact model snapshot was used (e.g. `gpt-4o-2024-08-06`), and is the reported return gross or net of the stated costs? [Paper-specific: whether 10 bps is one-way or round-trip; whether a commission/slippage model is in an appendix.]

If any of this is in an appendix I did not see, a pointer to it is sufficient. I have attached the two-page boundary note so you can see exactly what I recorded and where.

I will record your reply verbatim in the audit file, whether or not it is favourable, and I will correct any cell it resolves. If you would rather not reply, that is fine; the paper stays classified by what the published text states.

Thank you for the paper.

Sincerely,
[Name]
[School]
[Email]

## Per-paper asks

| Paper | Ask 1 | Ask 2 | Ask 3 |
|---|---|---|---|
| P1 | Per-checkpoint corpus composition | CRSP filters and universe | Whether code/prompts are available; what the Mendeley supplement contains |
| P2 | Exact monthly decision day | EDGAR acceptance vs period; news timestamp rule | GPT-4o snapshot; 10 bps one-way or round-trip; fill/slippage |
| P3 | Intraday decision time and fill price | News publication-time rule | GPT-4V snapshot; commission rate; code availability |
| P4 | Fill price and daily rebalance rule | 42-stock pool names and membership dates | GPT-4-Turbo snapshot; cost model; repo status |
| P5 | Per-task model versions and cutoffs | FinTrade decision time, horizon, cost | Whether any test set post-dates a model's cutoff |

## Rules

- Do not send from a school account without a parent/guardian copied, per `papers/llm-analyst-overlay/NEXT-STEPS.md`.
- Do not attach a PDF of the paper or a long extract; attach the boundary note only.
- Do not imply misconduct from silence.
- Record the date sent and the reply (or non-reply) in `decisions.md`.
