"""
Optional AI assistance for radiology reporting (FR-RAD-20..23).

Design rules enforced here and in the views:
  * Suggestions are stored as AISuggestion rows with status PENDING_REVIEW.
  * Nothing is written into a report until the radiologist explicitly applies
    a suggestion, and applying only touches a DRAFT/AMENDING report.
  * Signing and release always require a human with REPORT_AUTHOR/RELEASE.
  * Every version records whether AI assistance was used.

The default provider is deterministic and offline: it proposes the template's
normal-study text and a structured checklist. A real model can be plugged in
by adding a provider to PROVIDERS and setting RADIOLOGY_AI_PROVIDER.
"""
import os

from .templates import REPORT_TEMPLATES, suggest_template


class TemplateAssistProvider:
    name = "template-assist-v1"

    def suggest(self, report) -> dict:
        study = report.study
        key = report.template or suggest_template(study.modality, study.body_part)
        tpl = REPORT_TEMPLATES.get(key, REPORT_TEMPLATES["generic"])
        d = tpl["defaults"]
        checklist = [f["label"] for f in tpl["fields"]]
        return {
            "template": key,
            "technique": d.get("technique", ""),
            "findings": d.get("findings", ""),
            "impression": d.get("impression", ""),
            "checklist": checklist,
            "note": "Normal-study starting text from the template. It is NOT derived from the images. "
                    "Review every statement against the images before use.",
        }


PROVIDERS = {"template": TemplateAssistProvider}


def get_provider():
    return PROVIDERS.get(os.environ.get("RADIOLOGY_AI_PROVIDER", "template"), TemplateAssistProvider)()
