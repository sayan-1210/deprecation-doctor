---
name: security-audit
description: Run after every roadmap phase, before every release and after any dependency or input-handling change.
---
# Security audit

## Scans (install if missing)
1. `gitleaks detect` over full git history
2. `pip-audit` and `npm audit --audit-level=high`
3. `bandit -r backend ingest`
4. `trivy image` on the built Docker image (if Docker is available; otherwise rely on CI and say so)
5. `pytest backend/tests/security`

## Manual review against docs/THREAT_MODEL.md
For each threat: point to the code that stops it and the test that proves it. A threat with no test is a finding.

Then attack the running app: oversized body, deeply nested code, invalid library, HTML and script in the snippet, a comment saying "ignore previous instructions", a fake API key in the snippet, rapid repeated requests, spoofed X-Forwarded-For.

## Report
Append to docs/SECURITY_LOG.md: date, commit, tools run, findings, severity, fix, test added. High and critical must be fixed now. Medium and low: fix, or record the reason and risk.
Never write "no vulnerabilities". Write "no findings from these checks".
