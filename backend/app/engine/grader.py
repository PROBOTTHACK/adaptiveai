"""Pure grading: PASS = overall >= 0.7 AND no concept < 0.5 (SPEC section 3)."""
from dataclasses import dataclass, field

from app import config


@dataclass
class GradeResult:
    overall: float
    concept_scores: dict[str, float]
    passed: bool
    per_question: list[dict] = field(default_factory=list)


def grade(questions: list[dict], responses: dict[str, int]) -> GradeResult:
    """Grade full questions (with correct_index) against {question_id: chosen_index}. Missing answer = wrong."""
    asked: dict[str, int] = {}
    correct: dict[str, int] = {}
    per_question = []
    for q in questions:
        cid = q["concept_id"]
        chosen = responses.get(q["id"])
        ok = chosen == q["correct_index"]
        asked[cid] = asked.get(cid, 0) + 1
        correct[cid] = correct.get(cid, 0) + int(ok)
        per_question.append({
            "question_id": q["id"], "concept_id": cid, "chosen": chosen,
            "correct_index": q["correct_index"], "correct": ok, "explanation": q["explanation"],
        })
    scores = {cid: correct[cid] / asked[cid] for cid in asked}
    overall = sum(correct.values()) / len(questions) if questions else 0.0
    passed = overall >= config.PASS_OVERALL and all(s >= config.MIN_CONCEPT_SCORE for s in scores.values())
    return GradeResult(overall, scores, passed, per_question)
