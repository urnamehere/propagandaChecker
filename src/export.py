import io
from datetime import datetime
from typing import Any, Dict

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_VERDICT_COLORS = {
    "red": colors.HexColor("#dc2626"),
    "orange": colors.HexColor("#ea580c"),
    "yellow": colors.HexColor("#b45309"),
    "green": colors.HexColor("#16a34a"),
}

_SCORE_COLORS = {
    "HIGH": colors.HexColor("#dc2626"),
    "MEDIUM": colors.HexColor("#ea580c"),
    "LOW": colors.HexColor("#ca8a04"),
    "NONE": colors.HexColor("#16a34a"),
}


def _rating(score: float) -> str:
    if score >= 70:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    if score >= 20:
        return "LOW"
    return "NONE"


def generate_pdf(results: Dict[str, Any], query: str, start_date, end_date) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("PT", parent=base["Title"], fontSize=18, spaceAfter=4),
        "meta": ParagraphStyle("PM", parent=base["Normal"], fontSize=9, textColor=colors.grey, spaceAfter=10),
        "h2": ParagraphStyle("PH2", parent=base["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("PB", parent=base["Normal"], fontSize=10, spaceAfter=6, leading=14),
        "verdict": ParagraphStyle("PV", parent=base["Normal"], fontSize=15, fontName="Helvetica-Bold", spaceAfter=4),
        "score_big": ParagraphStyle("PS", parent=base["Normal"], fontSize=28, fontName="Helvetica-Bold", spaceAfter=6),
        "caption": ParagraphStyle("PC", parent=base["Normal"], fontSize=8, textColor=colors.grey, spaceAfter=4),
    }

    verdict, description, color_key = results["overall_verdict"]
    verdict_color = _VERDICT_COLORS.get(color_key, colors.black)
    overall = results["overall_score"]

    story = []

    # Header
    story.append(Paragraph("Propaganda &amp; Media Suppression Report", styles["title"]))
    story.append(Paragraph(
        f"Query: <b>{query}</b> &nbsp;|&nbsp; {start_date} — {end_date} &nbsp;|&nbsp; "
        f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}",
        styles["meta"],
    ))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1e293b")))
    story.append(Spacer(1, 0.12 * inch))

    # Overall verdict
    styles["verdict"].textColor = verdict_color
    story.append(Paragraph(verdict, styles["verdict"]))
    styles["score_big"].textColor = verdict_color
    story.append(Paragraph(f"{overall:.0f}<font size='12' color='grey'>/100</font>", styles["score_big"]))
    story.append(Paragraph(description, styles["body"]))
    story.append(Spacer(1, 0.08 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))

    # Signal table
    story.append(Paragraph("Signal Breakdown", styles["h2"]))

    signal_rows = [["Signal", "Score", "Rating"]]
    labels_map = [
        ("Narrative Concentration", "narrative"),
        ("Source Homogeneity", "homogeneity"),
        ("Velocity Spikes", "velocity"),
        ("Suppression Signal", "suppression"),
        ("Geographic Asymmetry", "geographic"),
    ]
    for label, key in labels_map:
        sc = results["scores"][key]
        rating = _rating(sc)
        signal_rows.append([label, f"{sc:.0f} / 100", rating])

    tbl = Table(signal_rows, colWidths=[3.0 * inch, 1.3 * inch, 1.8 * inch])
    tbl_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ])
    # Color the rating cells
    for row_idx, (_, key) in enumerate(labels_map, start=1):
        rating = _rating(results["scores"][key])
        cell_color = _SCORE_COLORS.get(rating, colors.black)
        tbl_style.add("TEXTCOLOR", (2, row_idx), (2, row_idx), cell_color)
        tbl_style.add("FONTNAME", (2, row_idx), (2, row_idx), "Helvetica-Bold")

    tbl.setStyle(tbl_style)
    story.append(tbl)
    story.append(Spacer(1, 0.12 * inch))

    # Individual signal details
    signal_details = [
        (
            "1. Narrative Concentration",
            results["narrative"]["label"],
            "Top recurring phrases: " + ", ".join(f'"{p}"' for p in results["narrative"]["top_phrases"][:6])
            if results["narrative"]["top_phrases"] else "",
        ),
        (
            "2. Source Homogeneity",
            results["homogeneity"]["label"],
            "Dominant sources: " + ", ".join(
                f"{k} ({v})" for k, v in list(results["homogeneity"]["top_sources"].items())[:5]
            ) if results["homogeneity"]["top_sources"] else "",
        ),
        (
            "3. Velocity Spikes",
            results["velocity"]["label"],
            "",
        ),
        (
            "4. Suppression Signal",
            results["suppression"]["label"],
            (
                f"Period 1 avg: {results['suppression']['stats'].get('first_half_avg', 'N/A')} articles/day → "
                f"Period 2 avg: {results['suppression']['stats'].get('second_half_avg', 'N/A')} articles/day "
                f"({results['suppression']['stats'].get('pct_change', 'N/A'):+.0f}%)"
            ) if results["suppression"]["stats"] else "",
        ),
        (
            "5. Geographic Asymmetry",
            results["geographic"]["label"],
            "Coverage by country: " + ", ".join(
                f"{k}: {v}" for k, v in list(results["geographic"]["country_data"].items())[:6]
            ) if results["geographic"]["country_data"] else "",
        ),
    ]

    for heading, body_text, detail in signal_details:
        story.append(HRFlowable(width="100%", thickness=0.3, color=colors.HexColor("#e2e8f0")))
        story.append(Paragraph(heading, styles["h2"]))
        story.append(Paragraph(body_text, styles["body"]))
        if detail:
            story.append(Paragraph(f"<i>{detail}</i>", styles["caption"]))

    story.append(Spacer(1, 0.1 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey))
    gdelt_n = len(results["raw"]["gdelt_articles"])
    mc_n = len(results["raw"]["mc_stories"])
    story.append(Paragraph(
        f"Data sources: GDELT ({gdelt_n} articles) + Media Cloud ({mc_n} stories). "
        "Scores reflect statistical anomalies in coverage patterns; they are evidence-based assessments, "
        "not algorithmic verdicts.",
        styles["caption"],
    ))

    doc.build(story)
    return buf.getvalue()


