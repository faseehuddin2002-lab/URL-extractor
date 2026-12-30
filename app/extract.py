"""Extract title, canonical URL and readable text from HTML."""
import re
from urllib.parse import urljoin
from lxml import html as lh

STRIP_TAGS = ["script", "style", "noscript", "template", "svg", "iframe", "form",
              "nav", "header", "footer", "aside", "button", "select"]
BLOCKS = {"p", "div", "section", "article", "main", "li", "ul", "ol", "br", "h1", "h2", "h3",
          "h4", "h5", "h6", "tr", "blockquote", "pre", "table", "figcaption"}
MAX_CHARS = 200_000


def _meta(doc, *names):
    for n in names:
        for el in doc.xpath(f'//meta[@property="{n}" or @name="{n}"]'):
            v = (el.get("content") or "").strip()
            if v:
                return v
    return None


def extract(html_text: str, base_url: str) -> dict:
    if not html_text.strip():
        return {"title": None, "canonical_url": None, "content": "", "metadata": {}}
    doc = lh.fromstring(html_text)
    doc.make_links_absolute(base_url, handle_failures="ignore")

    title = (doc.findtext(".//title") or "").strip() or _meta(doc, "og:title", "twitter:title")
    if not title:
        h1 = doc.find(".//h1")
        title = h1.text_content().strip() if h1 is not None else None
    title = re.sub(r"\s+", " ", title)[:500] if title else None

    canonical = None
    links = doc.xpath('//link[contains(concat(" ", normalize-space(@rel), " "), " canonical ")]/@href')
    if links:
        canonical = urljoin(base_url, links[0].strip())
    canonical = canonical or _meta(doc, "og:url") or base_url

    metadata = {k: v for k, v in {
        "description": _meta(doc, "description", "og:description"),
        "site_name": _meta(doc, "og:site_name"),
        "author": _meta(doc, "author", "article:author"),
        "published": _meta(doc, "article:published_time"),
        "language": doc.get("lang"),
    }.items() if v}

    for tag in STRIP_TAGS:
        for el in doc.xpath(f"//{tag}"):
            el.drop_tree()
    for el in doc.xpath("//comment()"):
        el.drop_tree()
    root = (doc.xpath("//article") or doc.xpath("//main") or doc.xpath("//body") or [doc])[0]
    # prefer <article>/<main> only if it carries meaningful text
    body = doc.find(".//body")
    if root is not body and body is not None and len(root.text_content().split()) < 80:
        root = body

    for el in root.iter():
        if isinstance(el.tag, str) and el.tag in BLOCKS:
            el.tail = "\n" + (el.tail or "")
            el.text = (el.text or "") if el.tag != "br" else "\n"
            if el.tag != "br":
                el.text = "\n" + el.text
    text = root.text_content()
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in text.splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:MAX_CHARS]
    return {"title": title, "canonical_url": canonical, "content": text, "metadata": metadata}
