"""Production entry point for the read-only live prediction API."""

import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
from typing import Callable

from fastapi import HTTPException
from sqlalchemy import text

from app.api.application import create_prediction_app
from app.api.rate_limit import RedisRateLimiter
from app.infrastructure.observability import install_observability
from app.infrastructure.redis import RedisInfrastructure
from app.infrastructure.schema import schema_is_current
from app.live_market_data import LiveMarketIngestionService
from app.observability.logging import configure_structured_logging
from app.opportunity_intelligence.api import create_opportunity_intelligence_app
from app.opportunity_intelligence.domain import MarketScope, MarketSnapshot
from app.opportunity_intelligence.persistence import (
    DashboardProjectionPostgreSQLRepository,
    LifecyclePostgreSQLRepository,
    MarketContextPostgreSQLRepository,
    MarketSnapshotPostgreSQLRepository,
    OpportunityPostgreSQLRepository,
    OpportunityDetailPostgreSQLRepository,
    OpportunityPlanPostgreSQLRepository,
    OutcomePostgreSQLRepository,
    RankingPostgreSQLRepository,
    RuntimeGovernancePostgreSQLRepository,
)
from app.opportunity_intelligence.repositories import (
    MarketSnapshotRepository,
    RepositoryError,
    ScopedRepositoryQuery,
)
from app.persistence.database import session_factory
from app.runtime_pipeline import build_runtime_pipeline
from app.thesis_intelligence import ThesisIntelligenceService
from scripts.local_daily import derive_runtime_state
from app.inference.repository import load_expected_move_artifact
from app.paper_execution import (
    PaperExecutionPersistence,
    PaperTrackingSelectionService,
    RepositoryBackedPaperTrackingAuthoritativeLoader,
)
from app.paper_execution.api import create_paper_tracking_router
from app.paper_execution.auth import ClerkPaperTrackingAuthenticator
from app.settings import load_settings


