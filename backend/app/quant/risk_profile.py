"""Perfil de tolerancia al riesgo a partir del cuestionario (contenido en content/risk_questionnaire.yaml)."""
from __future__ import annotations

from dataclasses import dataclass

PROFILES = ["conservador", "moderado_conservador", "moderado", "arriesgado"]
PROFILE_LABELS = {
    "conservador": "Conservador",
    "moderado_conservador": "Moderado-conservador",
    "moderado": "Moderado",
    "arriesgado": "Arriesgado",
}
DEFAULT_PROFILE = "moderado_conservador"


def rank(profile: str) -> int:
    return PROFILES.index(profile)


def most_conservative(*profiles: str | None) -> str:
    valid = [p for p in profiles if p in PROFILES]
    if not valid:
        return DEFAULT_PROFILE
    return min(valid, key=rank)


@dataclass(frozen=True)
class QuestionnaireResult:
    score: int
    max_score: int
    profile: str
    capped_by: list[str]


def score_questionnaire(questionnaire: dict, answers: dict[str, str]) -> QuestionnaireResult:
    """Suma los puntos de cada respuesta y aplica los topes ("cap") de respuestas de alerta.

    `questionnaire` tiene la forma de risk_questionnaire.yaml; `answers` es {id_pregunta: id_opcion}.
    Todas las preguntas deben estar respondidas.
    """
    questions = questionnaire["questions"]
    score = 0
    max_score = 0
    caps: list[str] = []
    cap_profile: str | None = None
    for q in questions:
        qid = q["id"]
        if qid not in answers:
            raise ValueError(f"Falta la respuesta a la pregunta '{qid}'")
        options = {o["id"]: o for o in q["options"]}
        chosen = options.get(answers[qid])
        if chosen is None:
            raise ValueError(f"Opción inválida en la pregunta '{qid}'")
        score += int(chosen["points"])
        max_score += max(int(o["points"]) for o in q["options"])
        if chosen.get("cap"):
            caps.append(qid)
            cap_profile = most_conservative(cap_profile, chosen["cap"]) if cap_profile else chosen["cap"]
    extra = set(answers) - {q["id"] for q in questions}
    if extra:
        raise ValueError("Hay respuestas a preguntas que no existen")

    profile = PROFILES[0]
    for band in questionnaire["bands"]:  # ordenadas de menor a mayor
        if score >= int(band["min_score"]):
            profile = band["profile"]
    if cap_profile:
        profile = most_conservative(profile, cap_profile)
    return QuestionnaireResult(score=score, max_score=max_score, profile=profile, capped_by=caps)
