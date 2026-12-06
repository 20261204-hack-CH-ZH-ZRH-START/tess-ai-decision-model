"""Frozen Swiss vaccination regulatory catalog (D01-D05, T01, 26 cantons, scope rules)."""

from __future__ import annotations

import re

from domain.errors import UnsupportedCantonError
from domain.models import ExtractedDose

OFFICIAL_DOCUMENTS: dict[str, dict[str, str]] = {
    "D01": {
        "id": "D01",
        "title": "Schweizerischer Impfplan 2026",
        "publisher": "BAG / EKIF",
        "version": "Stand Februar 2026",
    },
    "D02": {
        "id": "D02",
        "title": "Referenzdokument Prophylaktische Impfungen (KLV Art. 12a)",
        "publisher": "BAG",
        "version": "01.01.2027",
    },
    "D03": {
        "id": "D03",
        "title": "Kommentar zu den Änderungen der KLV per 01.07.2026 und 01.01.2027 (AS 2026 336)",
        "publisher": "BAG",
        "version": "24.06.2026",
    },
    "D04": {
        "id": "D04",
        "title": "Erlaubte Impfungen in der Apotheke nach Kantonen",
        "publisher": "pharmaSuisse",
        "version": "Stand 11.11.2026",
    },
    "D05": {
        "id": "D05",
        "title": "Empfehlungen zur Impfung gegen RSV, Update 2026 (BAG Bulletin 2026, 1, 36-88)",
        "publisher": "BAG / EKIF",
        "version": "29.09.2026",
    },
    "T01": {
        "id": "T01",
        "title": "Cantonal table: vaccinations allowed in pharmacies (8 vaccines x 26 cantons)",
        "publisher": "Cantonal law & pharmaSuisse",
        "version": "Freeze 02.12.2026",
    },
}

SWISS_CANTONS: dict[str, tuple[str, str]] = {
    "AG": ("Aargau", "https://www.ag.ch/media/kanton-aargau/dgs/dokumente/gesundheit/dienste-fuer-fachpersonen/berufsbewilligungen/apotheker/merkblatt-impfen-per-11-06-2026.pdf"),
    "AI": ("Appenzell Innerrhoden", ""),
    "AR": ("Appenzell Ausserrhoden", "https://ar.ch/fileadmin/user_upload/Departement_Gesundheit_Soziales/Amt_fuer_Gesundheit/04_AMD/04_Fachstelle_Heilmittelkontrolle/Heilmittelkontrolle/2026_Merkblatt_zur_Anwendung_verschreibungspflichtiger.pdf"),
    "BE": ("Bern", "https://apobern.ch/dienstleistungen/"),
    "BL": ("Basel-Landschaft", "https://bl-api.webcloud7.ch/politik-und-behorden/direktionen/volkswirtschafts-und-gesundheitsdirektion/amt-fur-gesundheit/heilmittel/merkblaetter-und-leitlinien-1/merkblaetter-und-leitlinien/merkblatt-impfen.pdf/@@download/file/Merkblatt%20Impfen.pdf"),
    "BS": ("Basel-Stadt", "https://www.bs.ch/api/government-resolutions/document/236e4ea47ca7472db56c809a10f69538-332/3/Dokument"),
    "FR": ("Fribourg", "https://fr.lexwork.naz.ch/fr/dta/821.45.112.pdf"),
    "GE": ("Genève", "https://www.ge.ch/protection-vaccination/vaccination-pharmacie"),
    "GL": ("Glarus", "https://gesetze.gl.ch/frontend/change_document_file_dictionaries/381/download_pdf_file?locale=de"),
    "GR": ("Graubünden", "https://www.lexfind.ch/tol/8558/de"),
    "JU": ("Jura", ""),
    "LU": ("Luzern", "https://srl.lu.ch/app/de/texts_of_law/805"),
    "NE": ("Neuchâtel", "https://www.ne.ch/sites/default/files/2025-10/ArreteCE_ListeVaccinsAutorises.pdf"),
    "NW": ("Nidwalden", ""),
    "OW": ("Obwalden", ""),
    "SG": ("St. Gallen", "https://lexaris.de/book/version/documentflat/head/256645"),
    "SH": ("Schaffhausen", ""),
    "SO": ("Solothurn", "https://so.ch/fileadmin/internet/ddi/ddi-gesa/PDF/Aufsicht_und_Bewilligungen/Gesundheitsfachpersonen/Infoschreiben_Merkblaetter/2026-03-06_Merkblatt-Impfen_und_Blutentnahme_durch.pdf"),
    "SZ": ("Schwyz", "https://www.sz.ch/public/upload/assets/91058/Liste_der_bewilligten_Impfungen_zur_Verabreichung_in_Apotheken_im_Kanton_Schwyz.pdf?fp=2"),
    "TG": ("Thurgau", "https://www.rechtsbuch.tg.ch/api/de/versions/2795/pdf_file"),
    "TI": ("Ticino", "https://www4.ti.ch/fileadmin/DSS/DSP/UFC/PDF/Rendiconto_OFCT_2024.pdf"),
    "UR": ("Uri", "https://www.lexfind.ch/tol/18235/de"),
    "VD": ("Vaud", ""),
    "VS": ("Valais", "https://www.vs.ch/fr/web/ssp/pharmaciens"),
    "ZG": ("Zug", "https://kr-geschaefte.zug.ch/dokumente/12409/3539-2-17634_Beilage_1_Beschluss-GD.pdf"),
    "ZH": ("Zürich", "https://www.zh.ch/de/gesundheit/heilmittel-betriebe/arznei-betaeubungsmittel.html"),
}

