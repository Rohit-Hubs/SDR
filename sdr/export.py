"""Exports SDR reports to styled Excel (.xlsx), CSV, JSON, and Markdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import SDRReport

HEADER_FILL = PatternFill(start_color="111111", end_color="111111", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="FFF1EC", end_color="FFF1EC", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F6F6F6", end_color="F6F6F6", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
SECTION_FONT = Font(color="FF5A1F", bold=True, size=12)
LINK_FONT = Font(color="FF5A1F", underline="single", size=10)
WRAP = Alignment(wrap_text=True, vertical="top")


def _style_table(ws, headers, rows, col_widths, link_col_idx: int | None = None):
    ws.append(headers)
    for col_i in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_i)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"

    for r_idx, row in enumerate(rows, start=2):
        ws.append(row)
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.alignment = WRAP
            if r_idx % 2 == 1:
                cell.fill = ZEBRA_FILL
            if link_col_idx is not None and c_idx == link_col_idx and isinstance(cell.value, str) and cell.value.startswith("http"):
                cell.hyperlink = cell.value
                cell.font = LINK_FONT

    for i, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width


def _export_excel(report: SDRReport, out_path: Path) -> Path:
    wb = Workbook()

    # Sheet 1: Executive Summary & ICP
    ws1 = wb.active
    ws1.title = "1. ICP & Summary"
    ws1.column_dimensions["A"].width = 28
    ws1.column_dimensions["B"].width = 92

    icp = report.icp
    kv_rows = [
        ("Company", report.company_name),
        ("Website", report.target_url),
        ("Generated At (UTC)", report.generated_at),
        ("Pages Crawled", str(report.pages_crawled)),
        ("ICP Generation Method", icp.generation_method),
        ("Total Verified Leads", str(len(report.leads))),
        ("Product Summary", icp.product_summary),
        ("Value Proposition", icp.value_proposition),
        ("Company Size Fit", icp.company_size),
        ("Target Geographies", ", ".join(icp.geographies)),
        ("Target Industries", "\n".join(f"• {x}" for x in icp.target_industries)),
        ("Buyer Personas", "\n".join(f"• {x}" for x in icp.buyer_personas)),
        ("Core Pain Points", "\n".join(f"• {x}" for x in icp.pain_points)),
        ("Buying Triggers", "\n".join(f"• {x}" for x in icp.buying_triggers)),
        ("Disqualifiers", "\n".join(f"• {x}" for x in icp.disqualifiers)),
        ("Excluded Existing Customers", ", ".join(icp.existing_customers_to_exclude) or "None detected"),
        ("Lead Discovery Queries", "\n".join(f"• {x}" for x in icp.search_queries)),
    ]

    ws1.append(["Field", "Details"])
    ws1["A1"].fill = HEADER_FILL
    ws1["B1"].fill = HEADER_FILL
    ws1["A1"].font = HEADER_FONT
    ws1["B1"].font = HEADER_FONT
    ws1.row_dimensions[1].height = 26
    ws1.freeze_panes = "A2"

    for r_idx, (k, v) in enumerate(kv_rows, start=2):
        ws1.append([k, v])
        c_k = ws1.cell(row=r_idx, column=1)
        c_v = ws1.cell(row=r_idx, column=2)
        c_k.font = Font(bold=True, color="111111")
        c_k.fill = SUBHEADER_FILL
        c_k.alignment = WRAP
        c_v.alignment = WRAP
        if r_idx == 3 and v.startswith("http"):
            c_v.hyperlink = v
            c_v.font = LINK_FONT

    # Sheet 2: Leads & Sources
    ws2 = wb.create_sheet("2. Verified Leads")
    lead_headers = [
        "ID",
        "Company",
        "Industry",
        "Person",
        "Role",
        "Location",
        "Fit Score",
        "Source Type",
        "Source Link",
        "Evidence / Trigger",
        "Why They Fit ICP",
        "Verification",
    ]
    lead_rows = [
        [
            l.lead_id,
            l.company,
            l.industry,
            l.person_name,
            l.role,
            l.location,
            l.fit_score,
            l.source_type,
            l.source_url,
            l.evidence_snippet,
            l.icp_fit_reason,
            l.verification_note,
        ]
        for l in report.leads
    ]
    _style_table(
        ws2,
        lead_headers,
        lead_rows,
        [6, 22, 20, 20, 26, 14, 10, 18, 36, 40, 38, 22],
        link_col_idx=9,
    )

    # Sheet 3: Personalized Outreach
    ws3 = wb.create_sheet("3. Personalized Emails")
    outreach_headers = [
        "ID",
        "Company",
        "Person",
        "Role",
        "Email 1 Subject",
        "Email 1 Body",
        "Follow-Up Subject",
        "Follow-Up Body",
        "Personalization Hook",
        "Method",
    ]
    outreach_rows = [
        [
            o.lead_id,
            o.company,
            o.person_name,
            o.role,
            o.email_1_subject,
            o.email_1_body,
            o.followup_subject,
            o.followup_body,
            o.personalization_hook,
            o.generation_method,
        ]
        for o in report.outreach
    ]
    _style_table(
        ws3,
        outreach_headers,
        outreach_rows,
        [6, 20, 18, 24, 30, 52, 28, 44, 32, 18],
    )

    wb.save(out_path)
    return out_path


def _export_csv(report: SDRReport, out_path: Path) -> Path:
    outreach_map: Dict[int, object] = {o.lead_id: o for o in report.outreach}
    rows = []
    for l in report.leads:
        o = outreach_map.get(l.lead_id)
        rows.append(
            {
                "lead_id": l.lead_id,
                "company": l.company,
                "industry": l.industry,
                "person_name": l.person_name,
                "role": l.role,
                "location": l.location,
                "fit_score": l.fit_score,
                "source_type": l.source_type,
                "source_url": l.source_url,
                "evidence_snippet": l.evidence_snippet,
                "icp_fit_reason": l.icp_fit_reason,
                "email_1_subject": o.email_1_subject if o else "",
                "email_1_body": o.email_1_body if o else "",
                "followup_subject": o.followup_subject if o else "",
                "followup_body": o.followup_body if o else "",
            }
        )
    pd.DataFrame(rows).to_csv(out_path, index=False, encoding="utf-8-sig")
    return out_path


def _export_markdown(report: SDRReport, out_path: Path) -> Path:
    icp = report.icp
    outreach_map = {o.lead_id: o for o in report.outreach}
    lines = [
        f"# AI SDR Output Report — {report.company_name}",
        "",
        f"- **Target Website:** {report.target_url}",
        f"- **Generated:** {report.generated_at}",
        f"- **Pages Crawled:** {report.pages_crawled}",
        f"- **ICP Method:** `{icp.generation_method}`",
        f"- **Leads Found:** {len(report.leads)}",
        "",
        "## 1. Ideal Customer Profile (ICP)",
        "",
        f"**Product Summary:** {icp.product_summary}",
        "",
        f"**Value Proposition:** {icp.value_proposition}",
        "",
        f"**Company Size:** {icp.company_size}",
        "",
        "**Target Industries:** " + ", ".join(icp.target_industries),
        "",
        "**Buyer Personas:**",
    ]
    lines.extend([f"- {p}" for p in icp.buyer_personas])
    lines.append("")
    lines.append("**Core Pain Points:**")
    lines.extend([f"- {p}" for p in icp.pain_points])
    lines.append("")
    lines.append("**Buying Triggers:**")
    lines.extend([f"- {t}" for t in icp.buying_triggers])
    if icp.existing_customers_to_exclude:
        lines.append("")
        lines.append("**Existing Customers Excluded:** " + ", ".join(icp.existing_customers_to_exclude))

    lines.extend(
        [
            "",
            "## 2. Verified Leads",
            "",
            "| # | Company | Person | Role | Industry | Fit Score | Source |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for l in report.leads:
        lines.append(
            f"| {l.lead_id} | {l.company} | {l.person_name} | {l.role} | {l.industry} | {l.fit_score} | [Link]({l.source_url}) |"
        )

    lines.extend(["", "## 3. Personalized Outreach Sequences", ""])
    for l in report.leads:
        o = outreach_map.get(l.lead_id)
        if not o:
            continue
        lines.extend(
            [
                f"### {l.lead_id}. {l.person_name} — {l.role}, {l.company}",
                f"- **Source:** {l.source_url}",
                f"- **Evidence:** {l.evidence_snippet}",
                "",
                f"**Email 1 Subject:** {o.email_1_subject}",
                "",
                "```text",
                o.email_1_body,
                "```",
                "",
                f"**Follow-Up Subject:** {o.followup_subject}",
                "",
                "```text",
                o.followup_body,
                "```",
                "",
            ]
        )

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def export_report(report: SDRReport, output_dir: str | Path, prefix: str) -> Dict[str, Path]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / f"{prefix}_report.json"
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    xlsx_path = _export_excel(report, out_dir / f"{prefix}_sdr_output.xlsx")
    csv_path = _export_csv(report, out_dir / f"{prefix}_leads.csv")
    md_path = _export_markdown(report, out_dir / f"{prefix}_report.md")

    return {
        "xlsx": xlsx_path,
        "csv": csv_path,
        "json": json_path,
        "md": md_path,
    }
