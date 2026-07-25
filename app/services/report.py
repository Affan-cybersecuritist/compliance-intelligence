"""
Takes the raw list of per-control results and turns it into a summary
report: overall compliance %, breakdown by theme, and a prioritized
list of the biggest gaps.
"""

from collections import defaultdict


def build_report(results: list[dict]) -> dict:
    total = len(results)
    if total == 0:
        return {"error": "No results to report on."}

    verdict_counts = defaultdict(int)
    theme_stats = defaultdict(lambda: {"Met": 0, "Partially Met": 0, "Missing": 0, "total": 0})

    for r in results:
        verdict_counts[r["verdict"]] += 1
        theme_stats[r["theme"]][r["verdict"]] += 1
        theme_stats[r["theme"]]["total"] += 1

    # Weighted compliance score: Met = 1.0, Partially Met = 0.5, Missing = 0.0
    score_map = {"Met": 1.0, "Partially Met": 0.5, "Missing": 0.0}
    weighted_score = sum(score_map.get(r["verdict"], 0.0) for r in results) / total * 100

    # Biggest gaps: Missing controls, sorted so low-confidence (i.e. clearly absent) show first
    gaps = [r for r in results if r["verdict"] == "Missing"]
    gaps_sorted = sorted(gaps, key=lambda r: r["confidence"])

    # Low-confidence "Met"/"Partial" verdicts (< 50% confidence) are worth a human double-checking
    needs_review = [r for r in results if r["verdict"] != "Missing" and r["confidence"] < 0.5]

    return {
        "total_controls": total,
        "compliance_score_percent": round(weighted_score, 1),
        "verdict_breakdown": dict(verdict_counts),
        "theme_breakdown": {theme: dict(stats) for theme, stats in theme_stats.items()},
        "top_gaps": [
            {
                "control_id": g["control_id"],
                "control_name": g["control_name"],
                "reasoning": g["reasoning"],
            }
            for g in gaps_sorted
        ],
        "flagged_for_human_review": [
            {
                "control_id": r["control_id"],
                "control_name": r["control_name"],
                "verdict": r["verdict"],
                "confidence": r["confidence"],
                "reasoning": r["reasoning"],
            }
            for r in needs_review
        ],
        "full_results": results,
    }


def build_dpdp_gap_analysis(dpdp_results: list[dict], dpdp_controls: list[dict]) -> dict:
    """
    Cross-references DPDP evaluation results against which DPDP controls have
    no real ISO 27001 equivalent (tagged "unique" or "partial" in
    dpdp_controls.json), to highlight what an ISO-27001-only compliance
    program would miss for this specific document.
    """
    overlap_by_id = {c["id"]: c.get("overlap", "unique") for c in dpdp_controls}

    dpdp_specific = [r for r in dpdp_results if overlap_by_id.get(r["control_id"]) in ("unique", "partial")]
    gaps = [r for r in dpdp_specific if r["verdict"] in ("Missing", "Partially Met")]
    covered = [r for r in dpdp_specific if r["verdict"] == "Met"]

    return {
        "dpdp_specific_requirements_total": len(dpdp_specific),
        "covered_by_this_document": len(covered),
        "gaps_not_covered_by_iso_alone": [
            {
                "control_id": r["control_id"],
                "control_name": r["control_name"],
                "verdict": r["verdict"],
                "reasoning": r["reasoning"],
            }
            for r in gaps
        ],
    }
