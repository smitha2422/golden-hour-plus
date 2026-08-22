import whisper

# "tiny" = fastest, least accurate. "small" = good balance for a demo.
# "base" is a middle ground if "small" feels slow on your machine.
_whisper_model = whisper.load_model("small")


def transcribe_audio(file_path: str) -> dict:
    result = _whisper_model.transcribe(file_path)
    return {
        "text": result["text"].strip(),
        "language": result["language"],
    }