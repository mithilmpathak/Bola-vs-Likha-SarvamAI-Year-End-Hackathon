# Bola vs Likha build plan

25 Dec 2026 · @Mithil

## Decision

Build Bola vs Likha in the Save More Money track. It checks what a life insurance buyer was told against what the policy says.

- **Timing:** RBI rules taking effect on 1 January 2027 require [banks to refund customers where mis-selling is established](https://www.business-standard.com/industry/banking/rbi-tightens-norms-on-compulsory-bundling-of-third-party-products-126061501221_1.html).
- **Existing tools:** I found [business-side call and document checks](https://www.nusummit.com/preventing-policy-mis-selling-ai-led-document-call-verification/), but no buyer-facing equivalent. A short search does not prove none exists.
- **Runner-up:** Form Bhar Do (voice-filled paper forms) is useful, but writing accurately onto arbitrary forms is harder to ship in five days.

## Product scope

The buyer gets a verdict per promise, the clause highlighted on the page, and a next step before the deadline.

1. **Say what you were told.** Upload a pitch recording, or just describe it from memory in Hindi, Tamil or code-mix. Most buyers will have no recording.
2. **Upload the policy**, up to 10 pages.
3. **See verdicts:** Backed, Contradicted, Not found, or Check this yourself.
4. **See the proof:** the clause is boxed on the page image.
5. **Act:** a countdown and a cancellation letter. The [free-look window is 30 days from receiving the policy](https://jumpp.finance/blog/protecting-your-finances/free-look-period-in-insurance/); some costs are deducted from the refund.

Out of scope: health and motor cover, loans, legal advice, accounts and logins. A memory-based claim is labelled as the buyer’s account, not as proof of what was said.

**60-second demo:** play a staged pitch promising guaranteed returns and withdrawal at any time. Upload a fictional policy. The lock-in clause lights up red, then the letter appears.

## Architecture

Use Streamlit over a plain Python package. Skip FastAPI unless a second client appears.

*Diagram: Two inputs meet in Prism, which decides each promise (data flow · 2 inputs, 3 Sarvam products)*

+ Pitch or memory · audio
+ Policy document · PDF or photo
+ Saaras · transcript
+ Document AI · text blocks and boxes
+ Prism (highlighted) · claim, clause, verdict
+ Result · proof and letter
+ Pitch or memory → Saaras
+ Policy document → Document AI
+ Saaras → Prism
+ Document AI → Prism
+ Prism → Result

```
bola-vs-likha/
  app.py                  # Streamlit UI
  core/
    stt.py                # Saaras
    docai.py              # Document AI -> blocks with bbox
    prism.py              # Prism: claims, evidence, verdict
    pipeline.py
    highlight.py          # draw bbox on page image
    letter.py             # fixed template, no LLM
    cache.py              # record and replay API responses
  data/claims.yaml        # about 12 common promises
  samples/                # fictional policy, staged audio
  eval/cases.jsonl        # labelled claim-clause pairs
  eval/run.py
  tests/
  README.md  .env.example  requirements.txt
```

### Integration flow

| Step | Sarvam call | Notes |
| --- | --- | --- |
| Read policy | `client.doc_ai.parse(..., output_format="json")` | Async job; [JSON has text blocks with bounding boxes](https://docs.sarvam.ai/api-reference/doc-ai/job/digitise) |
| Short memory note | `client.speech_to_text.transcribe(model="saaras:v4")` | [30 seconds maximum](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) |
| Full pitch | `client.speech_to_text_job.create_job(model="saaras:v4", with_diarization=True)` | [Batch, up to 2 hours](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/batch-api) |
| 1. Which promises were made | Prism, one yes/no question per claim | All claims in one request |
| 2. Which block addresses it | Prism choice: block IDs plus `none` | 2 to 255 options |
| 3. Does the block back it | Prism choice: supports, contradicts, silent | Include neighbouring blocks |

The calls use `client.decisions.create(model="sarvam-prism", state=..., questions=...)`. Each question, with its input and options, must fit in [32,768 tokens](https://docs.sarvam.ai/api-reference/decisions/systemone), so split long policies into batches of blocks.

## Reliability and failure modes

A wrong “Backed” is the worst outcome, so doubtful answers go to “Check this yourself”.

| Risk | Response |
| --- | --- |
| Wrong evidence block | Show the top two blocks |
| Negation (“returns are not guaranteed”) | Put such pairs in the test set |
| Low confidence | Start the cut-off at 0.7, then tune it on the test set |
| Missing clause read as a false promise | Say “Not found”, never “False” |
| Slow document or batch jobs | Progress bar; time both on day 1 |
| Page limits differ across Sarvam’s docs | Cap uploads at 10 pages |
| Speaker labels wrong | Do not let verdicts depend on them |
| API outage or credits gone | `DEMO_MODE` replays saved responses, labelled on screen as replayed |
| Private data in a public repo | Fictional insurer and staged audio only; keys in `.env` |

You get 1,000 credits, so cache every response while developing.

## Five-day plan

Commit every day from 25 to 29 December, and have all three products in the public repo by day 2. The [hackathon closes at midnight after 29 December](https://www.sarvam.ai/year-end-hackathon/faq).

| Day | Build | Done when | Commit | Also |
| --- | --- | --- | --- | --- |
| Fri 25 | Public repo, one real call each to Prism, Document AI, Saaras; fictional policy | Three calls return and are cached | `feat: sarvam api spikes` | Send “Started” update; join Discord |
| Sat 26 | `pipeline.py`, claims list, three Prism passes, command-line run | One audio file and one policy give verdicts | `feat: end-to-end verdicts` | Post 1 |
| Sun 27 | Streamlit UI, clause highlight, memory-note mode; 30 labelled cases | A stranger can finish the flow | `feat: ui and evidence highlight` | Ask two people to try it |
| Mon 28 | Letter and countdown, confidence cut-off, replay mode, fixes; deploy | Hosted link works on a phone | `feat: action letter, demo mode` | Post 2; feedback form |
| Tue 29 | README with measured accuracy, demo video, final submission | Fresh clone runs from README | `docs: submission` | Submit updates by 8 PM |

Feature freeze is Monday night. Leaderboard points take about 3 hours to be approved, with no reviews from midnight to 8 AM.
