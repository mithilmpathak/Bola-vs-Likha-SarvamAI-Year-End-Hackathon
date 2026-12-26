# Bola vs Likha

Checks what a life insurance buyer was told against what the policy says.
Each promise is marked Backed, Contradicted, Not found or Check this yourself, with the clause boxed on the page.

Built on Sarvam's Saaras (speech), Document AI (policy text and boxes) and Prism (decisions).

**[Try the demo](https://bola-vs-likha-sarvamai-year-end-hackathon-9y67adqds8rssyy6u6k2.streamlit.app/)**: it replays saved answers for a sample pitch and a fictional policy.

## Run

Needs Python 3.11 and a Sarvam API key.

```
python -m venv .venv
.venv\Scripts\activate          # macOS or Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env          # then add your key
streamlit run app.py
```

| Task | Command |
| --- | --- |
| Tests (no key needed) | `python -m pytest` |
| Make the sample pitch audio (uses credits) | `python scripts/make_pitch.py` |
| One live call per product | `python scripts/spike.py --audio samples/pitch.wav` |
| Verdicts in the terminal | `python -m core.pipeline --policy samples/policy.pdf --told samples/pitch.txt` |
| Accuracy on labelled cases | `python eval/run.py` |
| Rebuild the sample policy | `python scripts/make_policy.py` |

## Demo mode

`DEMO_MODE=1` replays the responses in `samples/replay` and never calls the API.
It offers only the sample pitch and sample policy, with the promise list fixed.
To record them, run the app once with `DEMO_MODE=0`, `CACHE_RESPONSES=1` and `CACHE_DIR=samples/replay`. Choose the sample pitch and sample policy, and leave the ticked promises unchanged.
Record again after changing a prompt or `data/claims.yaml`.

## Accuracy

On 30 hand-written claim and clause pairs (21 English, 5 Hindi, 4 Tamil), the judging step gave the expected verdict on 28 and sent the other 2 to "Check this yourself". None was wrongly marked Backed.
The prompt was changed after testing on some of the first 15 cases, and was not changed after the last 15 were written.
This does not measure transcription, finding the right clause, or performance on real policies.

## Limits

- It checks the promises in `data/claims.yaml`, not figures such as "12% a year".
- What a buyer types or says from memory is their account, not proof of what was said.
- The sample insurer and policy are fictional. The sample pitch audio is AI-generated with Sarvam's Bulbul. This is not legal advice.
