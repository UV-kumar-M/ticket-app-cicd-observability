"""Email/phone masking for outbound AI requests."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Candidate phone numbers: optional +, digits separated by spaces/dashes/parens/dots.
PHONE_CANDIDATE_RE = re.compile(
    r"(?<!\w)(?:\+?\d[\d\s().-]{5,}\d)(?!\w)"
)
DATE_LIKE_RE = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}$")


def _looks_like_phone(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7 or len(digits) > 15:
        return False
    compact = value.strip()
    # Avoid masking ISO-like dates (e.g. 2026-12-08).
    if DATE_LIKE_RE.match(compact):
        return False
    # Avoid pure year-like or short numeric tokens without separators/+.
    return not (compact.isdigit() and len(digits) <= 6)


def mask_pii(text: str) -> str:
    """Replace emails and phone numbers with literal placeholders."""
    if not text:
        return text
    masked = EMAIL_RE.sub("[EMAIL]", text)

    def _replace_phone(match: re.Match[str]) -> str:
        candidate = match.group(0)
        return "[PHONE]" if _looks_like_phone(candidate) else candidate

    return PHONE_CANDIDATE_RE.sub(_replace_phone, masked)
