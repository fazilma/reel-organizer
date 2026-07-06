from ingest.extract import extract_shortcodes


def test_extracts_and_dedupes_in_order():
    hrefs = [
        "/reel/AbC-12_x/",
        "https://www.instagram.com/reels/ZZZ999/",
        "/reel/AbC-12_x/",
        "/p/notareel/",
        None,
        "/explore/",
    ]
    assert extract_shortcodes(hrefs) == ["AbC-12_x", "ZZZ999"]


def test_empty_input():
    assert extract_shortcodes([]) == []
