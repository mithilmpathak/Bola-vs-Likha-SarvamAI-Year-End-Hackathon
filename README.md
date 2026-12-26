# Bola vs Likha

Checks what a life insurance buyer was told against what the policy says.
Each promise is marked Backed, Contradicted, Not found or Check this yourself, with the clause boxed on the page.

Built on Sarvam's Saaras (speech), Document AI (policy text and boxes) and Prism (decisions).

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
To record them, run the demo once with `CACHE_RESPONSES=1` and `CACHE_DIR=samples/replay`, using only the sample files.
Record again after changing a prompt or `data/claims.yaml`.

## Limits

- It checks the promises in `data/claims.yaml`, not figures such as "12% a year".
- What a buyer types or says from memory is their account, not proof of what was said.
- The sample insurer and policy are fictional. The sample pitch audio is AI-generated with Sarvam's Bulbul. This is not legal advice.
