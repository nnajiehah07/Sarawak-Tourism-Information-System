"""Shared options and limits used by search and comparison flows."""

from app.domain.listing import ListingCategory

CATEGORIES = tuple(ListingCategory)
LANGUAGE_OPTIONS = (("en", "English"), ("ms", "Bahasa Melayu"), ("zh", "中文"))
MIN_COMPARE_ITEMS = 2
MAX_COMPARE_ITEMS = 4


def sanitize_keywords(value: str) -> list[str]:
    """Keep letters, digits, spaces, and simple word separators in keywords."""
    import re

    cleaned = re.sub(r"[^\w\s'-]", " ", value or "", flags=re.UNICODE)
    return cleaned.split()
