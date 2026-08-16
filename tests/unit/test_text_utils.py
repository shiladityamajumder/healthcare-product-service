from app.utils.text import normalize_name, slugify


def test_slugify_is_stable_and_url_safe() -> None:
    assert slugify("  Crocin® Advance 500 MG ") == "crocin-advance-500-mg"


def test_normalize_name_is_case_and_space_insensitive() -> None:
    assert normalize_name("  Sodium   Chloride ") == "sodium chloride"
