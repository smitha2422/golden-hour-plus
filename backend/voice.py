import os
import subprocess
import tempfile
import whisper

_whisper_model = None

# Hints Whisper toward medical terminology, quiet whisper phrases, and multilingual symptom phrases
_INITIAL_PROMPT = (
    "Medical symptoms and emergency triage: chest pain, pressure, radiating to arm, "
    "shortness of breath, heart palpitations, severe headache, migraine, blurry vision, "
    "dizziness, fainting, asthma attack, wheezing, breathless, unconscious, numbness, "
    "seene mein dard, saas lene mein takleef, sir dard, chhati mein dard, nenju vali."
)

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        # Load 'base' for fast low-latency CPU transcription with high accuracy
        try:
            _whisper_model = whisper.load_model("base")
        except Exception:
            _whisper_model = whisper.load_model("tiny")
    return _whisper_model


def preprocess_audio_for_whisper(input_path: str) -> str:
    """
    Amplifies whispered / low-volume audio and converts to 16kHz mono WAV
    using ffmpeg dynamic audio normalization.
    """
    output_path = tempfile.mktemp(suffix="_norm.wav")
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-af", "volume=3.0,dynaudnorm=f=150:g=15:m=10.0",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            output_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 100:
            return output_path
    except Exception as e:
        print(f"[AUDIO PREPROCESS WARNING] ffmpeg normalization failed: {e}")
    
    return input_path


def transcribe_audio(file_path: str) -> dict:
    """
    Transcribes audio with whisper, boosting quiet whisper speech.
    """
    processed_path = preprocess_audio_for_whisper(file_path)
    model = get_whisper_model()

    try:
        result = model.transcribe(
            processed_path,
            initial_prompt=_INITIAL_PROMPT,
            fp16=False,
            temperature=(0.0, 0.2, 0.4),
            no_speech_threshold=0.4,
            logprob_threshold=-1.0,
        )
        text = result.get("text", "").strip()
        language = result.get("language", "en")
    except Exception as e:
        print(f"[WHISPER ERROR]: {e}")
        text = ""
        language = "en"
    finally:
        if processed_path != file_path and os.path.exists(processed_path):
            try:
                os.remove(processed_path)
            except Exception:
                pass

    return {
        "text": text,
        "language": language,
    }