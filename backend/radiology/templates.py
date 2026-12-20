"""
Modality-specific structured report templates (FR-RAD-11).

Each template defines structured fields (rendered as a form and stored in
RadiologyReport.structured_fields) plus default narrative text the
radiologist can start from. Add templates here; no code changes elsewhere.
"""

REPORT_TEMPLATES: dict[str, dict] = {
    "generic": {
        "label": "Generic imaging report",
        "modalities": [],
        "fields": [],
        "defaults": {"technique": "", "findings": "", "impression": ""},
    },
    "xr_chest": {
        "label": "X-Ray Chest (PA/AP)",
        "modalities": ["CR", "DX"],
        "fields": [
            {"key": "projection", "label": "Projection", "type": "choice", "options": ["PA", "AP", "Lateral", "PA + Lateral"]},
            {"key": "lungs", "label": "Lungs", "type": "text"},
            {"key": "pleura", "label": "Pleura", "type": "text"},
            {"key": "heart", "label": "Cardiac silhouette", "type": "text"},
            {"key": "ctr", "label": "Cardiothoracic ratio", "type": "number"},
            {"key": "mediastinum", "label": "Mediastinum / hila", "type": "text"},
            {"key": "bones", "label": "Bones / soft tissues", "type": "text"},
        ],
        "defaults": {
            "technique": "Frontal radiograph of the chest.",
            "findings": "Lungs are clear. No focal consolidation, pleural effusion or pneumothorax.\n"
                        "Cardiac silhouette is within normal limits.\nMediastinum and hila are unremarkable.\n"
                        "Visualised bones and soft tissues are unremarkable.",
            "impression": "No acute cardiopulmonary abnormality.",
        },
    },
    "xr_msk": {
        "label": "X-Ray Musculoskeletal",
        "modalities": ["CR", "DX"],
        "fields": [
            {"key": "region", "label": "Region", "type": "string"},
            {"key": "side", "label": "Side", "type": "choice", "options": ["Left", "Right", "Bilateral", "N/A"]},
            {"key": "views", "label": "Views", "type": "string"},
            {"key": "fracture", "label": "Fracture", "type": "choice", "options": ["None", "Present", "Indeterminate"]},
            {"key": "alignment", "label": "Alignment", "type": "text"},
            {"key": "joint_spaces", "label": "Joint spaces", "type": "text"},
        ],
        "defaults": {
            "technique": "Radiographs as listed.",
            "findings": "No acute fracture or dislocation. Alignment is maintained. Joint spaces are preserved. "
                        "No focal osseous lesion.",
            "impression": "No acute osseous abnormality.",
        },
    },
    "ct_brain": {
        "label": "CT Brain (plain)",
        "modalities": ["CT"],
        "fields": [
            {"key": "contrast", "label": "Contrast", "type": "choice", "options": ["Plain", "Contrast", "Plain + Contrast"]},
            {"key": "parenchyma", "label": "Brain parenchyma", "type": "text"},
            {"key": "ventricles", "label": "Ventricles", "type": "text"},
            {"key": "extra_axial", "label": "Extra-axial spaces", "type": "text"},
            {"key": "midline_shift_mm", "label": "Midline shift (mm)", "type": "number"},
            {"key": "bones", "label": "Calvarium / skull base", "type": "text"},
        ],
        "defaults": {
            "technique": "Axial non-contrast CT images of the brain.",
            "findings": "No intracranial haemorrhage, mass effect or midline shift. Grey-white differentiation is "
                        "preserved. Ventricles and sulci are normal for age. No extra-axial collection. "
                        "Calvarium is intact.",
            "impression": "No acute intracranial abnormality.",
        },
    },
    "us_abdomen": {
        "label": "Ultrasound Abdomen",
        "modalities": ["US"],
        "fields": [
            {"key": "liver", "label": "Liver", "type": "text"},
            {"key": "liver_span_cm", "label": "Liver span (cm)", "type": "number"},
            {"key": "gall_bladder", "label": "Gall bladder", "type": "text"},
            {"key": "cbd_mm", "label": "CBD (mm)", "type": "number"},
            {"key": "pancreas", "label": "Pancreas", "type": "text"},
            {"key": "spleen", "label": "Spleen", "type": "text"},
            {"key": "right_kidney", "label": "Right kidney", "type": "text"},
            {"key": "left_kidney", "label": "Left kidney", "type": "text"},
            {"key": "bladder", "label": "Urinary bladder", "type": "text"},
            {"key": "free_fluid", "label": "Free fluid", "type": "choice", "options": ["None", "Minimal", "Moderate", "Gross"]},
        ],
        "defaults": {
            "technique": "Real-time grey-scale ultrasound of the abdomen.",
            "findings": "Liver is normal in size and echotexture. No focal lesion. Gall bladder is well distended "
                        "with no calculi. CBD is not dilated. Pancreas and spleen are unremarkable. Both kidneys "
                        "are normal in size and echotexture with no hydronephrosis or calculi. Urinary bladder is "
                        "unremarkable. No free fluid.",
            "impression": "No significant sonographic abnormality.",
        },
    },
    "us_obstetric": {
        "label": "Ultrasound Obstetric",
        "modalities": ["US"],
        "fields": [
            {"key": "fetuses", "label": "Number of fetuses", "type": "number"},
            {"key": "cardiac_activity", "label": "Fetal cardiac activity", "type": "choice", "options": ["Present", "Absent"]},
            {"key": "fhr_bpm", "label": "FHR (bpm)", "type": "number"},
            {"key": "ga_weeks", "label": "Gestational age (weeks)", "type": "number"},
            {"key": "placenta", "label": "Placenta", "type": "text"},
            {"key": "liquor", "label": "Liquor", "type": "choice", "options": ["Adequate", "Reduced", "Increased"]},
            {"key": "efw_g", "label": "EFW (g)", "type": "number"},
        ],
        "defaults": {
            "technique": "Transabdominal obstetric ultrasound.",
            "findings": "",
            "impression": "",
        },
    },
    "mr_knee": {
        "label": "MRI Knee",
        "modalities": ["MR"],
        "fields": [
            {"key": "side", "label": "Side", "type": "choice", "options": ["Left", "Right"]},
            {"key": "acl", "label": "ACL", "type": "text"},
            {"key": "pcl", "label": "PCL", "type": "text"},
            {"key": "medial_meniscus", "label": "Medial meniscus", "type": "text"},
            {"key": "lateral_meniscus", "label": "Lateral meniscus", "type": "text"},
            {"key": "collaterals", "label": "Collateral ligaments", "type": "text"},
            {"key": "cartilage", "label": "Articular cartilage", "type": "text"},
            {"key": "effusion", "label": "Joint effusion", "type": "choice", "options": ["None", "Small", "Moderate", "Large"]},
        ],
        "defaults": {
            "technique": "Multiplanar multisequence MRI of the knee.",
            "findings": "Cruciate and collateral ligaments are intact. Menisci are normal in morphology and signal. "
                        "Articular cartilage is preserved. No joint effusion. No marrow oedema.",
            "impression": "No significant internal derangement.",
        },
    },
    "mammography": {
        "label": "Mammography",
        "modalities": ["MG"],
        "fields": [
            {"key": "breast_density", "label": "Breast density (ACR)", "type": "choice", "options": ["A", "B", "C", "D"]},
            {"key": "right_findings", "label": "Right breast", "type": "text"},
            {"key": "left_findings", "label": "Left breast", "type": "text"},
            {"key": "birads", "label": "BI-RADS category", "type": "choice", "options": ["0", "1", "2", "3", "4", "5", "6"]},
        ],
        "defaults": {"technique": "Bilateral CC and MLO views.", "findings": "", "impression": ""},
    },
}


def suggest_template(modality: str, body_part: str = "") -> str:
    bp = (body_part or "").lower()
    m = (modality or "").upper()
    if m in ("CR", "DX"):
        return "xr_chest" if "chest" in bp or "thorax" in bp else "xr_msk"
    if m == "CT" and ("brain" in bp or "head" in bp):
        return "ct_brain"
    if m == "US":
        return "us_obstetric" if "obst" in bp or "preg" in bp else "us_abdomen"
    if m == "MR" and "knee" in bp:
        return "mr_knee"
    if m == "MG":
        return "mammography"
    return "generic"