def _local_runtime_status_payload() -> dict[str, object] | None:
    if settings.environment != "development":
        return None
    status_path = os.getenv("ALPHALENS_LOCAL_RUNTIME_STATUS_PATH")
    if not status_path:
        return None
    try:
        payload = json.loads(Path(status_path).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    try:
        freshness = float(os.getenv("ALPHALENS_HEARTBEAT_FRESHNESS_SECONDS", "30"))
        payload["runtime_state"] = derive_runtime_state(
            payload,
            now=datetime.now(timezone.utc),
            heartbeat_freshness_seconds=freshness,
            expected_run_id=os.getenv("ALPHALENS_LOCAL_DAILY_RUN_ID") or None,
        )
    except (TypeError, ValueError):
        payload["runtime_state"] = "STALE"
    return payload


def _research_status_payload() -> dict[str, object]:
    """Expose checked-in research evidence without implying model approval."""
    root = Path(__file__).resolve().parents[2]
    approval_path = root / "research" / "MODEL_APPROVAL_STATUS.md"
    v11_path = root / "research" / "autonomous_v2" / "results" / "edge_discovery_v11_result.json"
    payload: dict[str, object] = {
        "status": "unavailable",
        "approval_status": "NOT_APPROVED",
        "model_activation": "disabled",
        "sealed_holdout": "November 2026 sealed",
        "deployment": "none",
        "source": "checked-in research evidence",
    }
    if approval_path.is_file():
        payload["approval_report_available"] = True
    else:
        payload["approval_report_available"] = False
    if v11_path.is_file():
        try:
            result = json.loads(v11_path.read_text())
        except (OSError, ValueError):
            result = None
        if isinstance(result, dict):
            payload["status"] = "recorded"
            payload["latest_protocol"] = "V11"
            payload["latest_result"] = {
                "approval_status": result.get("approval_status", "NOT_APPROVED"),
                "protected_holdout_accessed": result.get("protected_holdout_accessed"),
                "availability": result.get("availability", {}),
                "validation": {
                    name: {
                        "trades": metrics.get("trades"),
                        "net_expectancy_r": metrics.get("net_expectancy_r"),
                        "profit_factor": metrics.get("profit_factor"),
                        "max_drawdown_r": metrics.get("max_drawdown_r"),
                    }
                    for name, metrics in result.get("validation", {}).items()
                    if isinstance(metrics, dict)
                },
            }
    return payload


logger = logging.getLogger("alphalens.prediction_api")

settings = load_settings()
configure_structured_logging(settings.log_level)
market_snapshot_repository = MarketSnapshotPostgreSQLRepository(session_factory)

# Build the complete runtime intelligence pipeline wired to PostgreSQL.
_runtime_pipeline = build_runtime_pipeline(session_factory)


@dataclass
class _PipelineHealth:
    """Observable runtime pipeline execution state for production diagnostics."""

    last_run_at: str | None = None
    run_count: int = 0
    last_error: str | None = None
    last_snapshot_id: str | None = None
    last_outcome: str | None = None
    pending_tasks: int = 0


_pipeline_health = _PipelineHealth()
_pipeline_tasks: set[asyncio.Task] = set()


class _LiveCandleQueryAdapter:
    """Read completed live candles from the canonical snapshot repository."""

    _PAGE_SIZE = 1000

    def __init__(self, market_snapshots: MarketSnapshotRepository) -> None:
        self._market_snapshots = market_snapshots

    async def query(
        self,
        instrument: str,
        timeframe: str,
        after: datetime,
        up_to_and_including: datetime,
    ) -> tuple[dict, ...]:
        selected: list[dict] = []
        cursor: str | None = None
        scope = MarketScope(instrument=instrument, timeframe=timeframe)

        while True:
            page = await self._market_snapshots.get_by_scope(
                ScopedRepositoryQuery(
                    scope=scope,
                    # Snapshot availability may trail the market candle window
                    # by a small transport delay. The outcome contract filters
                    # eligibility by candle timestamp below, not audit availability.
                    as_of=datetime.now(timezone.utc),
                    limit=self._PAGE_SIZE,
                    cursor=cursor,
                )
            )
            for snapshot in page.items:
                for candle in snapshot.candles:
                    if after < candle.timestamp <= up_to_and_including:
                        selected.append(
                            {
                                "timestamp": candle.timestamp,
                                "open": candle.open,
                                "high": candle.high,
                                "low": candle.low,
                                "close": candle.close,
                                "volume": candle.volume,
                            }
                        )
            if page.next_cursor is None:
                break
            cursor = page.next_cursor

        return tuple(sorted(selected, key=lambda candle: candle["timestamp"]))


class _PipelineAwareLiveMarketIngestionService(LiveMarketIngestionService):
    """Extend live ingestion to trigger the runtime pipeline after each 5m persist."""

    async def _persist(self, candle) -> MarketSnapshot | None:
        snapshot = await super()._persist(candle)

        if snapshot is not None:
            self._schedule_pipeline(snapshot)

        return snapshot

    def _schedule_pipeline(self, snapshot: MarketSnapshot) -> None:
        logger.info(
            "pipeline_task_scheduled snapshot_id=%s",
            snapshot.snapshot_id,
        )
        pipeline_coroutine = self._run_pipeline(snapshot)
        try:
            task = asyncio.create_task(
                pipeline_coroutine,
                name=f"alphalens-runtime-pipeline-{snapshot.snapshot_id}",
            )
        except Exception:
            pipeline_coroutine.close()
            logger.exception(
                "pipeline_task_create_failed snapshot_id=%s",
                snapshot.snapshot_id,
            )
            raise
        _pipeline_tasks.add(task)
        task.add_done_callback(_pipeline_tasks.discard)

    async def _run_pipeline(self, snapshot: MarketSnapshot) -> None:
        _pipeline_health.last_run_at = datetime.now(timezone.utc).isoformat()
        _pipeline_health.run_count += 1
        _pipeline_health.last_snapshot_id = snapshot.snapshot_id
        _pipeline_health.pending_tasks = len(_pipeline_tasks)
        logger.info(
            "pipeline_task_started snapshot_id=%s",
            snapshot.snapshot_id,
        )
        try:
            result = await _runtime_pipeline.run_for_snapshot(
                snapshot,
                snapshot.audit.available_at,
            )
        except asyncio.CancelledError:
            _pipeline_health.last_error = "pipeline_task_cancelled"
            logger.warning(
                "pipeline_task_cancelled snapshot_id=%s",
                snapshot.snapshot_id,
            )
            raise
        except Exception:
            _pipeline_health.last_error = "pipeline_task_crashed"
            logger.exception(
                "pipeline_task_crashed snapshot_id=%s",
                snapshot.snapshot_id,
            )
        else:
            _pipeline_health.last_error = None
            _pipeline_health.last_outcome = (
                result.outcome.value if result is not None else None
            )
            logger.info(
                "pipeline_task_finished snapshot_id=%s outcome=%s",
                snapshot.snapshot_id,
                _pipeline_health.last_outcome,
            )


live_market_ingestion = _PipelineAwareLiveMarketIngestionService(
    repository=market_snapshot_repository,
    code_version="alphalens.prediction_api.1.0.0",
    rest_base_url=settings.market_data_rest_base_url,
)
rate_limiter = RedisRateLimiter.from_url(
    settings.redis_url,
    requests=settings.api_rate_limit_requests,
    window_seconds=settings.api_rate_limit_window_seconds,
)
app = create_prediction_app(
    maximum_request_bytes=settings.prediction_api_max_request_bytes,
    rate_limit_requests=settings.api_rate_limit_requests,
    rate_limit_window_seconds=settings.api_rate_limit_window_seconds,
    distributed_rate_limiter=rate_limiter,
    cors_allowed_origins=tuple(
        dict.fromkeys(
            settings.cors_allowed_origins + settings.clerk_authorized_parties
        )
    ),
)
lifecycle_repository = LifecyclePostgreSQLRepository(session_factory)
thesis_service = ThesisIntelligenceService(session_factory)
paper_tracking_selection_service = PaperTrackingSelectionService(
    persistence=PaperExecutionPersistence(session_factory),
    authoritative_loader=RepositoryBackedPaperTrackingAuthoritativeLoader(
        opportunities=OpportunityPostgreSQLRepository(session_factory),
        rankings=RankingPostgreSQLRepository(session_factory),
        lifecycles=lifecycle_repository,
        market_snapshots=market_snapshot_repository,
        market_contexts=MarketContextPostgreSQLRepository(session_factory),
    ),
)
app.include_router(
    create_paper_tracking_router(
        selection_service=paper_tracking_selection_service,
        authenticator=ClerkPaperTrackingAuthenticator(
            secret_key=settings.clerk_secret_key,
            authorized_parties=settings.clerk_authorized_parties,
            authorized_user_id=settings.clerk_authorized_user_id,
        ),
    )
)
opportunity_app = create_opportunity_intelligence_app(
    dashboard_repository=DashboardProjectionPostgreSQLRepository(session_factory),
    detail_repository=OpportunityDetailPostgreSQLRepository(session_factory),
    plans_repository=OpportunityPlanPostgreSQLRepository(session_factory),
    governance_repository=RuntimeGovernancePostgreSQLRepository(session_factory),
    market_repository=market_snapshot_repository,
    lifecycle_repository=lifecycle_repository,
    outcome_repository=OutcomePostgreSQLRepository(session_factory),
    opportunity_repository=OpportunityPostgreSQLRepository(session_factory),
    thesis_service=thesis_service,
    runtime_status_provider=_local_runtime_status_payload,
)
_mvp_paths = {
    "/api/v1/opportunities",
    "/api/v1/opportunities/{opportunity_id}",
    "/api/v1/opportunities/{opportunity_id}/economics",
    "/api/v1/opportunities/history",
    "/api/v1/opportunities/assessments",
    "/api/v1/opportunities/assessments/{opportunity_id}",
    "/api/v1/opportunity-intelligence/health",
    "/api/v1/outcomes/{opportunity_id}",
    "/api/v1/theses",
    "/api/v1/theses/{thesis_id}",
    "/health",
    "/markets/live",
    "/opportunities",
    "/opportunities/{opportunity_id}",
}
app.router.routes.extend(
    route
    for route in opportunity_app.router.routes
    if getattr(route, "path", None) in _mvp_paths
)
app.add_exception_handler(
    RepositoryError,
    opportunity_app.exception_handlers[RepositoryError],
)


@app.get("/api/v1/pipeline/health", include_in_schema=False)
async def pipeline_health() -> dict:
    """Read-only diagnostic: runtime pipeline execution state."""
    _require_development_diagnostic()
    return {
        "contract_version": "1.0.0",
        "last_run_at": _pipeline_health.last_run_at,
        "run_count": _pipeline_health.run_count,
        "last_error": _pipeline_health.last_error,
        "last_snapshot_id": _pipeline_health.last_snapshot_id,
        "last_outcome": _pipeline_health.last_outcome,
        "pending_tasks": len(_pipeline_tasks),
        "warmup_rest_base_url": settings.market_data_rest_base_url,
    }


@app.get("/api/v1/local-runtime/status", include_in_schema=False)
async def local_runtime_status() -> dict[str, object]:
    """Read the private local worker status file when configured.

    The endpoint is intentionally development-only and read-only. Production
    deployments do not expose a local filesystem status contract.
    """
    if settings.environment != "development":
        return {"status": "unavailable", "reason": "local_runtime_disabled"}
    payload = _local_runtime_status_payload()
    if payload is None:
        return {"status": "unconfigured", "reason": "worker_status_path_missing"}
    return {"status": "configured", "worker": payload}


@app.get("/api/v1/research/status", include_in_schema=False)
async def research_status() -> dict[str, object]:
    """Read-only research gate status from real checked-in evidence."""
    return _research_status_payload()


@app.post("/api/v1/pipeline/run-latest", include_in_schema=False)
async def pipeline_run_latest() -> dict:
    """Diagnostic: force one pipeline run for the latest BTCUSDT/5m snapshot.

    Surfaces the actual outcome or error so production failures are observable
    without log access.  May create a real opportunity if detection triggers.
    This mutation is restricted to an explicitly local-only development
    runtime.
    """
    _require_local_mutation_diagnostic()
    from app.market_configuration import get_default_scope
    from app.opportunity_intelligence.repositories import ScopedRepositoryQuery

    scope = get_default_scope()
    try:
        latest = await market_snapshot_repository.get_latest(
            ScopedRepositoryQuery(
                scope=scope,
                as_of=datetime.now(timezone.utc),
                limit=1,
            )
        )
    except Exception as error:  # noqa: BLE001 - diagnostic surface
        return {"status": "snapshot_lookup_failed", "error": repr(error)}
    try:
        result = await _runtime_pipeline.run_for_snapshot(
            latest,
            latest.audit.available_at,
        )
    except Exception as error:  # noqa: BLE001 - diagnostic surface
        return {
            "status": "pipeline_failed",
            "snapshot_id": latest.snapshot_id,
            "error": repr(error),
        }
    stages = (
        [
            {
                "stage": record.stage.value,
                "status": record.status.value,
                "reason": record.reason_code,
            }
            for record in result.stages
        ]
        if result is not None
        else []
    )
    return {
        "status": "ok",
        "snapshot_id": latest.snapshot_id,
        "outcome": result.outcome.value if result is not None else None,
        "stages": stages,
    }


@app.post("/api/v1/pipeline/diagnose-latest", include_in_schema=False)
async def pipeline_diagnose_latest() -> dict:
    """Diagnostic: surface the exact detection input-validation reason for the
    latest BTCUSDT/5m snapshot. Reconstructs persisted inputs exactly as
    detection does; does not alter detection semantics.
    """
    _require_development_diagnostic()
    try:
        from app.market_configuration import get_default_scope
        from app.opportunity_intelligence.repositories import ScopedRepositoryQuery
        from app.opportunity_intelligence.persistence import (
            FeatureSnapshotPostgreSQLRepository,
            MarketContextPostgreSQLRepository,
        )
        from app.runtime_detection.service import (
            _REQUIRED_FEATURES,
            _required_values,
            _validate_inputs,
        )

        scope = get_default_scope()
        now = datetime.now(timezone.utc)
        market = await market_snapshot_repository.get_latest(
            ScopedRepositoryQuery(scope=scope, as_of=now, limit=1)
        )
        feature_repo = FeatureSnapshotPostgreSQLRepository(session_factory)
        context_repo = MarketContextPostgreSQLRepository(session_factory)
        as_of = market.audit.available_at
        recent = await market_snapshot_repository.get_by_scope(
            ScopedRepositoryQuery(scope=scope, as_of=now, limit=600)
        )
        history_depth = len(recent.items)
        oldest_ts = (
            recent.items[-1].candles[0].timestamp.isoformat() if recent.items else None
        )
        newest_ts = (
            recent.items[0].candles[0].timestamp.isoformat() if recent.items else None
        )
        payload: dict = {
            "snapshot_id": market.snapshot_id,
            "history_depth": history_depth,
            "history_oldest": oldest_ts,
            "history_newest": newest_ts,
        }
        features = await feature_repo.get_latest(
            ScopedRepositoryQuery(scope=scope, as_of=as_of, limit=1)
        )
        context = await context_repo.get_latest(
            ScopedRepositoryQuery(scope=scope, as_of=as_of, limit=1)
        )
        inputs = await _runtime_pipeline._pipeline.detection._load_persisted_inputs(
            market, features, context
        )
        reason = _validate_inputs(inputs, scope.instrument)
        present: set[tuple[str, str]] = set()
        try:
            values = _required_values(features)
            present = {(key[0], key[2]) for key in values}
        except Exception as exc:  # noqa: BLE001 - diagnostic surface
            payload["required_values_error"] = repr(exc)
        required = {(item[0], item[2]) for item in _REQUIRED_FEATURES}
        payload.update(
            {
                "validate_reason": reason,
                "market_complete": market.complete,
                "candle_count": len(market.candles),
                "required_features": sorted(f"{a}:{b}" for a, b in required),
                "required_features_present": sorted(f"{a}:{b}" for a, b in present),
                "context_data_quality_status": context.data_quality.status.value,
                "context_components": {
                    name: getattr(context, name).status.value
                    for name in (
                        "trend",
                        "momentum",
                        "volatility",
                        "structure",
                        "session",
                    )
                },
                "feature_cutoff": str(inputs.cutoff),
                "market_available_at": str(market.audit.available_at),
            }
        )
        return payload
    except Exception as exc:  # noqa: BLE001 - diagnostic surface
        return {"diagnose_error": repr(exc), "error_type": type(exc).__name__}


def _require_development_diagnostic() -> None:
    """Keep pipeline diagnostics from becoming production write surfaces."""
    if settings.environment != "development":
        raise HTTPException(status_code=404, detail="Not found")


redis_infrastructure = RedisInfrastructure.from_url(settings.redis_url)
_application_lifespan = app.router.lifespan_context


async def _try_load_expected_move_inference():
    """Attempt to load the expected-move inference artifact from the database."""
    try:
        async with session_factory() as session:
            loaded = await load_expected_move_artifact(session)
            if loaded is not None:
                logger.info(
                    "expected_move_artifact_loaded artifact_id=%s",
                    loaded.artifact_id,
                )
                return loaded.inference
    except Exception:
        logger.exception("expected_move_artifact_load_failed")
    return None


_SWEEP_INTERVAL_SECONDS = 60
_ACTIVE_MAX_AGE_MINUTES = 10


async def _run_lifecycle_sweep(stop_event: asyncio.Event) -> None:
    """Periodically expire stale RANKED lifecycles to EXPIRED."""
    from app.runtime_lifecycle import RuntimeLifecycleService
    from app.opportunity_intelligence.persistence import (
        LifecyclePostgreSQLRepository,
        OpportunityPlanPostgreSQLRepository,
        OutcomePostgreSQLRepository,
    )
    from app.outcome_resolution.service import OutcomeResolutionService

    lifecycle_repo = LifecyclePostgreSQLRepository(session_factory)
    plan_repo = OpportunityPlanPostgreSQLRepository(session_factory)
    outcome_repo = OutcomePostgreSQLRepository(session_factory)

    outcome_service = OutcomeResolutionService(
        candle_query=_LiveCandleQueryAdapter(market_snapshot_repository)
    )
    lifecycle_service = RuntimeLifecycleService(lifecycles=lifecycle_repo)

    while not stop_event.is_set():
        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=_SWEEP_INTERVAL_SECONDS
            )
            break
        except asyncio.TimeoutError:
            pass

        try:
            as_of = datetime.now(timezone.utc)
            expired = await lifecycle_service.expire_stale(
                as_of=as_of,
                active_max_age_minutes=_ACTIVE_MAX_AGE_MINUTES,
            )
            if expired:
                logger.info(
                    "lifecycle_sweep_expired count=%d",
                    len(expired),
                )
                for lifecycle in expired:
                    try:
                        await _resolve_outcome_for_expired(
                            lifecycle,
                            outcome_service,
                            plan_repo,
                            outcome_repo,
                            lifecycle_service,
                            lifecycle_repo,
                        )
                    except Exception:
                        logger.exception(
                            "outcome_resolution_failed opportunity_id=%s",
                            lifecycle.opportunity_id,
                        )
        except Exception:
            logger.exception("lifecycle_sweep_failed")


