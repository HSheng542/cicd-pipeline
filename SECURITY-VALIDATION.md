# Security pipeline validation
## Security gate and branch protection validation — December 2026

### Current status

- Validation date: 2026-12-17
- Implementation branch: `lab/security-gate-week1`
- Repository visibility: Public
- Code Scanning: Operational
- Centralized security gate: Implemented and validated
- Main branch protection: Active

### GitHub Actions validation

| Test scenario | Run | Expected | Actual |
|---|---|---|---|
| Clean manual execution after visibility correction | [Run #39](https://github.com/HSheng542/cicd-pipeline/actions/runs/47782111275) | Pass | Pass |
| Clean execution with improved security gate | [Run #43](https://github.com/HSheng542/cicd-pipeline/actions/runs/48515609545) | Pass | Pass |
| Intentional security violations | [Run #44](https://github.com/HSheng542/cicd-pipeline/actions/runs/48516169125) | Fail | Fail |
| Clean pull request | [Run #45](https://github.com/HSheng542/cicd-pipeline/actions/runs/49756505437) | Pass | Pass |
| Intentional unit test failure | [Run #46](https://github.com/HSheng542/cicd-pipeline/actions/runs/49971558181) | Fail | Fail |

### Centralized security gate

Mandatory controls:
- Lint and unit tests
- Gitleaks
- CodeQL
- Checkov
- Trivy

Conditional control:
- Dependency Review is mandatory for pull requests.
- Dependency Review may be skipped during non-PR executions.

The final security gate uses `if: always()` to evaluate upstream job results even when a prerequisite fails. Mandatory controls must report success. Failed, cancelled or unexpectedly skipped mandatory controls cause the gate to fail.

### Local security gate validation

| Scenario | Expected exit code | Actual exit code |
|---|---|---|
| Mandatory CodeQL job skipped | 1 | 1 |
| Mandatory Gitleaks job cancelled | 1 | 1 |
| Dependency Review skipped during PR | 1 | 1 |
| All PR controls successful | 0 | 0 |

### Repository branch protection

Ruleset: `protect-main`

| Policy | Configuration |
|---|---|
| Enforcement | Active |
| Protected branch | `main` |
| Pull request required | Enabled |
| Required Security gate | Enabled |
| Require up-to-date branches | Enabled |
| Force pushes | Blocked |
| Branch deletions | Restricted |
| Bypass actors | None |
| Required approvals | 0 — solo project |

### Merge enforcement evidence

| Test | Evidence | Result |
|---|---|---|
| Clean PR | [PR #26](https://github.com/HSheng542/cicd-pipeline/pull/26) | Merge permitted |
| Failed PR | [PR #27](https://github.com/HSheng542/cicd-pipeline/pull/27) | Merge blocked |
| Direct push to main | GitHub error GH013 | Push rejected |

The negative PR intentionally modified a unit test assertion without introducing a real application vulnerability. The Quality job failed, the final Security gate returned exit code 1, and GitHub blocked merging. The test PR was closed without merging.

### Remaining hardening opportunities

- Protect security workflow and scanner policy changes.
- Automate regression testing of the actual security gate implementation.
- Validate scanner-specific failures through pull request enforcement.
- Introduce independent approval requirements when additional collaborators are available.

## Historical investigation — October 2026

The following sections retain the original investigation and evidence for historical reference. Repository visibility, Code Scanning availability and branch protection blockers described below have since been addressed.

Latest investigation: 2026-10-30. Work branch: `fix/clean-demo-isolation`, based on
`main` commit `dbf366a82b56bb2ecd388ba2eb8a87de4fa496b8`. The previous CodeQL fix is
now on main. This investigation's changes remain local; nothing has been pushed or merged.

## Latest main runs and current blocker

Both runs used the exact main SHA above and the `workflow_dispatch` event:

- [Run #26, clean](https://github.com/HSheng542/cicd-pipeline/actions/runs/40997322542),
  2026-10-30 11:25:45 MYT: `demo_mode=false`, confirmed by `.gitleaks.toml`,
  `codeql-config.yml`, the baseline image build, and the baseline Terraform step.
- [Run #27, demo](https://github.com/HSheng542/cicd-pipeline/actions/runs/40998007725),
  2026-10-30 11:33:03 MYT: `demo_mode=true`, confirmed by `.gitleaks-demo.toml`,
  `codeql-demo-config.yml`, the insecure image build, and the demo Terraform step.

The REST run metadata does not expose dispatch inputs directly; the mode values
above are verified from the existing boolean input expressions and executed steps.
Logs and all four SARIF artifacts were downloaded for both runs.
On 2026-10-30, automated checks against both actual artifact sets verified the
selected modes, SHA equality, finding counts, CodeQL gate exits 0/1, clean source
isolation, token permissions, and successful artifact preservation. The existing
73 tests and Ruff passed again. Local raw evidence and the machine-readable
comparison are ignored under `reports/mode-investigation/`.

| Job | Clean #26 | Demo #27 |
| --- | --- | --- |
| Ruff and pytest | Passed | Passed |
| Gitleaks | Passed: 0 findings | Intended failure: 1 fake-token finding |
| CodeQL | Gate passed: 0 findings; Analyze step failed uploading SARIF | Gate correctly failed: `py/code-injection`, error, 9.3; SARIF upload also failed |
| Checkov | Scanner passed 20 checks, 0 failures; baseline SARIF upload failed | Scanner failed on 3 intentional violations; demo SARIF upload also failed |
| Trivy | Vulnerability gate passed; SARIF upload failed | Gate failed on 24 fixed critical vulnerabilities; SARIF upload also failed |
| Dependency Review | Skipped: manual run | Skipped: manual run |
| Final Security gate | Failed because required jobs failed | Failed because required jobs failed |

The shared configuration error in CodeQL, Checkov, and Trivy is:

```text
Code scanning is not enabled for this repository. Please enable code scanning in the repository settings.
```

Authenticated repository metadata reports **private** visibility, and the Code
Scanning API returns HTTP **403**. Both run logs confirm `SecurityEvents: write`:
this is feature availability, not an omitted token permission. The existing
workflow intentionally treats failed report uploads as failed jobs.

Required correction: restore eligible Code Scanning access. For this personal
learning repository, public visibility supports Code Scanning. Keeping it private
requires an eligible organization with GitHub Code Security enabled; GitHub Pro
alone does not provide private Code Scanning. See
[GitHub's private-repository troubleshooting](https://docs.github.com/en/code-security/reference/code-scanning/troubleshoot-analysis-errors/private-repository-enablement).
Changing visibility exposes repository content/history and Actions logs, so that
decision remains with the owner. No visibility, licensing, permission, suppression,
scanner, or threshold setting was changed. SARIF upload failures remain blocking.

No demo leakage was found in clean mode: CodeQL extracted only the two files in
`src/demo_app`; Gitleaks used the baseline's training-path allowlist; Checkov
scanned only `terraform`; the baseline Docker build copies only the app and its
manifest and excludes `security-demos`. Clean Trivy's six findings are genuine
baseline **pip 25.0.1** vulnerabilities (5 medium, 1 low), not training fixtures.
They remain reported and correctly do not trip the fixed-critical-only gate.

The original CodeQL fix is now validated in actual GitHub execution: clean SARIF
has zero results; demo SARIF has one qualifying result and its gate exits 1.
Code Scanning uploads and a fully green clean workflow remain **unvalidated after
correction**, because repository feature availability has not been restored.
Only this validation record and the README prerequisites required updates on
the investigation branch; the scanner configurations already select the correct
targets and thresholds. No scanner code change is needed for these failures.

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

1. Owner chooses public visibility or eligible private Code Security access.
   Keep the existing advanced CodeQL workflow; do not add a duplicate default setup.
2. Rerun DevSecOps CI on main with `demo_mode=false`. Require every applicable
   job and all three Code Scanning uploads to pass, including the final gate.
3. Run the same main SHA with `demo_mode=true`. Require the four scanners to
   detect intentional qualifying findings, preserve reports, and fail the final
   gate. SARIF uploads themselves must now succeed. Record the new run URLs and SHAs.
4. Separately test a PR: Dependency Review skips on manual runs, and its private
   repository support also requires Code Security. A manual failure alone cannot
   demonstrate that a PR is blocked from merging.

On 2026-10-30, `main.protected=false`; querying rulesets returns HTTP 403 with
"Upgrade to GitHub Pro or make this repository public to enable this feature."
Once available, the owner must configure an active main rule requiring a PR and
the actual Security gate check before attempting a merge-blocking pilot.
Repository settings and licensing cannot be repaired by a code-only branch change.

## Scanner result summary

| Control | Expected clean / demo | Actual validated behavior | Further action |
| --- | --- | --- | --- |
| Ruff and pytest | Pass / pass | #26 and #27 passed; local 73 tests passed | None identified |
| Gitleaks | Pass / finding failure | #26: 0; #27: 1 fake token, redacted SARIF saved | None identified |
| CodeQL | Pass / qualifying finding failure | #26: 0/pass at severity gate; #27: 1 finding, 9.3/error/fail; both upload failures | Restore Code Scanning access, rerun |
| Checkov | Pass / finding failure | #26: 20 passed/0 failed; #27: `CKV_AWS_23`, `CKV_AWS_24`, `CKV2_AWS_5`; both uploads failed, artifacts saved | Restore Code Scanning access, rerun |
| Trivy | Pass / fixed critical failure | #26: 5 medium/1 low, gate passed; #27: 24 fixed critical, gate failed; both uploads failed, artifacts saved | Restore Code Scanning access, rerun; retain lower-severity baseline findings |
| Dependency Review | Pass on safe PR / skipped manually | #26 and #27 skipped correctly; previous public PT 01 PR passed | Verify PR once feature access is available |
| Final Security gate | Pass / fail | #26 and #27 failed; currently appropriate because required report uploads failed | Restore feature access and verify new runs; separately test main's required checks |
