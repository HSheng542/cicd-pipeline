"""Enforce error level OR security-severity >= 7.0 on CodeQL SARIF reports.

Exit codes: 0 = policy passed, 1 = qualifying findings, 2 = unusable report.
Uses only the Python standard library. Never executes scanned source code.
"""

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ReportError(ValueError):
    """A report cannot be evaluated safely."""


def _object(value: Any, label: str) -> dict:
    if not isinstance(value, dict):
        raise ReportError(f"{label} must be an object")
    return value


def _array(value: Any, label: str) -> list:
    if not isinstance(value, list):
        raise ReportError(f"{label} must be an array")
    return value


def _indexed(items: list, index: Any, label: str) -> dict:
    if type(index) is not int or not 0 <= index < len(items):
        raise ReportError(f"{label} is out of range or not an integer: {index!r}")
    return _object(items[index], label)


def _rule(tool: dict, result: dict) -> dict:
    """Resolve a driver rule or an explicitly referenced extension rule."""
    reference = _object(result.get("rule", {}), "result.rule")
    component_ref = _object(reference.get("toolComponent", {}), "rule.toolComponent")
    driver = _object(tool.get("driver"), "tool.driver")
    components = [driver, *_array(tool.get("extensions", []), "tool.extensions")]
    component = driver
    if "index" in component_ref:
        component = _indexed(components[1:], component_ref["index"], "toolComponent.index")
    elif "guid" in component_ref:
        matches = [c for c in components if c.get("guid") == component_ref["guid"]]
        if len(matches) != 1:
            raise ReportError("toolComponent.guid does not identify exactly one component")
        component = matches[0]
    for key in ("name", "guid"):
        if key in component_ref and component_ref[key] != component.get(key):
            raise ReportError(f"toolComponent.{key} conflicts with the referenced component")

    rules = _array(component.get("rules", []), "component.rules")
    rule_id = reference.get("id", result.get("ruleId"))
    if rule_id is not None and (not isinstance(rule_id, str) or not rule_id):
        raise ReportError("Rule id must be a nonempty string")
    rule_index = reference.get("index", result.get("ruleIndex"))
    if rule_index is not None:
        rule = _indexed(rules, rule_index, "rule index")
    else:
        matches = [
            _object(rule, "rule") for rule in rules
            if (rule_id is not None and rule.get("id") == rule_id)
            or ("guid" in reference and rule.get("guid") == reference["guid"])
        ]
        if len(matches) > 1:
            raise ReportError(f"Ambiguous rule reference: {rule_id!r}")
        # A SARIF producer can omit descriptors. Result metadata still applies.
        rule = matches[0] if matches else {}
    for key, value in (("id", rule_id), ("guid", reference.get("guid"))):
        if rule and value is not None and rule.get(key) != value:
            raise ReportError(f"Rule {key} conflicts with the referenced descriptor")
    if "ruleId" in result and "id" in reference and result["ruleId"] != reference["id"]:
        raise ReportError("result.ruleId conflicts with result.rule.id")
    if "ruleIndex" in result and "index" in reference:
        if result["ruleIndex"] != reference["index"]:
            raise ReportError("result.ruleIndex conflicts with result.rule.index")
    if reference and not rule:
        raise ReportError(f"Unresolved rule reference: {reference!r}")
    return rule


def _severity(owner: dict, label: str) -> float | None:
    properties = _object(owner.get("properties", {}), f"{label}.properties")
    if "security-severity" not in properties:
        return None
    raw = properties["security-severity"]
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ReportError(f"Invalid security-severity in {label}: {raw!r}") from exc
    if isinstance(raw, bool) or not math.isfinite(value) or not 0 <= value <= 10:
        raise ReportError(f"Invalid security-severity in {label}: {raw!r}")
    return value


@dataclass(frozen=True)
class Finding:
    rule_id: str
    level: str
    security_severity: float | None

    @property
    def blocked(self) -> bool:
        return self.level == "error" or (
            self.security_severity is not None and self.security_severity >= 7.0
        )


def evaluate_report(document: Any) -> list[Finding]:
    """Read policy fields, including SARIF rule defaults and extension references."""
    document = _object(document, "SARIF document")
    if document.get("version") != "2.1.0":
        raise ReportError("Expected SARIF version 2.1.0")
    runs = _array(document.get("runs"), "runs")
    if not runs:
        raise ReportError("SARIF contains no analysis runs")
    findings = []
    for run in runs:
        run = _object(run, "run")
        tool = _object(run.get("tool"), "run.tool")
        driver = _object(tool.get("driver"), "tool.driver")
        for component in [driver, *_array(tool.get("extensions", []), "tool.extensions")]:
            component = _object(component, "tool component")
            if not isinstance(component.get("name"), str) or not component["name"]:
                raise ReportError("Tool component must have a nonempty name")
            for rule in _array(component.get("rules", []), "component.rules"):
                _object(rule, "rule")
        for invocation in _array(run.get("invocations", []), "run.invocations"):
            invocation = _object(invocation, "invocation")
            if invocation.get("executionSuccessful") is False:
                raise ReportError("Scanner reported executionSuccessful=false")
        # CodeQL emits results=[] for a completed analysis with zero findings.
        for result in _array(run.get("results"), "run.results"):
            result = _object(result, "result")
            rule = _rule(tool, result)
            default = _object(rule.get("defaultConfiguration", {}), "rule.defaultConfiguration")
            level = result.get("level", default.get("level", "warning"))
            if level not in ("none", "note", "warning", "error"):
                raise ReportError(f"Invalid result level: {level!r}")
            scores = [
                score for score in (_severity(rule, "rule"), _severity(result, "result"))
                if score is not None
            ]
            if not rule and not scores and level != "error":
                raise ReportError("Result has no resolvable rule or security severity")
            findings.append(Finding(
                rule_id=result.get("ruleId", rule.get("id", "unknown-rule")),
                level=level,
                security_severity=max(scores) if scores else None,
            ))
    return findings


def evaluate_directory(directory: Path) -> tuple[int, list[Finding]]:
    if not directory.is_dir():
        raise ReportError(f"SARIF directory does not exist: {directory}")
    reports = sorted(directory.rglob("*.sarif"))
    if not reports:
        raise ReportError(f"No CodeQL SARIF reports found in {directory}")
    findings = []
    for report in reports:
        try:
            document = json.loads(report.read_text(encoding="utf-8-sig"))
            findings.extend(evaluate_report(document))
        except (OSError, UnicodeError, ValueError, TypeError, AttributeError) as exc:
            raise ReportError(f"Cannot evaluate {report}: {exc}") from exc
    return len(reports), findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sarif_directory", type=Path)
    args = parser.parse_args(argv)
    try:
        count, findings = evaluate_directory(args.sarif_directory)
    except ReportError as exc:
        print(f"CodeQL gate error: {exc}", file=sys.stderr)
        return 2
    blocked = [finding for finding in findings if finding.blocked]
    print(f"CodeQL reports: {count}; findings: {len(findings)}; blocked findings: {len(blocked)}")
    for finding in blocked:
        print(f"BLOCK: {finding.rule_id}; level={finding.level}; "
              f"security-severity={finding.security_severity}")
    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
