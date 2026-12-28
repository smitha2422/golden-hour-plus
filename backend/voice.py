import os
import importlib
import importlib.util
import math
import struct
import wave
import shutil
import subprocess
import tempfile
from dotenv import load_dotenv

_whisper_model = None

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_BACKEND_DIR)

# Known Windows & Linux ffmpeg binary paths
_FFMPEG_CANDIDATES = [
    "ffmpeg",
    r"C:\Users\Smithasrinivas\Desktop\ffmpeg-9.0.1-essentials_build\ffmpeg-9.0.1-essentials_build\bin\ffmpeg.exe",
    r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    r"C:\ffmpeg\bin\ffmpeg.exe",
    os.path.join(_ROOT_DIR, "ffmpeg", "bin", "ffmpeg.exe"),
]


def _load_voice_env():
    for env_path in (os.path.join(_ROOT_DIR, ".env"), os.path.join(_BACKEND_DIR, ".env")):
        if os.path.exists(env_path):
            load_dotenv(env_path, override=False)


def get_ffmpeg_cmd():
    """Finds a working ffmpeg executable path, or None if not installed."""
    which_ff = shutil.which("ffmpeg")
    candidates = ([which_ff] if which_ff else []) + _FFMPEG_CANDIDATES
    seen = set()
    for cmd in candidates:
        if not cmd or cmd in seen:
            continue
        seen.add(cmd)
        try:
            res = subprocess.run([cmd, "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3)
            if res.returncode == 0:
                return cmd
        except Exception:
            continue
    return None


def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        import whisper
        try:
            print("[VOICE] Loading multilingual Whisper 'base' model...")
            _whisper_model = whisper.load_model("base")
            print("[VOICE] Whisper model ready.")
        except Exception as e:
            print(f"[VOICE] Falling back to 'tiny' model: {e}")
            _whisper_model = whisper.load_model("tiny")
    return _whisper_model


def _analyze_wav_levels(wav_path: str) -> dict:
    """Computes duration, RMS, and peak amplitude (0.0..1.0) of a 16-bit mono PCM WAV using stdlib only."""
    try:
        with wave.open(wav_path, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 16000
            raw = wf.readframes(frames)
        if not raw or len(raw) < 4:
            return {"duration_sec": 0.0, "rms": 0.0, "peak": 0.0}
        count = len(raw) // 2
        samples = struct.unpack(f"<{count}h", raw[: count * 2])
        peak_int = max(abs(s) for s in samples) if samples else 0
        sum_sq = sum(float(s) * float(s) for s in samples)
        rms = math.sqrt(sum_sq / count) / 32768.0 if count else 0.0
        peak = peak_int / 32768.0
        return {
            "duration_sec": round(frames / float(rate), 2),
            "rms": round(rms, 5),
            "peak": round(peak, 5),
        }
    except Exception:
        return {"duration_sec": 0.0, "rms": 0.0, "peak": 0.0}


def preprocess_audio_for_whisper(input_path: str, ffmpeg_bin: str = None) -> tuple[str, dict]:
    """
    Converts to 16kHz mono 16-bit WAV, measures actual microphone loudness, and
    auto-boosts quiet whispers smoothly toward ~0.75 peak without distortion.
    """
    empty_stats = {"duration_sec": 0.0, "rms": 0.0, "peak": 0.0}
    if not ffmpeg_bin:
        return input_path, empty_stats

    base_wav = tempfile.mktemp(suffix="_base.wav")
    boosted_wav = tempfile.mktemp(suffix="_norm.wav")

    # Step 1: Decode phone audio to clean 16kHz mono PCM WAV (voice bandpass)
    try:
        cmd = [
            ffmpeg_bin, "-y", "-i", input_path,
            "-af", "highpass=f=60,lowpass=f=7500",
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
            base_wav,
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
        if not (res.returncode == 0 and os.path.exists(base_wav) and os.path.getsize(base_wav) > 200):
            return input_path, empty_stats
    except Exception as e:
        print(f"[AUDIO DECODE WARNING] {e}")
        return input_path, empty_stats

    stats = _analyze_wav_levels(base_wav)
    peak = stats["peak"]

    # Step 2: Auto-gain boost quiet whispers to ~0.75 peak (clamped 1x..25x)
    if 0.0005 < peak < 0.55:
        gain = max(1.5, min(25.0, 0.75 / peak))
        try:
            cmd_boost = [
                ffmpeg_bin, "-y", "-i", base_wav,
                "-af", f"volume={gain:.2f},alimiter=limit=0.95",
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                boosted_wav,
            ]
            res2 = subprocess.run(cmd_boost, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
            if res2.returncode == 0 and os.path.exists(boosted_wav) and os.path.getsize(boosted_wav) > 200:
                try:
                    os.remove(base_wav)
                except Exception:
                    pass
                boosted_stats = _analyze_wav_levels(boosted_wav)
                boosted_stats["gain_applied"] = round(gain, 1)
                boosted_stats["raw_peak"] = stats["peak"]
                return boosted_wav, boosted_stats
        except Exception as e:
            print(f"[AUDIO BOOST WARNING] {e}")

    stats["gain_applied"] = 1.0
    stats["raw_peak"] = stats["peak"]
    return base_wav, stats


def _is_prompt_hallucination(text: str) -> bool:
    """Filters out blank/punctuation-only outputs or Whisper echoing its own prompt."""
    clean = (text or "").strip().strip(".,!?-— ")
    if not clean:
        return True
    lowered = clean.lower()
    hallucinations = (
        "medical emergency triage symptoms",
        "emergency patient medical symptoms",
        "quiet whisper.",
        "thank you for watching",
        "thanks for watching",
        "subtitles by",
    )
    return any(h in lowered for h in hallucinations) and len(clean) < 120


def transcribe_audio(file_path: str) -> dict:
    """
    Transcribes audio in any language (English, Kannada, Hindi, etc.) including quiet whispers.
    Always returns diagnostic metadata so the UI shows real errors instead of misleading alerts.
    """
    _load_voice_env()

    file_size = os.path.getsize(file_path) if (file_path and os.path.exists(file_path)) else 0
    if file_size < 1000:
        return {
            "text": "",
            "language": "en",
            "engine": "none",
            "ffmpeg_available": bool(get_ffmpeg_cmd()),
            "audio_size_bytes": file_size,
            "error": "Recording was too short or empty. Please hold/speak for at least 2 seconds closer to the mic.",
        }

    ffmpeg_bin = get_ffmpeg_cmd()
    processed_path, audio_stats = preprocess_audio_for_whisper(file_path, ffmpeg_bin=ffmpeg_bin)
    raw_peak = audio_stats.get("raw_peak", audio_stats.get("peak", 0.0))
    dur_sec = audio_stats.get("duration_sec", 0.0)
    print(
        f"[VOICE INPUT] bytes={file_size} | dur={dur_sec}s | raw_peak={raw_peak} | "
        f"gain={audio_stats.get('gain_applied', 1.0)}x | ffmpeg={bool(ffmpeg_bin)}"
    )

    if ffmpeg_bin and dur_sec > 0.2 and raw_peak < 0.002:
        if processed_path != file_path and os.path.exists(processed_path):
            try:
                os.remove(processed_path)
            except Exception:
                pass
        return {
            "text": "",
            "language": "en",
            "engine": "none",
            "ffmpeg_available": True,
            "audio_size_bytes": file_size,
            "audio_duration_sec": dur_sec,
            "raw_peak": raw_peak,
            "error": (
                f"Mic recorded pure silence ({dur_sec}s, peak={raw_peak:.4f}). "
                "If Bluetooth earbuds/headset are connected, disconnect them or speak closer to the phone mic."
            ),
        }

    text = ""
    language = "en"
    engine = "none"
    last_error = ""

    # 1. Local Whisper (multilingual, tuned to keep short & quiet symptom phrases)
    whisper_available = False
    try:
        model = get_whisper_model()
        whisper_available = True
    except Exception as e:
        last_error = f"Whisper model unavailable: {e}"
        print(f"[WHISPER LOAD ERROR]: {e}")
        model = None

    if model is not None:
        # Ensure Whisper can find the discovered ffmpeg binary directory if not already on PATH
        if ffmpeg_bin and os.path.isabs(ffmpeg_bin):
            ff_dir = os.path.dirname(ffmpeg_bin)
            if ff_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = ff_dir + os.pathsep + os.environ.get("PATH", "")

        attempts = [
            (
                processed_path,
                {
                    "task": "transcribe",
                    "no_speech_threshold": 0.90,
                    "logprob_threshold": None,
                    "compression_ratio_threshold": 2.4,
                    "condition_on_previous_text": False,
                    "temperature": 0.0,
                    "fp16": False,
                },
                "whisper_norm",
            ),
            (
                processed_path,
                {
                    "task": "transcribe",
                    "no_speech_threshold": None,
                    "logprob_threshold": None,
                    "condition_on_previous_text": False,
                    "temperature": (0.0, 0.2, 0.4),
                    "fp16": False,
                },
                "whisper_sensitive",
            ),
        ]
        if processed_path != file_path and os.path.exists(file_path):
            attempts.append(
                (
                    file_path,
                    {
                        "task": "transcribe",
                        "no_speech_threshold": None,
                        "logprob_threshold": None,
                        "condition_on_previous_text": False,
                        "temperature": 0.0,
                        "fp16": False,
                    },
                    "whisper_raw",
                )
            )

        for target_path, kwargs, tag in attempts:
            try:
                result = model.transcribe(target_path, **kwargs)
                candidate = (result.get("text") or "").strip()
                language = result.get("language", language) or "en"
                if candidate and not _is_prompt_hallucination(candidate):
                    text = candidate
                    engine = tag
                    print(f"[WHISPER TRANSCRIBED:{tag}] (Lang: {language}): \"{text}\"")
                    break
            except Exception as e:
                last_error = f"{type(e).__name__}: {e}"
                print(f"[WHISPER ERROR:{tag}]: {e}")

    # 2. Gemini Multimodal Audio Fallback (works even without ffmpeg or Whisper!)
    if not text:
        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        if api_key:
            try:
                if importlib.util.find_spec("google.genai") is None:
                    raise ImportError("google-genai package not installed")
                genai = importlib.import_module("google.genai")
                types = importlib.import_module("google.genai.types")
                client = genai.Client(api_key=api_key)
                target_file = processed_path if (processed_path.endswith(".wav") and os.path.exists(processed_path)) else file_path
                with open(target_file, "rb") as af:
                    audio_bytes = af.read()

                ext = target_file.rsplit(".", 1)[-1].lower()
                mime = "audio/wav" if ext == "wav" else ("audio/mp4" if ext == "m4a" else "audio/aac")

                for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
                    try:
                        resp = client.models.generate_content(
                            model=model_name,
                            contents=[
                                types.Part.from_bytes(data=audio_bytes, mime_type=mime),
                                (
                                    "Transcribe the spoken words or quiet whispers in this audio file verbatim in whatever language "
                                    "is spoken (e.g. English, Kannada, Hindi, Tamil, Telugu). "
                                    "Output ONLY the transcribed speech with no commentary or quotes. If completely silent, output empty text."
                                ),
                            ],
                        )
                        if resp.text and not _is_prompt_hallucination(resp.text):
                            text = resp.text.strip()
                            engine = model_name
                            print(f"[GEMINI AUDIO TRANSCRIBED:{model_name}]: \"{text}\"")
                            break
                    except Exception as ge:
                        last_error = f"Gemini fallback ({model_name}): {ge}"
                        print(f"[GEMINI AUDIO FALLBACK WARNING:{model_name}]: {ge}")
            except Exception as e:
                last_error = f"Gemini audio setup error: {e}"
                print(f"[GEMINI AUDIO FALLBACK WARNING]: {e}")

    if processed_path != file_path and os.path.exists(processed_path):
        try:
            os.remove(processed_path)
        except Exception:
            pass

    error_out = ""
    if not text:
        if not ffmpeg_bin and engine == "none":
            error_out = "PC is missing ffmpeg (required to decode phone .m4a recordings). Install ffmpeg or add GEMINI_API_KEY in .env."
        elif not whisper_available and not (os.getenv("GEMINI_API_KEY") or "").strip():
            error_out = "Speech engine unavailable on backend (install openai-whisper + ffmpeg, or set GEMINI_API_KEY)."
        elif last_error and "WinError 2" in last_error:
            error_out = "ffmpeg was not found on your PC PATH. Install ffmpeg and restart the backend."
        elif last_error:
            error_out = f"Could not decode/transcribe audio: {last_error[:180]}"

    return {
        "text": text,
        "language": language,
        "engine": engine,
        "ffmpeg_available": bool(ffmpeg_bin),
        "audio_size_bytes": file_size,
        "audio_duration_sec": dur_sec,
        "raw_peak": raw_peak,
        "error": error_out,
    }
