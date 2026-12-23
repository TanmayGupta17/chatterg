"""Fetch an official page or PDF and return its text."""
import io
import re
import unicodedata

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

UA = {"User-Agent": "Mozilla/5.0 (compatible; source-check)"}


def fix_glyphs(text: str) -> str:
    """PDF fonts give odd characters: joined letters, and two stand-ins for the rupee sign."""
    text = text.replace("/uni20B9.INDIAN_RUPEE_SIGN", "₹").replace("`", "₹").replace("/f_", "f")
    return unicodedata.normalize("NFKC", text)


def fetch(url: str) -> tuple[bytes, bool]:
    response = requests.get(url, headers=UA, timeout=60)
    response.raise_for_status()
    return response.content, response.content[:5] == b"%PDF-"


def pdf_pages(content: bytes) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages]


def html_text(content: bytes, main_only: bool = False) -> str:
    soup = BeautifulSoup(content, "html.parser", from_encoding="utf-8")
    drop = ["script", "style", "noscript", "svg"]
    if main_only:
        drop += ["nav", "header", "footer", "form", "table"]
    for tag in soup(drop):
        tag.decompose()
    root = (soup.find("main") or soup.body or soup) if main_only else soup
    return re.sub(r"[ \t]+", " ", root.get_text("\n" if main_only else " "))
