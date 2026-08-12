# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 0.2.x   | ✅ Active development |
| < 0.2   | ❌ End of life        |

## Reporting a Vulnerability

**Please do not file a public issue.**

Email: `security@auditchain-guard.example` (replace with the project's
real contact before publishing).

We aim to acknowledge within **3 business days** and provide a fix or
mitigation within **90 days** for non-critical issues, faster for
critical ones.

When reporting, please include:

1. Description of the vulnerability and impact.
2. Reproduction steps or proof-of-concept.
3. Affected commit / version.
4. Your assessment of severity (Critical / High / Medium / Low).

## Cryptographic Material

- **Private keys** must NEVER be committed. `.gitignore` excludes `*.pem`.
- **Rotate immediately** if a private key is committed. Generate a new keypair
  on each affected agent and re-register with the server (`POST /api/v1/register`).
- For local dev, the agent generates a fresh `agent_private_key.pem` on first
  run; this file is **gitignored**.

## Tamper-Simulation Endpoints

`/api/v1/helper/tamper_file` and `/api/v1/helper/tamper_ledger` are
**dev-only**. They are gated behind `APP_ENV=dev` and return **404** in
`staging` and `prod`. Operators must not enable these in production.

## Historical Incidents

- **2026-08-12**: `agent_private_key.pem` was committed to the working
  directory in earlier revisions. The file was removed and rotated; the
  public key remains in the working directory but is **not secret**. Future
  commits must ensure `.gitignore` excludes `*.pem` from the start.

  - **Action taken**: removed `agent_private_key.pem`; backed up the rotated
    key outside the repo; added `.gitignore`, `.env.example`, and
    pre-commit `detect-private-key` hook.
  - **Recommended for downstream users**: re-generate agent keypairs.
