"""Information-gain priority ranker for outcome-changing clinical, cantonal, and KLV gates."""

from __future__ import annotations

from domain.models import ExtractedDose, FollowUpQuestion

_PROMPTS: dict[str, dict[str, str]] = {
    "age": {
        "EN": "What is the patient's exact age or date of birth (16+, 25-64, 65+, 75+ gate)?",
        "ES": "¿Cuál es la edad exacta o fecha de nacimiento del paciente (umbral 16+, 65+, 75+)?",
        "DE": "Wie alt ist die Person genau bzw. was ist das Geburtsdatum (Grenze 16+, 65+, 75+)?",
        "FR": "Quel est l'âge exact ou la date de naissance de la personne (seuil 16+, 65+, 75+) ?",
        "IT": "Qual è l'età esatta o la data di nascita della persona (soglia 16+, 65+, 75+)?",
    },
    "canton": {
        "EN": "In which Swiss canton is this pharmacy located (cantonal T01 authorization)?",
        "ES": "¿En qué cantón suizo se encuentra esta farmacia (autorización cantonal T01)?",
        "DE": "In welchem Schweizer Kanton befindet sich die Apotheke (kantonale Freigabe T01)?",
        "FR": "Dans quel canton suisse se trouve la pharmacie (autorisation cantonale T01) ?",
        "IT": "In quale cantone svizzero si trova la farmacia (autorizzazione cantonale T01)?",
    },
    "red_flags": {
        "EN": "Are pregnancy, immunodeficiency, or post-exposure circumstances present (KLV Art. 12a medical order gate)?",
        "ES": "¿Existe embarazo, inmunodeficiencia o situación post-exposición (orden médica KLV Art. 12a)?",
        "DE": "Liegen Schwangerschaft, Immunschwäche oder Postexpositionsprophylaxe vor (ärztliche Verordnung KLV Art. 12a)?",
        "FR": "Y a-t-il grossesse, immunodéficience ou post-exposition (prescription médicale OPAS art. 12a) ?",
        "IT": "Sono presenti gravidanza, immunodeficienza o post-esposizione (prescrizione medica OPre art. 12a)?",
    },
    "last_dose_date": {
        "EN": "Is a documented vaccination record available with the date of the last dose?",
        "ES": "¿Dispone de cartilla de vacunación documentada con la fecha de la última dosis?",
        "DE": "Liegt ein Impfausweis mit dem Datum der letzten dokumentierten Dosis vor?",
        "FR": "Un carnet de vaccination avec la date de la dernière dose est-il disponible ?",
        "IT": "È disponibile un libretto vaccinale con la data dell'ultima dose documentata?",
    },
    "dt_primary_series": {
        "EN": "Has the patient completed at least 3 primary diphtheria-tetanus doses?",
        "ES": "¿Ha completado el paciente al menos 3 dosis primarias de difteria-tétanos?",
        "DE": "Sind mindestens 3 Dosen der Diphtherie-Tetanus-Grundimmunisierung dokumentiert?",
        "FR": "Au moins 3 doses de primo-vaccination diphtérie-tétanos sont-elles documentées ?",
        "IT": "Sono documentate almeno 3 dosi della vaccinazione di base difterite-tetano?",
    },
    "dose_sequence": {
        "EN": "Is this the first dose of the series or a follow-up/booster dose?",
        "ES": "¿Se trata de la primera dosis de la serie o de una dosis de seguimiento/refuerzo?",
        "DE": "Handelt es sich um die erste Dosis der Serie oder um eine Folgedosis/Auffrischung?",
        "FR": "S'agit-il de la première dose ou d'une dose de suite / rappel ?",
        "IT": "Si tratta della prima dose del ciclo o di una dose successiva / richiamo?",
    },
    "booklet_relay": {
        "EN": "Please confirm the handwritten booklet entry date/vaccine hypothesis before evaluation.",
        "ES": "Confirme por favor la fecha/vacuna manuscrita en la cartilla antes de evaluar.",
        "DE": "Bitte bestätigen Sie das handschriftliche Datum bzw. den Impfstoff im Impfausweis (Booklet Relay).",
        "FR": "Veuillez confirmer la date/le vaccin manuscrit du carnet avant l'évaluation (Booklet Relay).",
        "IT": "Confermare la data/il vaccino manoscritto nel libretto prima della valutazione (Booklet Relay).",
    },
}


def rank_follow_up_questions(
    language: str,
    age: int | None,
    canton: str | None,
    red_flags_supplied: bool,
    vaccines: tuple[str, ...],
    doses: list[ExtractedDose],
    relay_confidence: float,
) -> tuple[FollowUpQuestion, ...]:
    """Compute and rank outcome-changing follow-up questions by Information Gain (bits)."""
    candidates: list[tuple[float, str, str, str]] = []
    if age is None:
        ig = 0.96 if ("zoster" in vaccines or "rsv" in vaccines or canton == "NE") else 0.94
        candidates.append((ig, "q_age", "age", "clinical_d01_d05"))
    if canton is None:
        candidates.append((0.91, "q_canton", "canton", "cantonal_t01"))
    if not red_flags_supplied:
        candidates.append((0.86, "q_red_flags", "red_flags", "klv_art12a_d02"))
    if _needs_booklet_relay(doses, relay_confidence):
        candidates.append((0.89, "q_booklet_relay", "extracted_doses", "booklet_relay"))
    if not doses and vaccines:
        candidates.append((0.79, "q_last_dose", "last_dose_date", "klv_art12a_d02"))
    if "dtpa" in vaccines and len([d for d in doses if "dt" in d.vaccine.lower() or "boostrix" in d.vaccine.lower()]) < 3:
        candidates.append((0.76, "q_dt_primary", "dt_primary_series", "klv_art12a_d02"))
    if canton == "VD" and ("zoster" in vaccines or "dtpa" in vaccines):
        candidates.append((0.74, "q_dose_sequence", "dose_sequence", "cantonal_t01"))
    return _finalize_ranked_questions(candidates, language)


def _needs_booklet_relay(doses: list[ExtractedDose], relay_confidence: float) -> bool:
    for dose in doses:
        if dose.ambiguous or len(dose.hypotheses) >= 2 or dose.confidence < relay_confidence:
            return True
    return False


def _finalize_ranked_questions(
    candidates: list[tuple[float, str, str, str]], language: str
) -> tuple[FollowUpQuestion, ...]:
    candidates.sort(key=lambda item: item[0], reverse=True)
    ranked: list[FollowUpQuestion] = []
    for rank, (ig_bits, q_id, field_key, axis) in enumerate(candidates, start=1):
        prompt_key = "booklet_relay" if field_key == "extracted_doses" else field_key
        text = _PROMPTS[prompt_key].get(language, _PROMPTS[prompt_key]["EN"])
        ranked.append(
            FollowUpQuestion(
                id=q_id,
                field=field_key,
                question=text,
                information_gain_bits=ig_bits,
                outcome_axis=axis,
                priority_rank=rank,
            )
        )
    return tuple(ranked)
