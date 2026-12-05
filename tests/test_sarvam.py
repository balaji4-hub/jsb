from finsight.sarvam import SARVAM_LANGUAGES, clean_financial_text, translate_text, generate_speech, is_sarvam_configured

def test_sarvam_configured():
    assert is_sarvam_configured() is True
    assert "hi-IN" in SARVAM_LANGUAGES
    assert "ta-IN" in SARVAM_LANGUAGES

def test_clean_financial_text():
    assert clean_financial_text("Cash ₹50,000") == "Cash Rupees 50,000"
    assert clean_financial_text("") == ""

def test_translate_same_language():
    res = translate_text("Hello", target_language_code="en-IN", source_language_code="en-IN")
    assert res["status"] == "success"
    assert res["translated_text"] == "Hello"

def test_translate_empty():
    res = translate_text("", target_language_code="hi-IN")
    assert res["status"] == "error"
