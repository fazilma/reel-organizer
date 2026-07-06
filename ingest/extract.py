import re

REEL_RE = re.compile(r"/reels?/([A-Za-z0-9_-]+)")


def extract_shortcodes(hrefs: list) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for href in hrefs:
        if not href:
            continue
        m = REEL_RE.search(href)
        if m and m.group(1) not in seen:
            seen.add(m.group(1))
            out.append(m.group(1))
    return out
