"""Ideal Customer Profile (ICP) extraction from any crawled company website."""

from __future__ import annotations

from typing import Dict, List

from .llm import active_llm_provider, generate_json
from .models import IdealCustomerProfile, SiteProfile

# Domain-agnostic archetype profiles for zero-key heuristic fallback
ARCHETYPES: Dict[str, Dict] = {
    "recruiting_hr": {
        "keywords": ["talent", "recruit", "hiring", "candidate", "resume", "interview", "ats", "hr", "onboarding", "campus hiring"],
        "target_industries": [
            "Retail & D2C",
            "Healthcare & Hospitals",
            "Pharmaceuticals & Life Sciences",
            "Logistics & Supply Chain",
            "Manufacturing & Automotive",
            "BFSI & Fintech",
            "IT Services & Consulting",
            "FMCG & Consumer Goods",
        ],
        "company_size": "Mid-market to Enterprise (500–50,000+ employees; high annual hiring volume)",
        "geographies": ["India", "APAC", "Middle East", "Global Enterprises"],
        "buyer_personas": [
            "VP / Global Head of Talent Acquisition",
            "Chief Human Resources Officer (CHRO)",
            "Head of Human Resources / Chief People Officer",
            "Director of Talent Acquisition",
            "Head of Campus & Volume Hiring",
        ],
        "pain_points": [
            "Manual resume screening and slow shortlisting across high-volume requisitions",
            "Interview scheduling bottlenecks and delayed hiring manager feedback",
            "Fragmented hiring across campus drives, walk-ins, frontline, and lateral roles",
            "Poor candidate drop-off rates due to slow, login-heavy portals",
            "Limited hiring visibility and analytics across existing HRMS/ATS stacks",
        ],
        "buying_triggers": [
            "New VP/Head of Talent Acquisition or CHRO appointed",
            "Major expansion into new cities, stores, plants, or hospitals",
            "High-volume seasonal, campus, or frontline hiring drives",
            "HR digital transformation or HRMS rollout/upgrade (Workday, SAP SuccessFactors, Oracle HCM, Darwinbox)",
        ],
        "disqualifiers": [
            "Early-stage startups with fewer than 100 employees and low hiring volume",
            "Companies with no dedicated TA/HR team",
            "Existing customers already using the platform",
        ],
    },
    "fintech_payments": {
        "keywords": ["payment", "checkout", "billing", "fintech", "banking", "treasury", "payout", "settlement", "invoice", "merchant"],
        "target_industries": ["E-commerce & D2C", "SaaS & Technology", "Marketplaces", "BFSI", "Travel & Hospitality"],
        "company_size": "Growth-stage to Enterprise (50–10,000+ employees processing high transaction volume)",
        "geographies": ["India", "North America", "Europe", "Global"],
        "buyer_personas": ["Chief Financial Officer (CFO)", "VP of Finance", "Head of Payments", "VP of Engineering"],
        "pain_points": [
            "Payment failures, low checkout conversion, and reconciliation overhead",
            "High cost of managing multiple payment gateways and compliance",
            "Slow vendor/payout settlement workflows",
        ],
        "buying_triggers": [
            "Expansion into new geographies or currencies",
            "Series B+ funding or rapid GMV growth",
            "New CFO or Head of Payments hired",
        ],
        "disqualifiers": ["Pre-revenue companies with minimal payment volume"],
    },
    "devtools_engineering": {
        "keywords": ["developer", "api", "sdk", "issue", "sprint", "deploy", "ci/cd", "git", "engineering", "observability", "cloud", "infrastructure"],
        "target_industries": ["B2B SaaS", "FinTech", "AI & Data Startups", "E-commerce Tech", "Enterprise Software"],
        "company_size": "Series A to Enterprise (25–5,000+ engineers/product staff)",
        "geographies": ["North America", "Europe", "India", "Global"],
        "buyer_personas": ["VP of Engineering", "CTO", "Head of Product", "Director of Platform Engineering"],
        "pain_points": [
            "Slow engineering velocity and bloated project/deployment tooling",
            "Fragmented visibility across engineering roadmap and incidents",
            "Developer burnout from manual toil and context switching",
        ],
        "buying_triggers": [
            "Rapid engineering headcount growth",
            "New CTO or VP Engineering appointment",
            "Platform reliability or scaling initiative",
        ],
        "disqualifiers": ["Non-technical organizations without internal software engineering teams"],
    },
    "sales_crm": {
        "keywords": ["crm", "pipeline", "sales", "outbound", "prospect", "revenue", "sdr", "leads", "conversion", "deal"],
        "target_industries": ["B2B SaaS", "IT Services", "EdTech", "Real Estate", "Financial Services"],
        "company_size": "SMB to Enterprise (50–5,000 employees with active sales teams)",
        "geographies": ["North America", "India", "Europe", "APAC"],
        "buyer_personas": ["VP of Sales", "Chief Revenue Officer (CRO)", "Head of Growth", "RevOps Director"],
        "pain_points": [
            "Inconsistent outbound pipeline and low reply rates",
            "Manual prospecting and CRM hygiene taking rep time away from selling",
            "Lack of personalization at scale",
        ],
        "buying_triggers": [
            "New CRO/VP Sales hired",
            "Expansion into new outbound markets",
            "Series A/B/C fundraising",
        ],
        "disqualifiers": ["Self-serve-only consumer apps with no sales motion"],
    },
    "b2b_saas_general": {
        "keywords": [],
        "target_industries": ["B2B SaaS & Technology", "Mid-Market Enterprises", "Professional Services", "E-commerce", "Healthcare"],
        "company_size": "Mid-market to Enterprise (100–10,000 employees)",
        "geographies": ["Global", "North America", "India", "Europe"],
        "buyer_personas": ["VP of Operations", "Chief Operating Officer (COO)", "Director of Strategy", "Head of Function"],
        "pain_points": [
            "Manual, repetitive workflows slowing down team output",
            "Disconnected tools creating data silos and poor reporting",
            "Scaling operational efficiency without linear headcount growth",
        ],
        "buying_triggers": [
            "Executive leadership change",
            "Recent funding round or expansion announcement",
            "Digital transformation or automation initiative",
        ],
        "disqualifiers": ["Very small businesses without budget or operational complexity"],
    },
}


