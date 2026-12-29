#!/usr/bin/env python3
"""General-purpose AI SDR CLI.

Examples:
  python run_sdr.py https://turbohire.co
  python run_sdr.py https://linear.app --max-leads 10
  python run_sdr.py https://turbohire.co --leads-file data/turbohire_verified_leads.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from sdr.crawler import crawl_website, normalize_url
from sdr.export import export_report
from sdr.icp import build_icp
from sdr.llm import active_llm_provider
from sdr.leads import find_leads
from sdr.models import SDRReport, SiteProfile
from sdr.outreach import generate_outreach

console = Console()


def _slugify_domain(url: str) -> str:
    host = urlparse(normalize_url(url)).netloc.lower().removeprefix("www.")
    base = host.split(".")[0]
    return re.sub(r"[^a-z0-9]+", "_", base).strip("_") or "company"


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Read any company website, identify its ICP, find real leads, and draft personalized outreach."
    )
    parser.add_argument("url", help="Target company website URL (e.g., https://turbohire.co)")
    parser.add_argument("--max-pages", type=int, default=6, help="Max pages to crawl on the target site")
    parser.add_argument("--max-leads", type=int, default=10, help="Number of leads to return")
    parser.add_argument("--output-dir", default="outputs", help="Directory for output sheets/reports")
    parser.add_argument("--leads-file", default=None, help="Optional JSON file of pre-verified leads")
    parser.add_argument("--site-cache", default=None, help="Optional JSON file of pre-crawled SiteProfile")
    parser.add_argument("--outreach-file", default=None, help="Optional JSON file of pre-reviewed OutreachSequence objects")
    parser.add_argument("--verify-urls", action="store_true", help="HTTP-check each lead's source URL")
    parser.add_argument("--exclude-customers", default="", help="Comma-separated known existing customers to exclude")
    args = parser.parse_args()

    url = normalize_url(args.url)
    prefix = _slugify_domain(url)
    provider = active_llm_provider() or "none (zero-key mode)"
    console.print(f"[bold cyan]AI SDR Pipeline[/bold cyan] -> {url} (LLM: {provider})")

    # 1. Crawl website (or load cached crawl)
    if args.site_cache:
        console.print(f"[dim]1/4 Loading crawled site profile from {args.site_cache}...[/dim]")
        site = SiteProfile(**json.loads(Path(args.site_cache).read_text(encoding="utf-8")))
    else:
        console.print(f"[dim]1/4 Crawling {url} (up to {args.max_pages} pages)...[/dim]")
        site = crawl_website(url, max_pages=args.max_pages)

    if args.exclude_customers:
        extras = [c.strip() for c in args.exclude_customers.split(",") if c.strip()]
        site.detected_customers = list(dict.fromkeys(site.detected_customers + extras))

    # 2. Identify ICP
    console.print(f"[dim]2/4 Identifying Ideal Customer Profile for {site.company_name}...[/dim]")
    icp = build_icp(site)
    console.print(f"    [green]OK[/green] ICP built via [bold]{icp.generation_method}[/bold] ({len(icp.target_industries)} industries, {len(icp.buyer_personas)} personas)")

    # 3. Find real leads
    console.print(f"[dim]3/4 Finding up to {args.max_leads} real, source-backed leads...[/dim]")
    leads = find_leads(
        icp,
        max_leads=args.max_leads,
        leads_file=args.leads_file,
        verify_urls=args.verify_urls,
    )
    console.print(f"    [green]OK[/green] Found [bold]{len(leads)}[/bold] leads")

    # 4. Generate personalized emails + follow-ups
    if args.outreach_file:
        from sdr.models import OutreachSequence
        console.print(f"[dim]4/4 Loading personalized outreach from {args.outreach_file}...[/dim]")
        raw_out = json.loads(Path(args.outreach_file).read_text(encoding="utf-8"))
        outreach = [OutreachSequence(**item) for item in raw_out[: len(leads)]]
    else:
        console.print("[dim]4/4 Drafting personalized Email 1 + Follow-up for each lead...[/dim]")
        outreach = generate_outreach(leads, icp)

    report = SDRReport(
        target_url=url,
        domain=site.domain,
        company_name=site.company_name,
        icp=icp,
        leads=leads,
        outreach=outreach,
        pages_crawled=len(site.key_pages),
    )

    outputs = export_report(report, args.output_dir, prefix=prefix)

    # Pretty console summary
    table = Table(title=f"Leads for {site.company_name}", show_lines=False)
    table.add_column("#", style="cyan", width=3)
    table.add_column("Company", style="bold")
    table.add_column("Person")
    table.add_column("Role")
    table.add_column("Score", justify="right")
    for l in leads:
        table.add_row(str(l.lead_id), l.company, l.person_name, l.role, str(l.fit_score))
    console.print(table)

    console.print("\n[bold green]Exports created:[/bold green]")
    for kind, path in outputs.items():
        console.print(f"  - {kind.upper():4s}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
