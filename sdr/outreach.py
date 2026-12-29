"""Personalized Email 1 + Follow-up generator grounded in verified lead facts."""

from __future__ import annotations

from typing import List

from .llm import active_llm_provider, generate_json
from .models import IdealCustomerProfile, Lead, OutreachSequence


def _first_name(full_name: str) -> str:
    return full_name.strip().split()[0] if full_name.strip() else "there"


def _build_template_outreach(
    lead: Lead,
    icp: IdealCustomerProfile,
) -> OutreachSequence:
    first = _first_name(lead.person_name)
    pain = icp.pain_points[lead.lead_id % len(icp.pain_points)] if icp.pain_points else "manual workflow bottlenecks"
    pain_short = pain.split(" and ")[0].lower()

    # Use the actual evidence snippet to anchor specificity without fabricating facts
    evidence = lead.evidence_snippet.strip()
    if evidence:
        hook = f"Saw the update regarding your role as {lead.role} at {lead.company} — {evidence}"
    else:
        hook = f"Noticed your work as {lead.role} at {lead.company} in {lead.industry or 'your sector'}."

    email_1_subject = f"{lead.company}'s {lead.role.split(',')[0].split('-')[0].strip()} priorities + quick idea"
    if len(email_1_subject) > 68:
        email_1_subject = f"Quick idea for {lead.company} ({icp.company_name})"

    email_1_body = (
        f"Hi {first},\n\n"
        f"{hook}\n\n"
        f"At {lead.company}, leaders in your seat often run into {pain_short} as teams scale across "
        f"{lead.industry or 'multiple functions'}. "
        f"That's exactly where {icp.company_name} helps — {icp.product_summary}\n\n"
        f"Given {lead.icp_fit_reason or f'your focus as {lead.role}'}, "
        f"would it be worth a brief 15-minute chat next week to compare notes on how teams like "
        f"{lead.company} are approaching this?\n\n"
        f"Best,\nRohith"
    )

    followup_subject = f"Re: {email_1_subject}"
    followup_body = (
        f"Hi {first},\n\n"
        f"Floating this back to the top of your inbox in case last week was packed.\n\n"
        f"Specifically for {lead.company}, the biggest win teams typically care about first is addressing "
        f"{pain_short} without ripping and replacing existing systems.\n\n"
        f"Happy to send over a 2-minute summary tailored to {lead.industry or 'your team'} if useful — "
        f"just let me know.\n\n"
        f"Best,\nRohith"
    )

    return OutreachSequence(
        lead_id=lead.lead_id,
        company=lead.company,
        person_name=lead.person_name,
        role=lead.role,
        email_1_subject=email_1_subject,
        email_1_body=email_1_body,
        followup_subject=followup_subject,
        followup_body=followup_body,
        personalization_hook=hook[:240],
        generation_method="template-grounded",
    )


def _generate_with_llm(lead: Lead, icp: IdealCustomerProfile) -> OutreachSequence | None:
    provider = active_llm_provider()
    if not provider:
        return None

    prompt = f"""
Write ONE concise, highly specific B2B cold outbound email and ONE short follow-up email.

SENDER COMPANY: {icp.company_name}
PRODUCT SUMMARY: {icp.product_summary}
VALUE PROPOSITION: {icp.value_proposition}
PAIN POINTS SOLVED: {'; '.join(icp.pain_points[:4])}

RECIPIENT:
- Name: {lead.person_name}
- Role: {lead.role}
- Company: {lead.company}
- Industry: {lead.industry}
- Verified Evidence / Trigger: {lead.evidence_snippet}
- Why they fit ICP: {lead.icp_fit_reason}

RULES:
- NEVER invent statistics, awards, mutual connections, or facts not stated above.
- Keep Email 1 under 115 words, conversational, zero fluff, no "I hope this email finds you well".
- Reference the specific company, role, and verified evidence/trigger naturally in the opening line.
- Keep Follow-up under 65 words, adding a fresh angle rather than just "bumping this".
- Sign off as "Rohith".

Return ONLY valid JSON:
{{
  "email_1_subject": "...",
  "email_1_body": "...",
  "followup_subject": "...",
  "followup_body": "...",
  "personalization_hook": "1-sentence summary of what makes this specific to the lead"
}}
"""
    data = generate_json(prompt, system_prompt="You are a top-1% enterprise B2B SDR. Return strictly valid JSON.")
    if not isinstance(data, dict) or not data.get("email_1_body") or not data.get("followup_body"):
        return None

    return OutreachSequence(
        lead_id=lead.lead_id,
        company=lead.company,
        person_name=lead.person_name,
        role=lead.role,
        email_1_subject=str(data.get("email_1_subject", "")),
        email_1_body=str(data.get("email_1_body", "")),
        followup_subject=str(data.get("followup_subject", "")),
        followup_body=str(data.get("followup_body", "")),
        personalization_hook=str(data.get("personalization_hook", "")),
        generation_method=f"llm:{provider}",
    )


def generate_outreach(
    leads: List[Lead],
    icp: IdealCustomerProfile,
) -> List[OutreachSequence]:
    """Generate personalized Email 1 + Follow-up for every lead."""
    sequences: List[OutreachSequence] = []
    for lead in leads:
        seq = _generate_with_llm(lead, icp) or _build_template_outreach(lead, icp)
        sequences.append(seq)
    return sequences
