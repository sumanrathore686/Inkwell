from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from ..models import Edition


class EditionPdfError(RuntimeError):
    pass


LANGUAGE_FONT_ENV = {"en": "PDF_FONT_PATH_EN", "hi": "PDF_FONT_PATH_HI", "kn": "PDF_FONT_PATH_KN"}
WINDOWS_FONT_CANDIDATES = {
    "en": [r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\times.ttf"],
    "hi": [r"C:\Windows\Fonts\Nirmala.ttf", r"C:\Windows\Fonts\NirmalaUI.ttf"],
    "kn": [r"C:\Windows\Fonts\Nirmala.ttf", r"C:\Windows\Fonts\NirmalaUI.ttf", r"C:\Windows\Fonts\Tunga.ttf"],
}
PDF_COPY = {
    "en": {"issue": "VOL. I / NO.", "tagline": "Your interests. Your stories. Your edition.", "source": "Source", "matches": "Why this was selected", "partial": "Publisher description; full text unavailable"},
    "hi": {"issue": "खंड I / अंक", "tagline": "आपकी रुचियाँ। आपकी खबरें। आपका संस्करण।", "source": "स्रोत", "matches": "चयन का कारण", "partial": "प्रकाशक का विवरण; पूरा लेख उपलब्ध नहीं"},
    "kn": {"issue": "ಸಂಪುಟ I / ಸಂಚಿಕೆ", "tagline": "ನಿಮ್ಮ ಆಸಕ್ತಿಗಳು. ನಿಮ್ಮ ಸುದ್ದಿಗಳು. ನಿಮ್ಮ ಆವೃತ್ತಿ.", "source": "ಮೂಲ", "matches": "ಆಯ್ಕೆಯ ಕಾರಣ", "partial": "ಪ್ರಕಾಶಕರ ವಿವರಣೆ; ಪೂರ್ಣ ಲೇಖನ ಲಭ್ಯವಿಲ್ಲ"},
}
MONTH_NAMES = {
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "kn": ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"],
}


def _font_path(language: str) -> str:
    configured = os.getenv(LANGUAGE_FONT_ENV[language], "").strip()
    candidates = [configured] if configured else WINDOWS_FONT_CANDIDATES[language]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise EditionPdfError(
        f"No Unicode PDF font configured for {language}. Set {LANGUAGE_FONT_ENV[language]} to an installed TTF font that supports this script."
    )


def _localized_date(value: datetime, language: str) -> str:
    if language == "en":
        return value.strftime("%B %d, %Y")
    month = MONTH_NAMES[language][value.month - 1]
    return f"{value.day} {month} {value.year}"


def render_edition_pdf(edition: Edition) -> bytes:
    language = edition.language
    if language not in LANGUAGE_FONT_ENV:
        raise EditionPdfError(f"PDF export does not support language '{language}'.")
    font = _font_path(language)
    pdf = FPDF(format="A4", unit="mm")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.set_margins(18, 14, 18)
    pdf.add_font("Inkwell", fname=font)
    pdf.set_font("Inkwell", size=9)
    copy = PDF_COPY[language]
    if language in {"hi", "kn"}:
        try:
            pdf.set_text_shaping(use_shaping_engine=True, script="Devanagari" if language == "hi" else "Kannada", language=language)
        except (ImportError, RuntimeError) as error:
            raise EditionPdfError("Complex-script shaping requires the uharfbuzz dependency.") from error

    pdf.set_text_color(90, 77, 65)
    publication_line = f"{copy['issue']} {edition.id:02d}  ·  {_localized_date(edition.published_at, language)}"
    pdf.cell(0, 6, publication_line, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(40, 35, 31)
    pdf.line(18, pdf.get_y() + 1, 192, pdf.get_y() + 1)
    pdf.set_font("Inkwell", size=34)
    pdf.set_text_color(40, 35, 31)
    pdf.cell(0, 17, "Inkwell", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Inkwell", size=10)
    pdf.cell(0, 7, copy["tagline"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.line(18, pdf.get_y() + 2, 192, pdf.get_y() + 2)
    pdf.ln(7)

    for item in edition.content_snapshot:
        pdf.set_text_color(141, 57, 62)
        pdf.set_font("Inkwell", size=9)
        pdf.multi_cell(0, 5, str(item.get("category", "News")).upper())
        pdf.set_text_color(40, 35, 31)
        pdf.set_font("Inkwell", size=17)
        pdf.multi_cell(0, 8, str(item.get("title", "")))
        pdf.set_text_color(88, 79, 70)
        pdf.set_font("Inkwell", size=10)
        pdf.multi_cell(0, 5, str(item.get("summary", "")))
        if item.get("summary_source") == "feed_description":
            pdf.set_font("Inkwell", size=8)
            pdf.multi_cell(0, 4, copy["partial"])
        pdf.set_font("Inkwell", size=8)
        pdf.set_text_color(110, 101, 92)
        pdf.multi_cell(0, 5, f"{copy['source']}: {item.get('source', '')}  ·  {item.get('url', '')}")
        explanation = item.get("recommendation_explanation", "")
        if explanation:
            pdf.multi_cell(0, 5, f"{copy['matches']}: {explanation}")
        pdf.ln(5)

    return bytes(pdf.output())