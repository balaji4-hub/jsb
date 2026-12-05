from __future__ import annotations
import base64
import logging
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

SARVAM_LANGUAGES = {
    "hi-IN": "हिन्दी (Hindi)",
    "kn-IN": "ಕನ್ನಡ (Kannada)",
    "ta-IN": "தமிழ் (Tamil)",
    "te-IN": "తెలుగు (Telugu)",
    "mr-IN": "मराठी (Marathi)",
    "bn-IN": "বাংলা (Bengali)",
    "gu-IN": "ગુજરાતી (Gujarati)",
    "en-IN": "English (Indian)"
}

_TRANSLATION_CACHE: dict[str, str] = {}
_SPEECH_CACHE: dict[str, bytes] = {}

def get_sarvam_api_key() -> str:
    return os.getenv("SARVAM_API_KEY", "").strip()

def is_sarvam_configured() -> bool:
    return bool(get_sarvam_api_key())

def clean_financial_text(text: str) -> str:
    if not text:
        return ""
    t = text.replace("₹", "Rupees ").replace("Rs.", "Rupees ").replace("Rs ", "Rupees ")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:1500]

def translate_text(
    text: str,
    target_language_code: str = "hi-IN",
    source_language_code: str = "en-IN",
    mode: str = "formal",
    timeout: int = 15
) -> dict:
    if not text or not text.strip():
        return {"status": "error", "error": "Empty text provided", "translated_text": text}
    
    clean_input = clean_financial_text(text)
    if target_language_code == source_language_code:
        return {"status": "success", "translated_text": clean_input, "language_code": target_language_code}
    
    cache_key = f"{source_language_code}->{target_language_code}:{clean_input}"
    if cache_key in _TRANSLATION_CACHE:
        return {
            "status": "success",
            "translated_text": _TRANSLATION_CACHE[cache_key],
            "language_code": target_language_code,
            "cached": True
        }
    
    api_key = get_sarvam_api_key()
    if not api_key:
        return {"status": "unconfigured", "error": "Sarvam API key not configured", "translated_text": clean_input}
    
    url = "https://api.sarvam.ai/translate"
    headers = {
        "api-subscription-key": api_key,
        "Content-Type": "application/json"
    }
    payload = {
        "input": clean_input,
        "source_language_code": source_language_code,
        "target_language_code": target_language_code,
        "mode": mode
    }
    
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            translated = data.get("translated_text", clean_input)
            _TRANSLATION_CACHE[cache_key] = translated
            return {"status": "success", "translated_text": translated, "language_code": target_language_code}
        else:
            log.warning("Sarvam translate returned status %s: %s", resp.status_code, resp.text[:200])
            return {"status": "error", "error": f"API returned {resp.status_code}", "translated_text": clean_input}
    except Exception as e:
        log.exception("Sarvam translate failed")
        return {"status": "error", "error": str(e), "translated_text": clean_input}

def generate_speech(
    text: str,
    language_code: str = "hi-IN",
    model: str = "bulbul:v3",
    speaker: str = "aditya",
    speech_sample_rate: int = 8000,
    timeout: int = 20
) -> dict:
    if not text or not text.strip():
        return {"status": "error", "error": "Empty text provided", "audio_bytes": None}
    
    clean_input = clean_financial_text(text)
    cache_key = f"{language_code}:{speaker}:{clean_input}"
    if cache_key in _SPEECH_CACHE:
        return {
            "status": "success",
            "audio_bytes": _SPEECH_CACHE[cache_key],
            "language_code": language_code,
            "cached": True
        }
    
    api_key = get_sarvam_api_key()
    if not api_key:
        return {"status": "unconfigured", "error": "Sarvam API key not configured", "audio_bytes": None}
    
    url = "https://api.sarvam.ai/text-to-speech"
    headers = {
        "api-subscription-key": api_key,
        "Content-Type": "application/json"
    }
    payload = {
        "text": clean_input,
        "language_code": language_code,
        "model": model,
        "speaker": speaker,
        "speech_sample_rate": speech_sample_rate
    }
    
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            audios = data.get("audios", [])
            if audios and audios[0]:
                audio_bytes = base64.b64decode(audios[0])
                _SPEECH_CACHE[cache_key] = audio_bytes
                return {"status": "success", "audio_bytes": audio_bytes, "language_code": language_code}
            return {"status": "error", "error": "No audio returned in response", "audio_bytes": None}
        else:
            log.warning("Sarvam TTS returned status %s: %s", resp.status_code, resp.text[:200])
            return {"status": "error", "error": f"API returned {resp.status_code}", "audio_bytes": None}
    except Exception as e:
        log.exception("Sarvam TTS failed")
        return {"status": "error", "error": str(e), "audio_bytes": None}

def speak_and_translate(
    text: str,
    target_language_code: str = "hi-IN",
    source_language_code: str = "en-IN"
) -> dict:
    trans_res = translate_text(text, target_language_code=target_language_code, source_language_code=source_language_code)
    final_text = trans_res.get("translated_text", text)
    speech_res = generate_speech(final_text, language_code=target_language_code)
    
    return {
        "translated_text": final_text,
        "audio_bytes": speech_res.get("audio_bytes"),
        "language_code": target_language_code,
        "status": "success" if speech_res.get("status") == "success" else "partial",
        "error": speech_res.get("error") or trans_res.get("error")
    }
