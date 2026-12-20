from django.utils import timezone

from common.pdf import (BODY, H2, H3, SMALL, Spacer, build_pdf, clinic_header, colors, kv_table, para)

from .templates import REPORT_TEMPLATES


def render_report_pdf(report, version) -> bytes:
    c = version.content
    study, p = report.study, report.patient
    tpl = REPORT_TEMPLATES.get(c.get("template") or "generic", REPORT_TEMPLATES["generic"])
    signer = version.signed_by.get_full_name() or version.signed_by.username
    signed_at = timezone.localtime(version.signed_at).strftime("%d %b %Y %H:%M")
    latest = report.latest_version
    superseded = latest and latest.version_number > version.version_number

    story = clinic_header(report.clinic)
    title = "Radiology Report"
    if version.is_amendment:
        title += " (AMENDED)"
    story.append(para(title, H2))
    if superseded:
        story.append(para(f"SUPERSEDED: a later version (v{latest.version_number}) of this report exists.",
                          SMALL.clone("warn", textColor=colors.red, fontSize=10)))
    story.append(kv_table([
        ("Patient", f"{p.full_name}  ({p.mrn})"),
        ("Sex / DOB", f"{p.get_sex_display()} / {p.date_of_birth or '-'}"),
        ("Accession", study.accession_number),
        ("Study", " ".join(x for x in [study.modality, study.body_part, study.description] if x) or "-"),
        ("Study date", str(study.study_date or timezone.localtime(study.created_at).date())),
        ("Referring", study.referring_physician or "-"),
    ]))
    story.append(Spacer(1, 8))

    for label, key in [("Clinical history", "clinical_history"), ("Technique", "technique"),
                       ("Comparison", "comparison")]:
        if c.get(key):
            story += [para(label, H3), para(c[key])]

    sf = c.get("structured_fields") or {}
    rows = [(f["label"], sf.get(f["key"])) for f in tpl["fields"] if sf.get(f["key"]) not in (None, "")]
    if rows:
        story += [para("Structured findings", H3), kv_table(rows)]

    story += [para("Findings", H3), para(c.get("findings", ""))]
    story += [para("Impression", H3), para(c.get("impression", ""), BODY.clone("imp", fontName="Helvetica-Bold"))]
    if c.get("recommendations"):
        story += [para("Recommendations", H3), para(c["recommendations"])]

    if version.is_amendment:
        story += [Spacer(1, 6), para("Amendment reason", H3), para(version.amendment_reason)]

    story += [Spacer(1, 14), para(f"Electronically signed by {signer} on {signed_at}. Version {version.version_number}.")]
    if version.ai_assisted:
        story.append(para("AI assistance was used while drafting; all content was reviewed and signed by the "
                          "reporting radiologist.", SMALL))
    story.append(para(f"Integrity hash (SHA-256): {version.content_sha256}", SMALL))
    story.append(para("Demo system: synthetic data only. Not for clinical use.", SMALL))
    return build_pdf(story, f"Report {study.accession_number} v{version.version_number}")
