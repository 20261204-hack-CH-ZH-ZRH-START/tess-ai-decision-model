"""Selects approved official verification links (L01-L04 + Cantonal Pharmacist Office)."""

from __future__ import annotations

from config import Config
from domain.models import VerificationLink
from domain.swiss_regulatory_catalog import OFFICIAL_DOCUMENTS, SWISS_CANTONS


def build_verification_links(
    config: Config,
    canton: str | None,
    oos_signals: dict[str, list[str]],
    booklet_issues: list[str],
    query_text: str,
) -> tuple[VerificationLink, ...]:
    """Return deduplicated official verification links ordered by clinical relevance."""
    links: list[VerificationLink] = []
    lower = query_text.lower()
    if "product_smpc" in oos_signals:
        links.append(_l02_link(config))
    if "non_case_vaccine" in oos_signals or "clinical_diagnosis" in oos_signals:
        links.append(_l01_link(config))
        links.append(_l03_link(config))
    if booklet_issues:
        links.append(_l03_link(config))
        links.append(_l04_link(config))
        links.append(_l01_link(config))
    if any(k in lower for k in ("klv", "okp", "insurance", "krankenkasse", "assurance", "2027")):
        links.append(_l04_link(config))
    if canton is not None or any(k in lower for k in ("canton", "kanton", "cantone")):
        links.append(_cantonal_office_link(config, canton))
    if not links:
        links.extend([_l01_link(config), _l03_link(config), _l04_link(config), _l02_link(config)])
    return _deduplicate_links(links)


def select_referenced_documents(
    vaccines: tuple[str, ...], canton: str | None, query_text: str
) -> tuple[dict[str, str], ...]:
    """Select verified in-scope documents (D01-D05, T01) applicable to the query."""
    doc_ids: list[str] = ["D01", "D02", "D03"]
    if "rsv" in vaccines or "rsv" in query_text.lower():
        doc_ids.append("D05")
    if canton or vaccines:
        doc_ids.extend(["T01", "D04"])
    seen: set[str] = set()
    docs: list[dict[str, str]] = []
    for doc_id in doc_ids:
        if doc_id not in seen and doc_id in OFFICIAL_DOCUMENTS:
            seen.add(doc_id)
            docs.append(dict(OFFICIAL_DOCUMENTS[doc_id]))
    return tuple(docs)


def _l01_link(config: Config) -> VerificationLink:
    return VerificationLink(
        id="L01",
        title="Infovac - Swiss Vaccination Information",
        url=config.link_l01_infovac,
        publisher="Infovac (University of Geneva)",
        reason="Verify non-standard, travel, or patient-specific vaccination guidance.",
    )


def _l02_link(config: Config) -> VerificationLink:
    return VerificationLink(
        id="L02",
        title="Swissmedicinfo - Official Product Information (SmPC)",
        url=config.link_l02_swissmedicinfo,
        publisher="Swissmedic / HCI",
        reason="Verify brand-specific SmPC, excipients, contraindications, and storage rules.",
    )


def _l03_link(config: Config) -> VerificationLink:
    return VerificationLink(
        id="L03",
        title="BAG - Schweizerischer Impfplan",
        url=config.link_l03_bag_impfplan,
        publisher="BAG / EKIF",
        reason="Verify official Swiss national vaccination schedule and catch-up tables.",
    )


def _l04_link(config: Config) -> VerificationLink:
    return VerificationLink(
        id="L04",
        title="BAG - Prophylaktische Impfungen (KLV Art. 12a OKP)",
        url=config.link_l04_bag_klv,
        publisher="BAG",
        reason="Verify OKP insurance reimbursement and medical-order rules under KLV Art. 12a.",
    )


def _cantonal_office_link(config: Config, canton: str | None) -> VerificationLink:
    if canton and canton in SWISS_CANTONS:
        name, cant_url = SWISS_CANTONS[canton]
        return VerificationLink(
            id="CANTONAL_OFFICE",
            title=f"Cantonal Pharmacist Office - {name} ({canton})",
            url=cant_url or config.doc_d04_pharmasuisse,
            publisher=f"Kanton {name} / Kantonsapothekeramt",
            reason=f"Verify cantonal pharmacy vaccination authorization in {name} ({canton}).",
        )
    return VerificationLink(
        id="CANTONAL_OFFICE",
        title="Cantonal Pharmacist Office / pharmaSuisse Cantonal Overview",
        url=config.doc_d04_pharmasuisse,
        publisher="Cantonal Authorities / pharmaSuisse",
        reason="Verify cantonal pharmacy vaccination authorization for the local canton.",
    )


def _deduplicate_links(links: list[VerificationLink]) -> tuple[VerificationLink, ...]:
    seen: set[str] = set()
    unique: list[VerificationLink] = []
    for lnk in links:
        if lnk.id not in seen:
            seen.add(lnk.id)
            unique.append(lnk)
    return tuple(unique)
