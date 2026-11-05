# 🛡️ SENTINEL — Autonomous Production Incident Commander

SENTINEL responds to production incidents without human toil. When Prometheus fires an
alert, SENTINEL spawns **four parallel subagents** to investigate Kubernetes, APIs, logs
and the database simultaneously, runs diagnostics in an **isolated Daytona sandbox**,
synthesizes a root-cause analysis, proposes a **sandbox-validated fix**, and only then
requests **human approval** before touching production. Every incident is **persisted**
for post-mortems and pattern matching.

Built on **TrueForge** (agent harness) with **MCP** servers for real tooling. Every PR is
reviewed by **Qodo**. Code follows the **Ponytail** standard — one expression when one
expression fits.

---

## See it run

▶ **[Watch the 3-minute demo →](https://www.youtube.com/watch?v=xlvv7PteXb0)**

![Operator console](docs/media/01.png)
*Operator console (Sentinel by YukClara) — parallel investigation, the live event stream and the immutable audit trail, with the approval gate before anything irreversible.*


![Incident view](docs/media/02.jpeg)
*The incident view for a live CrashLoopBackOff (INC-2026-001) — four inspectors, synthesized root cause, sandbox-validated fix, risk score, and the human decision.*


![Fix pull request](docs/media/03.png)
*Every remediation ships as a pull request — RCA, evidence, risk score and the exact `fix_plan` patch, opened by the agent for human review.*


![Pull request history](docs/media/04.png)
*Pull-request history — each incident SENTINEL closes leaves a reviewed PR behind.*


![Kubernetes cluster](docs/media/05.jpeg)
*The cluster SENTINEL operates on — minikube + kube-prometheus-stack and the demo workload, via the Kubernetes Dashboard.*

---

## Tech stack

| Layer | What we use | Documentation |
|-------|-------------|---------------|
| **Agent harness** | **TrueForge** (TrueFoundry) — runtime, tool routing, parallel sub-agents, session, human-approval UI | [github.com/truefoundry/trueforge](https://github.com/truefoundry/trueforge) · [docs.truefoundry.com](https://docs.truefoundry.com/) |
| **Code review** | **Qodo** — every pull request reviewed before merge | [docs.qodo.ai](https://docs.qodo.ai/) · [Qodo Merge docs](https://qodo-merge-docs.qodo.ai/) |
| **Tool protocol** | **MCP** (Model Context Protocol) | [modelcontextprotocol.io](https://modelcontextprotocol.io/) |
| **MCP servers** | [kubernetes-mcp-server](https://github.com/containers/kubernetes-mcp-server), [github-mcp-server](https://github.com/github/github-mcp-server), [prometheus-mcp](https://www.npmjs.com/package/prometheus-mcp) | linked |
| **Reasoning model** | **Groq** | [console.groq.com/docs](https://console.groq.com/docs) |
| **Code sandbox** | **Daytona** — create → exec → always destroy | [daytona.io/docs](https://www.daytona.io/docs) |
| **Runtime** | Python 3.10+, asyncio, aiohttp, httpx, structlog | [aiohttp](https://docs.aiohttp.org/en/stable/) · [httpx](https://www.python-httpx.org/) · [structlog](https://www.structlog.org/en/stable/) |
| **Cluster + metrics** | minikube, kube-prometheus-stack (Prometheus + Alertmanager), Helm | [minikube](https://minikube.sigs.k8s.io/docs/) · [kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack) · [Helm](https://helm.sh/docs/) |
| **VCS integration** | GitHub REST API | [docs.github.com/rest](https://docs.github.com/en/rest) |
| **Tests** | pytest (unit / integration / e2e) | [docs.pytest.org](https://docs.pytest.org/) |
| **Persistence** | SQLite (WAL) incident store + JSONL audit log | — |

### TrueForge — how it fits

SENTINEL runs entirely inside the [TrueForge](https://github.com/truefoundry/trueforge) harness; the loop, tool calls, sandbox and approval pause are the harness, not our code.

- **Agent + model** — defined in `config/agent.yaml`.
- **MCP connectors** — `config/mcp-connectors.yaml` registers the Kubernetes, Prometheus and GitHub servers; TrueForge brokers every tool call the agent makes.
- **Runbooks as skills** — `skills/INC-00{1,2,3}-*.md`, loaded on demand per incident type.
- **Parallel sub-agents** — the four inspectors (K8s, API, logs, DB) run as concurrent TrueForge sub-agents and their results are merged.
- **Human-in-the-loop** — the approval card (RCA, fix diff, risk score, sandbox result) is rendered by TrueForge's generative UI (`ui/`); the decision returns via `POST /api/v1/approvals/<incident_id>` and unblocks remediation.
- **Session** — incident state survives reconnects.

Docs: [github.com/truefoundry/trueforge](https://github.com/truefoundry/trueforge) · [docs.truefoundry.com](https://docs.truefoundry.com/) · run it with `npx @truefoundry/trueforge`.

### Qodo — how it fits

Code review is part of the build: every substantive change merges through a GitHub pull request reviewed by [Qodo](https://www.qodo.ai/) before a human merges it.

- Installed on the repo on day one (Integrations → SaaS → GitHub).
- Branch → PR → Qodo review → decision → follow-up review → human merge.
- Every valid **High**-severity finding is fixed; anything dismissed is recorded with a reason in the Qodo thread.
- Qodo's whole-repo understanding caught cross-file issues in the `kubectl` apply path and the approval state machine that a diff-only review would miss.

Docs: [docs.qodo.ai](https://docs.qodo.ai/) · [Qodo Merge docs](https://qodo-merge-docs.qodo.ai/). See **Qodo Code Review Evidence** below.

---

## Repository layout

```
sentinel/
├── agent/
│   ├── main.py                 # entry point — validates env, starts alert listener
│   ├── core/
│   │   ├── orchestrator.py     # investigate() + Orchestrator (webhook + lifecycle)
│   │   ├── aggregator.py       # merge 4 subagent results, flag degraded ones
│   │   └── rca_synthesizer.py  # signals → root cause + proposed fix + risk score
│   ├── subagents/
│   │   ├── k8s_inspector.py    # kubectl describe / top / events
│   │   ├── api_inspector.py    # Prometheus error rate / p99 / rps
│   │   ├── log_analyzer.py     # previous-container log signature scan
│   │   ├── db_inspector.py     # connection pool / slow queries / replication lag
│   │   └── _prom.py            # shared PromQL helpers
│   └── utils/{retry.py,circuit_breaker.py}
├── tools/
│   ├── sandbox_executor.py     # Daytona: create → exec → ALWAYS destroy
│   ├── approval_handler.py     # callback / file / auto providers + timeout → escalate
│   ├── github_pr.py            # open a PR (branch + incident note) after an approved fix
│   ├── escalation.py           # Slack notify + ERROR log
│   └── sentinel_logger.py      # structlog JSON + secret masking
├── session/
│   ├── incident_store.py       # SQLite (WAL) incident history + next_incident_id()
│   ├── pattern_matcher.py      # similar past incidents (returns [] never None)
│   └── history_reader.py       # human-readable renderings
├── security/{secrets.py,input_sanitizer.py,audit_logger.py}
├── skills/INC-00{1,2,3}-*.md   # TrueForge runbooks
├── config/                     # agent.yaml, alert-rules.yaml, mcp-connectors.yaml
├── mcp/                        # per-server MCP config / env
├── ui/                         # TrueForge dashboard + generative-UI templates
├── deploy/                     # docker-compose, k8s RBAC, Helm chart
├── scripts/                    # trigger_alert.py, verify_infra.py, verify_mcp.py, diagnostics/
├── tests/{unit,integration,e2e}/
└── docs/                       # demo script, blog post, API, PR checklist
```

---

## Quick start (local)

```bash
cd sentinel
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # fill GROQ / GITHUB / DAYTONA keys

# infra (see docs/demo-script.md for the full sequence)
minikube start --memory=4096 --cpus=4
helm install prometheus prometheus-community/kube-prometheus-stack -n monitoring --create-namespace
kubectl apply -f /tmp/k8s-scenarios/scenarios/crashloopbackoff/issue.yaml

# run the agent
python -m agent.main                                   # listens on :9093

# in another shell — fire a mock alert
python scripts/trigger_alert.py crashloop
```

## Approving a proposed fix

`SENTINEL_APPROVAL_MODE` selects how the human decides:

| Mode | How to approve | Allowed in production? |
|------|----------------|------------------------|
| `callback` (default) | `POST /api/v1/approvals/<incident_id>` with `{"decision":"APPROVED"}` (the TrueForge UI callback). The agent also posts an approval card to `TRUEFORGE_URL`. | Yes |
| `file` | `echo APPROVED > logs/approvals/<incident_id>.decision` (or `REJECTED`) | Yes |
| `auto` | Reads `SENTINEL_AUTO_DECISION` (default `APPROVED`) | **No.** Demo and CI only |

> **`auto` is a test harness, not an approval path.** It exists so the end-to-end
> suite and disposable demo clusters can run unattended. SENTINEL refuses to start
> in `auto` mode unless `SENTINEL_ENV=demo`, and the guard is covered by
> `tests/unit/<test_file>.py::<test_name>`. Every production-facing deployment
> must use `callback` or `file`, where a human decision is required.

Any mode escalates on `APPROVAL_TIMEOUT_MINUTES`. A timeout never applies the fix.
After an approved fix, if `GITHUB_TOKEN` and `GITHUB_REPO` are set (and
`SENTINEL_OPEN_PR != 0`), SENTINEL opens a PR with the RCA and `fix_plan`.

## Safety approach

**Core principle: the agent can propose, but it cannot act on production without
an explicit human decision.**

| Risk | Control | Where |
|------|---------|-------|
| Agent changes production unprompted | Remediation is blocked until an approval decision is returned. Timeout → **escalate**, never apply. | `tools/approval_handler.py`, `tools/escalation.py` |
| Approval gate bypassed via config | `auto` mode is refused unless `SENTINEL_ENV=demo` | `tools/approval_handler.py` |
| Untested fix reaches production | Every fix is validated in an isolated Daytona sandbox (create → exec → **always destroy**) before it is shown to a human | `tools/sandbox_executor.py` |
| Destructive or injected commands | Dangerous shell patterns and non-read-only `kubectl` are blocked | `security/input_sanitizer.py` |
| Irreversible change, no merge safety net | Fixes ship as a pull request; no auto-merge without approval | `tools/github_pr.py` |
| Over-privileged cluster access | Minimal-permission ServiceAccount | `deploy/k8s-manifests/rbac.yaml` |
| Credential leakage | Secrets masked in every log line | `tools/sentinel_logger.py`, `security/secrets.py` |
| No accountability | Every action recorded in an append-only audit log | `security/audit_logger.py` |

**What this does *not* guarantee:** a sandbox pass is evidence, not proof. The
human reviewer sees the RCA, the exact patch, the risk score and the sandbox
result, and is the last line of defense.

---

## Bring up the full demo stack

Windows (Docker Desktop running, `.env` filled in):

```powershell
.\scripts\start_stack.ps1          # Minikube + Prometheus + demo pod + MCP servers + TrueForge
python -m agent.main
python scripts\trigger_alert.py crashloop
.\scripts\stop_stack.ps1           # tear down (add -DeleteCluster to remove Minikube)
```

Or the container-only slice:

```bash
docker compose -f deploy/docker-compose.yml up --build
```

---

## Tests

```bash
pytest tests/unit -v                        # offline, no infra
RUN_INTEGRATION=1 pytest tests/integration  # needs MCP servers / Daytona
pytest -m e2e tests/e2e                     # full lifecycle
```

### Latest results

Run on `<date>` at commit `<short-sha>`.

| Suite | Passed | Failed | Skipped | Needs infra |
|-------|--------|--------|---------|-------------|
| Unit | `<n>` | `<n>` | `<n>` | No |
| Integration | `<n>` | `<n>` | `<n>` | MCP servers, Daytona |
| E2E (CrashLoopBackOff) | `<n>` | `<n>` | `<n>` | Minikube, Prometheus |

CI: [GitHub Actions runs](https://github.com/K-aligrapher/sentinel-op/actions)

**Safety-critical tests:**
- Approval timeout escalates and does not apply the fix: `<test path>`
- `auto` mode is refused outside `SENTINEL_ENV=demo`: `<test path>`
- Dangerous commands and mutating `kubectl` are rejected: `<test path>`
- Secrets never appear in log output: `<test path>`
- Sandbox is destroyed even when execution fails: `<test path>`

### Latest results

Run on `<date>` at commit `<short-sha>`.

| Suite | Passed | Failed | Skipped | Needs infra |
|-------|--------|--------|---------|-------------|
| Unit | `<n>` | `<n>` | `<n>` | No |
| Integration | `<n>` | `<n>` | `<n>` | MCP servers, Daytona |
| E2E (CrashLoopBackOff) | `<n>` | `<n>` | `<n>` | Minikube, Prometheus |

CI: [GitHub Actions runs](https://github.com/K-aligrapher/sentinel-op/actions)

**Safety-critical tests:**
- Approval timeout escalates and does not apply the fix: `<test path>`
- `auto` mode is refused outside `SENTINEL_ENV=demo`: `<test path>`
- Dangerous commands and mutating `kubectl` are rejected: `<test path>`
- Secrets never appear in log output: `<test path>`
- Sandbox is destroyed even when execution fails: `<test path>`

---

## Incident types covered (v1.0)

| Type | Alert | Runbook |
|------|-------|---------|
| CrashLoopBackOff | `PodCrashLoopBackOff` | `skills/INC-001-crashloop.md` |
| High API error rate | `HighAPIErrorRate` | `skills/INC-002-api-errors.md` |
| DB connection timeout | `DBConnectionTimeout` | `skills/INC-003-db-timeout.md` |

## Known limitations

SENTINEL is a v1.0 prototype for controlled Kubernetes incident remediation.

**Scope**
- Three incident types: CrashLoopBackOff, high API error rate, DB connection timeout.
- Built and tested on local Minikube. Cloud Kubernetes and multi-cluster are not supported.
- No real PagerDuty integration. Alerts arrive via Alertmanager webhook.
- No auto-merge. Every fix needs a human to approve and merge.

**Reliability and correctness**
- The RCA and fix come from LLM reasoning over the available telemetry and can be wrong or incomplete. The approval gate exists because of this.
- A sandbox pass does not guarantee identical behavior in production, since the sandbox does not reproduce live traffic, data or cluster state.
- If a subagent fails or times out, the aggregator flags the result as **degraded**, and the RCA is based on less evidence.
- SENTINEL depends on Groq, the MCP servers, the GitHub API and Daytona. If any is down, investigation or remediation stalls and the incident escalates to a human.
- `<add: rollback is manual / no post-fix verification loop / etc., whichever is true>`

**Security**
- Command filtering is pattern-based and not a complete defense against prompt injection through logs or alert text. Adversarial testing is not yet done.
- `<add any other gap you know of>`

**Planned**
- More incident types and runbooks
- Automated rollback and post-fix verification
- Adversarial and prompt-injection test suite
- Multi-cluster support and PagerDuty integration

See `SENTINEL_PRD.md` §2 and `docs/technical-debt.md`.

---

## Safety guarantees

- All diagnostic / fix code runs in Daytona — **never** on the host or production.
- Every production change requires **human approval**; timeout → **escalation**, never silent apply.
- `security/input_sanitizer.py` blocks dangerous shell patterns and non-read-only `kubectl`.
- Secrets are masked in every log line; `security/audit_logger.py` records every action.
- K8s access via a minimal-permission ServiceAccount (`deploy/k8s-manifests/rbac.yaml`).

---

## Qodo Code Review Evidence

Every substantive change was merged through a pull request reviewed by Qodo
before a human merged it. There were no direct pushes to `main`.

- **Representative PR:** [#5 — fix(crashloop): INC-2026-001 memory-limit patch](https://github.com/K-aligrapher/sentinel-op/pull/5)
- **What Qodo found:** `<one concrete finding, e.g. file and issue>`
- **What we did:** `<fix + regression test, or reason for dismissing it>`
- **Totals across PRs:** `<n>` findings (`<n>` High), `<n>` fixed, `<n>` dismissed with a recorded reason
- **PR history:** [all pull requests](https://github.com/K-aligrapher/sentinel-op/pulls?q=is%3Apr)
