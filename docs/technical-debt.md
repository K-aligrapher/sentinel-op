# Technical Debt — SENTINEL v1.0

Tracked low-severity items and known limitations. Address post-hackathon.

| # | Item | Impact | v2 fix |
|---|------|--------|--------|
| TD-1 | SQLite serializes writes | Write contention under high incident volume | Postgres with row locking (TrueForge hosted mode) |
| TD-2 | Groq free-tier rate limits | Slow under load | Dedicated endpoint or model swap |
| TD-3 | Minikube only | No real cloud K8s | EKS/GKE via kubeconfig federation |
| TD-4 | 3 incident types only | Limited coverage | Add SKILL.md runbooks incrementally |
| TD-5 | Mock PagerDuty webhook | Demo only | PagerDuty Events API v2 |
| TD-6 | ~~Fix plan execution and validation~~ **Done** — the concrete patch/rollback is server-side dry-run validated in Daytona, and application is blocked unless validation succeeds | — | Deployment name remains a heuristic (ownerRef minus ReplicaSet hash); the write ClusterRole is unbound by default and requires explicit operator provisioning |
| TD-7 | ~~GitHub PR behavior unclear~~ **Done** — `tools/github_pr.py` opens a report-only incident PR after approval of a sandbox-validated plan | — | Uses the REST API directly, not the `github` MCP server |
| TD-8 | ~~Auto approval could run outside demo~~ **Done** — `auto` provider selection requires `SENTINEL_ENV=demo` | — | `file` and `callback` remain supported human-decision modes |
| TD-9 | ~~Prometheus failure looked like a resolved incident~~ **Done** — persisted `resolved` is `NULL` when verification is unavailable | — | Keep verification status distinct from alert state |
| TD-10 | ~~Unbounded alert task creation~~ **Done** — fixed worker pool and bounded pending queue; full batches receive HTTP 503 | — | Tune `ALERT_WORKERS` and `MAX_PENDING_ALERTS` for deployment capacity |
| TD-11 | ~~Incident ID collisions under parallel alerts~~ **Done** — SQLite sequence reservation uses an immediate transaction | — | SQLite still serializes writes |
