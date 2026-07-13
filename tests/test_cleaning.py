from parser.cleaning import (
    is_page_number,
    margin_key,
    normalize_line,
    should_dehyphenate,
    starts_list_item,
)


def test_normalize_ligatures() -> None:
    assert normalize_line("ﬁnal ﬂow") == "final flow"


def test_normalize_spaces() -> None:
    assert normalize_line("Deep   Generative\tAI") == "Deep Generative AI"


def test_normalize_bullet() -> None:
    assert normalize_line("• First item") == "- First item"


def test_page_number_detection() -> None:
    assert is_page_number("12")
    assert is_page_number("Page 12")
    assert is_page_number("12 of 30")
    assert not is_page_number("Section 12")


def test_repeated_margin_key() -> None:
    assert margin_key("Page 1 of 20") == margin_key("Page 2 of 20")


def test_dehyphenation() -> None:
    assert should_dehyphenate("genera-", "tive")
    assert not should_dehyphenate("state-of-the-", "Art")


def test_list_item_detection() -> None:
    assert starts_list_item("- First item")
    assert starts_list_item("1. Introduction")
    assert starts_list_item("a) Example")