_VACCINE_ALIASES: dict[str, tuple[str, ...]] = {
    "influenza": ("influenza", "grippe", "flu", "gripe", "vaxigrip", "flucelvax", "efluelda"),
    "covid19": ("covid", "covid-19", "covid19", "sars-cov-2", "comirnaty", "spikevax"),
    "fsme": ("fsme", "tbe", "zecken", "tiques", "zecca", "garrapata", "encepur", "fsme-immun"),
    "zoster": ("zoster", "shingles", "zona", "gürtelrose", "guertelrose", "culebrilla", "shingrix"),
    "dtpa": ("dtpa", "dtap", "tdap", "boostrix", "diphtherie", "diphtheria", "tetanus", "tétanos", "tetano", "pertussis", "coqueluche", "keuchhusten", "di-te-per"),
    "pneumococcal": ("pneumococcal", "pneumokokken", "pneumocoque", "pneumococco", "neumococo", "pneumovax", "prevenar", "vaxneuvance"),
    "meningococcal": ("meningococcal", "meningokokken", "méningocoque", "meningocoque", "meningococco", "meningococo", "bexsero", "menveo", "menquadfi"),
    "rsv": ("rsv", "vrs", "arexvy", "abrysvo"),
}

_OOS_VACCINES: tuple[str, ...] = (
    "yellow fever", "gelbfieber", "fièvre jaune", "fievre jaune", "fiebre amarilla", "febbre gialla",
    "rabies", "tollwut", "rage", "rabia", "rabbia", "malaria", "typhoid", "typhus", "tifo",
    "dengue", "cholera", "japanese encephalitis", "hepatitis a", "hepatitis b", "havrix", "engerix",
    "twinrix", "hpv", "gardasil", "mmr", "masern", "rougeole", "morbillo", "sarampión", "sarampion",
    "varicella", "windpocken", "varicelle", "bcg", "rotavirus", "mpox", "monkeypox", "chikungunya",
)
_OOS_SMPC_TERMS: tuple[str, ...] = (
    "smpc", "fachinformation", "packungsbeilage", "excipient", "hilfsstoff", "adjuvant",
    "cold chain", "kühlkette", "storage temperature", "batch recall", "chargenrückruf", "lot number",
)
_OOS_DIAGNOSIS_TERMS: tuple[str, ...] = (
    "diagnose my", "diagnose this", "antibiotic", "antibiotika", "antibiotique",
    "what disease do i have", "chest pain", "prescribe medication",
)
_OOS_FOREIGN_TERMS: tuple[str, ...] = (
    "stiko", "cdc schedule", "nhs schedule", "in germany", "in france", "in austria", "in usa",
)


