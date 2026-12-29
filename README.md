# General-Purpose AI SDR Tool

A modular, reusable Python CLI tool that takes **any B2B company website URL** and runs a 4-stage outbound SDR pipeline:

1. **Reads the website** (`sdr/crawler.py`) — Crawls the homepage plus highest-signal internal pages (`/about`, `/solutions`, `/platform`, `/customers`, `/integrations`, `/pricing`, etc.) and extracts titles, headings, features, integrations, and clean text.
2. **Identifies the Ideal Customer Profile** (`sdr/icp.py`) — Determines what the company sells, its target industries, company size, geographies, buyer personas, pain points, buying triggers, disqualifiers, existing customers to exclude, and web search queries.
3. **Finds 10 real, source-backed leads** (`sdr/leads.py`) — Searches the live web (Tavily / Serper / zero-key DuckDuckGo HTML) and strictly grounds every `(company, person, role, source_url)` in real search results — zero hallucinated names or URLs. Supports optional HTTP source verification (`--verify-urls`) and deterministic `--leads-file` review queues.
4. **Writes personalized Email 1 + Follow-up** (`sdr/outreach.py`) — Generates one tailored opening email and one concise follow-up per lead anchored in the person's exact role, company, industry, and verified trigger/evidence.
5. **Exports an executive-ready output pack** (`sdr/export.py`):
   - **Excel (`.xlsx`)** with 3 styled tabs: `1. ICP & Summary`, `2. Verified Leads` (with clickable hyperlinks), and `3. Personalized Emails`
   - **CSV (`.csv`)** ready for Google Sheets / HubSpot / Apollo / CRM import
   - **JSON (`.json`)** full structured output
   - **Markdown (`.md`)** readable briefing

## Project Structure

```text
SDR/
├── run_sdr.py                        # CLI entrypoint for ANY website
├── requirements.txt
├── .env.example                      # Optional LLM & Search API keys
├── sdr/
│   ├── models.py                     # Pydantic schemas
│   ├── crawler.py                    # Polite multi-page website crawler
│   ├── llm.py                        # Auto-detects Gemini / OpenAI / Anthropic
│   ├── icp.py                        # LLM-first + heuristic ICP generator
│   ├── leads.py                      # Tavily / Serper / DuckDuckGo lead discovery & verifier
│   ├── outreach.py                   # Personalized Email 1 + Follow-up generator
│   └── export.py                     # Styled Excel, CSV, JSON, Markdown exporter
├── data/
│   ├── turbohire_site_cache.json     # Cached crawl profile for TurboHire
│   ├── turbohire_verified_leads.json # 10 verified, real, non-customer leads for TurboHire
│   └── turbohire_outreach.json       # Curated, evidence-grounded outreach for TurboHire
└── outputs/
    ├── turbohire_sdr_output.xlsx     # Final styled deliverable workbook
    ├── turbohire_leads.csv
    ├── turbohire_report.json
    └── turbohire_report.md
```

## Quick Start

```bash
pip install -r requirements.txt
```

### Launch the Web UI (Black, White & Orange theme)

```bash
streamlit run app.py
```

### Run live on ANY company website (zero API keys required!)

```bash
python run_sdr.py https://turbohire.co
python run_sdr.py https://stripe.com --max-leads 10
python run_sdr.py https://linear.app --max-leads 10 --verify-urls
```

### Upgrade with optional API keys

Copy `.env.example` to `.env` and add **any one** LLM key (`GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`) and/or search key (`TAVILY_API_KEY` or `SERPER_API_KEY`). The tool auto-detects them and upgrades ICP analysis, lead extraction, and email copy automatically.

### Reproducible TurboHire Deliverable Run

```bash
python run_sdr.py https://turbohire.co \
  --site-cache data/turbohire_site_cache.json \
  --leads-file data/turbohire_verified_leads.json \
  --outreach-file data/turbohire_outreach.json
```

## Anti-Hallucination & Accuracy Design

- **Zero fabricated people or URLs:** In live mode, `sdr/leads.py` validates that every extracted `source_url` matches an actual URL returned by the search backend verbatim, and skips anonymous/generic results.
- **Customer exclusion:** Known existing customers (e.g., Tata Motors, Cipla, Britannia, Ola, Springer Nature, ClearTax, Hanu, Kauvery Hospital, Lenskart, Wakefit, Urban Company for TurboHire) are excluded so we never cold-pitch an existing customer.
- **Optional `--verify-urls`:** Runs HTTP HEAD/GET reachability checks on every lead's source link and records the status in the output sheet.
- **Honest fallback:** Works with zero paid API keys via DuckDuckGo search + deterministic archetype ICP extraction + grounded email templates, and upgrades seamlessly when LLM/search keys are present.
