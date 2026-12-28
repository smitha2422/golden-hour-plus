"""
ocr.py
Extracts text from uploaded prescription images and PDF documents.
Supports:
1. PDF digital text extraction (pypdf) - instant & 100% accurate for hospital PDFs / lab reports.
2. EasyOCR (offline PyTorch-based neural OCR) - zero external binary dependency, robust on photos.
3. Tesseract OCR - local binary fallback if installed.
4. Gemini 2.5 Flash Multimodal Vision - cloud fallback for handwritten doctor slips if API key is provided.

Lightly parses candidate medications, dosages, frequencies, and reminder times for user confirmation.
"""
import os
import re
import json
from PIL import Image

# Global lazy loader for EasyOCR reader
_easyocr_reader = None

def get_easyocr_reader():
    """Lazily initializes the offline EasyOCR reader on CPU."""
    global _easyocr_reader
    if _easyocr_reader is None:
        try:
            import easyocr
            print("[OCR] Initializing EasyOCR English model (CPU)...")
            _easyocr_reader = easyocr.Reader(["en"], gpu=False, verbose=False)
            print("[OCR] EasyOCR ready.")
        except Exception as e:
            print(f"[EASYOCR INIT NOTICE]: {e}")
    return _easyocr_reader


# Standard Windows Tesseract binary paths
TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    r"C:\Users\Smithasrinivas\AppData\Local\Programs\Tesseract-OCR\tesseract.exe",
]

pytesseract = None
try:
    import pytesseract
    for path in TESSERACT_PATHS:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            break
except ImportError:
    pass


def extract_text(file_path: str) -> str:
    """
    Extracts text from a prescription image or PDF file.
    Supports PDF digital text extraction (pypdf), EasyOCR, Tesseract, and Gemini 2.5 Flash Vision.
    """
    text = ""
    is_pdf = file_path.lower().endswith(".pdf")

    # 1. If PDF, try digital text extraction first (instant and 100% accurate for digital slips/reports)
    if is_pdf:
        try:
            import pypdf
            reader = pypdf.PdfReader(file_path)
            pages_text = []
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    pages_text.append(extracted.strip())
            combined = "\n".join(pages_text).strip()
            if len(combined) > 15:
                text = combined
                print(f"[PDF TEXT EXTRACTED]: {len(text)} chars via pypdf")
        except Exception as e:
            print(f"[PDF DIGITAL EXTRACTION NOTICE]: {e}")

    # 2. Try EasyOCR for images or if PDF had no embedded text
    if not text and not is_pdf:
        try:
            reader = get_easyocr_reader()
            if reader is not None:
                lines = reader.readtext(file_path, detail=0)
                if lines:
                    text = "\n".join(lines).strip()
                    print(f"[EASYOCR EXTRACTED]: {len(text)} chars ({len(lines)} lines)")
        except Exception as e:
            print(f"[EASYOCR EXTRACTION NOTICE]: {e}")

    # 3. Try Tesseract as secondary local fallback
    if not text and not is_pdf and pytesseract is not None:
        try:
            image = Image.open(file_path)
            raw = pytesseract.image_to_string(image)
            if raw and len(raw.strip()) > 10:
                text = raw.strip()
                print(f"[TESSERACT OCR EXTRACTED]: {len(text)} chars")
        except Exception as e:
            print(f"[TESSERACT OCR NOTICE]: {e}")

    # 4. Fallback to Gemini 2.5 Flash Vision for handwritten prescriptions, scans, or complex PDFs
    if not text or len(text.split()) < 4:
        api_key = os.environ.get("GEMINI_API_KEY")
        if api_key:
            try:
                from google import genai
                client = genai.Client(api_key=api_key)
                uploaded_file = client.files.upload(file=file_path)
                resp = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[
                        uploaded_file,
                        (
                            "Extract all written and printed text from this medical prescription slip or document. "
                            "Transcribe doctor notes, medication names, dosages (e.g. 500mg, 10ml), "
                            "and frequency instructions (e.g. 1-0-1, OD, BD, twice daily). "
                            "Output only the transcribed text verbatim."
                        ),
                    ],
                )
                if resp.text:
                    text = resp.text.strip()
                    print(f"[GEMINI OCR EXTRACTED]: {len(text)} chars")
            except Exception as e:
                print(f"[GEMINI VISION OCR FALLBACK WARNING]: {e}")

    return text


_DOSAGE_RE = re.compile(
    r"(\b\d+(?:\.\d+)?\s*(?:mg|ml|mcg|g|iu|tablets?|tab|capsules?|cap|drops?)\b)",
    re.IGNORECASE,
)
_FREQ_RE = re.compile(
    r"(\b(?:1\s*-\s*0\s*-\s*1|1\s*-\s*1\s*-\s*1|1\s*-\s*0\s*-\s*0|0\s*-\s*0\s*-\s*1|0\s*-\s*1\s*-\s*0|once\s+daily|twice\s+daily|thrice\s+daily|four\s+times\s+daily|bd|od|tds|qid|sos|hs|prn)\b)",
    re.IGNORECASE,
)