def normalize_canton(raw_canton: str | None) -> str | None:
    """Validate optional Swiss 2-letter canton code."""
    if raw_canton is None or not raw_canton.strip():
        return None
    cleaned = raw_canton.strip().lstrip("$").upper()
    if cleaned not in SWISS_CANTONS:
        raise UnsupportedCantonError(
            f"Unsupported canton '{raw_canton}'. Expected one of the 26 Swiss cantons."
        )
    return cleaned


def extract_in_scope_vaccines(
    text: str,
    explicit_vaccines: list[str] | None,
    doses: list[ExtractedDose],
) -> tuple[str, ...]:
    """Map multilingual substance names and booklet trade names to neutral antigen classes."""
    lowered = text.lower()
    corpus = [lowered] + [v.lower().lstrip("$") for v in (explicit_vaccines or [])]
    corpus.extend(d.vaccine.lower() for d in doses if d.vaccine)
    joined = " | ".join(corpus)
    matched: list[str] = []
    for canonical, aliases in _VACCINE_ALIASES.items():
        if any(_contains_term(joined, alias) for alias in aliases):
            matched.append(canonical)
    return tuple(matched)


def _contains_term(haystack: str, term: str) -> bool:
    pattern = r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
    return bool(re.search(pattern, haystack))


def detect_out_of_scope_signals(text: str, doses: list[ExtractedDose]) -> dict[str, list[str]]:
    """Identify travel/non-case vaccines, SmPC queries, diagnostic requests, or foreign law."""
    haystack = " | ".join([text.lower()] + [d.vaccine.lower() for d in doses if d.vaccine])
    buckets: dict[str, list[str]] = {
        "non_case_vaccine": [t for t in _OOS_VACCINES if _contains_term(haystack, t)],
        "product_smpc": [t for t in _OOS_SMPC_TERMS if _contains_term(haystack, t)],
        "clinical_diagnosis": [t for t in _OOS_DIAGNOSIS_TERMS if _contains_term(haystack, t)],
        "foreign_jurisdiction": [t for t in _OOS_FOREIGN_TERMS if _contains_term(haystack, t)],
    }
    return {k: v for k, v in buckets.items() if v}


def cantonal_override_alerts_for(
    canton: str | None, vaccines: tuple[str, ...]
) -> tuple[str, ...]:
    """Return authoritative T01 cantonal override warnings where cantonal law differs from D04."""
    if not canton:
        return ()
    alerts: list[str] = []
    vset = set(vaccines)
    if canton == "NE" and "zoster" in vset:
        alerts.append("NE override (T01 > D04): Herpes zoster allowed in pharmacy only for persons over 65 (arrêté 05.09.2023).")
    if canton == "NE" and ("pneumococcal" in vset or "meningococcal" in vset):
        alerts.append("NE override (T01 > D04): Pneumococcal and meningococcal vaccines are NOT on the NE cantonal pharmacy list; cantonal text prevails over pharmaSuisse.")
    if canton == "VD" and ("zoster" in vset or "dtpa" in vset):
        alerts.append("VD restriction (T01): Pharmacy administration limited to follow-up doses only.")
    if canton in {"FR", "VD"} and "dtpa" in vset:
        alerts.append(f"{canton} restriction (T01): Polio (IPV) component not permitted; no dTpa-IPV combination in pharmacy.")
    if canton in {"AI", "JU", "NW", "OW", "SH", "VD"}:
        alerts.append(f"{canton} source note (T01): Confirmed via pharmaSuisse overview (D04) without separate published cantonal vaccine list.")
    return tuple(alerts)
