# Security pipeline validation

Validated locally and against existing GitHub evidence on 2026-10-27.
Work branch: `fix/security-validation`, based on `main` commit `1d32da0`.
No fixes have been pushed or merged. GitHub runs using this fix remain pending approval.

## Root cause and fixes

[Demo run #24](https://github.com/HSheng542/cicd-pipeline/actions/runs/40436841313)
successfully extracted `security-demos/codeql/insecure.py`, but its CodeQL SARIF
contained **zero results**. The old `eval(expression)` function had no recognized
untrusted source. This was a fixture problem, not a scanner execution failure.

The gate also had a separate defect: it read only `result.level` and
`result.properties.security-severity`. CodeQL normally stores the score and
default level in a rule descriptor. Run #24's `py/code-injection` descriptor is
in `tool.extensions`, with security severity **9.3** and default level **error**.
The newly generated local finding omits `result.level`, demonstrating why rule
defaults must also be resolved. The previous gate would miss that result.

| File | Change |
| --- | --- |
| `security-demos/codeql/insecure.py` | Isolated Flask training app: an HTTP request parameter flows to `eval`. Never imported by the real app or included in its Docker build. |
| `scripts/codeql_gate.py` | Resolve driver/extension rules by SARIF references; use the explicit result level or rule default; check both rule and result severity properties. |
| `tests/test_codeql_gate.py` | Automated synthetic SARIF regression tests. No vulnerable fixture is executed. |
| `.github/workflows/reusable-security.yml` | Call the tested gate with a fixed report directory; lint the script; explicitly limit Trivy to `vuln` to avoid duplicating Gitleaks. |
| `.gitignore` | Ignore downloaded evidence, local analyzer tools, databases, and reports under `reports/`. |
| `README.md` | Include the gate script in lint and reuse instructions. |

The CodeQL blocking policy remains **effective error level OR security severity
>= 7.0**. An explicit result level overrides the rule's default level. If both
rule and result scores exist, either can meet the threshold. Missing, malformed,
or unusable SARIF produces a clear gate error. Exit codes: 0 = pass, 1 = policy
violation, 2 = report error. Other security thresholds are unchanged.

## Tests and evidence

- Ruff passed on `src`, `tests`, and `scripts`; workflow/configuration YAML parsed.
- Pytest: **73 passed** (71 gate tests and 2 application tests). Coverage includes
  clean reports, rule/result scores, extension references, the 7.0 boundary,
  lower scores, effective error levels, malformed/missing reports, and CLI exits.
- Real CodeQL CLI **2.27.3**, query pack **codeql/python-queries 1.8.13**, same
  versions as run #24: ran the 52-query `security-extended` suite with each
  existing CodeQL configuration. Clean: **0 findings, gate exit 0**. Demo:
  **1 `py/code-injection` finding**, effective error level, score **9.3**, gate
  exit **1**, at `security-demos/codeql/insecure.py:12`.
- Local CodeQL execution used Windows and Python 3.14. GitHub uses Ubuntu with
  its runner environment; the local results do not replace a new GitHub run.
- Downloaded authenticated run #24 logs and all four SARIF artifacts. CodeQL,
  Checkov, Trivy, and Gitleaks report generation/artifact uploads succeeded.
  Checkov and Trivy Code Scanning uploads also succeeded.
- [Clean manual run #13](https://github.com/HSheng542/cicd-pipeline/actions/runs/35966868503):
  all applicable jobs passed on the original baseline; Dependency Review skipped.
- [PT 01 PR run #15](https://github.com/HSheng542/cicd-pipeline/actions/runs/35976786438):
  all seven jobs passed, including Dependency Review.

Reproduce the local checks from the repository root:

```text
python -m ruff check src tests scripts
python -m pytest -q -p no:cacheprovider
python scripts/codeql_gate.py reports/validation/clean
python scripts/codeql_gate.py reports/validation/demo
```

The last command is expected to exit 1. Actual local SARIF, analyzer databases,
and downloaded run #24 logs/artifacts are retained in ignored `reports/validation/`.
The verified official CodeQL bundle is under ignored `reports/tools/`; no new
project dependencies or global analyzer installation were added.

## Remaining GitHub validation

Full clean/demo runs of the modified workflow are **not yet completed** because
publishing the branch requires the repository owner's approval. Docker is not
running locally, so a new local container build/scan was unavailable.

After approval to commit and push `fix/security-validation`:

1. Open Actions > DevSecOps CI > Run workflow. Select **fix/security-validation**.
2. Leave `demo_mode` unchecked for Scenario A. Expect every applicable scanner
   and the final Security gate to pass. Dependency Review skips on manual runs.
3. Run the same branch again with `demo_mode` checked for Scenario B. Expect
   Gitleaks, CodeQL, Checkov, Trivy, and the final gate to fail on findings. Confirm
   that CodeQL reports `py/code-injection`, score 9.3, and gate exit 1; preserve SARIF.
4. Record both run URLs, commit SHAs, and job results here. Inspect the actual
   finding output; an authentication, download, or report error does not count
   as a successful negative test. Vulnerability counts may change as databases update.

On 2026-10-27 the GitHub API reported `main.protected=false`, no rulesets, and no
classic branch protection. A failed manual run therefore **does not prove merge
blocking**. To test enforcement, the owner must first configure an active rule
for `main` that requires a PR and the actual Security gate check. Then open a
separate temporary vulnerability PR, verify GitHub blocks merging, and close it
without merging. Do not enable a global demo mode on this fix PR: the demo fixture
must remain excluded from normal application scans.

## Scanner result summary

| Control | Expected clean / demo | Actual validated behavior | Further action |
| --- | --- | --- | --- |
| Ruff and pytest | Pass / pass | Run #24 passed; local 73 tests and lint passed | New GitHub A/B runs |
| Gitleaks | Pass / finding failure | Run #24: 1 fake-token finding (`demo-fake-api-key`); redacted SARIF artifact saved | New GitHub A/B runs |
| CodeQL | Pass / qualifying finding failure | Old run #24: 0 findings; repaired local clean: 0/pass; demo: 1 finding, 9.3/error/fail | New GitHub A/B runs |
| Checkov | Pass / finding failure | Run #24: 3 intended findings: `CKV_AWS_23`, `CKV_AWS_24`, `CKV2_AWS_5`; SARIF saved/uploaded | New GitHub A/B runs |
| Trivy | Pass / fixed critical failure | Run #24: 207 SARIF results; critical gate found 24 fixed critical vulnerabilities, e.g. `CVE-2022-1664`; SARIF saved/uploaded | New GitHub A/B runs |
| Dependency Review | Pass on safe PR / skipped manually | PT 01 PR passed; run #24 skipped as designed; Dependabot updates are separate | A new PR run; no vulnerability was introduced to dependencies here |
| Final Security gate | Pass / fail | Historical clean #13 passed; demo #24 failed | New GitHub A/B runs and separately verify required-check merge enforcement |
