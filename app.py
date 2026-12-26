from concurrent.futures import ThreadPoolExecutor
from datetime import date

import streamlit as st

from core import docai, letter, pipeline, prism, stt
from core.config import MAX_PAGES, ROOT, flag
from core.highlight import highlight

COLOURS = {
    prism.Verdict.BACKED: ("green", "#067647"),
    prism.Verdict.CONTRADICTED: ("red", "#d92d20"),
    prism.Verdict.NOT_FOUND: ("gray", "#667085"),
    prism.Verdict.CHECK: ("orange", "#dc6803"),
}
LANGUAGES = {"English": "en-IN", "Hindi": "hi-IN", "Tamil": "ta-IN"}
TYPE, SPEAK, UPLOAD, SAMPLE = (
    "Type it", "Speak (up to 30 seconds)", "Upload the pitch recording", "Use the sample pitch",
)
DEMO = flag("DEMO_MODE")  # only the sample files have saved responses, so offer nothing else

st.set_page_config(page_title="Bola vs Likha", page_icon=":material/fact_check:")
st.title("Bola vs Likha")
st.write("Check what you were told about a life insurance policy against what the policy says.")
if DEMO:
    st.info("Demo mode: these are saved responses to the sample files being replayed, not live answers.")

st.header("1. What were you told?")
way = st.radio("How do you want to tell us?", [SAMPLE] if DEMO else [TYPE, SPEAK, UPLOAD, SAMPLE])
typed, audio = "", None
if way == TYPE:
    typed = st.text_area("What the seller said, in any language")
elif way == SPEAK:
    audio = st.audio_input("Say what you were told")
elif way == SAMPLE:
    st.audio(str(ROOT / "samples/pitch_full.wav"), alt="Sample life insurance sales pitch recording")
    st.caption("A staged sales pitch in an AI-generated voice.")
else:
    audio = st.file_uploader("Recording", type=["wav", "mp3", "m4a", "ogg", "flac"])
if way in (TYPE, SPEAK):
    st.caption("This is your own account. It is not proof of what was said.")

st.header("2. Your policy")
sample = st.checkbox("Use the fictional sample policy", value=DEMO, disabled=DEMO)
uploads = [] if sample else st.file_uploader(
    f"One PDF, or photos in page order (up to {MAX_PAGES} pages)",
    type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True,
)
language = "en-IN" if sample else LANGUAGES[st.selectbox("Language of the policy", list(LANGUAGES))]
if not DEMO:
    st.caption("Your files are sent to Sarvam AI to be read.")


@st.cache_data(max_entries=32, scope="session")  # policy pages must not outlive the visit
def render_highlight(pdf: bytes, block: docai.Block, colour: str):
    return highlight(pdf, block, colour)


def get_words() -> str:
    if way == SAMPLE:
        return stt.transcribe_recording("pitch_full.wav", (ROOT / "samples/pitch_full.wav").read_bytes())
    if audio is None:
        return typed
    read = stt.transcribe_note if way == SPEAK else stt.transcribe_recording
    return read(audio.name, audio.getvalue())


if st.button(
    "Read both",
    type="primary",
    icon=":material/search:",
    disabled=not ((typed.strip() or audio or way == SAMPLE) and (sample or uploads)),
):
    st.session_state.clear()
    try:
        with st.spinner("Reading. A long recording can take a few minutes."):
            files = [("policy.pdf", (ROOT / "samples/policy.pdf").read_bytes())] if sample else [
                (u.name, u.getvalue()) for u in uploads
            ]
            pdf = docai.to_pdf(files)
            with ThreadPoolExecutor() as pool:
                policy_job = pool.submit(docai.parse_policy, pdf, language)
                told = pool.submit(get_words).result()
                policy = policy_job.result()
            made = pipeline.likely(prism.detect_promises(told))
        st.session_state.update(pdf=pdf, policy=policy, told=told, made=made)
    except Exception as e:
        st.error(str(e))

if "policy" in st.session_state:
    s = st.session_state
    st.header("3. Confirm the promises")
    with st.expander("What we heard"):
        st.write(s.told)
    if not s.made:
        st.warning("We did not recognise a promise. Pick any that were made to you.")
    chosen = st.multiselect(
        "Add or remove any we got wrong", prism.load_claims(), default=s.made, format_func=lambda c: c.label,
        disabled=DEMO,
    )
    if DEMO:
        st.caption("The list is fixed in demo mode.")
    if st.button("Check these against the policy", type="primary", icon=":material/fact_check:", disabled=not chosen):
        try:
            with st.spinner("Checking"):
                s.findings = prism.check(chosen, s.policy)
        except Exception as e:
            st.error(str(e))


@st.fragment
def cancellation_section():
    s = st.session_state
    st.header("5. What you can do")
    received = st.date_input("When did you receive the policy?", value=None, max_value=date.today())
    if received:
        left = letter.days_left(received, date.today())
        if left < 0:
            st.warning("The 30-day free-look window has closed. You can still complain to the insurer.")
        else:
            st.metric("Days left to cancel", left, help=f"Last day: {letter.deadline(received):%d %B %Y}")
            with st.container(horizontal=True):
                who = st.text_input("Your name")
                insurer = st.text_input("Insurer")
                number = st.text_input("Policy number")
            if who and insurer and number:
                bad = [
                    (f.claim.promise, max(f.evidence, key=lambda e: e.stance["contradicts"]).block.page)
                    for f in s.findings if f.verdict is prism.Verdict.CONTRADICTED
                ]
                text = letter.cancellation_letter(letter.Details(who, insurer, number, received), bad, date.today())
                st.text_area("Cancellation letter", text, height=380)
                st.download_button(
                    "Download letter",
                    text,
                    "cancellation-letter.txt",
                    icon=":material/download:",
                )


if "findings" in st.session_state:
    s = st.session_state
    st.header("4. What the policy says")
    if s.policy.missing_pages:
        st.warning(f"We could not read page {', '.join(map(str, s.policy.missing_pages))}, so check those yourself.")
    for f in s.findings:
        name, colour = COLOURS[f.verdict]
        with st.container(border=True):
            st.markdown(f"**{f.claim.label}** :{name}[**{f.verdict.value}**]")
            if f.verdict is prism.Verdict.NOT_FOUND:
                st.write("We found no clause about this. Ask the insurer to show it to you in writing.")
                continue
            for i, e in enumerate(f.evidence):
                exp = st.expander(
                    f"Page {e.block.page}: {e.block.text[:90]}",
                    key=f"ev_{f.claim.id}_{i}_{e.block.id}",
                    on_change="rerun",
                )
                if exp.open:
                    with exp:
                        st.image(
                            render_highlight(s.pdf, e.block, colour),
                            alt=f"Page {e.block.page} highlighted with clause: {e.block.text[:80]}",
                        )

    cancellation_section()
st.caption("This is not legal advice. Read the policy before you act.")
