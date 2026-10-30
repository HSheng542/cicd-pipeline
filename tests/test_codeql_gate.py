"""Synthetic SARIF policy tests. No vulnerable application code is executed."""

import json
from copy import deepcopy

import pytest

from scripts.codeql_gate import ReportError, evaluate_directory, evaluate_report, main


def sarif(*, severity=None, level="warning", result_severity=None):
    rule = {"id": "test/rule", "defaultConfiguration": {"level": "warning"}}
    result = {"ruleId": "test/rule", "ruleIndex": 0, "level": level,
              "message": {"text": "Synthetic finding"}}
    if severity is not None:
        rule["properties"] = {"security-severity": severity}
    if result_severity is not None:
        result["properties"] = {"security-severity": result_severity}
    return {
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "CodeQL", "rules": [rule]}},
                  "results": [result]}],
    }


def test_no_findings_passes():
    document = sarif()
    document["runs"][0]["results"] = []
    assert evaluate_report(document) == []


@pytest.mark.parametrize("score", ["7.0", 7, "8.1", "9.3", "10.0"])
def test_high_and_critical_rule_scores_block_warning_results(score):
    finding, = evaluate_report(sarif(severity=score))
    assert finding.blocked
    assert finding.security_severity == float(score)


@pytest.mark.parametrize("score", ["0", "3.1", 6.9])
def test_lower_rule_scores_do_not_block_warning_results(score):
    finding, = evaluate_report(sarif(severity=score))
    assert not finding.blocked


@pytest.mark.parametrize("level,blocked", [("error", True), ("warning", False), ("note", False)])
def test_error_level_blocks_independently_of_security_score(level, blocked):
    finding, = evaluate_report(sarif(severity="1.0", level=level))
    assert finding.blocked is blocked


@pytest.mark.parametrize("score,blocked", [("7.0", True), (8.8, True), ("6.9", False)])
def test_result_level_score_is_supported(score, blocked):
    finding, = evaluate_report(sarif(result_severity=score))
    assert finding.blocked is blocked


def test_lower_result_score_does_not_mask_high_rule_score():
    finding, = evaluate_report(sarif(severity="9.3", result_severity="2.0"))
    assert finding.blocked


def test_default_error_level_applies_when_result_omits_level():
    document = sarif()
    run = document["runs"][0]
    del run["results"][0]["level"]
    run["tool"]["driver"]["rules"][0]["defaultConfiguration"]["level"] = "error"
    finding, = evaluate_report(document)
    assert finding.blocked
    # Explicit result level overrides the SARIF rule's default level.
    run["results"][0]["level"] = "note"
    finding, = evaluate_report(document)
    assert not finding.blocked


@pytest.mark.parametrize("lookup", ["id", "index"])
def test_driver_rule_lookup(lookup):
    document = sarif(severity="8.0")
    result = document["runs"][0]["results"][0]
    del result["ruleIndex" if lookup == "id" else "ruleId"]
    finding, = evaluate_report(document)
    assert finding.rule_id == "test/rule"
    assert finding.blocked


@pytest.mark.parametrize("reference", [{"index": 0}, {"guid": "test-extension-guid"}])
@pytest.mark.parametrize("lookup", [{"id": "test/rule"}, {"index": 0}])
def test_explicit_extension_rule_lookup(reference, lookup):
    document = sarif(severity="9.3")
    run = document["runs"][0]
    rules = run["tool"]["driver"].pop("rules")
    run["tool"]["extensions"] = [{
        "name": "python-queries", "guid": "test-extension-guid", "rules": rules,
    }]
    run["results"] = [{"rule": {**lookup, "toolComponent": reference}, "level": "warning",
                       "message": {"text": "Synthetic extension finding"}}]
    finding, = evaluate_report(document)
    assert finding.blocked


def test_multiple_runs_are_all_checked():
    document = sarif(severity="2.0")
    document["runs"].append(sarif(severity="9.3")["runs"][0])
    assert [f.blocked for f in evaluate_report(document)] == [False, True]


@pytest.mark.parametrize("score", ["bad", "NaN", "inf", "-1", 11, True, None, ""])
@pytest.mark.parametrize("owner", ["rule", "result"])
def test_invalid_security_scores_are_report_errors(score, owner):
    document = sarif()
    run = document["runs"][0]
    target = run["results"][0] if owner == "result" else run["tool"]["driver"]["rules"][0]
    target["properties"] = {"security-severity": score}
    with pytest.raises(ReportError, match="Invalid security-severity"):
        evaluate_report(document)


