import re
from typing import Optional
from urllib.parse import parse_qs, urlparse

import httpx

DOUYIN_URL_RE = re.compile(
    r"https?://(?:v\.douyin\.com|www\.douyin\.com|m\.douyin\.com|www\.iesdouyin\.com|iesdouyin\.com)/[^\s\"'<>]+"
)
VIDEO_ID_PATH_RE = re.compile(r"/(?:video|note)/(\d+)")
TRAILING_PUNCT = ".,。，！!？?）)】]；;：:'\"”’"


def normalize_douyin_url(url: str) -> str:
    """Normalize Douyin modal_id / share / mobile URLs to canonical douyin.com/video/<id>."""
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()

    if "douyin.com" in host or "iesdouyin.com" in host:
        qs = parse_qs(parsed.query)
        modal_ids = qs.get("modal_id") or []
        for mid in modal_ids:
            if mid.isdigit():
                return f"https://www.douyin.com/video/{mid}"

        match = VIDEO_ID_PATH_RE.search(parsed.path or "")
        if match:
            return f"https://www.douyin.com/video/{match.group(1)}"

    return url


def extract_douyin_url(raw_text: str) -> Optional[str]:
    """Extract and normalize a Douyin share/video URL from pasted text or browser address."""
    if not raw_text:
        return None
    match = DOUYIN_URL_RE.search(raw_text.strip())
    if not match:
        return None
    url = match.group(0).rstrip(TRAILING_PUNCT)
    if not url:
        return None
    return normalize_douyin_url(url)


def resolve_canonical_douyin_url(url: str) -> str:
    """Normalize URL and resolve v.douyin.com short links to canonical /video/<id> when possible."""
    normalized = normalize_douyin_url(url)
    parsed = urlparse(normalized)
    if (parsed.netloc or "").lower() != "v.douyin.com":
        return normalized

    try:
        with httpx.Client(follow_redirects=True, timeout=10.0) as client:
            res = client.get(
                normalized,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    )
                },
            )
            return normalize_douyin_url(str(res.url))
    except Exception:
        return normalized
