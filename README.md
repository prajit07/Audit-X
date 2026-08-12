# 🛡️ AuditChain Guard

[![CI](https://github.com/YOUR_ORG/auditchain-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_ORG/auditchain-guard/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Blockchain-Augmented Agentic GRC Framework** — a tamper-evident endpoint
compliance auditing system. Edge agents collect Windows security telemetry,
cryptographically sign it, and submit it to a replicated ledger. A Streamlit
dashboard surfaces compliance posture, anomaly alerts, and integrity audits.

> Status: **v0.2.0** — under active development toward v1.0.

---

## ✨ Features

- **Cryptographic attestation** — RSA-2048 / PKCS1v15 / SHA-256.
- **3-node replicated ledger** — SQLite + WAL, 2-of-3 consensus, hash-chained blocks.
- **ML anomaly detection** — Isolation Forest over a 4-feature compliance tuple.
- **Risk engine** — Annual Loss Expectancy (ALE) per failed control.
- **Streamlit dashboard** — live metrics, integrity audits, ledger explorer.
- **Tamper simulation** — dev-only endpoints to demo insider-attack detection.
- **Prometheus metrics** — `/metrics` endpoint for observability.
- **Request tracing** — `X-Request-ID` correlation across all logs.
- **Admin auth** — optional Bearer token gating on agent registration.

---

## 🚀 Quick Start

### One-shot (Windows)

```bat
scripts\start_all.bat
```

### One-shot (macOS / Linux / Git Bash)

```bash
./scripts/start_all.sh
```

### Make (any platform with `make`)

```bash
make install
make start           # background; logs in logs/
make status          # /healthz + /readyz
make stop
```

Then open <http://localhost:8501>.

### Manual (3 terminals)

```bash
python server.py                       # API on :8000
streamlit run dashboard.py             # UI on :8501
python agent.py                        # edge client (loops every 30s)
```

---

## 🧱 Architecture

```
┌─────────────────┐         ┌──────────────────────────┐         ┌─────────────────┐
│  agent.py       │  HTTPS  │  app/ (FastAPI)           │  HTTP   │  dashboard.py   │
│  Edge Client    │ ───────►│  ├── main.py (routes)     │◄────────│  Streamlit      │
│                 │         │  ├── middleware.py         │         │                 │
│  - RSA signing  │         │  ├── crypto.py             │         │  - Compliance   │
│  - Retry w/     │         │  ├── db.py (3-node ledger)│         │  - Integrity    │
│    backoff      │         │  ├── ml.py (IsolationForest)│        │  - Ledger       │
│  - UUID IDs     │         │  ├── metrics.py (Prometheus)│        │  - Anomalies    │
└─────────────────┘         │  ├── risk.py (ALE)        │         └─────────────────┘
                            │  └── config.py (Settings) │
                            └──────────────────────────┘
                                       │
                            ┌──────────┼──────────┐
                            ▼          ▼          ▼
                       ledger_1.db  ledger_2.db  ledger_3.db
                                  SQLite + WAL

                evidence_store/   ← JSON evidence (immutable)
                ml_model.joblib   ← persisted model
```

---

## 🛠️ Development

```bash
# Install everything
pip install -r requirements-dev.txt
cp .env.example .env

# Lint + type-check + test
make lint
make test

# Pre-commit hooks (install once)
pre-commit install
```

### Layout

```
app/                  FastAPI application package
├── config.py         Settings (pydantic-settings)
├── crypto.py         Canonical JSON + signature verification
├── db.py             Ledger node management + chain verification
├── logging_config.py structlog setup
├── main.py           FastAPI app + routes
├── metrics.py        Prometheus metric definitions
├── middleware.py      Request ID, security headers, Prometheus timing
├── ml.py             Anomaly detection (Isolation Forest)
└── risk.py           ALE risk engine
tests/                pytest suite (unit + integration)
scripts/              Launcher scripts (sh, bat, ps1)
```

---

## 🐳 Production Deployment

### Docker Compose

```bash
cp .env.example .env
# Edit .env: set APP_ENV=prod, ADMIN_API_TOKEN=<strong-token>
docker compose up -d
```

### Key production settings

| Variable | Description | Required |
|----------|-------------|----------|
| `APP_ENV=prod` | Disables tamper helpers, enables HSTS | Yes |
| `ADMIN_API_TOKEN` | Bearer token for `/api/v1/register` | Recommended |
| `CORS_ORIGINS` | Allowed dashboard origins | Yes |
| `LOG_JSON=true` | Structured JSON logs for ELK/Loki | Recommended |

### Health Checks

- `GET /healthz` — liveness (process is up)
- `GET /readyz` — readiness (DB nodes + ML model)
- `GET /metrics` — Prometheus text exposition

---

## 🔒 Security

See [`SECURITY.md`](SECURITY.md) for supported versions and the disclosure
process. **Never commit private keys** — `.gitignore` excludes `*.pem`.

The tamper-simulation endpoints (`/api/v1/helper/*`) are gated to
`APP_ENV=dev` and return **404 in production** to avoid leaking existence.

---

## 📜 License

[MIT](LICENSE)

---

## 📚 References

See [`docs/references.md`](docs/references.md) for the research paper and
related work (AuditX, AuditChain Guard academic paper).