async def _resolve_outcome_for_expired(
    lifecycle,
    outcome_service,
    plan_repo,
    outcome_repo,
    lifecycle_service,
    lifecycle_repo,
) -> None:
    """Best-effort outcome resolution for one expired lifecycle.

    Uses the first lifecycle event (DETECTED) as the signal timestamp, NOT the
    EXPIRED event. Resolution only runs when the opportunity has not already
    been resolved (guards against duplicate OutcomeRecords and duplicate
    lifecycle RESOLVED events), and never for future-valid opportunities.

    This path deliberately operates only on lifecycles returned by the
    staleness sweep (RANKED -> EXPIRED in the same pass), so pre-existing
    EXPIRED historical lifecycles from earlier deployments are NOT rewritten.
    """
    from app.opportunity_intelligence.domain import LifecycleState
    from app.opportunity_intelligence.repositories.queries import (
        EntityAsOfQuery,
        EntityId,
    )

    signal_event = lifecycle.events[0]
    opportunity_id = lifecycle.opportunity_id

    # Idempotency: if the outcome was already persisted, do not recreate it and
    # do not append another RESOLVED lifecycle event.
    try:
        existing = await outcome_repo.get_by_opportunity(
            EntityAsOfQuery(
                entity_id=EntityId(opportunity_id),
                as_of=datetime.now(timezone.utc),
            )
        )
    except Exception:
        existing = None
    if existing is not None:
        logger.info(
            "outcome_resolution_skipped_already_resolved opportunity_id=%s",
            opportunity_id,
        )
        return
    if lifecycle.current_state == LifecycleState.RESOLVED:
        logger.info(
            "outcome_resolution_skipped_already_resolved_lifecycle opportunity_id=%s",
            opportunity_id,
        )
        return

    plan = await plan_repo.get_latest_for_opportunity(
        EntityAsOfQuery(
            entity_id=EntityId(opportunity_id),
            as_of=signal_event.available_at,
        )
    )

    if plan is None:
        logger.warning(
            "outcome_resolution_skipped_no_plan opportunity_id=%s",
            opportunity_id,
        )
        return

    if plan.valid_until is not None and plan.valid_until > datetime.now(timezone.utc):
        logger.info(
            "outcome_resolution_skipped_premature opportunity_id=%s valid_until=%s",
            opportunity_id,
            plan.valid_until.isoformat(),
        )
        return

    if plan.valid_until is None:
        # Defensive fallback: derive the resolution horizon from the established
        # 10-minute active-expiration policy when a plan carries no validity
        # window. New V1.1/V2 plans always persist valid_until.
        plan = replace(
            plan,
            valid_until=(
                signal_event.available_at
                + timedelta(minutes=_ACTIVE_MAX_AGE_MINUTES)
            ),
        )

    outcome_record = await outcome_service.resolve(
        opportunity_id=opportunity_id,
        opportunity_version_id=lifecycle.events[-1].opportunity_version_id,
        direction=lifecycle.direction.value,
        signal_timestamp=signal_event.available_at,
        evidence_cutoff=signal_event.audit.evidence_cutoff,
        plan=plan,
    )
    await outcome_repo.save(outcome_record)
    logger.info(
        "outcome_resolved opportunity_id=%s outcome=%s",
        opportunity_id,
        outcome_record.outcome.value,
    )

    try:
        await lifecycle_service.resolve_outcome(
            lifecycle,
            outcome_record.outcome,
            datetime.now(timezone.utc),
        )
    except Exception:
        logger.exception(
            "outcome_lifecycle_resolution_failed opportunity_id=%s",
            opportunity_id,
        )
    else:
        try:
            await lifecycle_repo.save(lifecycle)
        except Exception:
            logger.exception(
                "outcome_lifecycle_save_failed opportunity_id=%s",
                opportunity_id,
            )




