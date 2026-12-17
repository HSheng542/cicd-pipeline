# DevSecOps CI Security Pipeline

A production-inspired DevSecOps pipeline demonstrating automated security scanning, centralized security policy enforcement, reusable CI workflows, and protected branch governance for a containerized Python application.

This project is part of an ongoing Secure Cloud-Native DevSecOps Platform portfolio.

## Pipeline architecture

```mermaid
flowchart TD
    A[Developer commit] --> B[Pull request]
    A --> C[Direct push to main]
    C --> D[Rejected by branch ruleset]

    B --> E[Quality]
    B --> F[Gitleaks]
    B --> G[CodeQL SAST]
    B --> H[Checkov IaC]
    B --> I[Build and Trivy]
    B --> J[Dependency Review]

    E --> K[Final Security Gate]
    F --> K
    G --> K
    H --> K
    I --> K
    J --> K

    K --> L{All required controls passed?}
    L -->|Yes| M[Merge eligible]
    L -->|No| N[Merge blocked]

    style D fill:#dc2626,color:#ffffff
    style M fill:#16a34a,color:#ffffff
    style N fill:#dc2626,color:#ffffff
    style K fill:#2563eb,color:#ffffff
```

The diagram illustrates pull request enforcement. The pipeline also supports manual workflow execution and builds triggered by updates to `main`.

Dependency Review is mandatory for pull requests. Dependabot independently monitors dependency advisories and provides automated update pull requests.

## What is included

| Control | Responsibility | Blocking policy |
| --- | --- | --- |
| Ruff + pytest | Python correctness and code quality | Any lint or test failure |
| Gitleaks | Secret detection in Git history | Any detected secret |
| CodeQL | Semantic Python SAST (`security-extended`) | Error-level or security severity 7.0+ result |
| Checkov | Terraform configuration controls | Any selected baseline-control failure |
| Dependabot | Ongoing advisory monitoring and update PRs | Continuous monitoring |
| Dependency Review | Newly introduced dependency risk on a PR | High/critical vulnerability or denied license |
| Trivy | Built Docker image OS and library CVEs | Critical vulnerability with an available fix |
| Centralized Security Gate | Aggregates applicable control results | Any required control not reporting success |
| GitHub Branch Ruleset | Repository-level merge enforcement | Missing or unsuccessful required status check |

This separation is intentional. Gitleaks owns secret detection, CodeQL owns source-code data flow analysis, Checkov owns infrastructure policy, Trivy owns the resulting container image, and dependency tooling owns package advisories.

Trivy is not used as an additional source or IaC scanner.

## Project layout

```text
src/demo_app/                         Small Flask application
tests/                                Application and security gate unit tests
scripts/codeql_gate.py                 Tested SARIF severity gate
terraform/                            Secure S3 Terraform example

.github/workflows/ci.yml               Push, PR and manual triggers
.github/workflows/reusable-security.yml
                                      Reusable test, scan, report and gate workflow

.github/codeql/                        Baseline and training CodeQL configurations
.github/dependabot.yml                 Dependency and action update configuration
security-demos/                        Isolated intentionally insecure training fixtures

Dockerfile                            Container image definition
README.md                             Project documentation
SECURITY-VALIDATION.md                 Security testing and validation evidence
```

## Run the app and quality checks locally

Python 3.11+ is required.

```bash
python -m pip install -e ".[dev]"
python -m ruff check src tests scripts
python -m pytest -q
python -m flask --app demo_app.app:app run --port 8080
```

Open the application at:

```text
http://127.0.0.1:8080/
```

Health endpoint:

```text
http://127.0.0.1:8080/health
```

### Container execution

To build and run the container image locally:

```bash
docker build -t devsecops-demo:local .
docker run --rm -p 8080:8080 devsecops-demo:local
```

The image contains no application secrets, uses a supported slim Python image, and runs as an unprivileged user.

## GitHub setup