def generate_csv(results: Dict[str, Any], query: str, start_date, end_date) -> bytes:
    rows = []
    for a in results["raw"]["gdelt_articles"]:
        rows.append({
            "data_source": "GDELT",
            "title": a.get("title", ""),
            "domain": a.get("domain", ""),
            "date": a.get("seendate", ""),
            "country": a.get("sourcecountry", ""),
            "language": a.get("language", ""),
            "url": a.get("url", ""),
        })
    for s in results["raw"]["mc_stories"]:
        from src.mediacloud_client import MediaCloudClient
        rows.append({
            "data_source": "MediaCloud",
            "title": s.get("title", ""),
            "domain": MediaCloudClient.extract_domain(s),
            "date": s.get("publish_date", ""),
            "country": "",
            "language": s.get("language", ""),
            "url": s.get("url", ""),
        })

    articles_df = pd.DataFrame(rows) if rows else pd.DataFrame(
        columns=["data_source", "title", "domain", "date", "country", "language", "url"]
    )

    scores = results["scores"]
    summary_df = pd.DataFrame([{
        "query": query,
        "start_date": str(start_date),
        "end_date": str(end_date),
        "overall_score": round(results["overall_score"], 1),
        "overall_verdict": results["overall_verdict"][0],
        "narrative_concentration": round(scores["narrative"], 1),
        "source_homogeneity": round(scores["homogeneity"], 1),
        "velocity_spikes": round(scores["velocity"], 1),
        "suppression_signal": round(scores["suppression"], 1),
        "geographic_asymmetry": round(scores["geographic"], 1),
    }])

    # Combine into one CSV: summary block, blank line, then articles
    summary_csv = summary_df.to_csv(index=False)
    articles_csv = articles_df.to_csv(index=False)
    combined = f"=== ANALYSIS SUMMARY ===\n{summary_csv}\n=== ARTICLE DATA ===\n{articles_csv}"
    return combined.encode("utf-8")
