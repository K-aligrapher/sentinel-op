# SENTINEL Internal API

## Alert webhook (HTTP)

`POST /api/v1/alerts` on `:$ALERT_WEBHOOK_PORT` (default 9093)

Accepts an Alertmanager-style JSON list, a single alert object, or `{"alerts": [...]}`.
Each alert needs `labels` with either `sentinel_type` (`crashloop` | `api_errors` |
`db_timeout`) or a known `alertname` (`PodCrashLoopBackOff`, `HighAPIErrorRate`,
`DBConnectionTimeout`), plus `pod` and `namespace`.

```json
[{"labels": {"alertname": "PodCrashLoopBackOff", "pod": "api-server-7f4d", "namespace": "prod"}}]
```

Response: `202 {"received": <n>}` when the alerts are queued. Pending work is bounded
by `MAX_PENDING_ALERTS` (default `100`) and processed by `ALERT_WORKERS` (default `4`).
If the entire submitted batch cannot fit, the endpoint returns `503` and queues none of
that batch. Invalid body shapes return `400`.

`POST /api/v1/approvals/{incident_id}` — the TrueForge UI callback. Body `{"decision":
"APPROVED"}` (or `REJECTED`; also accepted as `?decision=`). Resolves the waiting
`CallbackApprovalProvider`; a decision that arrives before the agent starts waiting is
stashed and consumed when it does. → `200 {"accepted": true}`.

`GET /healthz` → `200 {"status": "ok"}`.

## Python entry points

| Module | Function | Purpose |
|--------|----------|---------|
| `agent.core.orchestrator` | `investigate(incident_id, pod, ns, prom_url) -> dict` | Run 4 subagents in parallel, return `{results, aggregate, rca, elapsed_s}` |
| `agent.core.orchestrator` | `Orchestrator.handle_alert(alert) -> dict` | Full lifecycle; session always persisted. `resolved` is `true`, `false`, or `null` when post-fix verification could not be completed. |
| `agent.core.rca_synthesizer` | `synthesize(*, k8s, api, logs, db, meta=None) -> dict` | `summary, root_cause, evidence, proposed_fix, fix_plan, risk_score, confidence` |
| `agent.core.aggregator` | `aggregate(k8s, api, logs, db) -> dict` | `subagents, degraded, complete, results` |
| `tools.sandbox_executor` | `exec_in_sandbox(script, incident_id, label) -> dict` | `status` ∈ `OK / FAIL / BLOCKED / SKIPPED / ERROR`; workspace always destroyed |
| `tools.approval_handler` | `ApprovalProvider.request(*, incident_id, rca, risk_score, sandbox_result) -> Decision` | `APPROVED / REJECTED / ESCALATED`; timeout → escalate. Providers: `CallbackApprovalProvider` (default, HTTP callback + TrueForge card), `FileApprovalProvider`, `AutoApproveProvider` |
| `tools.approval_handler` | `submit_decision(incident_id, raw) -> bool` | Deliver a callback decision (used by the `/api/v1/approvals` route) |
| `tools.github_pr` | `open_fix_pr(incident_id, incident_type, rca, applied) -> dict` | Report-only branch + `incidents/<id>.md` note + PR via GitHub REST after approval of a sandbox-validated plan; does not modify application source; `status` ∈ `OK / SKIPPED / DISABLED / ERROR` |
| `session.incident_store` | `save_incident`, `mark_resolved`, `load_incident`, `get_recent`, `next_incident_id` | SQLite (WAL) persistence; `INC-YYYY-NNN` ids |
| `session.pattern_matcher` | `find_similar_patterns(...) -> list`, `suggest_from_history(type) -> str \| None` | Returns `[]` / `None`, never raises |
| `security.input_sanitizer` | `is_safe_command(cmd) -> bool`, `mask_secrets(text) -> str` | Command allowlist + secret redaction |
| `security.secrets` | `validate_env() -> dict` | Exits if a required secret is missing |

## fix_plan shape

`rca["fix_plan"]` is what `Orchestrator._apply_fix` executes:

| kind | verb | action |
|------|------|--------|
| `memory_limit` | `patch` | `kubectl patch deployment <name> -p <strategic-merge raising container mem limit/request>` |
| `rollback` | `rollout` | `kubectl rollout undo deployment/<name>` |
| `pool_and_timeout` | `null` | `status: MANUAL` — app-config change, no cluster write |
| `manual` | `null` | `status: MANUAL` — escalate |

`<name>` = k8s subagent `owner` with the ReplicaSet hash stripped (heuristic).

## Subagent result dataclasses

`K8sResult`, `APIResult`, `LogResult`, `DBResult` — each carries `degraded: bool` and
`error: str | None` so the aggregator can flag an incomplete investigation.

## Environment variables

See `SENTINEL_PRD.md` §14-A and `.env.example`. Notable additions:
`SENTINEL_APPROVAL_MODE` (`callback` | `file` | `auto`), `TRUEFORGE_URL`,
`GITHUB_API_URL`, `GITHUB_DEFAULT_BRANCH`, `SENTINEL_OPEN_PR` (`0` to disable PRs),
`MAX_PENDING_ALERTS`, and `ALERT_WORKERS`. `auto` approval is refused unless
`SENTINEL_ENV=demo`.
Local-only toggles: `SENTINEL_SKIP_ENV_CHECK=1`, `SENTINEL_AUTO_DECISION`.

## Remediation and permissions

Sandbox validation runs the concrete patch or rollback with Kubernetes server-side
dry-run; it does not apply the change. The default RBAC manifest leaves the
`sentinel-write-approved` ClusterRole unbound. An operator must explicitly provision
the required write access for remediation; the agent does not dynamically bind it.
GitHub PRs document the incident and do not change the application's source code.