1. Create a GitHub repository, push this project, and make `main` the default branch.

   For a personal learning project using GitHub Code Scanning and Dependency Review, use a public repository after reviewing its contents, commit history and workflow evidence for sensitive information.

   Keeping the repository private requires eligible GitHub Code Security access.

   See the [GitHub eligibility documentation](https://docs.github.com/en/code-security/reference/code-scanning/troubleshoot-analysis-errors/private-repository-enablement).

2. In **Settings → Code security and analysis**, enable Dependabot alerts and Dependabot security updates.

   The supplied `dependabot.yml` also configures version-update pull requests for Python, Docker, Terraform, and GitHub Actions.

3. For an organization repository, add the appropriate `GITLEAKS_LICENSE` repository secret if required by the Gitleaks action.

   Personal repositories do not require it under the current action configuration.

4. In **Settings → Rules → Rulesets**, configure an active `protect-main` ruleset targeting `main`:

   - Require a pull request before merging.
   - Require the final Security gate status check.
   - Require branches to be up to date before merging.
   - Block force pushes.
   - Restrict branch deletions.
   - Configure no bypass actors.

5. Keep the existing advanced CodeQL workflow rather than enabling a duplicate default setup.

   Independent code-scanning merge enforcement and security workflow protection are future hardening opportunities.

If CodeQL, Checkov, and Trivy report:

```text
Code scanning is not enabled for this repository
```

during SARIF upload, check repository visibility and Code Security access.

This is a repository feature or configuration failure. Keep the report uploads and security gates enforced, correct the feature access, and rerun both clean and demo modes.

See [SECURITY-VALIDATION.md](SECURITY-VALIDATION.md) for the verified clean/demo investigation and resolution.

The workflow uses `GITHUB_TOKEN` and does not require cloud credentials or a container registry push.

The `security-events: write` permission is used to publish SARIF results to GitHub Code Scanning.

## Centralized security gate

The security pipeline uses a centralized decision point to evaluate the outcome of all applicable quality and security controls.

### Mandatory controls

The following controls must succeed:

- Quality: Ruff and pytest
- Gitleaks
- CodeQL
- Checkov
- Trivy

A failed, cancelled or unexpectedly skipped mandatory control causes the final Security gate to fail.

### Conditional controls

Dependency Review is mandatory for pull requests.

For non-PR executions, Dependency Review may be skipped because there is no pull request dependency change to evaluate.

| Workflow event | Dependency Review requirement |
| --- | --- |
| `pull_request` | Must succeed |
| `workflow_dispatch` | May be skipped |
| `push` | May be skipped |

An unexpected failure or cancellation is not accepted.

### Gate execution and logging

The final Security gate uses `if: always()` so that it can evaluate upstream job results even when prerequisite jobs fail.

Each control produces an individual result:

```text
Workflow event: pull_request
[PASS] Quality: success
[PASS] Gitleaks: success
[PASS] CodeQL: success
[PASS] Checkov: success
[PASS] Trivy: success
[PASS] Dependency Review: success
Security Gate: PASSED
```

A failed control produces a descriptive failure:

```text
Workflow event: pull_request
[FAIL] Quality: failure
[PASS] Gitleaks: success
[PASS] CodeQL: success
[PASS] Checkov: success
[PASS] Trivy: success
[PASS] Dependency Review: success
Security Gate: FAILED
```

Exit codes:

| Exit code | Meaning |
| --- | --- |
| `0` | All applicable controls passed |
| `1` | One or more required controls did not pass |

This design centralizes security policy evaluation and avoids requiring every individual scanner as a separate branch ruleset status check.

## Branch protection and merge enforcement

The repository uses an active GitHub branch ruleset named `protect-main`.

| Policy | Configuration |
| --- | --- |
| Target branch | `main` |
| Enforcement status | Active |
| Require pull request | Enabled |
| Require status checks | Enabled |
| Required status check | `Test, scan, and enforce security gates / Security gate` |
| Expected check source | GitHub Actions |
| Require up-to-date branches | Enabled |
| Force pushes | Blocked |
| Branch deletions | Restricted |
| Bypass actors | None |
| Required approvals | 0 — solo portfolio project |

The ruleset prevents direct pushes to `main` and blocks pull requests when the required Security gate fails.

Independent reviewer approval and additional protection of security workflow changes remain future hardening opportunities.

## Reports and evidence

Each execution generates security evidence:

- CodeQL uploads results to GitHub Code Scanning and retains generated SARIF artifacts for 30 days.
- Checkov and Trivy upload SARIF results to GitHub Code Scanning and preserve workflow artifacts for 30 days, including after scanner failures.
- Gitleaks generates a redacted SARIF artifact and a job summary through its official action.
- Dependabot alerts and Dependency Review results are retained by GitHub.
- The final Security gate records the individual status of every applicable control.

Security artifacts and workflow logs must be reviewed before sharing. They may contain sensitive locations, dependency information, metadata or other potentially confidential details.

Never commit real credentials, access tokens, cloud secrets or unreviewed sensitive reports to this public repository.

## Security policy choices

The baseline uses intentionally narrow, documented security gates to provide meaningful enforcement without excessive noise.

- Any detected secret or selected Terraform control violation stops the run.
- CodeQL blocks effective error-level results or security severity scores of 7.0 or above.
- CodeQL job failures propagate into the mandatory centralized Security gate.
- Dependency Review blocks newly introduced high or critical known dependency vulnerabilities.
- Dependency Review denies GPL-3.0 and AGPL-3.0 licenses under the project's current policy.
- Trivy blocks critical image vulnerabilities with available fixes.
- `ignore-unfixed: true` prevents vulnerabilities without available fixes from permanently blocking development. This is an explicit policy limitation that requires periodic review.
- Mandatory controls must report success. Failed, cancelled or unexpectedly skipped controls cause the Security gate to fail.
- Dependency Review is required for pull requests but may be skipped during non-PR executions.
- Changes to `main` must satisfy the active branch ruleset and required Security gate.

The Checkov baseline focuses on the controls illustrated by the Terraform module:

- Encryption
- Versioning
- Access logging
- Public access blocking

In a real production application, expand the Checkov policy coverage or use a centrally reviewed policy bundle.

The project demonstrates security enforcement but does not guarantee that all vulnerabilities are detected.

## Demonstrate failures safely

The `security-demos/` directory contains isolated, intentionally insecure training fixtures.

These fixtures are excluded from the normal application scanning targets and container build.

Never deploy, execute or apply the insecure training infrastructure.

### Manual security scanner validation

In GitHub Actions:

1. Select **DevSecOps CI**.
2. Click **Run workflow**.
3. Select the appropriate testing branch.
4. Set `demo_mode` to `true`.
5. Run the workflow.

The workflow is expected to fail, demonstrating the applicable scanner gates.

| Fixture | Expected scanner result |
| --- | --- |
| `gitleaks/fake-secrets.env` | Synthetic-token finding |
| `codeql/insecure.py` | Code injection finding |
| `terraform/main.tf` | Insecure security-group configuration findings |
| `Dockerfile.insecure` | Vulnerable container image findings |
| `dependabot/requirements.txt` | Dependabot advisory or update PR |

The synthetic Gitleaks token is non-functional and cannot authenticate with a real service.

Do not replace it with a real token.

Dependency Review is not executed during manual workflow runs.

### Pull request merge enforcement validation

Repository-level security enforcement has been tested using three scenarios.

#### Scenario 1: Clean pull request

A pull request containing the improved Security gate implementation was submitted.

Expected result:

- All mandatory controls succeed.
- Dependency Review succeeds.
- Final Security gate succeeds.
- Pull request becomes eligible for merging.

Evidence:

[Pull Request #26](https://github.com/HSheng542/cicd-pipeline/pull/26)

#### Scenario 2: Negative pull request

A temporary testing branch named `lab/negative-pr-test` was created.

An existing application unit test was intentionally modified to expect an incorrect HTTP response status.

Expected result:

- Ruff linting succeeds.
- Pytest fails.
- Other security jobs continue running.
- Final Security gate identifies the Quality failure.
- GitHub blocks the pull request from merging.

The actual workflow reported 1 failed test and 72 passed tests. The Security gate returned exit code `1`, and GitHub blocked the merge.

The negative pull request was closed without merging.

Evidence:

[Pull Request #27](https://github.com/HSheng542/cicd-pipeline/pull/27)

#### Scenario 3: Direct push restriction

An empty commit was created on an isolated local testing branch and a direct push to `main` was attempted.

GitHub rejected the push:

```text
remote: error: GH013: Repository rule violations found for refs/heads/main.

remote: - Changes must be made through a pull request.

remote: - Required status check
"Test, scan, and enforce security gates / Security gate"
is expected.
```

No application files were changed on `main`.

This confirms that repository-level restrictions prevent direct changes that bypass the pull request workflow.

### Dependency Review validation

Dependency Review evaluates dependency changes introduced by a pull request.

For a future scanner-specific negative test, use an isolated testing branch and a controlled training dependency change. Do not deploy or install intentionally vulnerable dependencies in a real environment.

The existing Dependabot fixture is not installed by the application and is intended for observing dependency advisories and update pull requests.

## Reuse with another app

The security pipeline is implemented as a reusable GitHub Actions workflow.

Retain:

- `reusable-security.yml`
- Scanner configuration files
- `scripts/codeql_gate.py`
- The centralized `security_gate` job

An example caller workflow:

```yaml
jobs:
  security:
    uses: ./.github/workflows/reusable-security.yml
    with:
      image_name: my-service
```

Adjust the following according to the target application:

- Python installation and testing commands
- CodeQL source paths
- Terraform directory
- Container image build context
- Approved Checkov policies
- Security severity thresholds

Keep scanner responsibilities distinct and modify security gates only through a documented policy decision or risk acceptance process.

## Validation performed

Latest validation: **17 December 2026**

### GitHub workflow validation

| Validation scenario | Expected | Actual | Evidence |
| --- | --- | --- | --- |
| Clean workflow after visibility correction | Pass | Pass | [Run #39](https://github.com/HSheng542/cicd-pipeline/actions/runs/47782111275) |
| Clean workflow with improved Security gate | Pass | Pass | [Run #43](https://github.com/HSheng542/cicd-pipeline/actions/runs/48515609545) |
| Intentional security scanner violations | Fail | Fail | [Run #44](https://github.com/HSheng542/cicd-pipeline/actions/runs/48516169125) |
| Clean pull request | Merge eligible | Merge eligible | [Run #45](https://github.com/HSheng542/cicd-pipeline/actions/runs/49756505437) |
| Intentional unit test failure | Merge blocked | Merge blocked | [Run #46](https://github.com/HSheng542/cicd-pipeline/actions/runs/49971558181) |
| Direct push to main | Rejected | Rejected | GitHub GH013 |

### Local security gate logic validation

The gate decision logic was also tested locally using a standalone Bash test copy.

| Test scenario | Expected exit code | Actual exit code |
| --- | --- | --- |
| Mandatory CodeQL job skipped | 1 | 1 |
| Mandatory Gitleaks job cancelled | 1 | 1 |
| Dependency Review skipped during PR | 1 | 1 |
| All PR controls successful | 0 | 0 |

### Additional validation

- Ruff linting validated successfully.
- Pytest baseline: 73 passing tests, including application and CodeQL SARIF gate tests.
- GitHub Actions workflows executed successfully in clean mode.
- Code Scanning results successfully published during clean execution.
- Intentional scanner failures verified in demo mode.
- Conditional Dependency Review execution verified.
- Centralized Security gate blocking behavior verified.
- Active branch ruleset configuration verified.
- Direct push restrictions verified.

See [SECURITY-VALIDATION.md](SECURITY-VALIDATION.md) for detailed investigation records, test scenarios and supporting evidence.

## Current project status

### Phase 1 — Secure CI/CD foundation

- [x] Python application and unit testing
- [x] Container image build
- [x] Reusable GitHub Actions workflow
- [x] Secret scanning with Gitleaks
- [x] Source-code scanning with CodeQL
- [x] Infrastructure scanning with Checkov
- [x] Container vulnerability scanning with Trivy
- [x] Dependency monitoring with Dependabot
- [x] Pull request Dependency Review
- [x] Centralized Security gate
- [x] Mandatory and conditional control enforcement
- [x] Security gate logging
- [x] Branch protection configuration
- [x] Positive and negative pull request validation
- [x] Direct push restriction validation

### Phase 2 — Infrastructure and cloud security

- [ ] Terraform infrastructure expansion
- [ ] Azure infrastructure design
- [ ] Cloud network security
- [ ] Identity and access management
- [ ] Secure cloud authentication using OIDC
- [ ] Cloud resource security validation

### Phase 3 — Secure container deployment

- [ ] Container registry integration
- [ ] Secure container image publishing
- [ ] Cloud-native application deployment
- [ ] Deployment security gates
- [ ] Environment protection
- [ ] Deployment rollback strategy

### Phase 4 — Security monitoring and operational readiness

- [ ] Application monitoring
- [ ] Security logging
- [ ] Vulnerability monitoring
- [ ] Alerting and incident response integration
- [ ] Architecture documentation
- [ ] Operational runbooks

## Future security hardening

- Extract the centralized Security gate into a reusable script so that local regression tests and GitHub Actions execute the same implementation.
- Automate regression testing for security gate failure, cancellation and skip scenarios.
- Validate scanner-specific failures through pull request enforcement.
- Protect security workflow and scanner configuration changes from unauthorized modification.
- Evaluate independent GitHub Code Scanning merge enforcement.
- Introduce independent reviewer approvals when additional collaborators are available.
- Review third-party GitHub Actions and pin dependencies to trusted immutable commit SHAs.
- Refine workflow permissions according to least privilege.
- Expand Terraform policy coverage for future cloud infrastructure.
- Review vulnerability severity thresholds and documented risk exceptions periodically.

## Project objective

The goal is to evolve this repository into a production-inspired Secure Cloud-Native DevSecOps Platform that demonstrates:

- Automated CI/CD
- Security policy enforcement
- Infrastructure as Code
- Cloud security
- Container security
- Identity and access management
- Secure deployment
- Security monitoring
- Repository governance

Target MVP completion: **28 March 2027**.