def _detect_archetype(site: SiteProfile) -> str:
    text = f"{site.tagline} {site.summary} {site.combined_text[:8000]}".lower()
    best_name = "b2b_saas_general"
    best_score = 0
    for name, cfg in ARCHETYPES.items():
        if name == "b2b_saas_general":
            continue
        score = sum(text.count(kw) for kw in cfg["keywords"])
        if score > best_score:
            best_score = score
            best_name = name
    return best_name if best_score >= 3 else "b2b_saas_general"


def _build_search_queries(company: str, personas: List[str], industries: List[str]) -> List[str]:
    queries: List[str] = []
    for ind in industries[:4]:
        for persona in personas[:2]:
            short_p = persona.split("/")[0].strip()
            queries.append(f'"{short_p}" "{ind.split("&")[0].strip()}" appointed OR joins OR leadership')
    # Add broad executive appointment queries
    top_persona = personas[0].split("/")[0].strip() if personas else "VP"
    queries.append(f'appointed "{top_persona}" OR "{personas[1] if len(personas) > 1 else "Head of"}" 2025 OR 2026')
    return queries[:6]


def build_icp(site: SiteProfile) -> IdealCustomerProfile:
    """Build a structured ICP from a crawled SiteProfile.

    Uses an LLM when an API key is configured; otherwise uses deterministic
    content-based archetype analysis so the tool works with zero API keys.
    """
    provider = active_llm_provider()
    if provider:
        prompt = f"""
You are a senior B2B Revenue Operations and SDR strategist.
Analyze the following crawled website content for **{site.company_name}** ({site.input_url}).

Return ONLY a valid JSON object matching this exact schema:
{{
  "company_name": "{site.company_name}",
  "product_summary": "1-2 clear sentences describing what they sell",
  "value_proposition": "Core business outcome/ROI they deliver",
  "target_industries": ["5-8 specific industries"],
  "company_size": "Ideal headcount/revenue/volume profile",
  "geographies": ["Primary target regions"],
  "buyer_personas": ["4-6 exact job titles who own budget/buying decision"],
  "pain_points": ["4-6 concrete operational pain points"],
  "buying_triggers": ["4-5 observable events indicating high buying intent"],
  "disqualifiers": ["2-4 clear bad-fit criteria"],
  "existing_customers_to_exclude": ["any customer logos/names explicitly mentioned on the site"],
  "search_queries": ["5-6 web search queries to find real, named decision-makers fitting this ICP (avoid guessing emails)"]
}}

Detected integrations: {', '.join(site.detected_integrations) or 'None detected'}
Detected features/headings: {' | '.join(site.detected_features[:10])}

Website Content:
{site.combined_text[:12000]}
"""
        data = generate_json(prompt, system_prompt="You output strictly valid JSON with no extra commentary.")
        if isinstance(data, dict) and data.get("buyer_personas") and data.get("target_industries"):
            try:
                data["generation_method"] = f"llm:{provider}"
                return IdealCustomerProfile(**data)
            except Exception:
                pass

    archetype_key = _detect_archetype(site)
    cfg = ARCHETYPES[archetype_key]

    product_summary = site.summary or f"{site.company_name} provides B2B software solutions."
    if len(product_summary) > 320:
        product_summary = product_summary[:317].rsplit(" ", 1)[0] + "..."

    value_prop = site.tagline or f"Helps enterprises streamline workflows and improve outcomes with {site.company_name}."
    if site.detected_integrations:
        value_prop += f" Integrates with {', '.join(site.detected_integrations[:4])}."

    search_queries = _build_search_queries(
        site.company_name,
        cfg["buyer_personas"],
        cfg["target_industries"],
    )

    return IdealCustomerProfile(
        company_name=site.company_name,
        product_summary=product_summary,
        value_proposition=value_prop,
        target_industries=cfg["target_industries"],
        company_size=cfg["company_size"],
        geographies=cfg["geographies"],
        buyer_personas=cfg["buyer_personas"],
        pain_points=cfg["pain_points"],
        buying_triggers=cfg["buying_triggers"],
        disqualifiers=cfg["disqualifiers"],
        existing_customers_to_exclude=site.detected_customers,
        search_queries=search_queries,
        generation_method=f"heuristic:{archetype_key}",
    )
