# Preorder Hub 3.3 DEV 1 — Foundation

Status: development candidate; not a production release. Base: supplied ZIP, commit `74b68b0480823c0b34e14c2853f4944f0f0a5666`. No production access, no remote changes. Frontend including its version marker and release remains 3.2.2, deliberately unchanged. DEV 1 identifies the whole development package.

## Changes and traceability

| Audit item | DEV 1 change | Status |
| --- | --- | --- |
| PH-OPS-001 | `/health/live` and `/health/ready`; `/ping` unchanged. One read-only SQL statement resolves required columns; timeout target 5 s; 503 on failure, no error/secret in response, no-store. | Local mock PASS; actual Turso pending |
| PH-DB-001 | Reference base schema, three indexes, local exclusive-create initializer; existing public and weekly migrations reused; read-only production schema inspection SQL. | Fresh SQLite PASS; production schema/migration HOLD |
| PH-SEC-002 | Remove obsolete `api.py` from active tree; copy only active API modules into Docker image. Original ZIP and Git history retain old source. | Static check PASS; image build pending |
| PH-CICD-001 | GitHub Actions on PR, main and dev/** pushes, manual run; Python 3.10/3.13 matrix, Node 22, pytest, Node tests, mocked Chromium GUI. No deploy job. | Local equivalent PASS on 3.13; actual CI pending |
| PH-CICD-001 | Pin direct active runtime/test dependencies to versions tested locally; old libsql-client removed from runtime, retained for legacy maintenance utility in separate requirements-tools.txt. | Local PASS; fresh install, full transitive lock, dependency vulnerability review and 3.10 pending |

The original historical `requirements_preorder.txt` and `update-covers.py` are retained. The latter is not part of CI or the API image and may change database records if run; do not run it during DEV 1 testing.

## Monitoring contract

- `GET /ping`: unchanged response, no database access (existing cron/monitor compatibility).
- `GET /health/live`: HTTP 200 `{"status":"ok"}`, process health only.
- `GET /health/ready`: HTTP 200 `{"status":"ok"}` or 503 `{"status":"unavailable"}`. Checks four base tables and required columns, plus public tables if `PUBLIC_LAUNCH_ENABLED=true`, plus weekly table if `CRON_SECRET` is set. No records returned; one SELECT with LIMIT 0 plus stream cleanup. Readiness is public and makes DB requests; choose a modest polling interval (e.g. 1–5 min) and use existing edge controls where appropriate. Not an exhaustive DB audit; does not prove write permissions, correctness of constraints, actual availability of IGDB/Telegram, or performance. Five seconds is the async probe deadline, not a hard end-to-end SLA including scheduling, cleanup and HTTP network latency.
- Keep existing monitoring and Telegram cron unchanged until staging verification. Do not configure production readiness yet.

## Reference database — not a production migration

From the repository root, use a new local filename:

```bash
python tools/init_reference_db.py reference.sqlite
```

This creates nine application tables, the indexes, and SQLite's internal sqlite_sequence; no users or example data. An existing file or symlink is refused. This SQLite file is for schema and simulated-HTTPS tests; the running API still needs Turso HTTPS (it does not accept a SQLite file URL). No startup migration or production connection is introduced. Base schema derives from the existing regression fixture and API contracts, with three reference indexes. Foreign keys, production constraints, triggers, historical columns and indexes are not inferred. Do not apply 0001_reference_baseline.sql to an existing database; it is deliberately not idempotent. Inspect the real schema separately using migrations/inspect_existing_readonly.sql with authorized read-only access. Review outputs privately and take a verified backup before any subsequent production change. A migration/restore plan for the real Turso database remains open.

## Local verification (isolated)

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q tests/test_preorder_https.py tests/test_foundation.py tests/test_deployment_paths.py
node tests/pwa_logic.test.cjs
node tests/redirects.test.cjs
node tests/recovery.test.cjs
python -m playwright install chromium
python tests/test_browser_inline.py
```

Python 3.13 and Node 22 were available for the local test. Chromium is either `/usr/bin/chromium`, the Playwright-installed browser, or `PH_CHROMIUM_PATH` if explicitly configured. The GUI test intercepts network traffic and uses a mock API. The existing physical-host / HTTP-browser test `python tests/test_browser_launch.py` is not part of the CI gate and was blocked in the prior audit environment; it still needs a native browser smoke on an authorized local/staging environment. No live API, Turso, Telegram, IGDB or user accounts should be used for testing. **The unchanged frontend's `v3/config.js` still points at production.** For a manual preview use demo mode `/v3/index.html?demo=1` without real credentials; for integrated testing set up a separate staging configuration and database first. Do not point a development client at production.

## Safe Git integration

Use a clean checkout of the exact source snapshot, confirm `git rev-parse HEAD`, and branch from the intended commit. Do not overwrite a newer main with the ZIP. A patch is supplied separately, intended for the given baseline. From repo root:

```bash
git status --short
git switch -c dev/3.3-dev1
git apply --check /path/to/PreorderHub-3.3-DEV1.patch
git apply --index /path/to/PreorderHub-3.3-DEV1.patch
git diff --cached --stat
git diff --cached --check
git commit -m "Preorder Hub 3.3 DEV1: foundation and health checks"
```

Check GitHub/Render/Cloudflare auto-deployment settings before pushing; only push a development branch if it cannot trigger production deploy. No automatic release/deploy in the supplied workflow. If applying via ZIP overlay instead, explicitly remove old `api.py` with Git and include the hidden `.github` directory; patch is preferable. If HEAD differs from the base, do not force the patch; inspect differences first. The original source ZIP remains rollback material. Production rollback not tested; no production DB migration in DEV 1.

## Results and release gate

- Local Python: 41/41 (27 original API regressions, 11 foundation tests, 3 deployment path tests), run against fresh reference SQLite via simulated Turso HTTPS.
- Node: 24 PWA groups, 45 redirects, 2 recovery cases, JS syntax PASS.
- Chromium: inline/mock rendering and account flows PASS; not real HTTP or native Android installation.
- Docker not available; actual image, dependency resolution in a clean Python 3.10 env, GitHub Actions execution, production schema and live integrations not verified. Direct pins only, not a full hash-locked environment. No vulnerability scan or performance/load tests.

GO for further isolated development, HOLD for production deployment. DEV 2: history of actual purchases and optimistic locking for edits, including old frontend compatibility, migration strategy and conflict handling. Session revocation/CSP belong to DEV 3. No changes to purchase, editing, authentication, user data or frontend behavior in DEV 1 (except new health endpoints). Earlier known loss of purchase history and stale edit behavior are not fixed here.
