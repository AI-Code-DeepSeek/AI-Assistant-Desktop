"""网络工具：抓取网页正文、联网搜索（Bing，失败时回退 DuckDuckGo）。"""
from __future__ import annotations

import base64
import html as html_mod
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .. import netutil
from . import ToolContext, ToolResult


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "head", "iframe", "canvas"}
    BLOCK = {
        "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
        "header", "footer", "ul", "ol", "table", "pre", "blockquote", "hr", "title",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.in_title = False
        self.title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = True
        if tag in self.SKIP:
            self.skip_depth += 1
            return
        if tag in self.BLOCK and self.skip_depth == 0:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag in self.SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if tag in self.BLOCK and self.skip_depth == 0:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
            return
        if self.skip_depth == 0 and data:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = []
        for line in raw.splitlines():
            s = re.sub(r"[ \t\u00a0]+", " ", line).strip()
            if s:
                lines.append(s)
        out = "\n".join(lines)
        out = re.sub(r"\n{3,}", "\n\n", out)
        return out

    @property
    def title(self) -> str:
        return re.sub(r"\s+", " ", "".join(self.title_parts)).strip()


def _decode_body(body: bytes, content_type: str) -> str:
    charset = ""
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if m:
        charset = m.group(1)
    if not charset:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
        if m:
            charset = m.group(1).decode("ascii", "ignore")
    for enc in ([charset] if charset else []) + ["utf-8", "gbk", "latin-1"]:
        try:
            return body.decode(enc)
        except Exception:
            continue
    return body.decode("utf-8", "replace")


def _open_url(url: str, settings: dict, data: bytes | None = None, headers: dict | None = None, timeout: float = 25):
    h = {
        "User-Agent": netutil.DEFAULT_UA,
        "Accept": "text/html,application/xhtml+xml,application/json,text/plain;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
    }
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    opener = netutil.build_opener(url, settings)
    return opener.open(req, timeout=timeout)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n…（已截断，共 {len(text)} 字符）"


def web_fetch(args: dict, ctx: ToolContext) -> ToolResult:
    url = str(args.get("url") or "").strip()
    if not url:
        return ToolResult("错误：url 不能为空", is_error=True)
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    try:
        max_chars = max(500, min(30000, int(args.get("max_chars") or 8000)))
    except Exception:
        max_chars = 8000
    try:
        resp = _open_url(url, ctx.settings, timeout=25)
        try:
            ctype = resp.headers.get("Content-Type", "")
            body = resp.read(3 * 1024 * 1024)
            final_url = resp.geturl()
            status = getattr(resp, "status", 200)
        finally:
            resp.close()
    except urllib.error.HTTPError as e:
        return ToolResult(f"错误：抓取失败 HTTP {e.code}：{e.reason}", is_error=True)
    except Exception as e:
        return ToolResult(f"错误：抓取失败：{e}", is_error=True)

    text = _decode_body(body, ctype)
    if "html" in ctype.lower() or text.lstrip().lower().startswith(("<!doctype html", "<html")):
        # 先剥掉脚本/样式/头部等非正文块（比依赖 HTMLParser 的 CDATA 模式更稳）
        mt = re.search(r"(?is)<title[^>]*>(.*?)</title>", text)
        title = _strip_tags(mt.group(1)) if mt else ""
        cleaned = re.sub(r"(?is)<(script|style|noscript|svg|template|iframe|canvas|head)[^>]*>.*?</\1\s*>", " ", text)
        cleaned = re.sub(r"(?is)<(script|style|noscript|svg|template|iframe|canvas)[^>]*>.*$", " ", cleaned)
        parser = _TextExtractor()
        try:
            parser.feed(cleaned)
            parser.close()
        except Exception:
            pass
        if not title:
            title = parser.title
        content = parser.text()
        out = f"标题：{title or '（无标题）'}\nURL：{final_url}\nHTTP {status}\n\n{content}"
    else:
        # JSON 美化
        stripped = text.strip()
        if stripped[:1] in "{[":
            try:
                text = json.dumps(json.loads(stripped), ensure_ascii=False, indent=1)
            except Exception:
                pass
        out = f"URL：{final_url}\nHTTP {status}\n\n{text}"
    return ToolResult(_clip(out, max_chars))


def _strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s or "")
    s = html_mod.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _decode_bing_url(href: str) -> str:
    href = html_mod.unescape(href or "")
    if "bing.com/ck/a" in href:
        try:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            u = (qs.get("u") or [""])[0]
            if u.startswith("a1"):
                u = u[2:]
                pad = "=" * (-len(u) % 4)
                real = base64.urlsafe_b64decode(u + pad).decode("utf-8", "replace")
                if real.startswith("http"):
                    return real
        except Exception:
            pass
    return href