@pytest.mark.parametrize("document", [None, [], {}, {"version": "2.1.0", "runs": []}])
def test_invalid_document_structure_is_rejected(document):
    with pytest.raises(ReportError):
        evaluate_report(document)


@pytest.mark.parametrize("tool", [None, {}, {"driver": {}}, {"driver": {"name": ""}},
                                  {"driver": {"name": "CodeQL", "rules": "invalid"}}])
def test_invalid_tool_metadata_is_rejected_even_with_no_findings(tool):
    document = sarif()
    document["runs"][0].update(tool=tool, results=[])
    with pytest.raises(ReportError):
        evaluate_report(document)


@pytest.mark.parametrize("score,blocked", [("9.3", True), ("6.9", False)])
def test_result_score_can_be_evaluated_without_rule_descriptors(score, blocked):
    document = sarif(result_severity=score)
    run = document["runs"][0]
    run["tool"]["driver"]["rules"] = []
    del run["results"][0]["ruleIndex"]
    finding, = evaluate_report(document)
    assert finding.blocked is blocked


@pytest.mark.parametrize("value", [None, "", {}])
def test_missing_or_invalid_results_are_not_treated_as_zero_findings(value):
    document = sarif()
    document["runs"][0]["results"] = value
    with pytest.raises(ReportError, match="run.results"):
        evaluate_report(document)


def test_failed_scanner_invocation_is_rejected():
    document = sarif()
    document["runs"][0]["invocations"] = [{"executionSuccessful": False}]
    with pytest.raises(ReportError, match="executionSuccessful=false"):
        evaluate_report(document)


@pytest.mark.parametrize("index", [999, -1, "0", True])
def test_broken_rule_index_is_report_error(index):
    document = sarif()
    document["runs"][0]["results"][0]["ruleIndex"] = index
    with pytest.raises(ReportError, match="rule index"):
        evaluate_report(document)


def test_conflicting_rule_identity_is_rejected():
    document = sarif()
    document["runs"][0]["results"][0]["ruleId"] = "other/rule"
    with pytest.raises(ReportError, match="conflicts"):
        evaluate_report(document)


def test_unresolved_extension_reference_is_rejected():
    document = sarif()
    document["runs"][0]["results"][0]["rule"] = {
        "id": "missing/rule", "toolComponent": {"index": 0},
    }
    with pytest.raises(ReportError, match="toolComponent.index"):
        evaluate_report(document)


@pytest.mark.parametrize("content", ["", "{broken", "null", '{"version":"2.1.0"}'])
def test_invalid_sarif_file_returns_clear_cli_error(tmp_path, capsys, content):
    (tmp_path / "python.sarif").write_text(content, encoding="utf-8")
    assert main([str(tmp_path)]) == 2
    assert "CodeQL gate error:" in capsys.readouterr().err


def test_missing_directory_returns_clear_cli_error(tmp_path, capsys):
    assert main([str(tmp_path / "missing")]) == 2
    assert "directory does not exist" in capsys.readouterr().err


def test_empty_directory_returns_clear_cli_error(tmp_path, capsys):
    assert main([str(tmp_path)]) == 2
    assert "No CodeQL SARIF reports" in capsys.readouterr().err


@pytest.mark.parametrize("score,expected", [("2.0", 0), ("9.3", 1)])
def test_cli_policy_exit_codes(tmp_path, capsys, score, expected):
    (tmp_path / "python.sarif").write_text(json.dumps(sarif(severity=score)), encoding="utf-8")
    assert main([str(tmp_path)]) == expected
    assert "CodeQL reports: 1" in capsys.readouterr().out


def test_all_files_must_be_valid_before_gate_passes(tmp_path):
    (tmp_path / "a.sarif").write_text(json.dumps(sarif(severity="1.0")), encoding="utf-8")
    (tmp_path / "z.sarif").write_text("not json", encoding="utf-8")
    with pytest.raises(ReportError, match="z.sarif"):
        evaluate_directory(tmp_path)


def test_gate_does_not_mutate_sarif():
    document = sarif(severity="9.3")
    original = deepcopy(document)
    evaluate_report(document)
    assert document == original
