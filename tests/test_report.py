from app.services.reporting.report import build_dpdp_gap_analysis, build_report
from app.models.domain import ComplianceResult, Control


def _result(control_id, verdict, confidence=0.8, theme="Organizational"):
    return ComplianceResult(
        control_id=control_id,
        control_name=control_id,
        theme=theme,
        framework="ISO27001",
        verdict=verdict,
        confidence=confidence,
        quoted_evidence="some quote" if verdict != "Missing" else None,
        reasoning="because",
    )


def test_build_report_empty_results():
    assert build_report([]) == {"error": "No results to report on."}


def test_build_report_compliance_score_weighting():
    results = [
        _result("A.1", "Met"),
        _result("A.2", "Partially Met"),
        _result("A.3", "Missing"),
        _result("A.4", "Missing"),
    ]
    report = build_report(results)
    # (1.0 + 0.5 + 0 + 0) / 4 * 100 = 37.5
    assert report["compliance_score_percent"] == 37.5
    assert report["verdict_breakdown"] == {"Met": 1, "Partially Met": 1, "Missing": 2}


def test_build_report_flags_low_confidence_non_missing():
    results = [
        _result("A.1", "Met", confidence=0.9),
        _result("A.2", "Met", confidence=0.4),
        _result("A.3", "Missing", confidence=0.0),
    ]
    report = build_report(results)
    flagged_ids = {r["control_id"] for r in report["flagged_for_human_review"]}
    assert flagged_ids == {"A.2"}


def test_build_report_gaps_sorted_by_confidence():
    results = [
        _result("A.1", "Missing", confidence=0.5),
        _result("A.2", "Missing", confidence=0.1),
    ]
    report = build_report(results)
    assert [g["control_id"] for g in report["top_gaps"]] == ["A.2", "A.1"]


def test_dpdp_gap_analysis_excludes_overlapping_controls():
    dpdp_controls = [
        Control(id="DPDP-1", name="1", description="desc", overlap="unique"),
        Control(id="DPDP-2", name="2", description="desc", overlap="overlaps"),
        Control(id="DPDP-3", name="3", description="desc", overlap="partial"),
    ]
    results = [
        _result("DPDP-1", "Missing"),
        _result("DPDP-2", "Missing"),
        _result("DPDP-3", "Met"),
    ]
    analysis = build_dpdp_gap_analysis(results, dpdp_controls)
    # DPDP-2 is fully "overlaps" with ISO, so it's excluded from the DPDP-specific count
    assert analysis["dpdp_specific_requirements_total"] == 2
    assert analysis["covered_by_this_document"] == 1
    gap_ids = {g["control_id"] for g in analysis["gaps_not_covered_by_iso_alone"]}
    assert gap_ids == {"DPDP-1"}
