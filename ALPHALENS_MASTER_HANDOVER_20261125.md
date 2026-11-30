# AlphaLens Master Handover

Checkpoint: 2026-11-25, Asia/Kolkata
Status: recovery and development stopped; production certification not started.

## Operating constraints

- Preserve AlphaLens source, uncommitted work, databases, research, evidence, backups, and Docker metadata.
- Protect ShadowSwap, AI Blackbox, Peakcut, VerifyX, Canary, and unrelated projects.
- No root credentials, credential disclosure, force-pushes, destructive database operations, architecture redesign, paid cloud resources, or unapproved uploads.
- The repository operating manual remains authoritative: one approved phase at a time, chronological research validation, auditable/reproducible evidence, and explicit human review for semantic ambiguity.

## Completed work and decisions

### Storage and cleanup

- Audited Colima, Lima, Docker Desktop, AlphaLens repositories, dependency trees, databases, research, and evidence.
- Permanently removed only previously approved reproducible dependency trees and temporary recovery artifacts moved to Trash. The entire macOS Trash was not emptied.
- Removed approximately 1.3 GiB of approved dependency material. Original virtual disks, databases, source, evidence, backups, and unrelated projects were preserved.
- The 30–45 GiB target was not safely achievable because Colima remains stopped and its Docker storage contains unique persistent data.

### AWS and S3

- IAM Identity Center profiles: alphalens-admin for administrative setup and alphalens-backup for backup operations. Neither used root credentials.
- Permission set created and verified: AlphaLensBackupOperator.
- Existing destination: bucket alphalens-backup-853257230746-ap-south-1, region ap-south-1, prefix alphalens/.
- Bucket controls: versioning enabled, SSE-S3 AES256 default encryption, public access blocked, BucketOwnerEnforced, TLS-only policy.
- Migrated and checksum-verified 32 existing backup/research files, initially totaling 98,899,170 bytes.
- Removed only the exact 14-version placeholder-key upload after corrected objects were verified.
- Current S3 checkpoint: 37 objects, 115,060,193 bytes.
- Verified encrypted upload/download checksum equality, unencrypted upload denial, outside-prefix list denial, and backup-role deletion/admin restrictions.
- No AWS upload occurred in the final checkpoint.

### Database backup and restore

Previously verified isolated PostgreSQL restores:

- alphalens-production-0040-20261005.dump: 65 application tables.
- alphalens-production-pre-release-20261003.dump: 64 application tables.
- local-alphalens-postgres-1-20261008.sql.gz: 59 application tables and one Alembic version row.
- PostgreSQL 18 dump conversion used pg_restore 18.6; only unsupported transaction_timeout was filtered. SQL restore filtering was limited to isolated role/database creation.
- Restore clusters were isolated, stopped, and temporary directories removed.
- The pre-existing Homebrew PostgreSQL server was never used as a restore target.

### Private recovery artifacts

- Private S3 repository-recovery prefix: alphalens/repository-recovery/20261124T182956Z/.
- Tracked diff patch: 14,645,704 bytes.
- Untracked source archive: 1,504,643 bytes.
- Manifest: 315 bytes.
- Reconstruction passed: patch applied cleanly; 53 untracked entries and 668 reconstructed files verified.
- Screening excluded .env*, databases, evidence, research, backups, patches, compose files where appropriate, and Canary content. Secret values were never printed or uploaded.

### Canonical repository

- Canonical base selected by evidence: /Users/sonalingowda/alphalens-rebuild-20261105, commit 3697f6d65ad42935cfbcce25dd318c7f7bfb9793.
- Basis: newer verified readiness, historical opportunity, feed-status, abort/isolation, and local-runtime behavior supported by architecture docs, Git history, and tests.
- Older local dashboard/feed behavior conflicts semantically with the newer implementation and was preserved privately rather than merged by guesswork.
- GitHub recovery branch: recovery/source-reconciliation-20261125.
- Public recovery commit: 4936d549d52ad9321b1d7415e7aa747a03292a86.
- Canonical focused tests: 2 files, 15 passed. Active local tests under Node 22: 2 files, 12 passed.

## Offline Colima ext4 recovery

Original disk: /Users/sonalingowda/.colima/_lima/_disks/colima/datadisk.

Successful read-only method:

- hdiutil attach -nomount -readonly -imagekey diskimage-class=CRawDiskImage <datadisk>
- gpt -r show -l <datadisk>
- /opt/homebrew/opt/e2fsprogs/sbin/debugfs -R 'stats' /dev/disk5s1
- /opt/homebrew/opt/e2fsprogs/sbin/e2fsck -n /dev/disk5s1
- hdiutil detach /dev/disk5

Results:

- GPT partition 1 begins at sector 2048 and appeared as /dev/disk5s1.
- ext4 label: lima-colima; recorded last mount: /var/lib/containerd.
- Approximately 38.7 GiB used and 2.2 GiB free in the ext4 filesystem.
- Filesystem reported three historical errors and a free-block mismatch.
- e2fsck -n was read-only; no repair was run.
- Docker daemon and application containers were never started.
- Every read-only attachment was ejected.

## PostgreSQL volume inventory

All paths are inside the original image under /docker/volumes/.../_data. Sizes are logical file totals measured by read-only debugfs; temporary extracted allocation was measured sequentially and then removed.

| Volume path | Version | Logical size |
|---|---:|---:|
| /docker/volumes/alphalens_postgres_data/_data | 16 | 100,581,155 bytes |
| /docker/volumes/alphalens_research_20261001_pgdata/_data | 16 | 68,534,057 bytes |
| /docker/volumes/alphalens-demo_postgres_data/_data | 16 | 217,481,089 bytes |
| /docker/volumes/alphalens-localhost-20261022-postgres-data/_data | 16 | 70,614,913 bytes |
| /docker/volumes/alphalens-ops-20261024_alphalens_ops_postgres_20261024/_data | 16 | 90,931,951 bytes |
| /docker/volumes/alphalens-rehearsal-postgres-20261112-data/_data | 16 | 298,529,036 bytes |
| Total |  | 846,672,201 bytes / approximately 807.5 MiB |