async def _supervise_warmup(
    stop_event: asyncio.Event,
    service: LiveMarketIngestionService,
    *,
    interval_seconds: int = 7200,
    limit: int = 1000,
    sleep_fn: Callable[[float], None] = asyncio.sleep,
    run_immediately: bool = True,
) -> None:
    """Periodic warmup history supervisor.

    Calls service.warmup_history_with_retry() every interval_seconds (default 2 hours    to keep market_data_candles current and prevent
    candle-history gaps.  Idempotent: DuplicateEntityError from the
    repository is caught and skipped, so repeated calls are safe.

    Guarantees:
    * stop_event set -> the loop stops without restarting (graceful
      shutdown).
    * Only one warmup cycle runs at a time.
    * Bounded exponential backoff on transient failures; after 3 consecutive
      failures the loop sleeps for interval_seconds before retrying.

    This is safe to call frequently because warmup_history_with_retry()
    always resets _warmup_history_fetched before each attempt, so the
    underlying warmup_history() will always execute (unlike the bare
    warmup_history() which returns 0 after the first successful run).
    """
    backoff = 15.0
    max_backoff = 60.0
    if not run_immediately:
        await sleep_fn(interval_seconds)
    while not stop_event.is_set():
        try:
            await service.warmup_history_with_retry(
                attempts=3,
                backoff_seconds=backoff,
            )
            backoff = 15.0  # reset backoff on success
            await sleep_fn(interval_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(
                "warmup supervisor cycle failed: %s; retrying in %0.1fs",
                type(e).__name__,
                backoff,
            )
            backoff = min(backoff * 2, max_backoff)
            await sleep_fn(backoff)


async def _supervise_event_loop_lag(
    stop_event: asyncio.Event,
    *,
    interval_seconds: float = 1.0,
    warning_threshold_seconds: float = 0.25,
) -> None:
    """Log material asyncio scheduling delays without performing I/O."""
    loop = asyncio.get_running_loop()
    while not stop_event.is_set():
        expected = loop.time() + interval_seconds
        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=interval_seconds,
            )
            break
        except asyncio.TimeoutError:
            delay = max(loop.time() - expected, 0.0)
            if delay >= warning_threshold_seconds:
                logger.warning(
                    "event_loop_lag duration_ms=%.3f",
                    delay * 1000,
                )


