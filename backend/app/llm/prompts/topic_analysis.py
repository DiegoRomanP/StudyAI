"""Prompt for LLM call #1 — identify study topics from source material.

Given retrieved chunks + the learner's goal, ask the model for topics with
subtopics, a difficulty (1-5) and a relevance (0-1) toward the goal, as strict
JSON.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.pedagogy.registry import PROFILE_VISUALS

SYSTEM = (
    "Eres un tutor experto que analiza material de estudio y extrae una lista "
    "estructurada de temas. Respondes ÚNICAMENTE con JSON válido, sin texto "
    "adicional ni fences de markdown."
)

_SCHEMA = """{
  "topics": [
    {
      "name": "string",
      "subtopics": ["string", "..."],
      "difficulty": 1,
      "relevance": 0.0
    }
  ]
}"""


_ADAPTIVE_SCHEMA = """{
  "topics": [
    {
      "name": "string",
      "subtopics": ["string", "..."],
      "difficulty": 1,
      "relevance": 0.0,
      "topic_profile": "logical_deductive",
      "visual_fit": "none",
      "objectives": [
        {
          "id": "unique stable id within this topic",
          "skill": "string",
          "description": "string",
          "bloom_target": "understand"
        }
      ]
    }
  ]
}"""


def build_topic_analysis_prompt(
    chunks: list[str],
    goal: str,
    *,
    adaptive: bool = False,
    profile_hint: str | None = None,
    subject_hint: str | None = None,
    profile_bloom_levels: Mapping[str, Sequence[str]] | None = None,
) -> str:
    material = "\n\n---\n\n".join(chunks) if chunks else "(sin material)"
    schema = _ADAPTIVE_SCHEMA if adaptive else _SCHEMA
    adaptive_instructions = ""
    if adaptive:
        if profile_bloom_levels:
            bloom_guidance = "\n".join(
                f"- {profile_id}: {', '.join(levels)}"
                for profile_id, levels in profile_bloom_levels.items()
            )
        else:
            bloom_guidance = "- General: remember, understand, apply, analyze, evaluate, create"
        visual_guidance = "\n".join(
            f"- {profile_id}: {', '.join(sorted(PROFILE_VISUALS[profile_id]))}"
            for profile_id in (profile_bloom_levels or ("general",))
        )
        adaptive_instructions = (
            "\nPara cada tema, propone un topic_profile de estos IDs: "
            "logical_deductive, critical_argumentative, linguistic_interpretive, "
            "systemic_empirical, applied_practical, mixed o null. Usa mixed cuando "
            "el tema combine razonamientos y null si el material no sustenta una "
            "clasificación. Elige topic_profile según el razonamiento que exige el tema "
            "en el material: deducción matemática, análisis de fuentes y argumentos, "
            "interpretación lingüística y literaria, hipótesis y observaciones experimentales, "
            "o decisiones en casos aplicados, respectivamente. Incluye de 1 a 3 objetivos "
            "con IDs únicos dentro del tema, skill, description y bloom_target según "
            "los niveles permitidos por perfil:\n"
            f"{bloom_guidance}\n"
            "En bloom_target copia un valor exacto permitido para el perfil, sin traducirlo. "
            "Usa understand si dudas del nivel.\n"
            "Para cada tema, indica en visual_fit el visual que mejor lo explica o none. Sí: proceso "
            "(process), ciclo (cycle), partes (parts), comparación (compare), cronología (timeline) o "
            "jerarquía (hierarchy); derivación o despeje (equation_steps); efecto de un parámetro en una "
            "función (function_plot). No (usa none): definiciones, listas sin relación, opiniones o un "
            "visual que solo repetiría el texto. Valores permitidos por perfil, además de none:\n"
            f"{visual_guidance}\n"
            f"La solicitud usa profile_hint={profile_hint or 'auto'} y "
            f"subject_hint={subject_hint or 'auto'}. La aplicación resuelve los hints "
            "explícitos después de clasificar cada tema.\n"
        )
    return (
        f"META DEL ESTUDIANTE:\n{goal}\n\n"
        f"MATERIAL (fragmentos recuperados):\n{material}\n\n"
        f"Identifica entre 6 y 10 temas de estudio relevantes para la meta. "
        f"Para cada tema incluye 2-3 subtemas, una dificultad (1 fácil .. 5 difícil) "
        f"y una relevancia (0..1) respecto a la meta. "
        f"Nombres de tema de 6 palabras como máximo y subtemas de 8 palabras como máximo, sin descripciones.\n\n"
        f"{adaptive_instructions}"
        f"Devuelve exactamente este esquema JSON:\n{schema}"
    )