All six PostgreSQL system identifiers were distinct. No exact duplicate cluster was proven. Names indicate separate production, research, demo, localhost, operations, and rehearsal environments.

## PostgreSQL locale blocker

The raw clusters contain Linux locale metadata such as en_US.utf8. macOS provides en_US.UTF-8 but does not recognize the exact stored name. PostgreSQL therefore rejects connections with database locale is incompatible with operating system.

The extracted copy was tested with config_file=/dev/null and a loopback-only Unix socket. No catalog workaround was applied because changing locale metadata could alter database semantics. The original image was never changed.

## Tools and versions

- macOS 26.6-arm64, Apple Silicon.
- Homebrew 7.0.16.
- Colima 0.10.3.
- Lima 2.2.0.
- Docker client 29.6.2; context colima; daemon not started.
- e2fsprogs/debugfs 1.47.4; approximately 7.8 MiB installed.
- Node 22.23.5; approximately 57 MiB for the formula plus dependencies.
- Initial Node runtime 20.20.0 was incompatible with the frontend tooling.
- PostgreSQL 16.12 Homebrew; pg_restore 18.6.

## Current repository and protected resources

- Active repository: /Users/sonalingowda/Downloads/alphalens.
- Branch: release/railway-0f7f460.
- HEAD: ac298508fc55c8c53756caf68d78ef3d48aff3e3.
- Existing uncommitted/untracked work remains untouched, including source, research/evidence documents, backend tests, frontend changes, and canary_repo/.
- Colima primary disk: /Users/sonalingowda/.colima/_lima/_disks/colima/datadisk, approximately 37 GiB actual usage.
- Colima boot disk: /Users/sonalingowda/.colima/_lima/colima/disk, approximately 1.5 GiB actual usage.
- Lima forensic disk: /Users/sonalingowda/.lima/alphalens-ext4-forensic-20261105t1705/disk, approximately 2.5 GiB.
- Docker Desktop raw disk: /Users/sonalingowda/Library/Containers/com.docker.docker/Data/vms/0/data/Docker.raw, approximately 5.1 GiB.
- Local backups: /Users/sonalingowda/alphalens-backups, approximately 77 MiB.
- ShadowSwap, AI Blackbox, Peakcut, VerifyX, Canary, and unrelated projects were not modified.

## Financial status

- No EC2, EBS, snapshot, NAT gateway, subscription, reserved instance, or other temporary recovery infrastructure was created.
- The AWS budget remains $10/month; no alert subscribers are configured.
- Cost Explorer showed effectively zero current service usage, with only negligible S3/data-transfer metering.
- The billing console reported promotional credits, but eligibility and expiration were not independently available through the authenticated APIs. Treat them as unavailable for planning.
- No new financial commitment was made. AWS budgets are not hard spending limits.

## Final process state

- No recovery disk is attached.
- No temporary recovery PostgreSQL server, pg_ctl, debugfs, hdiutil, Lima, Colima, or Docker recovery process remains running.
- A pre-existing Homebrew PostgreSQL 16 server remains at /opt/homebrew/var/postgresql@16; it was not created by recovery and was not stopped.
- Docker com.docker.vmnetd remains as a system helper; the Docker daemon and application containers were not started.
- Temporary extraction and restore directories were removed only after failed/verified use. Original disks and backups remain.
- Current Mac free space: approximately 4.8 GiB.

## Exact next steps for tomorrow

1. Read this document and ALPHALENS_RECOVERY_PROGRESS_20261125.md; do not repeat AWS setup, S3 migration, checksum verification, or historical restore tests.
2. Obtain explicit approval before starting any Linux runtime or copying raw database data again.
3. Preferred path: an isolated free Linux environment with PostgreSQL 16 and the matching en_US.utf8 locale, no Docker daemon, and no external network.
4. Extract one volume at a time, run logical dumps, checksum them, restore into separate PostgreSQL 16 clusters, and compare database/table/row counts and Alembic heads.
5. Compare system identifiers and logical contents before classifying duplicates or disposable data.
6. Keep conflicting dashboard implementations private until semantic review is documented.
7. Use Node 22 for frontend commands; do not install dependencies into the dirty active repository without approval.
8. Do not reclaim Colima, Lima, Docker Desktop, or database storage until durable recovery is independently verified.
9. Do not begin final production certification.

## Known verified checksums

- alphalens/research/evidence/expected_move_ridge_artifact.json: 58dd74d495fd4a634efdc7710be1aa590ee3e4538d3a010bdc8d74a6047ad491.
- alphalens/research/evidence/expected_move_binance_btcusdt_5m.json: f17dfdab0dfcaa1e24508d9484942eee6677c2e56ddb96869ce774e85ca80fbc.
- Corrected migration manifest: alphalens/manifests/corrected-20261124T180340Z.tsv.
- Repository reconstruction manifest: alphalens/repository-recovery/20261124T182956Z/alphalens-current-recovery-20261124T182956Z.tsv.

This handover contains no credentials, secret values, private keys, environment values, or database contents.

## Autonomous mission checkpoint — 2026-11-25

- Reused prior recovery evidence: six PostgreSQL clusters, 21 logical dumps, fresh-cluster restore verification, and existing AWS backup verification were not repeated.
- Added `ALPHALENS_DATABASE_RECOVERY_MANIFEST_20261125.sha256` with the exact 21 dump locations relative to `/Users/sonalingowda/alphalens-recovery-20261125` and their SHA-256 values.
- Current free space is approximately 6.3 GiB, versus approximately 5.6 GiB at this mission’s start. Original Colima, Lima, and Docker virtual disks remain preserved; no unverified unique data was deleted.
- Recovery branch `recovery/source-reconciliation-20261125` remains the canonical consolidated recovery branch at `4936d549d52ad9321b1d7415e7aa747a03292a86`; active dirty work was not reset or merged over.
- Repaired stale local pipeline harness lifecycle imports in `backend/scripts/run_live_ingestion_pipeline.py` and `backend/scripts/run_memory_pipeline.py`.
- Backend, frontend, and real-data in-memory pipeline checks passed. Final production certification remains explicitly prohibited and was not started.
- Full evidence and remaining blockers are in `ALPHALENS_AUTONOMOUS_EXECUTION_REPORT_20261125.md`.