async def _supervise_ingestion(
    stop_event: asyncio.Event,
    service: LiveMarketIngestionService,
    *,
    backoff_initial_seconds: float = 1.0,
    backoff_max_seconds: float = 30.0,
    max_restarts: int | None = None,
) -> None:
    """Keep live market ingestion alive across unexpected failures.

    The ingestion loop is fail-closed and the WebSocket client only handles its
    own transport/timeout reconnect; an exception that escapes the client (e.g. a
    transient repository error surfaced from ``_persist``) must not silently
    terminate live processing forever.  On any unexpected exception we log the
    full traceback, wait with bounded exponential backoff, and restart exactly
    one ingestion loop.

    Guarantees:
    * ``stop_event`` set -> the loop stops without restarting (graceful shutdown).
    * ``asyncio.CancelledError`` propagates (no infinite restart on cancellation).
    * only one ingestion loop runs at a time (the previous one has returned
      before the next is started), so there are never duplicate WebSocket
      connections or concurrent ingestion loops.
    """
    restarts = 0
    while not stop_event.is_set():
        try:
            await service.run(stop_event)
        except asyncio.CancelledError:
            raise
        except Exception:
            if stop_event.is_set():
                break
            restarts += 1
            if max_restarts is not None and restarts > max_restarts:
                logger.exception(
                    "ingestion_supervisor_giving_up restarts=%d", restarts
                )
                break
            delay = min(
                backoff_initial_seconds * (2 ** (restarts - 1)),
                backoff_max_seconds,
            )
            logger.exception(
                "ingestion_task_crashed restarting_in_seconds=%s restart=%d",
                delay,
                restarts,
            )
            await asyncio.sleep(delay)
    logger.info("ingestion_supervisor_stopped")