def _search_bing(query: str, count: int, settings: dict) -> list[dict]:
    url = "https://cn.bing.com/search?" + urllib.parse.urlencode({"q": query, "count": count, "setlang": "zh-Hans"})
    resp = _open_url(url, settings, timeout=20)
    try:
        body = resp.read(2 * 1024 * 1024)
        ctype = resp.headers.get("Content-Type", "")
    finally:
        resp.close()
    page = _decode_body(body, ctype)
    results: list[dict] = []
    blocks = re.split(r'<li[^>]+class="[^"]*b_algo[^"]*"', page)[1:]
    for blk in blocks:
        m = re.search(r"<h2[^>]*>.*?<a[^>]*?href=\"([^\"]+)\"[^>]*>(.*?)</a>", blk, re.S | re.I)
        if not m:
            continue
        link = _decode_bing_url(m.group(1))
        title = _strip_tags(m.group(2))
        sm = re.search(r"<p[^>]*>(.*?)</p>", blk, re.S | re.I)
        snippet = _strip_tags(sm.group(1)) if sm else ""
        if not snippet:
            sm = re.search(r'class="[^"]*b_caption[^"]*"[^>]*>(.*?)</div>', blk, re.S | re.I)
            if sm:
                snippet = _strip_tags(sm.group(1))
        if title and link.startswith("http"):
            results.append({"title": title, "url": link, "snippet": snippet[:300]})
        if len(results) >= count:
            break
    return results


def _search_ddg(query: str, count: int, settings: dict) -> list[dict]:
    url = "https://html.duckduckgo.com/html/"
    data = urllib.parse.urlencode({"q": query}).encode("utf-8")
    resp = _open_url(url, settings, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=20)
    try:
        page = _decode_body(resp.read(2 * 1024 * 1024), resp.headers.get("Content-Type", ""))
    finally:
        resp.close()
    results: list[dict] = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        link = html_mod.unescape(m.group(1))
        if "uddg=" in link:
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                link = (qs.get("uddg") or [link])[0]
            except Exception:
                pass
        title = _strip_tags(m.group(2))
        # 摘要
        snippet = ""
        tail = page[m.end(): m.end() + 1500]
        sm = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', tail, re.S)
        if sm:
            snippet = _strip_tags(sm.group(1))
        if title and link.startswith("http"):
            results.append({"title": title, "url": link, "snippet": snippet[:300]})
        if len(results) >= count:
            break
    return results


def web_search(args: dict, ctx: ToolContext) -> ToolResult:
    query = str(args.get("query") or "").strip()
    if not query:
        return ToolResult("错误：query 不能为空", is_error=True)
    try:
        count = max(1, min(15, int(args.get("max_results") or 6)))
    except Exception:
        count = 6
    errors: list[str] = []
    results: list[dict] = []
    for name, fn in (("Bing", _search_bing), ("DuckDuckGo", _search_ddg)):
        try:
            results = fn(query, count, ctx.settings)
            if results:
                break
        except Exception as e:
            errors.append(f"{name}: {e}")
    if not results:
        detail = "；".join(errors) if errors else "无结果（可能被反爬拦截或页面结构变化）"
        return ToolResult(f"搜索失败：{detail}", is_error=True)
    lines = [f"搜索「{query}」的结果（{len(results)} 条）："]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']}\n   {r['url']}\n   {r['snippet']}")
    return ToolResult("\n".join(lines))