## Source preservation checkpoint — 2026-11-29

- Publishable application code and tests were committed on `recovery/source-preservation-20261129`; exact commit and remote verification are recorded in the GitHub checkpoint report below.
- All other modified and untracked work remains local and untouched. Excluded categories: private research/provenance/evidence, recovery and storage reports/manifests, generated validation results, expected-move research script, environment examples/configuration, patch files, and the nested `canary_repo/`.
- Remaining tasks: (1) owner review of source-preservation commit, (2) separately review private work for future disposition, (3) establish independent physical recovery storage, (4) verify database-backed E2E on a disposable PostgreSQL target, (5) resolve dashboard semantic conflicts with explicit review, and (6) perform production certification only after explicit owner approval.
- No force-push, deployment, cloud spend, deletion, or production certification occurred.

## Canonical source reconciliation checkpoint — 2026-11-29

- Dedicated integration branch created from canonical baseline `4936d549d52ad9321b1d7415e7aa747a03292a86`: `integration/source-reconciliation-20261129`.
- Reconciliation source was limited to recovered commit `1ae050c52f551880112e1ad1379d2db8154ae174`. The 21-file comparison was screened individually; newer dashboard rail/history/readiness contracts and lifecycle-safe polling were retained.
- Effective source delta on the canonical baseline: pipeline harness wiring in `backend/scripts/run_live_ingestion_pipeline.py` and `backend/scripts/run_memory_pipeline.py`, recovered expected-move validation source and strict close-price checks, the engineering fixture identity label, and frontend transient-detail regression coverage. The remaining recovered files were already equivalent or were resolved to canonical implementations.
- Backend regression: **PASS** — `1003 passed, 30 skipped, 502 subtests passed`; two dependency deprecation warnings remain.
- Frontend regression: **PASS** — `8 test files passed, 41 tests passed`; TypeScript `typecheck` **PASS**.
- PostgreSQL repository integration: **PASS** — 3 tests passed against isolated local PostgreSQL on private port 55459.
- Database-backed real-data E2E: **PASS** — Binance public REST supplied 1,000 BTCUSDT 5-minute candles; 1,000 `MarketSnapshot` aggregates persisted; newest completed snapshot was read back by `/markets/live` with `complete: true`, provenance, and `available_at=2026-11-29T10:55:00.999Z`; all 15 real-data pipeline stages completed through opportunity detail.
- Runtime/API checks: **PASS** — readiness reported PostgreSQL, Redis, and schema ready; frontend `/local-login` returned HTTP 200; opportunities endpoint returned a valid empty assessment-only feed without fabricated records.
- Limitation: the standalone real-data verification runner uses PostgreSQL for market snapshots and in-memory repositories for downstream pipeline artifacts. This was recorded rather than represented as full downstream PostgreSQL persistence.
- Concrete failures fixed during reconciliation: missing recovered expected-move script, non-fail-closed close-price lookup, and missing engineering-fixture identity label. No private data, cloud resource, deployment, or remote branch was modified.
- The pre-reconciliation dirty worktree, including private reports/evidence and `canary_repo/`, remains preserved in local stash/untracked state and was not published.

## Final integration closure checkpoint — 2026-11-29

- Screened integration commit `7972d42c14e4cd6640a06a1b1e114e37a69c0f3f` and final closure commit `599c41b305591367e28f2d0809d07d81d9aa6b62` were published to `origin/integration/source-reconciliation-20261129`; the final local and remote refs match exactly.
- Automatic deployment review: `.github/workflows/backend.yml`, `frontend.yml`, and `containers.yml` run CI/build validation on push; the container workflow uses `push: false`; no production deployment workflow or `--prod`/promotion trigger was found. The linked Vercel Git integration does create a preview check for this non-production branch, visible as a pending `Vercel` status on the commit. Vercel team inspection was blocked by team-scope authorization; no authorization, promotion, production deployment, or cancellation was attempted.
- Production persistence inspection: `build_runtime_pipeline()` constructs PostgreSQL repositories for market snapshots, feature snapshots, market context, detection, evidence, opportunity assessment, plans, qualification, scoring, ranking, lifecycle, dashboard, detail, explanations, and notifications. The earlier persistence limitation belonged to the standalone verification runner, not the production runtime.
- Full production-wiring E2E: **PASS** against fresh isolated PostgreSQL/Redis. Binance supplied 1,000 real BTCUSDT 5-minute candles; all 1,000 market snapshots persisted with revision-one canonical hashes. The production pipeline replayed the newest snapshot idempotently and returned `NO_CANDIDATE` on both runs. Applicable artifacts persisted: market snapshot, feature snapshot, market context, and detection attempt. No downstream artifacts were fabricated for the legitimate no-candidate result.
- E2E invariants: **PASS** — 1,003 immutable aggregates total, no duplicate logical groups, all rows revision 1, all canonical hashes length 64, transaction-backed writes, and restart retrieval preserved the newest snapshot and API contract.
- Restart/API/dashboard checks: **PASS** — after stopping and restarting the isolated application, readiness reported PostgreSQL/Redis/schema ready; `/markets/live` returned the same snapshot, provenance, result hash, and complete status; opportunities returned the same valid empty assessment-only feed; frontend returned HTTP 200. Opportunity detail was correctly not applicable because no opportunity existed.
- Skipped-test investigation: **PASS/JUSTIFIED** — 12 PostgreSQL/queue/research/thesis tests previously skipped were enabled and passed against the isolated database. The remaining 18 transfer/bootstrap/restore tests remain justified skips because their approved closure/release manifests and dedicated disposable targets are absent; no substitute fixture was fabricated.
- Readiness: **PASS** — backend full regression 1003 passed/30 justified skipped/502 subtests; frontend 41 tests passed; TypeScript, ESLint, Ruff, Python compile, production build, Actions lint, ShellCheck, and both Compose configurations passed with non-secret placeholders.
- Security: **PASS for production dependencies** — Next.js and eslint-config-next advanced from 16.4.3 to 16.4.6; `npm audit --omit=dev --audit-level=high` reports zero vulnerabilities. Full dev-tree audit still reports 19 tooling/transitive advisories and non-force audit remediation failed; no `--force` upgrade was applied. `pip-audit` was not installed and is recorded as not run.
- Execution evidence is retained privately in `/private/tmp/alphalens_full_postgres_e2e.json` and the isolated state directory `/private/tmp/alphalens-final-integration-20261129`; the stack was stopped without deleting its state. No private research, recovered database, disk, unrelated project, cloud resource, or production deployment was modified.

