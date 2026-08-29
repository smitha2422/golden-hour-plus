import whisper

_whisper_model = whisper.load_model("medium")

# Hints Whisper toward medical terminology and multilingual symptom phrases
_INITIAL_PROMPT = (
    "Symptoms: chest pain, headache, fever, dizziness, breathlessness, "
    "nausea, cough, stomach ache, unconscious, bleeding. "
    "Hindi: seene mein dard, bukhar, sir dard. "
    "Tamil: nenju vali, kaichal. "
    "Telugu: enju noppi, jwaram."
)

def transcribe_audio(file_path: str) -> dict:
    result = _whisper_model.transcribe(file_path, initial_prompt=_INITIAL_PROMPT)
    return {
        "text": result["text"].strip(),
        "language": result["language"],
    }