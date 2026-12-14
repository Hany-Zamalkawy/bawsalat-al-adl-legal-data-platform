"""Arabic legal NLP utilities: normalization, Gazette visual-order PDF decoding, article parsing, and sorting."""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime

from models import Article

logger = logging.getLogger(__name__)

_ARABIC_INDIC_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")
_ALEF_VARIANTS_RE = re.compile(r"[إأآٱ]")
_TA_MARBUTA_RE = re.compile(r"ة")
_ALEF_MAQSURA_RE = re.compile(r"ى")
_HORIZONTAL_SPACE_RE = re.compile(r"[ \t]+")
_EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")
_UNSAFE_FILENAME_RE = re.compile(r"[^\w\-.]")

# Visual-order Official Gazette PDF glyph helpers
_VISUAL_MIRROR_TRANS = str.maketrans("()[]{}<>«»", ")(][}{><»«")
_LTR_RUN_RE = re.compile(
    r"[0-9\u0660-\u0669\u06F0-\u06F9A-Za-z]+(?:[./:,][0-9\u0660-\u0669]+)*"
)
_ARABIC_ANY_RE = re.compile(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_PRESENTATION_FORMS_RE = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")

_ARABIC_MONTHS: dict[str, int] = {
    "يناير": 1,
    "فبراير": 2,
    "مارس": 3,
    "ابريل": 4,
    "مايو": 5,
    "ماي": 5,
    "يونيو": 6,
    "يونيه": 6,
    "يوليو": 7,
    "يوليه": 7,
    "اغسطس": 8,
    "سبتمبر": 9,
    "سبتمبرا": 9,
    "اكتوبر": 10,
    "نوفمبر": 11,
    "ديسمبر": 12,
}

_ARABIC_LETTER_ORDER: dict[str, int] = {
    "ا": 1,
    "ب": 2,
    "ج": 3,
    "د": 4,
    "ه": 5,
    "و": 6,
    "ز": 7,
    "ح": 8,
    "ط": 9,
    "ي": 10,
}


def normalize_arabic_digits(text: str) -> str:
    """Convert Eastern Arabic-Indic numerals to standard ASCII digits."""
    if not text:
        return ""
    return text.translate(_ARABIC_INDIC_TRANS)


def normalize_arabic_text(
    text: str,
    remove_diacritics: bool = True,
    unify_alef: bool = True,
) -> str:
    """
    Standardize Arabic text for consistent search, validation, and boundary matching.

    - Removes Tatweel / Kashida.
    - Converts Eastern Arabic numerals to ASCII digits.
    - Optionally strips Tashkeel (diacritics) and unifies Alef variants.
    """
    if not text:
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.replace("\u0640", "")
    cleaned = normalize_arabic_digits(cleaned)

    if remove_diacritics:
        cleaned = _DIACRITICS_RE.sub("", cleaned)

    if unify_alef:
        cleaned = _ALEF_VARIANTS_RE.sub("ا", cleaned)

    cleaned = _HORIZONTAL_SPACE_RE.sub(" ", cleaned)
    cleaned = _EXCESS_NEWLINES_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def normalize_arabic_search_query(text: str) -> str:
    """
    Aggressive query/search folding for recall-boosted Arabic lexical matching.

    Folds Alef variants, strips diacritics/tatweel, converts digits, and unifies
    final Ta-Marbuta (ة -> ه) and Alef-Maqsura (ى -> ي) for fuzzy search forms.
    """
    base = normalize_arabic_text(text, remove_diacritics=True, unify_alef=True)
    if not base:
        return ""
    folded = _TA_MARBUTA_RE.sub("ه", base)
    folded = _ALEF_MAQSURA_RE.sub("ي", folded)
    return folded


def is_visual_order_arabic(text: str) -> bool:
    """
    Detect whether extracted PDF text uses visual-order Arabic Presentation Forms
    (common in Egyptian Official Gazette PDFs where lines are stored LTR-reversed).
    """
    if not text:
        return False
    pres_count = len(_PRESENTATION_FORMS_RE.findall(text))
    arabic_count = len(_ARABIC_ANY_RE.findall(text))
    return arabic_count >= 10 and (pres_count / arabic_count) >= 0.25


def fix_visual_order_line(line: str) -> str:
    """Decode a single visual-order Arabic presentation-form line into logical RTL Unicode."""
    if not _ARABIC_ANY_RE.search(line):
        return line
    rev = line[::-1].translate(_VISUAL_MIRROR_TRANS)
    rev = _LTR_RUN_RE.sub(lambda match: match.group()[::-1], rev)
    rev = unicodedata.normalize("NFKC", rev)
    return rev.replace("\u0640", "")


def fix_visual_order_arabic(text: str) -> tuple[str, bool]:
    """
    Decode visual-order Arabic PDF text if Presentation Forms are detected.

    Returns `(decoded_text, was_reshaped)`. Safe to call on already-logical text
    (leaves normal UTF-8 Arabic text untouched).
    """
    if not is_visual_order_arabic(text):
        return text, False
    decoded = "\n".join(fix_visual_order_line(line) for line in text.split("\n"))
    return decoded, True


def sanitize_filename(filename: str) -> str:
    """Replace characters unsafe for cross-platform filenames with underscores."""
    sanitized = _UNSAFE_FILENAME_RE.sub("_", filename.strip())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    return sanitized or "document"


def build_cached_pdf_name(year: int | str, law_number: str) -> str:
    """Build a deterministic local filename for a cached PDF attachment."""
    stem = sanitize_filename(f"{year}_{law_number}")
    return f"{stem}.pdf"


def parse_arabic_date(raw: str | None) -> str | None:
    """
    Parse an Arabic or numeric date string into ISO-8601 format (YYYY-MM-DD).

    Examples:
        "15 مارس 2021"   -> "2021-03-15"
        "١٥ أكتوبر ٢٠٢٤" -> "2024-10-15"
        "2021/03/15"     -> "2021-03-15"
    """
    if not raw or not raw.strip():
        return None

    cleaned = normalize_arabic_digits(raw.strip())

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue

    normalized = normalize_arabic_text(cleaned)
    match = re.search(r"(\d{1,2})\s+([^\d]+?)\s+(\d{4})", normalized)
    if match:
        day = int(match.group(1))
        month_word = match.group(2).strip()
        year = int(match.group(3))
        month = _ARABIC_MONTHS.get(month_word)
        if month:
            try:
                return datetime(year, month, day).date().isoformat()
            except ValueError:
                pass

    logger.warning("Could not parse date string: %r", raw)
    return None


class ArticleParser:
    """
    Split Arabic legislation text into structured Article records.

    Matches headers on normalized lines (so vocalized headers like 'المادَّةُ الأُولَى'
    and Arabic-Indic numerals like 'مادة (١٢) مكرر' are recognized reliably) while
    preserving the original text inside each Article's content.
    """

    _ORDINAL_MAP: dict[str, str] = {
        "الاولى": "1",
        "اولى": "1",
        "الاول": "1",
        "الثانية": "2",
        "ثانية": "2",
        "الثاني": "2",
        "الثالثة": "3",
        "ثالثة": "3",
        "الثالث": "3",
        "الرابعة": "4",
        "رابعة": "4",
        "الرابع": "4",
        "الخامسة": "5",
        "خامسة": "5",
        "الخامس": "5",
        "السادسة": "6",
        "سادسة": "6",
        "السادس": "6",
        "السابعة": "7",
        "سابعة": "7",
        "السابع": "7",
        "الثامنة": "8",
        "ثامنة": "8",
        "الثامن": "8",
        "التاسعة": "9",
        "تاسعة": "9",
        "التاسع": "9",
        "العاشرة": "10",
        "عاشرة": "10",
        "العاشر": "10",
        "الحادية عشرة": "11",
        "الحادي عشر": "11",
        "الثانية عشرة": "12",
        "الثاني عشر": "12",
        "الثالثة عشرة": "13",
        "الثالث عشر": "13",
        "الرابعة عشرة": "14",
        "الرابع عشر": "14",
        "الخامسة عشرة": "15",
        "الخامس عشر": "15",
    }

    _NUMERIC_HEADER_RE = re.compile(
        r"^[\(\[（]?\s*(?:المادة|مادة)\s*[\(\[（]?\s*"
        r"(\d+(?:\s*(?:مكرر(?:ا)?(?:\s*(?:ثانيا|ثالثا|رابعا|[اأبجدهوز]))?|[اأبجدهوز]))?)"
        r"\s*[\)\]）]?(?:\s*[:\-–—.]|\s+|$)"
    )

    _ORDINAL_KEYS_PATTERN = "|".join(
        sorted(_ORDINAL_MAP.keys(), key=len, reverse=True)
    )
    _ORDINAL_HEADER_RE = re.compile(
        r"^[\(\[（]?\s*(?:المادة|مادة)\s+("
        + _ORDINAL_KEYS_PATTERN
        + r")(?:\s+(مكرر(?:ا)?))?\s*[\)\]）]?(?:\s*[:\-–—.]|\s+|$)"
    )

    @classmethod
    def _extract_header_number(cls, raw_line: str) -> str | None:
        normalized_line = normalize_arabic_text(raw_line)
        if not normalized_line:
            return None

        numeric_match = cls._NUMERIC_HEADER_RE.match(normalized_line)
        if numeric_match:
            raw_num = re.sub(r"\s+", " ", numeric_match.group(1)).strip()
            raw_num = re.sub(r"\bمكررا\b", "مكرر", raw_num)
            return raw_num

        ordinal_match = cls._ORDINAL_HEADER_RE.match(normalized_line)
        if ordinal_match:
            word = ordinal_match.group(1)
            base_num = cls._ORDINAL_MAP.get(word, word)
            if ordinal_match.group(2):
                return f"{base_num} مكرر"
            return base_num

        return None

    @classmethod
    def parse(cls, raw_text: str) -> list[Article]:
        """Extract ordered Article objects from a full legal document text."""
        if not raw_text or not raw_text.strip():
            return []

        decoded_text, _ = fix_visual_order_arabic(raw_text)
        lines = decoded_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        articles: list[Article] = []
        current_number: str | None = None
        current_lines: list[str] = []

        for line in lines:
            detected_number = cls._extract_header_number(line)
            if detected_number is not None:
                if current_number is not None:
                    body = "\n".join(current_lines).strip()
                    if body:
                        articles.append(Article(article_number=current_number, content=body))
                current_number = detected_number
                current_lines = [line.strip()]
            elif current_number is not None:
                current_lines.append(line)

        if current_number is not None:
            body = "\n".join(current_lines).strip()
            if body:
                articles.append(Article(article_number=current_number, content=body))

        if not articles:
            logger.debug("No article boundaries detected in provided legal text.")

        return articles

    @classmethod
    def parse_articles(cls, raw_text: str) -> list[Article]:
        """Backward-compatible alias for ArticleParser.parse()."""
        return cls.parse(raw_text)


def normalize_article_key(raw: str | int | None) -> str | None:
    """
    Canonicalize an article identifier for warehouse joins and comparisons.

    Examples:
        '05'            -> '5'
        '١٢٤'           -> '124'
        '11 مكرر'       -> '11-1'
        '18 مكرر ثانيا' -> '18-2'
        '12 مكرر ب'     -> '12-2'
        'الأولى'        -> 'ord-1'
    """
    if raw is None:
        return None
    cleaned = normalize_arabic_text(str(raw))
    cleaned = re.sub(r"^(?:المادة|مادة)\s*", "", cleaned).strip(" ()[]")
    if not cleaned:
        return None

    if re.fullmatch(r"\d+", cleaned):
        return str(int(cleaned))

    mokarrar = re.fullmatch(r"(\d+)\s*مكرر(?:ا)?\s*(.*)", cleaned)
    if mokarrar:
        base = str(int(mokarrar.group(1)))
        tail = mokarrar.group(2).strip(" ()")
        if "ثانيا" in tail:
            return f"{base}-2"
        if "ثالثا" in tail:
            return f"{base}-3"
        if "رابعا" in tail:
            return f"{base}-4"
        if tail in _ARABIC_LETTER_ORDER:
            return f"{base}-{_ARABIC_LETTER_ORDER[tail]}"
        return f"{base}-1"

    if cleaned in ArticleParser._ORDINAL_MAP:
        return f"ord-{ArticleParser._ORDINAL_MAP[cleaned]}"

    return cleaned


def article_sort_key(article_number: str | int | None) -> tuple[int, int, int, str]:
    """
    Natural numeric sort key for Egyptian statutory article identifiers.

    Ensures promulgation ordinals ('ord-1' / 'الأولى') sort first or cleanly,
    followed by ('1', '1 مكرر', '1 مكرر ب', '2', '10', '100') instead of ASCII ('1', '10', '2').
    """
    canonical = normalize_article_key(article_number) or ""
    if canonical.startswith("ord-"):
        return (0, int(canonical.split("-", 1)[1]), 0, str(article_number or ""))
    exact_num = re.fullmatch(r"(\d+)(?:-(\d+))?", canonical)
    if exact_num:
        base = int(exact_num.group(1))
        sub = int(exact_num.group(2) or 0)
        return (1, base, sub, str(article_number or ""))
    leading = re.match(r"(\d+)\s*([اأبجدهوز])?", normalize_arabic_text(str(article_number or "")))
    if leading:
        base = int(leading.group(1))
        letter = leading.group(2) or ""
        return (1, base, _ARABIC_LETTER_ORDER.get(letter, 0), str(article_number or ""))
    return (2, 999_999, 0, str(article_number or ""))
