from collections import defaultdict
from app.models.domain import ComplianceResult, Control

def build_report(results: list[ComplianceResult]) -> dict:
    total = len(results)
    if total == 0:
        return {"error": "No results to report on."}

    verdict_counts = defaultdict(int)
    theme_stats = defaultdict(lambda: {"Met": 0, "Partially Met": 0, "Missing": 0, "total": 0})

    for r in results:
        verdict_counts[r.verdict] += 1
        theme_stats[r.theme][r.verdict] += 1
        theme_stats[r.theme]["total"] += 1

    score_map = {"Met": 1.0, "Partially Met": 0.5, "Missing": 0.0}
    weighted_score = sum(score_map.get(r.verdict, 0.0) for r in results) / total * 100

    gaps = [r for r in results if r.verdict == "Missing"]
    gaps_sorted = sorted(gaps, key=lambda r: r.confidence)

    needs_review = [r for r in results if r.verdict != "Missing" and r.confidence < 0.5]

    return {
        "total_controls": total,
        "compliance_score_percent": round(weighted_score, 1),
        "verdict_breakdown": dict(verdict_counts),
        "theme_breakdown": {theme: dict(stats) for theme, stats in theme_stats.items()},
        "top_gaps": [
            {
                "control_id": g.control_id,
                "control_name": g.control_name,
                "reasoning": g.reasoning,
            }
            for g in gaps_sorted
        ],
        "flagged_for_human_review": [
            {
                "control_id": r.control_id,
                "control_name": r.control_name,
                "verdict": r.verdict,
                "confidence": r.confidence,
                "reasoning": r.reasoning,
            }
            for r in needs_review
        ],
        "full_results": [r.to_dict() for r in results],
    }

def build_dpdp_gap_analysis(dpdp_results: list[ComplianceResult], dpdp_controls: list[Control]) -> dict:
    overlap_by_id = {c.id: c.overlap or "unique" for c in dpdp_controls}

    dpdp_specific = [r for r in dpdp_results if overlap_by_id.get(r.control_id) in ("unique", "partial")]
    gaps = [r for r in dpdp_specific if r.verdict in ("Missing", "Partially Met")]
    covered = [r for r in dpdp_specific if r.verdict == "Met"]

    return {
        "dpdp_specific_requirements_total": len(dpdp_specific),
        "covered_by_this_document": len(covered),
        "gaps_not_covered_by_iso_alone": [
            {
                "control_id": r.control_id,
                "control_name": r.control_name,
                "verdict": r.verdict,
                "reasoning": r.reasoning,
            }
            for r in gaps
        ],
    }
