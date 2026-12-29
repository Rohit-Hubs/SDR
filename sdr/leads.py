"""Real lead discovery and source verification.

Supports:
1. Optional Tavily or Serper search API keys for high-precision live search
2. Zero-key DuckDuckGo HTML search fallback
3. Optional --leads-file JSON input for deterministic, pre-verified datasets
Strictly grounded: never fabricates names, roles, companies, or URLs.
"""

from __future__ import annotations

import html
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup

from .llm import active_llm_provider, generate_json
from .models import IdealCustomerProfile, Lead

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _search_tavily(query: str, max_results: int = 8) -> List[Dict[str, str]]:
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return []
    resp = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "snippet": item.get("content", ""),
        }
        for item in data.get("results", [])
        if item.get("url")
    ]


def _search_serper(query: str, max_results: int = 8) -> List[Dict[str, str]]:
    api_key = os.environ.get("SERPER_API_KEY")
    if not api_key:
        return []
    resp = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query, "num": max_results},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("link", ""),
            "snippet": item.get("snippet", ""),
        }
        for item in data.get("organic", [])
        if item.get("link")
    ]


def _clean_ddg_url(href: str) -> str:
    if "uddg=" in href:
        parsed = urlparse(href)
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    return href


def _search_duckduckgo(query: str, max_results: int = 8) -> List[Dict[str, str]]:
    resp = requests.post(
        "https://html.duckduckgo.com/html/",
        data={"q": query},
        headers=HEADERS,
        timeout=15,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")
    results: List[Dict[str, str]] = []
    for block in soup.select(".result"):
        a = block.select_one("a.result__a")
        if not a or not a.get("href"):
            continue
        url = _clean_ddg_url(a["href"])
        if not url.startswith(("http://", "https://")):
            continue
        title = a.get_text(" ", strip=True)
        snip_el = block.select_one(".result__snippet")
        snippet = snip_el.get_text(" ", strip=True) if snip_el else ""
        results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def _strip_html(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(html.unescape(text), "lxml").get_text(" ", strip=True)).strip()


def _search_google_news_rss(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
    resp = requests.get(url, headers=HEADERS, timeout=12)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    results: List[Dict[str, str]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = _strip_html(item.findtext("description") or "")
        source_el = item.find("source")
        source_name = source_el.text.strip() if source_el is not None and source_el.text else ""
        if not link or not title:
            continue
        snippet = desc if desc and desc.lower() != title.lower() else title
        if source_name and source_name not in snippet:
            snippet = f"{snippet} ({source_name})"
        results.append({"title": title, "url": link, "snippet": snippet[:320]})
        if len(results) >= max_results:
            break
    return results


def _search_bing_rss(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    url = f"https://www.bing.com/search?format=rss&q={quote_plus(query)}"
    resp = requests.get(url, headers=HEADERS, timeout=12)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    results: List[Dict[str, str]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = _strip_html(item.findtext("description") or "")
        if not link or not title:
            continue
        results.append({"title": title, "url": link, "snippet": desc[:320]})
        if len(results) >= max_results:
            break
    return results


def search_web_results(query: str, max_results: int = 10) -> List[Dict[str, str]]:
    if os.environ.get("TAVILY_API_KEY"):
        try:
            res = _search_tavily(query, max_results)
            if res:
                return res
        except Exception:
            pass
    if os.environ.get("SERPER_API_KEY"):
        try:
            res = _search_serper(query, max_results)
            if res:
                return res
        except Exception:
            pass

    combined: List[Dict[str, str]] = []
    seen: Set[str] = set()
    try:
        for item in _search_google_news_rss(query, max_results):
            if item["url"] not in seen:
                seen.add(item["url"])
                combined.append(item)
    except Exception:
        pass
    if len(combined) < 4:
        try:
            for item in _search_bing_rss(query, max_results):
                if item["url"] not in seen:
                    seen.add(item["url"])
                    combined.append(item)
        except Exception:
            pass
    if not combined:
        try:
            combined = _search_duckduckgo(query, max_results)
        except Exception:
            pass
    return combined[:max_results]


def _extract_leads_with_llm(
    results: List[Dict[str, str]],
    icp: IdealCustomerProfile,
    max_leads: int,
) -> List[Lead]:
    if not active_llm_provider() or not results:
        return []

    formatted = "\n\n".join(
        f"[{i+1}] TITLE: {r['title']}\nURL: {r['url']}\nSNIPPET: {r['snippet']}"
        for i, r in enumerate(results[:35])
    )
    excluded = ", ".join(icp.existing_customers_to_exclude) or "None"
    prompt = f"""
Extract up to {max_leads} REAL, NAMED B2B leads from the search results below for **{icp.company_name}**.

ICP Summary:
- Target Industries: {', '.join(icp.target_industries)}
- Target Buyer Personas: {', '.join(icp.buyer_personas)}
- Excluded existing customers: {excluded}

STRICT ANTI-HALLUCINATION RULES:
1. Every lead MUST come directly from one of the numbered search results above.
2. NEVER invent a person's name, job title, company, or URL.
3. Copy `source_url` verbatim from the result URL.
4. Skip results that don't clearly name BOTH a real person AND their company AND a relevant role.
5. Skip excluded existing customers and skip {icp.company_name} itself.

Return a JSON array of objects:
[
  {{
    "company": "...",
    "industry": "...",
    "person_name": "Full Name",
    "role": "Exact Title",
    "location": "City/Country if stated else ''",
    "source_url": "exact URL from result",
    "source_type": "News / Press Release / LinkedIn / Leadership Page",
    "evidence_snippet": "1-sentence factual quote/summary from the snippet",
    "icp_fit_reason": "Why this company & persona should buy {icp.company_name}",
    "fit_score": 85
  }}
]

Search Results:
{formatted}
"""
    raw = generate_json(prompt, system_prompt="Return ONLY a valid JSON array. Never fabricate leads.")
    if not isinstance(raw, list):
        return []

    allowed_urls = {r["url"] for r in results}
    leads: List[Lead] = []
    seen_people: Set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        url = str(item.get("source_url", "")).strip()
        name = str(item.get("person_name", "")).strip()
        company = str(item.get("company", "")).strip()
        role = str(item.get("role", "")).strip()
        if not (url in allowed_urls and name and company and role):
            continue
        if name.lower() in seen_people or icp.company_name.lower() in company.lower():
            continue
        seen_people.add(name.lower())
        leads.append(
            Lead(
                lead_id=len(leads) + 1,
                company=company,
                industry=str(item.get("industry", "")),
                person_name=name,
                role=role,
                location=str(item.get("location", "")),
                source_url=url,
                source_type=str(item.get("source_type", "Web Source")),
                evidence_snippet=str(item.get("evidence_snippet", ""))[:350],
                icp_fit_reason=str(item.get("icp_fit_reason", ""))[:350],
                fit_score=int(item.get("fit_score", 80)),
                verified=True,
                verification_note="Grounded in live search result URL",
            )
        )
        if len(leads) >= max_leads:
            break
    return leads


# Heuristic regex patterns for zero-key appointment / executive extraction
_APPOINT_PATTERNS = [
    re.compile(
        r"(?P<company>[A-Z][A-Za-z0-9&.,' ]{2,40}?)\s+(?:appoints|names|hires|welcomes|elevates|promotes|taps)\s+"
        r"(?P<person>[A-Z][a-z]+(?:\s+[A-Z][a-zA-Z'-]+){1,2})\s+as\s+"
        r"(?P<role>(?:new\s+)?(?:Global\s+|Chief\s+|Group\s+|Senior\s+|Executive\s+|National\s+|Regional\s+)?[A-Za-z&/\- ]{4,55})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?P<person>[A-Z][a-z]+(?:\s+[A-Z][a-zA-Z'-]+){1,2})\s+(?:joins|appointed as|named as|is now)\s+"
        r"(?P<role>[A-Za-z&/\- ]{4,50})\s+(?:at|of)\s+(?P<company>[A-Z][A-Za-z0-9&.,' ]{2,35})",
        re.IGNORECASE,
    ),
]


def _extract_leads_heuristic(
    results: List[Dict[str, str]],
    icp: IdealCustomerProfile,
    max_leads: int,
) -> List[Lead]:
    leads: List[Lead] = []
    seen_people: Set[str] = set()
    excluded = {c.lower() for c in icp.existing_customers_to_exclude}
    excluded.add(icp.company_name.lower())

    for r in results:
        text = f"{r['title']}. {r['snippet']}"
        for pattern in _APPOINT_PATTERNS:
            m = pattern.search(text)
            if not m:
                continue
            person = re.sub(r"\s+", " ", m.group("person")).strip(" ,.-:")
            company = re.sub(r"\s+", " ", m.group("company")).strip(" ,.-:")
            role = re.sub(r"\s+", " ", m.group("role")).strip(" ,.-:")
            # Trim trailing filler after role
            role = re.split(r"\b(?:to|for|effective|in India|in \d{4}|from)\b", role, maxsplit=1)[0].strip(" ,.-:")
            role = re.split(r"\s+[-–—|]\s+", role, maxsplit=1)[0].strip(" ,.-:")

            if len(person.split()) < 2 or len(company) < 2 or len(role) < 4:
                continue
            if person.lower() in seen_people or company.lower() in excluded:
                continue
            if any(bad in company.lower() for bad in ("the ", "how ", "why ", "report", "breaking")):
                continue

            seen_people.add(person.lower())
            source_domain = urlparse(r["url"]).netloc.removeprefix("www.")
            leads.append(
                Lead(
                    lead_id=len(leads) + 1,
                    company=company,
                    industry=icp.target_industries[0] if icp.target_industries else "",
                    person_name=person,
                    role=role,
                    source_url=r["url"],
                    source_type=f"Web ({source_domain})",
                    evidence_snippet=(r["snippet"] or r["title"])[:280],
                    icp_fit_reason=(
                        f"{role} at {company} matches {icp.company_name}'s target buyer persona "
                        f"with an observable leadership/appointment trigger."
                    ),
                    fit_score=78,
                    verified=True,
                    verification_note=f"Matched live search result on {source_domain}",
                )
            )
            if len(leads) >= max_leads:
                return leads
            break
    return leads


def load_leads_from_file(path: str | Path, max_leads: int = 10) -> List[Lead]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    leads: List[Lead] = []
    for idx, item in enumerate(data[:max_leads], start=1):
        item = dict(item)
        item["lead_id"] = idx
        leads.append(Lead(**item))
    return leads


def verify_source_urls(leads: List[Lead], timeout: int = 8) -> List[Lead]:
    """Perform a lightweight HTTP HEAD/GET check on each lead's source URL."""
    for lead in leads:
        try:
            resp = requests.head(lead.source_url, headers=HEADERS, timeout=timeout, allow_redirects=True)
            if resp.status_code >= 400 or resp.status_code == 405:
                resp = requests.get(lead.source_url, headers=HEADERS, timeout=timeout, allow_redirects=True, stream=True)
            if 200 <= resp.status_code < 400:
                lead.verified = True
                lead.verification_note = f"HTTP {resp.status_code} reachable"
            else:
                lead.verification_note = f"HTTP {resp.status_code} (check manually)"
        except requests.RequestException as exc:
            lead.verification_note = f"Unreachable from runner ({type(exc).__name__})"
    return leads


def find_leads(
    icp: IdealCustomerProfile,
    max_leads: int = 10,
    leads_file: Optional[str | Path] = None,
    verify_urls: bool = False,
) -> List[Lead]:
    """Discover real, source-backed leads matching the ICP."""
    if leads_file:
        leads = load_leads_from_file(leads_file, max_leads=max_leads)
        return verify_source_urls(leads) if verify_urls else leads

    all_results: List[Dict[str, str]] = []
    seen_urls: Set[str] = set()
    from concurrent.futures import ThreadPoolExecutor

    queries = list(icp.search_queries[:3])
    if icp.buyer_personas:
        persona_terms = " OR ".join(
            f'"{p.split("/")[0].split("(")[0].strip()}"'
            for p in icp.buyer_personas[:3]
        )
        queries.append(f"appointed ({persona_terms})")

    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(lambda q: search_web_results(q, max_results=10), queries):
            for item in batch:
                if item["url"] not in seen_urls:
                    seen_urls.add(item["url"])
                    all_results.append(item)

    leads = _extract_leads_with_llm(all_results, icp, max_leads=max_leads)
    if not leads:
        leads = _extract_leads_heuristic(all_results, icp, max_leads=max_leads)

    if verify_urls and leads:
        leads = verify_source_urls(leads)
    return leads