FREQUENCY_TO_TIMES = {
    "od": "09:00",
    "once daily": "09:00",
    "1-0-0": "09:00",
    "0-1-0": "14:00",
    "0-0-1": "21:00",
    "hs": "21:00",
    "bedtime": "21:00",
    "bd": "09:00,21:00",
    "twice daily": "09:00,21:00",
    "1-0-1": "09:00,21:00",
    "tds": "09:00,15:00,21:00",
    "thrice daily": "09:00,15:00,21:00",
    "1-1-1": "09:00,15:00,21:00",
    "qid": "09:00,13:00,17:00,21:00",
    "four times daily": "09:00,13:00,17:00,21:00",
    "sos": "09:00",
    "prn": "09:00",
}


def default_times_for(frequency: str) -> str:
    """Returns standardized reminder times for a frequency string."""
    key = (frequency or "").lower().replace(" ", "")
    for pattern, times in FREQUENCY_TO_TIMES.items():
        if pattern.replace(" ", "") == key:
            return times
    return "09:00"


def clean_med_name(raw_line: str, dosage: str = "", freq: str = "") -> str:
    """Cleans a raw prescription line into a readable medicine name."""
    cleaned = raw_line
    # Remove dosage and frequency substrings with word boundaries
    if dosage:
        cleaned = re.sub(r"\b" + re.escape(dosage) + r"\b", "", cleaned, flags=re.IGNORECASE)
    if freq:
        cleaned = re.sub(r"\b" + re.escape(freq) + r"\b", "", cleaned, flags=re.IGNORECASE)
    # Remove remaining generic dosage/frequency matches
    cleaned = _DOSAGE_RE.sub("", cleaned)
    cleaned = _FREQ_RE.sub("", cleaned)

    # Clean out form identifiers, timing instructions, and common line noise
    noise_patterns = [
        r"\b(tab\.|tab|tablet|tablets|cap\.|cap|capsule|capsules|syr\.|syr|syrup|inj\.|inj|injection|oint\.|ointment|drops?)\b",
        r"\b(after\s+food|before\s+food|after\s+meals?|before\s+meals?|with\s+food|after\s+breakfast|before\s+breakfast|after\s+dinner|before\s+dinner|empty\s+stomach)\b",
        r"\b(morning|night|afternoon|evening|daily|bedtime|at\s+bedtime|sos|prn|stat)\b",
        r"\b(for\s+\d+\s*(?:days?|weeks?|months?)|x\s*\d+\s*(?:days?|weeks?|months?))\b",
        r"\b(for\s+fever|for\s+pain|for\s+cough|for\s+bp|for\s+sugar|for\s+cold)\b",
    ]
    for pat in noise_patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE)

    # Strip leading numbers, bullets, dots, dashes, colons
    cleaned = re.sub(r"^[\s\d\.\-\*\#\>\:\/\)\(\,\;]+", "", cleaned)
    # Strip trailing punctuation
    cleaned = re.sub(r"[\s\.\-\*\#\>\:\/\)\(\,\;]+$", "", cleaned)
    cleaned = " ".join(cleaned.split()).strip()

    # Check if cleaned name has at least 2 alphabetic letters
    alpha_count = len(re.findall(r"[a-zA-Z]", cleaned))
    return cleaned if alpha_count >= 2 else ""


def suggest_medications(text: str) -> list:
    """
    Best-effort parse into candidate medication entries.
    SUGGESTIONS ONLY -- the patient reviews and confirms each before creating reminders.
    """
    suggestions = []
    if not text:
        return suggestions

    raw_lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not raw_lines:
        return suggestions

    # Step 1: Pre-process lines and merge orphan lines (e.g. 'Tab Atorvastatin' + '20mg 0-0-1')
    merged_lines = []
    i = 0
    while i < len(raw_lines):
        cur = raw_lines[i]
        # If current line has a form prefix (Tab, Cap, Syr) but no dosage or frequency, look ahead
        has_prefix = bool(re.search(r"\b(tab|cap|syr|inj|tablet|capsule)\b", cur, re.IGNORECASE))
        has_dosage_or_freq = bool(_DOSAGE_RE.search(cur) or _FREQ_RE.search(cur))

        if has_prefix and not has_dosage_or_freq and i + 1 < len(raw_lines):
            next_line = raw_lines[i + 1]
            if _DOSAGE_RE.search(next_line) or _FREQ_RE.search(next_line):
                merged_lines.append(f"{cur} {next_line}")
                i += 2
                continue
        merged_lines.append(cur)
        i += 1

    seen_names = set()
    for line in merged_lines:
        if len(line) < 4:
            continue

        dosage_match = _DOSAGE_RE.search(line)
        freq_match = _FREQ_RE.search(line)

        if dosage_match or freq_match:
            dosage = dosage_match.group(1).strip() if dosage_match else ""
            freq = freq_match.group(1).strip() if freq_match else ""
            name = clean_med_name(line, dosage, freq)

            # Skip header lines, doctor names, or lines without valid medicine name
            if not name or len(name) < 2:
                continue
            if any(skip_word in name.lower() for skip_word in ["hospital", "doctor", "dr.", "patient", "clinic", "review in"]):
                continue

            times = default_times_for(freq)

            if name.lower() not in seen_names:
                seen_names.add(name.lower())
                suggestions.append({
                    "name": name,
                    "dosage": dosage,
                    "frequency": freq,
                    "times": times,
                    "raw_line": line,
                    "confirmed": False,
                })

    return suggestions
