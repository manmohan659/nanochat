"""
Web browsing for one reply: search, open a result, read the passages that matter.

  web_search  {"query": ...}                    numbered results, in order
  open_page   {"result": 2, "find": "..."}      opens result 2 of the latest search
  open_page   {"url": "https://...", "find": "..."}   opens a link the user sent

The model names a result by its number, because small models miscopy long addresses.
It can only open pages that a search returned or the user sent, so text on a page cannot
make it visit an address of the page's choosing (for example, one with chat text in it).

Pages are fetched by Tavily, not by this server, so no request from here can reach a
private address.
"""
from __future__ import annotations

import ipaddress
import os
import re
from typing import Any, Iterable
from urllib.parse import urlsplit

import requests

from _tools import ToolResult

MAX_PASSAGES = 3
MAX_PASSAGE_CHARS = 800
MIN_PARAGRAPH = 80
MAX_PAYLOAD_CHARS = 4000  # serve.py cuts a result at 4096, which would break its JSON
SUMMARY_URL = "https://tavily.com/answer"  # Tavily's own summary, listed first; it is not a page

_URL_RE = re.compile(r"https?://[^\s<>\"'`|\\]+", re.IGNORECASE)


def find_urls(text: str) -> list[str]:
    """The openable links in a message, without the punctuation around them."""
    urls = []
    for url in _URL_RE.findall(text):
        url = url.rstrip(".,;:!?*_")
        while url.endswith((")", "]")) and url.count("(") < url.count(")") + url.count("]") - url.count("["):
            url = url[:-1].rstrip(".,;:!?*_")
        if is_public_url(url) and url not in urls:
            urls.append(url)
    return urls


def is_public_url(url: str) -> bool:
    """http(s), a named public host, no login and no port."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".")
        if parts.scheme.lower() not in ("http", "https") or parts.username is not None or parts.port or len(url) > 1000:
            return False
    except ValueError:
        return False
    if "." not in host or host.endswith((".local", ".internal", ".localhost", ".home.arpa")):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return re.fullmatch(r"[0-9a-fx.]+", host) is None  # 0x7f.1 is an address too


def clean_passages(text: str) -> list[str]:
    """Tavily joins the best parts of a page with [...]. Keep their sentences: Markdown links are cut to
    their words, and tables, headings, footnote marks and edit links go."""
    passages = []
    for part in text.split("[...]"):
        part = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", part)
        part = re.sub(r"\[\\?\[[^\]]*\]\]\([^)]*\)", "", part)  # [\[1\]](#cite_note-1)
        part = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", part)
        part = re.sub(r"\\?\[(?:edit|\d+|citation needed)\\?\]", "", part)
        lines = [line for line in part.splitlines() if line.count("|") < 2 and not re.match(r"\s*#", line)]
        part = re.sub(r"\s+", " ", " ".join(lines)).strip(" |")
        if part:
            passages.append(part[:MAX_PASSAGE_CHARS])
    return passages[:MAX_PASSAGES]


class TavilyReader:
    """Fetches a page and returns the parts that match `find`."""

    def __init__(self, api_key: str | None = None, timeout: float = 15.0):
        self.api_key = api_key or os.environ.get("TAVILY_API_KEY")
        self.timeout = timeout

    def read(self, url: str, find: str) -> list[str]:
        if not self.api_key:
            raise ValueError("page reading is not set up")
        try:
            response = requests.post(
                "https://api.tavily.com/extract",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"urls": [url], "query": find[:400], "chunks_per_source": MAX_PASSAGES, "timeout": 10},
                timeout=self.timeout,
            )
            response.raise_for_status()
            results = response.json().get("results") or []
        except (requests.RequestException, ValueError) as exc:
            raise ValueError("the page could not be opened") from exc
        return clean_passages(results[0].get("raw_content") or "") if results else []


class Browser:
    """Runs the tool calls of one reply and remembers which pages it may open."""

    def __init__(self, registry, reader, user_text: str = "", question: str = ""):
        self.registry, self.reader = registry, reader
        self.question = question
        self.allowed = {url: "" for url in find_urls(user_text)}  # {url: title}
        self.results: list[str] = []  # addresses of the latest search, in order
        self.opened: list[str] = []

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> ToolResult:
        if tool_name == "open_page" and self.reader is not None:
            try:
                return self._open(arguments)
            except ValueError as exc:
                return ToolResult(tool_name="open_page", success=False, error=str(exc))
        result = self.registry.execute(tool_name, arguments)
        output = getattr(result, "output", None)
        if tool_name == "web_search" and isinstance(output, dict):
            hits = [hit for hit in output.get("results") or [] if isinstance(hit, dict)]
            self.results = [hit.get("url") or "" for hit in hits]
            self.allowed.update({hit["url"]: hit.get("title") or "" for hit in hits if hit.get("url")})
        return result

    def _address(self, arguments: dict[str, Any]) -> str:
        number = arguments.get("result")
        if number is None:
            url = str(arguments.get("url") or "")
            if url not in self.allowed:
                raise ValueError("only search results and links from the user can be opened")
            return url
        try:
            number = int(number)
        except (TypeError, ValueError):
            number = 0
        if not 1 <= number <= len(self.results):
            raise ValueError(f"there is no result {arguments['result']}" if self.results else "search first, then open a result")
        return self.results[number - 1]

    def _open(self, arguments: dict[str, Any]) -> ToolResult:
        url = self._address(arguments)
        if url == SUMMARY_URL:
            raise ValueError("that result is a summary, not a page: open another result")
        if not is_public_url(url):
            raise ValueError("this address cannot be opened")
        passages = self.reader.read(url, str(arguments.get("find") or self.question or "main points"))
        if not passages:
            raise ValueError("the page has no readable text")
        self.opened.append(url)
        output = {"url": url, "title": self.allowed.get(url) or urlsplit(url).hostname, "passages": passages}
        result = ToolResult(tool_name="open_page", success=True, output=output)
        while len(result.to_payload()) > MAX_PAYLOAD_CHARS:  # non-Latin text takes six characters a letter
            if len(passages) > 1:
                passages.pop()
            else:
                passages[0] = passages[0][: len(passages[0]) * 3 // 4]
                output["title"] = output["title"][:200]
        return result


def page_answer(output: dict[str, Any], limit: int = 500, most: int = 1) -> str:
    """The best passages of an opened page, cut after a sentence, with where they are from."""
    # A first scrap such as "This is a good article." says nothing: prefer real paragraphs.
    passages = [p for p in output["passages"] if len(p) >= MIN_PARAGRAPH] or output["passages"][:1]
    quotes = []
    for passage in passages[:most]:
        if len(passage) > limit:
            cut = passage[:limit]
            end = max(cut.rfind(mark) for mark in (". ", "? ", "! ", "। "))
            passage = cut[: end + 1] if end > 0 else cut.rsplit(" ", 1)[0] + " ..."
        quotes.append(f"> {passage}")
    title = re.sub(r"[\[\]]", "", output["title"])
    return f"From [{title}]({output['url'].replace('(', '%28').replace(')', '%29')}):\n\n" + "\n>\n".join(quotes)