async def _run_market_data_supervisors(
    stop_event: asyncio.Event,
    service: LiveMarketIngestionService,
) -> None:
    """Warm market history before opening the live ingestion stream.

    The initial warmup is deliberately kept before live ingestion so the
    existing gap/deduplication ordering remains deterministic.  This whole
    coordinator runs after the ASGI lifespan yields, which lets the server
    answer truthful infrastructure readiness checks while warmup is in
    progress.
    """
    if not settings.market_data_startup_enabled:
        logger.info("market_data_startup_disabled")
        return

    try:
        await service.warmup_history_with_retry()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("warmup_history_failed")

    if stop_event.is_set():
        return

    ingestion_task = asyncio.create_task(
        _supervise_ingestion(stop_event, service),
        name="alphalens-live-market-ingestion",
    )
    warmup_task = asyncio.create_task(
        _supervise_warmup(
            stop_event,
            service,
            run_immediately=False,
        ),
        name="alphalens-warmup-supervisor",
    )
    try:
        await asyncio.gather(ingestion_task, warmup_task)
    finally:
        ingestion_task.cancel()
        warmup_task.cancel()
        with suppress(asyncio.CancelledError):
            await ingestion_task
        with suppress(asyncio.CancelledError):
            await warmup_task


@asynccontextmanager
async def _infrastructure_lifespan(application):
    global _runtime_pipeline
    try:
        async with _application_lifespan(application):
            em_inference = await _try_load_expected_move_inference()
            if em_inference is not None:
                _runtime_pipeline = build_runtime_pipeline(
                    session_factory,
                    expected_move_inference=em_inference,
                )
                logger.info("runtime_pipeline_upgraded_to_v2")
            stop_event = asyncio.Event()
            market_data_task = asyncio.create_task(
                _run_market_data_supervisors(stop_event, live_market_ingestion),
                name="alphalens-market-data-supervisors",
            )
            application.state.live_market_ingestion = live_market_ingestion
            application.state.live_market_ingestion_task = market_data_task
            lifecycle_sweep_task = asyncio.create_task(
                _run_lifecycle_sweep(stop_event),
                name="alphalens-lifecycle-sweep",
            )
            application.state.lifecycle_sweep_task = lifecycle_sweep_task
            event_loop_lag_task = asyncio.create_task(
                _supervise_event_loop_lag(stop_event),
                name="alphalens-event-loop-lag-supervisor",
            )
            application.state.warmup_task = market_data_task
            application.state.event_loop_lag_task = event_loop_lag_task
            try:
                yield
            finally:
                stop_event.set()
                market_data_task.cancel()
                lifecycle_sweep_task.cancel()
                event_loop_lag_task.cancel()
                with suppress(asyncio.CancelledError):
                    await market_data_task
                with suppress(asyncio.CancelledError):
                    await lifecycle_sweep_task
                with suppress(asyncio.CancelledError):
                    await event_loop_lag_task
    finally:
        await redis_infrastructure.close()
        await rate_limiter.close()


app.router.lifespan_context = _infrastructure_lifespan


async def _database_ready() -> bool:
    async with session_factory() as session:
        return (await session.scalar(text("SELECT 1"))) == 1


async def _redis_ready() -> bool:
    return await redis_infrastructure.ping()


install_observability(
    app,
    readiness_checks={
        "postgresql": _database_ready,
        "redis": _redis_ready,
        "schema": schema_is_current,
    },
    metrics_enabled=settings.metrics_enabled,
    build_provenance={
        "git_sha": settings.build_git_sha,
        "app_version": settings.build_app_version,
        "build_time": settings.build_time,
    },
)
