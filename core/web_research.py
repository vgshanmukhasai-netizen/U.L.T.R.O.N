"""Live internet research & web page text extraction for ULTRON."""

from __future__ import annotations

from html.parser import HTMLParser
import logging
import re
from typing import Any
from urllib.parse import quote_plus

import httpx

_log = logging.getLogger("ultron.web_research")
_HEADERS = {"User-Agent": "ULTRON-OS/7.0 (Windows Assistant Research Agent)"}


class _ReadableTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "footer"} and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self.chunks.append(cleaned)


def extract_html_text(html_body: str, max_chars: int = 5000) -> str:
    parser = _ReadableTextParser()
    parser.feed(html_body)
    joined = " ".join(parser.chunks)
    return joined[:max_chars]


def fetch_url_text(url: str, max_chars: int = 5000, timeout: float = 10.0) -> dict[str, Any]:
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"
    with httpx.Client(timeout=timeout, follow_redirects=True, headers=_HEADERS) as client:
        resp = client.get(target)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "json" in content_type.lower():
            text = resp.text[:max_chars]
        else:
            text = extract_html_text(resp.text, max_chars=max_chars)
    return {"url": str(resp.url), "text": text}


def research_topic(query: str, max_results: int = 5, timeout: float = 10.0) -> dict[str, Any]:
    """Perform live internet research via DuckDuckGo Instant Answer + Wikipedia REST summary."""
    clean_query = query.strip()
    if not clean_query:
        return {"query": "", "summary": "", "results": []}

    findings: list[dict[str, str]] = []
    summary_parts: list[str] = []

    with httpx.Client(timeout=timeout, follow_redirects=True, headers=_HEADERS) as client:
        # 1. DuckDuckGo Instant Answer JSON API
        try:
            ddg_url = f"https://api.duckduckgo.com/?q={quote_plus(clean_query)}&format=json&no_html=1&skip_disambig=1"
            r_ddg = client.get(ddg_url)
            if r_ddg.status_code == 200:
                data = r_ddg.json()
                abstract = str(data.get("AbstractText") or "").strip()
                abstract_url = str(data.get("AbstractURL") or "").strip()
                if abstract:
                    summary_parts.append(abstract)
                    findings.append({"title": str(data.get("Heading") or clean_query), "snippet": abstract, "url": abstract_url})
                for topic in data.get("RelatedTopics", [])[:max_results]:
                    if isinstance(topic, dict) and topic.get("Text"):
                        findings.append(
                            {
                                "title": str(topic.get("Text", ""))[:80],
                                "snippet": str(topic.get("Text", "")),
                                "url": str(topic.get("FirstURL", "")),
                            }
                        )
        except Exception as exc:
            _log.debug("DDG research lookup failed: %s", exc)

        # 2. Wikipedia REST summary
        try:
            wiki_slug = quote_plus(clean_query.replace(" ", "_"))
            r_wiki = client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{wiki_slug}")
            if r_wiki.status_code == 200:
                wdata = r_wiki.json()
                extract = str(wdata.get("extract") or "").strip()
                page_url = str(wdata.get("content_urls", {}).get("desktop", {}).get("page", ""))
                if extract and extract not in summary_parts:
                    summary_parts.append(extract)
                    findings.append({"title": str(wdata.get("title") or clean_query), "snippet": extract, "url": page_url})
        except Exception as exc:
            _log.debug("Wikipedia research lookup failed: %s", exc)

    unique_results = findings[:max_results]
    combined = "\n\n".join(summary_parts) if summary_parts else "\n".join(f"- {r['snippet']} ({r['url']})" for r in unique_results)
    if not combined:
        combined = f"No live instant summaries returned for '{clean_query}'. Try opening a browser search or providing a direct URL."

    return {
        "query": clean_query,
        "summary": combined[:4500],
        "results": unique_results,
    }
