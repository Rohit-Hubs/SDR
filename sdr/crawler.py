"""Polite, general-purpose multi-page website crawler."""

from __future__ import annotations

import re
from typing import List, Set, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .models import CrawledPage, SiteProfile

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

HIGH_SIGNAL_KEYWORDS = (
    "about",
    "product",
    "platform",
    "solution",
    "feature",
    "customer",
    "case-stud",
    "industr",
    "enterprise",
    "integration",
    "pricing",
    "who-we-serve",
    "use-case",
)

IGNORED_EXTENSIONS = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".svg",
    ".webp",
    ".gif",
    ".css",
    ".js",
    ".zip",
    ".xml",
    ".json",
    ".mp4",
)

KNOWN_INTEGRATIONS = [
    "SAP SuccessFactors",
    "Oracle HCM",
    "Workday",
    "Darwinbox",
    "Salesforce",
    "HubSpot",
    "Slack",
    "Microsoft Teams",
    "Jira",
    "GitHub",
    "Zapier",
    "Snowflake",
    "BigQuery",
    "ServiceNow",
    "Zendesk",
    "Shopify",
    "Stripe",
    "Razorpay",
    "Greenhouse",
    "Lever",
    "BambooHR",
]


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url.rstrip("/")


def domain_to_company_name(domain: str) -> str:
    base = domain.lower().removeprefix("www.").split(".")[0]
    parts = re.split(r"[-_]+", base)
    return " ".join(p.capitalize() for p in parts if p)


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _extract_page(url: str, html: str, status_code: int) -> Tuple[CrawledPage, List[str]]:
    soup = BeautifulSoup(html, "lxml")

    # Collect links before stripping nav/footer
    raw_links: List[str] = []
    for a in soup.find_all("a", href=True):
        raw_links.append(a["href"].strip())

    title = _clean_text(soup.title.string) if soup.title and soup.title.string else ""
    meta_desc = ""
    meta_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if not meta_tag:
        meta_tag = soup.find("meta", attrs={"property": re.compile("^og:description$", re.I)})
    if meta_tag and meta_tag.get("content"):
        meta_desc = _clean_text(meta_tag["content"])

    # Remove non-content elements
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "form"]):
        tag.decompose()

    headings: List[str] = []
    seen_h: Set[str] = set()
    for h in soup.find_all(["h1", "h2", "h3"]):
        txt = _clean_text(h.get_text(" ", strip=True))
        if 3 <= len(txt) <= 140 and txt.lower() not in seen_h:
            seen_h.add(txt.lower())
            headings.append(txt)
        if len(headings) >= 25:
            break

    body_text = _clean_text(soup.get_text(" ", strip=True))
    page = CrawledPage(
        url=url,
        title=title,
        meta_description=meta_desc,
        headings=headings,
        text_excerpt=body_text[:4500],
        status_code=status_code,
    )
    return page, raw_links


def _score_link(href: str, base_domain: str) -> Tuple[int, str]:
    parsed = urlparse(href)
    if parsed.scheme not in ("http", "https"):
        return 0, ""
    if parsed.netloc.lower().removeprefix("www.") != base_domain:
        return 0, ""
    path_lower = parsed.path.lower()
    if any(path_lower.endswith(ext) for ext in IGNORED_EXTENSIONS):
        return 0, ""
    if path_lower in ("", "/"):
        return 0, ""
    if any(skip in path_lower for skip in ("/login", "/signup", "/signin", "/privacy", "/terms", "/cookie", "/blog/")):
        return 0, ""

    score = 0
    for idx, kw in enumerate(HIGH_SIGNAL_KEYWORDS):
        if kw in path_lower:
            score += max(1, 15 - idx)
    # Prefer concise top-level marketing pages
    depth = len([seg for seg in path_lower.split("/") if seg])
    if depth <= 2:
        score += 3
    clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    return score, clean_url


def _detect_company_name(pages: List[CrawledPage], domain: str) -> str:
    if pages and pages[0].title:
        # Take the cleanest short segment separated by | - — :
        parts = [p.strip() for p in re.split(r"[|—–\-:]", pages[0].title) if p.strip()]
        domain_token = domain.split(".")[0].lower()
        for part in parts:
            if domain_token in part.lower().replace(" ", "") and len(part) <= 35:
                return part
        if parts and 2 <= len(parts[0]) <= 30:
            return parts[0]
    return domain_to_company_name(domain)


def _detect_integrations(combined_text: str) -> List[str]:
    lower = combined_text.lower()
    found = [name for name in KNOWN_INTEGRATIONS if name.lower() in lower]
    return found


def _detect_features(pages: List[CrawledPage]) -> List[str]:
    features: List[str] = []
    seen: Set[str] = set()
    for p in pages:
        for h in p.headings:
            if 10 <= len(h) <= 85 and h.lower() not in seen:
                # Skip noisy nav-like or cookie headings
                if any(bad in h.lower() for bad in ("cookie", "subscribe", "copyright", "privacy policy", "follow us")):
                    continue
                seen.add(h.lower())
                features.append(h)
            if len(features) >= 12:
                return features
    return features


def crawl_website(url: str, max_pages: int = 6, timeout: int = 15) -> SiteProfile:
    """Crawl the target website homepage + highest-signal internal pages."""
    start_url = normalize_url(url)
    parsed = urlparse(start_url)
    base_domain = parsed.netloc.lower().removeprefix("www.")

    session = requests.Session()
    session.headers.update(HEADERS)

    resp = session.get(start_url, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    homepage, raw_links = _extract_page(resp.url, resp.text, resp.status_code)

    pages: List[CrawledPage] = [homepage]
    visited: Set[str] = {start_url.rstrip("/"), resp.url.rstrip("/")}

    scored_candidates: dict[str, int] = {}
    for href in raw_links:
        abs_url = urljoin(resp.url, href)
        score, clean_url = _score_link(abs_url, base_domain)
        if score > 0 and clean_url not in visited:
            scored_candidates[clean_url] = max(scored_candidates.get(clean_url, 0), score)

    top_links = sorted(scored_candidates.items(), key=lambda x: x[1], reverse=True)[: max(0, max_pages - 1)]

    for candidate_url, _ in top_links:
        if candidate_url in visited:
            continue
        visited.add(candidate_url)
        try:
            r = session.get(candidate_url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200 and "text/html" in r.headers.get("Content-Type", ""):
                page, _ = _extract_page(r.url, r.text, r.status_code)
                if len(page.text_excerpt) >= 150:
                    pages.append(page)
        except requests.RequestException:
            continue

    combined_parts = []
    for p in pages:
        combined_parts.append(f"PAGE: {p.url}\nTITLE: {p.title}\nMETA: {p.meta_description}\nHEADINGS: {' | '.join(p.headings[:10])}\nCONTENT: {p.text_excerpt[:2200]}")
    combined_text = "\n\n".join(combined_parts)

    company_name = _detect_company_name(pages, base_domain)
    tagline = homepage.headings[0] if homepage.headings else homepage.title
    summary = homepage.meta_description or (homepage.text_excerpt[:400] if homepage.text_excerpt else "")

    return SiteProfile(
        input_url=start_url,
        domain=base_domain,
        company_name=company_name,
        tagline=tagline,
        summary=summary,
        key_pages=pages,
        detected_integrations=_detect_integrations(combined_text),
        detected_features=_detect_features(pages),
        combined_text=combined_text[:18000],
    )