## Final closure checkpoint — 2026-11-29

- CI container workflow repair: **PASS** — supplied all production Compose validation variables as CI-only non-secret placeholders, corrected backend/frontend image tags to `1.0.0`, matched the frontend runtime and build-time Clerk configuration, and preserved `push: false`. Base and production `docker compose config --quiet`, resolved-image inspection, `actionlint`, and `git diff --check` passed.
- Container execution: **PASS on isolated GitHub runner / BLOCKED locally** — final run [46259099175](https://github.com/Sonalingowda/alphalens/actions/runs/46259099175) built backend and frontend images, started PostgreSQL, Redis, backend, worker, and frontend, passed service health/wait checks, and passed API/frontend connectivity. Local Docker execution remains unavailable because the Colima daemon is stopped; protected local storage was not started.
- GitHub Actions: **PASS** — final commit’s Backend, Frontend, and Containers workflows all completed successfully. The first container run exposed missing frontend runtime configuration; the second exposed missing Docker build arguments; the third exposed invalid placeholder format; each was corrected and the final run passed. No production deployment trigger is present in the inspected workflows; the container workflow does not push images.
- Dependency closure: **PASS for production / BLOCKED for Python audit / FAIL for complete development closure** — production npm audit has zero high-severity findings after the Next.js security update. The full npm tree still reports 19 development/transitive advisories; non-force lockfile remediation failed and no forced upgrade was applied. `pip-audit` is unavailable and was not run.
- Production configuration and secret handling: **PASS for static validation** — required production variables are fail-closed in the Compose overlay, placeholder validation does not persist credentials, and no secret values are committed or printed. Deployed-preview authentication and authorization remain **BLOCKED** by Vercel team-scope authorization.
- Real-data application verification: **PASS with legitimate NO_CANDIDATE** — the isolated PostgreSQL/Redis production-wiring run fetched and persisted 1,000 Binance BTCUSDT 5-minute candles, replayed idempotently, preserved canonical hashes/provenance and restart retrieval, and returned no candidate on both runs. Candidate-dependent opportunity detail and notification delivery are **NOT RUN** because no legitimate opportunity was produced; no opportunity was fabricated.
- Regression/readiness: **PASS** — backend `1003 passed, 30 justified skipped, 502 subtests`; frontend 41 tests; TypeScript, ESLint, Ruff, Python compile, production build, ShellCheck, Actions lint, Compose validation, and the enabled PostgreSQL/queue/research/thesis tests passed. Remaining 18 transfer/bootstrap/restore skips are justified by absent approved closure/release manifests or dedicated disposable targets.
- Data protection/storage: **PRESERVED / NOT RUN** — original databases, disks, private research, evidence, and `canary_repo/` remain untouched. Independent new backup creation, temporary-evidence migration, storage reclamation, and repository consolidation were not performed because targets/approval were not established and deletion risk is out of scope.
- Production infrastructure and launch: **BLOCKED** — Vercel authorization, Railway deployment configuration, production database/Redis access, AWS cost remediation, owner deployment approval, production deployment, production connectivity, and production smoke tests were not available or authorized. No paid resource, deployment, or force-push was performed.

## Final blocker resolution and storage checkpoint — 2026-11-29

- Local Clerk boundary fix: **PASS** — `AppShell` receives the server-resolved local-only flag, and `/auth-check` renders a local owner status component without invoking Clerk hooks. Production retains the `ClerkProvider` path. Commit `ea8823049661a7eea4c713fbd1ef85cb2f5c7ac9` is published to `origin/integration/source-reconciliation-20261129`.
- Local browser acceptance: **PASS** — Playwright completed loopback login, dashboard load, dashboard navigation, and Auth Check navigation without the prior provider error. Isolated local readiness reported PostgreSQL, Redis, and schema ready. Application health/dashboard endpoints returned the existing `ARTIFACT_UNAVAILABLE` 503 because no verified production artifact is mounted.
- Verified Binance replay: **PASS for candidate and upstream persistence; legitimate ranking exclusion** — Binance archive `BTCUSDT-5m-2026-10.zip` SHA-256 `c7f1aaa8f8b709eab248d447c8f54e60dfc2134909db6fe9ec31408fd8d63490` contained 8,928 candles. Unchanged EMA/RSI policy scanning found 5,452 condition hits; runtime detection produced a real candidate at `2026-10-01T02:35:00Z`. Isolated PostgreSQL retained 600 market snapshots and feature, context, detection, evidence, plan, opportunity, qualification, score, and ranking artifacts. The quality gate excluded score 50 below its unchanged minimum 55, so lifecycle, notification, and dashboard artifacts were correctly not emitted.
- Restart durability: **PASS** — after stopping and restarting the isolated stack, 610 immutable runtime aggregates remained retrievable and readiness returned HTTP 200.
- npm remediation: **ASSESSED / NOT ACCEPTED** — controlled `shadcn` 4.23.1 reduced advisories from 19 to 12 but caused broad unrelated lockfile churn and changed the exact pin; the attempt was reverted. No force upgrade or advisory suppression was used.
- Storage migration/reclamation: **BLOCKED / NOT RUN** — 40 local dump/SQL artifacts were inventoried at 150.97 MiB; recovered archive trees contain 9 non-template database dumps at 33.51 MiB. No independent external volume is mounted, only about 8.9 GiB local free space is available, and Colima is stopped with about 37 GiB in its VM disk. No backup upload, deletion, or reclamation was attempted.
- New evidence is privately retained and checksum-verified under `/Users/sonalingowda/alphalens-recovery-20261125/execution-evidence-20261129`. No production deployment, cloud spend, private-data publication, force-push, or unrelated-project change occurred.

## Artifact and storage closure checkpoint — 2026-11-30

- Artifact investigation: **BLOCKED/REJECTED** — the current `alphalens` database has no `ACTIVE` inference artifact, explaining `ARTIFACT_UNAVAILABLE`. The old `alphalens_final_verify_20261003` database contains one internally hash- and lineage-valid artifact (`a6576881-77d2-4947-a8b6-5b3707d8e76a`), but its verified scope is BTC/USD/1d with 12 legacy features and pipeline 1.1.0; it is incompatible with the current BTCUSDT/5m runtime and was not mounted or promoted.
- Browser dashboard sweep: **PASS** — local owner login, `/`, `/auth-check`, and `/markets/live` each returned HTTP 200 with no Playwright page errors. The UI truthfully reflects backend artifact unavailability.
- Historical replay: **NOT ADVANCED** — the prior verified Binance candidate replay remains bounded by the unchanged ranking quality gate and absent compatible approved artifact; no thresholds were lowered and no opportunity was fabricated.
- Container CI: **PENDING** for head `4ae65e18c0e7b636ce96751f1e696cca8d9a63f2`; Compose validation and backend/frontend image builds passed, while infrastructure startup/connectivity had not completed at the last check. The previous container run for `ea8823049661a7eea4c713fbd1ef85cb2f5c7ac9` completed successfully.
- Backup plan: **PREPARED/NOT EXECUTED** — 21 recovered dumps total 35,156,529 bytes / 33.527879 MiB; 40.233455 MiB is the minimum recommended destination capacity with a 20% working margin. The plan specifies recipient-authorized encryption, encrypted-archive checksum, independent transfer, and isolated restore verification.
- Free private storage: **BLOCKED** — no external volume is mounted; `~/Library/CloudStorage` is approximately 1.3 MiB and `~/Library/Mobile Documents` approximately 40 KiB. No upload, billable operation, disk deletion, or Colima reclamation occurred.

## Production artifact closure checkpoint — 2026-11-29

- Compatible artifact decision: **BLOCKED** — the current database has no active inference artifact. The only internally hash- and lineage-valid active artifact found in recovered verification data is legacy BTC/USD/1d Ridge with 12 features and pipeline 1.1.0; it is incompatible with the current BTCUSDT/5m five-feature contract and was not mounted or promoted.
- Compatible data integrity: **PASS, insufficient for promotion** — the verified BTCUSDT/5m development file contains 17,280 contiguous, strictly increasing 5-minute candles from 2026-07-14 through 2026-09-12, with no duplicate timestamps and finite OHLCV. Its manifest records only 60 days, no fitting, no protected-test access, unavailable raw source, and unbound runner identity.
- Reusable implementations: the research-only expected-move walk-forward script and legacy Ridge packaging implementation were inspected. The former uses a 17-feature research schema; the latter packages BTC/USD/1d. Neither produces the current approved BTCUSDT/5m promotion envelope.
- Training and validation: **NOT RUN by design** — existing evidence fails the immutable minimum data/protected-validation gates before fitting. No thresholds, feature definitions, chronology rules, or acceptance criteria were weakened; no unapproved artifact was generated or promoted.
- Governance: **FAIL for promotion / BLOCKED for closure** — the required 365-day history, source coverage, 25,000 development labels, protected 8-week test, adequacy, independent review, and complete provenance evidence are not available.
- CI: **PASS** — Backend, Frontend, and Containers workflows are green on published head `a2a4e9a6b99ca7da6bd2bfa8e38c044fdbba6daa`.
- Detailed private evidence is retained at `artifact-training-assessment-20261129.md`; no production deployment, cloud expenditure, private-data publication, legacy-artifact mounting, or protected-storage deletion occurred.

## Final model development mission checkpoint — 2026-11-29

- Scientific scope decision: **BLOCKED before acquisition** — the frozen Candidate C acquisition policy is Kraken-only and explicitly prohibits substituting Binance or mixing venues without a new approved policy version. The requested Binance BTCUSDT/5m path therefore cannot be used for confirmatory training under the current governance.
- Acceptance compatibility: **BLOCKED** — Candidate C’s frozen gates are class-label gates, while the current BTCUSDT/5m contract defines a continuous absolute-forward-log-move target. No approved end-to-end acceptance protocol exists for this contract; thresholds and definitions were not inferred or changed.
- Model development: **NOT RUN** — no Binance archive was downloaded, no model was fitted or tuned, no protected data was accessed, and no artifact was packaged, mounted, promoted, or deployed.
- Reusable implementation review: the 17-feature research walk-forward script, legacy BTC/USD/1d Ridge packager, and fail-closed five-feature contract were identified; none is a complete authorized compatible promotion path.
- CI: **PASS** — Backend, Frontend, and Containers all passed on published head `d3b1030df9a193758bb33d2142e1aeb7505735a9`; the prior Frontend unhandled-error rerun passed without source changes.
- New private evidence: `model-development-mission-20261129.md`. Further work requires explicit approval of a Binance BTCUSDT/5m quantitative policy and promotion criteria.

## AWS security and migration preparation checkpoint — 2026-11-30

- AWS identity: **PASS** — profile `alphalens-new` authenticated to account `828573071280` in `us-east-1` with temporary STS credentials; no root or permanent credentials used.
- Least privilege: **BLOCKED** — the assumed `AccountFullAccessRole` has AWS-managed `AdministratorAccess`; a read-only Agent Toolkit proxy mode is available, but no IAM role or policy was modified. Organization SCPs explicitly deny RDS, ElastiCache, ECR, Lambda, SageMaker, CloudFormation, and account-alias reads; SCP documents were not readable by this profile.
- Migration preparation: **PASS / NOT EXECUTED** — reused the existing 21-dump manifest and checksums. Selected dumps, research, and execution evidence total 124,211,258 bytes / 118.457086 MiB; 20% working capacity is 149,053,510 bytes / 142.148503 MiB. No bucket, object, key, resource, or upload was created.
- Policy preparation: **PASS / DRAFT ONLY** — private un-applied S3 backup, EC2 inspection, and SageMaker observation policies are retained with the migration plan. The backup draft excludes delete permission and requires TLS/SSE-S3 under a dedicated prefix.
- Cost plan: **PASS / ZERO SPEND** — no AWS compute or managed database/cache was created. S3 storage at the prepared size is negligible and remains an estimate only; no charge or credit consumption occurred.
- Mac reclamation: **BLOCKED / NOT RUN** — independent backup and unique-data verification remain prerequisites. Original disks, databases, evidence, and unrelated repositories were preserved.
- Credit-earning/use plan: **PREPARED / NOT EXECUTED** — credits are a spending balance, not an earned-resource mechanism. No compute, managed database, cache, or upload activity was started; any future S3 or bounded compute use requires explicit authorization, cost guardrails, and cleanup evidence.

## Secure backup execution readiness checkpoint — 2026-11-30

- Policy validation: **PASS** — the three individual S3/EC2/SageMaker IAM drafts returned no IAM Access Analyzer findings. The drafts remain un-applied.
- Unique-data reconciliation: **PASS** — 29 non-empty files in `/Users/sonalingowda/alphalens-backups` are not hash-equivalent to the selected recovery/research/evidence set; two zero-byte duplicates were excluded. Complete proposed backup source is 204,591,267 bytes / 195.113437 MiB; recommended 20% working capacity is 234.136124 MiB.
- Execution readiness: **READY FOR AUTHORIZATION / NOT EXECUTED** — one consolidated procedure specifies a private S3 bucket, public-access blocking, BucketOwnerEnforced ownership, versioning, SSE-S3, TLS-only access, client-side encryption, restricted prefix permissions, checksum upload/download, isolated restore, and no automatic deletion.
- Required owner inputs: exact bucket or approved existing bucket ARN, restricted-role trust principal ARN, client-side encryption recipient public key, independent-destination confirmation, and capacity approval. The `age` binary is not installed locally.
- Storage reclamation: **BLOCKED / NOT RUN** — independent backup and isolated restoration must pass first. Original disks, databases, recovery data, evidence, and unrelated projects remain preserved.
- Detailed private procedure: `aws-secure-backup-execution-authorization-20261130.md`; no AWS write, upload, IAM change, paid upgrade, advanced feature, or production change occurred.

## Backup execution gate checkpoint — 2026-11-30

- Execution result: **STOPPED BEFORE WRITE** — STS identity remained account `828573071280` with temporary credentials and Cost Explorer reported estimated November spend of `$0.00`.
- Security/billing blockers: Free-plan credit eligibility was not independently verifiable through the installed CLI; no external volume or independent encryption-key recovery destination was available; `age` was not installed and no key was generated.
- Non-actions: no bucket, IAM role, policy, key, archive, upload, restore, lifecycle rule, or local deletion occurred. Original data and unrelated projects remain preserved.
- Private evidence: `aws-backup-execution-gate-20261130.md`; execution remains ready only after the two genuine authorization inputs are resolved.

## Backup blocker resolution checkpoint — 2026-11-30

- External storage: **BLOCKED** — no external disk is mounted and `/Volumes` contains only the system volume; independent backup creation was not attempted.
- Local encryption tooling: **PASS** — `age` v1.3.2 installed through Homebrew; no key was generated because independent key recovery is not yet available.
- AWS Support: **PREPARED / NOT SENT** — private inquiry draft requests confirmation of Free plan status, `$120` promotional-credit eligibility, backup service coverage, and disclosure of prior account `960328030812` versus target account `828573071280`.
- Non-actions: no AWS write, bucket, IAM role, encryption key, archive, upload, download, restoration, or deletion occurred.
- Private evidence: `aws-support-free-plan-credit-inquiry-20261130.md`; originals and unrelated projects remain preserved.

## AWS-first execution continuation checkpoint — 2026-11-30

- AWS eligibility/support: **BLOCKED** — target identity remains verified, but the AWS Support API requires Premium Support; no eligibility confirmation or AWS write was attempted.
- Safe Mac reclamation: **PASS** — npm cache garbage collection/cleanup and age-specific Homebrew cleanup reclaimed 3.324493 GiB. Colima, Lima, Docker Desktop data, recovery databases, research, evidence, backups, repositories, and unrelated projects were preserved.
- Frontend CI defect: **FIXED LOCALLY** — added global Testing Library cleanup to prevent React work after jsdom teardown. Local frontend tests (41), typecheck, and lint pass. The fix is pending publication/CI verification.
- Development advisories: **OPEN** — the existing 19 development/transitive npm advisories remain; no forced upgrade or suppression was applied. Production dependency checks remain previously green.
- Scientific protocol: **PREPARED / OWNER APPROVAL REQUIRED** — private Binance BTCUSDT/5m protocol draft records provider, continuous target, five-feature contract, chronology, walk-forward, protected holdout, economics, reproducibility, and independent-review gates. No acquisition or fitting occurred.

## Fixed tracker continuation checkpoint — 2026-11-30

- Container CI: **PENDING** — Backend and Frontend passed on `f04f45b`; Containers was still running at the last check.
- Development dependency closure: **RISK ACCEPTANCE PREPARED / NOT CLOSED** — the non-force `npm audit fix --dry-run --package-lock-only` reproduced npm's `edgesOut` failure without lockfile changes. Nineteen development/transitive advisories remain; production dependency checks remain green. Private risk acceptance records the bounded development-only exposure and owner-acceptance requirement.
- AWS Support path: **PREPARED** — Free-plan account/billing inquiries can be submitted without Premium Support through Support Center → Create case → Account and billing. The prepared inquiry discloses account `828573071280` and prior account `960328030812`; no case was submitted by the CLI.

## AWS Support and final CI checkpoint — 2026-11-30

- AWS Support case: **SUBMITTED / PENDING** — case `179605561800562` was submitted by the owner for Free-plan and promotional-credit eligibility. No duplicate case, eligibility recheck, AWS write, paid upgrade, or advanced-feature activation was performed.
- CI: **PASS** — Backend, Frontend, and Containers all passed on published commit `bcaacc3fad5afaeb582fd13b1ae905b407e6a4df`. The Frontend teardown fix is confirmed in CI.
- Scientific protocol: **FINAL OWNER-APPROVAL DRAFT** — the private Binance BTCUSDT/5m protocol freezes provider scope, completed-candle chronology, continuous target, five-feature contract, fold-local preprocessing, walk-forward/baseline evaluation, economic/regime/calibration checks, protected holdout custody, reproducibility, independent review, and separate promotion approval. No research data or model was run.
- Development security: **RISK ACCEPTANCE OPEN** — 19 development/transitive advisories remain after non-force remediation reproduced npm `edgesOut`; no forced upgrade or suppression was used. Production dependency checks remain green.
- Fixed tracker IDs are preserved; no new checkpoint was created. AWS writes, model training, promotion, deployment, and data deletion remain blocked pending their existing approvals.

## Owner research and engineering approval checkpoint — 2026-11-30

- Checkpoint 04: **CLOSED WITH RESIDUAL RISK** — production images exclude development dependencies; CI permissions are read-only; container push is disabled; development servers are not exposed; fork-originated PR jobs now skip instead of executing untrusted code; advisory monitoring triggers and risk controls are documented. Nineteen development advisories remain owner-accepted residual risk.
- Checkpoint 05: **RESEARCH POLICY APPROVED / PRODUCTION DISABLED** — separate Binance BTCUSDT/5m policy v1.0.0 freezes the five-feature continuous target, 365-day/99.5%/80%/25,000-label data gates, eight-week protected holdout, chronological walk-forward, fold-local preprocessing, purge/embargo, continuous decile and ESS requirements, compatible baselines, provisional model thresholds, economic scenarios, independent review, and non-promotion rules. Kraken Candidate C is unchanged.
- Execution remains gated: no protected holdout access, confirmatory training, artifact promotion, AWS write, deployment, notification, or deletion occurred.

## Checkpoint 06 exploratory execution — 2026-11-30

- Container CI: **PASS** — Backend, Frontend, and Containers completed successfully for `06a581a8d07606aa35e63c4e363911783d94a8f7`.
- Checkpoint 04: **CLOSED WITH RESIDUAL RISK CONFIRMED** — the CI result externally confirms the documented read-only permissions, fork-originated PR guard, non-publishing container workflow, and production exclusion of development dependencies. The 19 development advisories remain accepted residual risk under the recorded controls.
- Checkpoint 05: **COMPLETED — RESEARCH GOVERNANCE** — the owner-approved Binance BTCUSDT/5m policy is recorded separately from Kraken Candidate C; no quantitative definition was changed.
- Checkpoint 06: **EXPLORATORY RESEARCH COMPLETE / CONFIRMATORY GATE NOT PASSED** — 16 official development-only archives (5.56 MiB compressed) covered 365 days before the protected boundary with zero gaps and 105,115 valid labels. The five-feature Ridge implementation matched the production pipeline within 1e-9 on a 300-row comparison. Across 39 expanding walk-forward folds, Ridge MAE was 0.0013267988 and R² 0.1847355 versus ATR×1.5 MAE 0.0014739629/R² 0.0676231 and rolling-mean-50 MAE 0.0018202531/R² -0.7643680. The provisional +0.05 correlation-improvement gate versus ATR was not met (+0.0037); no artifact was packaged or promoted.
- Evidence: private `binance-development-20261130/exploratory-research-report-20261130.md`, `exploratory-results.json`, rerun, archive hashes, and source runner. Protected holdout, confirmatory training, economic acceptance, AWS writes, deployment, and deletion remain blocked or not authorized.

## Checkpoint 06 model-research diagnostics — 2026-11-30

- Exact ESS correction: 8,759 non-overlapping 60-minute blocks have ESS **175.30** under the frozen first-non-positive autocorrelation rule; raw-label ESS is **377.22**. The minimum observed seven-day validation-fold ESS is **5.50**, below the frozen 100 threshold. The earlier capped-lag estimate was corrected; no acceptance threshold was changed.
- Weak ATR correlation improvement is explained by baseline strength and bias correction: Ridge correlation `0.4315` versus ATR `0.4277` (+0.0037), while Ridge reduces MAE and negative bias. Ridge is learning volatility calibration more than new rank information.
- Diagnostics: monotonic pooled calibration; residual median absolute error `0.000922`, 90th `0.002692`, 95th `0.003818`, 99th `0.007938`; VIFs show high collinearity for Bollinger width `13.73` and rolling standard deviation `18.06`; ADX contribution is minimal. Full detail is in private `research-diagnostics.json` and the updated exploratory report.
- Additional 2024-10 through 2025-09 history is estimated at **5,539,262 compressed bytes** and is storage-feasible, but more history cannot fix the current fold ESS. A compliant fold-duration change and any alternative-model/alpha selection protocol require owner approval before execution.
- Checkpoint 06 remains **EXPLORATORY COMPLETE / CONFIRMATORY BLOCKED**. No protected holdout, alternative model, AWS write, artifact promotion, deployment, or deletion occurred.

## Checkpoint 06 expanded research — 2026-11-30

- **Expanded development executed under approval.** Added official October 2024–September 2025 archives; protected boundary stayed 2026-10-05 UTC and zero protected rows were read.
- **Nested validation:** two 180-day outer folds with 365-day minimum training, 90-day inner selection, fold-local preprocessing, and 250-candle purge. Outer fold ESS values were 109.67 and 169.55, above the frozen 100 minimum. Development ESS improved to 302.49 but remains below the frozen 2,000 minimum.
- **Candidates:** Ridge, Elastic Net, and Huber were run using the predeclared grids. Pooled MAE/R²/correlation: Ridge `0.0013481/0.1857/0.4314`; Elastic Net `0.0013337/0.1840/0.4293`; Huber `0.0012826/0.1569/0.4310`; ATR baseline `0.0015106/0.0541/0.4173`. Correlation improvements versus ATR were only `+0.0141`, `+0.0120`, and `+0.0137`; all fail the frozen `+0.05` gate.
- **Tail failure:** ATR outperformed all candidates at the 90th and 95th target tails. Candidate selections varied between folds, showing instability.
- **Disposition:** **Checkpoint 06 remains EXPLORATORY COMPLETE / CONFIRMATORY BLOCKED.** No candidate qualifies for artifact preparation or promotion. Evidence is private `expanded-research-report-20261130.md` and `expanded-research-results.json`; no AWS write, deployment, holdout access, or deletion occurred.

## Checkpoint 06 nonlinear research branch — 2026-11-30

- **Feature feasibility screen PASS / model fitting NOT RUN:** the existing library provides EMA/MACD/RSI, volume SMA, candle geometry, directional movement, statistical volatility, and research-only Parkinson/Garman–Klass implementations. The development-only screen found strongest descriptive correlations for Garman–Klass `0.42087`, ATR `0.40629`, realized-volatility-12 `0.40320`, and realized-volatility-60 `0.37322`; volume ratio and z-score were `0.08481` and `0.06798`.
- **Redundancy confirmed:** nine pairs exceeded absolute correlation 0.90, including Bollinger/rolling standard deviation `0.96136`, ATR/Garman–Klass `0.92252`, EMA-gap/MACD fraction `0.95175`, and 60-candle return/trend `1.0`. The five-feature production contract remains unchanged.
- **Amendment prepared:** private `nonlinear-research-amendment-v1.1.0-20261130.md` predeclares thematic feature sets, HistGradientBoosting candidates, nested chronological validation, stopping criteria, and unchanged thresholds. Nonlinear fitting requires independent review/approval of this amendment and was not run.
- Checkpoint 06 remains **EXPLORATORY COMPLETE / CONFIRMATORY BLOCKED**. No protected data, AWS writes, promotion, deployment, or deletion occurred.

## Checkpoint 06 bounded nonlinear experiment — 2026-11-30

- Independent amendment review passed; the finite run executed six feature sets, sixteen HistGradientBoosting configurations, and two chronological outer folds. Repeated output was scientifically identical; runtime was 196.52s and 196.10s with no warnings.
- Best nonlinear correlation gain versus ATR was only **+0.0107** (combined thematic features), below the frozen **+0.05** requirement. ATR outperformed every nonlinear set at the 90th and 95th target tails. Development ESS remained **302.49** versus the frozen **2,000** requirement.
- Existing linear controls remained stronger on the complete acceptance vector; no nonlinear candidate passed all gates. The amendment's stopping criteria were met and this branch is **STOPPED**. No further HPO cycle is justified without a new approved scientific question.
- Checkpoint 06 remains **EXPLORATORY COMPLETE / CONFIRMATORY BLOCKED**. No protected holdout, production-contract change, artifact promotion, AWS write, deployment, or deletion occurred. Evidence is private `nonlinear-experiment-report-20261130.md` and `nonlinear-experiment-results.json`.

## End-of-day save and handover — 2026-11-30

### Fixed 12-checkpoint tracker

- **Completed:** Checkpoint 04 — CI and dependency security controls; Checkpoint 05 — scientific research governance.
- **Remaining:** 10 checkpoints — 01, 02, 03, 06, 07, 08, 09, 10, 11, and 12. No checkpoint IDs were added, removed, or renumbered.
- **Checkpoint 06:** exploratory research complete, linear and bounded nonlinear branches stopped without a qualifying artifact; confirmatory validation and model promotion remain blocked.

### Engineering and research closure

- Integrated application source is published on `integration/source-reconciliation-20261129` at commit `a4b195440bbed46e1428de7aa94ea3eeb4f8ac7e`.
- Completed engineering evidence includes PostgreSQL persistence/restart verification, browser/dashboard checks, Clerk local-owner isolation, dependency risk acceptance, container hardening, and CI workflow history.
- Completed research evidence includes the frozen Binance BTCUSDT/5m policy, 365-day and expanded 730-day development studies, exact ESS correction, Ridge/Elastic Net/Huber comparisons, feature redundancy analysis, bounded HistGradientBoosting experiments, unsuccessful candidates, tail/regime/calibration results, reproducibility runs, manifests, and checksums.
- No candidate passed all frozen scientific requirements. No production artifact was packaged, promoted, mounted, or activated. The five-feature production contract remains unchanged.

### Final available CI and operational state

- For `a4b1954`: Backend **PASS**, Frontend **PASS**, Containers **IN PROGRESS** at the last status read. The prior published commit `b6b36b7` had all three workflows **PASS**.
- AWS Support case `179605561800562`: **SUBMITTED / PENDING** for Free-plan and promotional-credit eligibility. No duplicate case or eligibility recheck was made.
- Last verified AWS balance: **$120 available credits**; recorded AWS expenditure: **$0**.
- Mac storage reclaimed: **3.324493 GiB**. No original database, disk, recovery source, private evidence, or unrelated project was deleted.
- External storage remains deferred. Critical recovery copies, research datasets, experiment configurations, reports, and checksum manifests remain on the Mac under `/Users/sonalingowda/alphalens-recovery-20261125/`.
- Uncommitted/untracked work is preserved. The unrelated untracked `canary_repo/` was not inspected, staged, modified, or deleted.

### Tomorrow starting checkpoint

Start with: **PRODUCT COMPLETION AND RESEARCH FREEZE**.

Priorities: complete model-independent product capabilities; advance opportunity intelligence, authentication, and live reliability; resume AWS migration only after eligibility confirmation; keep external storage deferred; keep predictive-model promotion blocked. Do not repeat completed audits or nonlinear experiments. No AWS writes, paid services, deployment, deletion, or unrelated-project changes are authorized by this handover.
