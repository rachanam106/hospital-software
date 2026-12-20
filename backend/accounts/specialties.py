"""
Specialty configuration (SRS 5.10).

One platform, many specialties: each specialty is data, not a separate app.
The frontend renders dashboards, consultation forms and investigation pickers
from this config. Clinics can override pieces through Clinic.settings.
"""

SPECIALTIES: dict[str, dict] = {
    "general_medicine": {
        "label": "General Medicine",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "investigations", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "pending_investigations", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "bp", "label": "Blood pressure", "type": "string"},
            {"key": "pulse", "label": "Pulse (bpm)", "type": "number"},
            {"key": "temperature", "label": "Temperature (°C)", "type": "number"},
            {"key": "spo2", "label": "SpO2 (%)", "type": "number"},
            {"key": "examination", "label": "Examination", "type": "text"},
        ],
        "investigation_types": ["CBC", "Blood sugar", "Lipid profile", "LFT", "KFT", "Urine routine", "X-Ray", "ECG"],
    },
    "orthopaedics": {
        "label": "Orthopaedics",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "investigations", "radiology", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "pending_imaging", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "affected_site", "label": "Affected site", "type": "string"},
            {"key": "side", "label": "Side", "type": "choice", "options": ["Left", "Right", "Bilateral"]},
            {"key": "rom", "label": "Range of motion", "type": "text"},
            {"key": "pain_score", "label": "Pain score (0-10)", "type": "number"},
            {"key": "neuro_vascular", "label": "Neurovascular status", "type": "text"},
        ],
        "investigation_types": ["X-Ray", "MRI", "CT", "Bone densitometry", "Uric acid", "ESR", "CRP"],
    },
    "dentistry": {
        "label": "Dentistry",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "investigations", "radiology", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "teeth_involved", "label": "Teeth involved (FDI)", "type": "string"},
            {"key": "oral_hygiene", "label": "Oral hygiene", "type": "choice", "options": ["Good", "Fair", "Poor"]},
            {"key": "procedure_planned", "label": "Procedure planned", "type": "text"},
        ],
        "investigation_types": ["IOPA X-Ray", "OPG", "CBCT", "Blood sugar"],
    },
    "radiology": {
        "label": "Radiology",
        "modules": ["appointments", "queue", "investigations", "radiology", "billing"],
        "dashboard_widgets": ["worklist", "unreported_studies", "reports_awaiting_release", "pending_delivery"],
        "consultation_fields": [
            {"key": "clinical_indication", "label": "Clinical indication", "type": "text"},
            {"key": "referring_doctor", "label": "Referring doctor", "type": "string"},
        ],
        "investigation_types": ["X-Ray", "Ultrasound", "CT", "MRI", "Mammography", "Doppler"],
    },
    "gynaecology": {
        "label": "Gynaecology",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "investigations", "radiology", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "pending_investigations", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "lmp", "label": "LMP", "type": "date"},
            {"key": "gravida_para", "label": "G/P/L/A", "type": "string"},
            {"key": "menstrual_history", "label": "Menstrual history", "type": "text"},
            {"key": "bp", "label": "Blood pressure", "type": "string"},
        ],
        "investigation_types": ["Ultrasound (obstetric)", "Ultrasound (pelvic)", "CBC", "Beta hCG", "TSH", "Pap smear"],
    },
    "paediatrics": {
        "label": "Paediatrics",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "investigations", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "weight_kg", "label": "Weight (kg)", "type": "number"},
            {"key": "height_cm", "label": "Height (cm)", "type": "number"},
            {"key": "head_circumference_cm", "label": "Head circumference (cm)", "type": "number"},
            {"key": "immunization_status", "label": "Immunization status", "type": "text"},
            {"key": "milestones", "label": "Developmental milestones", "type": "text"},
        ],
        "investigation_types": ["CBC", "Urine routine", "Chest X-Ray", "Stool routine"],
    },
    "ayurveda": {
        "label": "Ayurveda (BAMS)",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "prakriti", "label": "Prakriti", "type": "choice", "options": ["Vata", "Pitta", "Kapha", "Dwandaja", "Sama"]},
            {"key": "nadi", "label": "Nadi pariksha", "type": "string"},
            {"key": "agni", "label": "Agni", "type": "string"},
            {"key": "ashtavidha", "label": "Ashtavidha pariksha notes", "type": "text"},
        ],
        "investigation_types": ["CBC", "Blood sugar", "LFT"],
    },
    "homeopathy": {
        "label": "Homeopathy (BHMS)",
        "modules": ["appointments", "queue", "consultations", "prescriptions", "billing"],
        "dashboard_widgets": ["today_queue", "appointments_today", "revenue_today"],
        "consultation_fields": [
            {"key": "chief_complaint", "label": "Chief complaint", "type": "text"},
            {"key": "mentals", "label": "Mental generals", "type": "text"},
            {"key": "physical_generals", "label": "Physical generals", "type": "text"},
            {"key": "modalities", "label": "Modalities", "type": "text"},
            {"key": "miasm", "label": "Miasm", "type": "string"},
        ],
        "investigation_types": ["CBC", "Blood sugar", "Thyroid profile"],
    },
}

SPECIALTY_CHOICES = [(k, v["label"]) for k, v in SPECIALTIES.items()]


def config_for_clinic(clinic) -> dict:
    """Specialty defaults merged with the clinic's own overrides."""
    base = dict(SPECIALTIES.get(clinic.specialty, SPECIALTIES["general_medicine"]))
    overrides = (clinic.settings or {}).get("specialty_overrides", {})
    base.update({k: v for k, v in overrides.items() if k in base})
    base["key"] = clinic.specialty
    return base
