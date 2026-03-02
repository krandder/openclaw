#!/usr/bin/env python3
"""Recovery detector primitives + recoverable incident taxonomy (T735).

Implements conservative detector primitives for section-2 recovery classes from:
- docs/ops/meta/auto-recovery-cronjobs-plan.md
- docs/ops/recovery/recovery-matrix.md

Focus:
- deterministic consecutive-failure gating
- deterministic threshold gating
- explicit recoverable incident taxonomy for auto-recovery classes
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Comparator = Literal[">", ">=", "<", "<="]


@dataclass(frozen=True)
class RecoverableIncident:
    detector_id: str
    incident_class: str
    severity: str
    trigger_summary: str
    action_class: str
    recoverable: bool = True


RECOVERABLE_INCIDENT_TAXONOMY: dict[str, RecoverableIncident] = {
    "gateway.down": RecoverableIncident(
        detector_id="gateway.down",
        incident_class="service-process-down",
        severity="SEV-1",
        trigger_summary="Gateway health probe fails 2 consecutive checks",
        action_class="gateway-restart",
    ),
    "executor.stall": RecoverableIncident(
        detector_id="executor.stall",
        incident_class="service-stall",
        severity="SEV-2",
        trigger_summary="Executor heartbeat stale while queue is non-empty",
        action_class="executor-restart",
    ),
    "session.stale_lane": RecoverableIncident(
        detector_id="session.stale_lane",
        incident_class="stale-session-lane",
        severity="SEV-3",
        trigger_summary="Session lock stale and no active process observed",
        action_class="lane-rebind",
    ),
    "cron.miss": RecoverableIncident(
        detector_id="cron.miss",
        incident_class="cron-miss",
        severity="SEV-2",
        trigger_summary="Critical cron run missed by >2x interval",
        action_class="cron-force-run",
    ),
    "ingestion.lag": RecoverableIncident(
        detector_id="ingestion.lag",
        incident_class="ingestion-lag",
        severity="SEV-2",
        trigger_summary="Data-feed lag exceeds SLO threshold for sustained window",
        action_class="provider-fallback-switch",
    ),
    "dashboard.exporter_stale": RecoverableIncident(
        detector_id="dashboard.exporter_stale",
        incident_class="exporter-stale",
        severity="SEV-3",
        trigger_summary="Dashboard exporter heartbeat stale beyond threshold",
        action_class="exporter-restart",
    ),
}


@dataclass(frozen=True)
class DetectorDecision:
    fired: bool
    detector_id: str
    breach_count: int
    threshold: int


class ConsecutiveFailureGate:
    """Gate that fires only after N consecutive failures.

    - observe(success=True) resets consecutive failures to 0.
    - observe(success=False) increments failures and fires once threshold is reached.
    """

    def __init__(self, detector_id: str, required_failures: int = 2):
        if required_failures < 1:
            raise ValueError("required_failures must be >= 1")
        self.detector_id = detector_id
        self.required_failures = int(required_failures)
        self._consecutive_failures = 0

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    def observe(self, *, success: bool) -> DetectorDecision:
        if success:
            self._consecutive_failures = 0
        else:
            self._consecutive_failures += 1
        return DetectorDecision(
            fired=self._consecutive_failures >= self.required_failures,
            detector_id=self.detector_id,
            breach_count=self._consecutive_failures,
            threshold=self.required_failures,
        )


class ThresholdGate:
    """Numeric threshold gate with optional consecutive breach requirement."""

    def __init__(
        self,
        detector_id: str,
        *,
        threshold: float,
        comparator: Comparator = ">",
        required_consecutive_breaches: int = 1,
    ):
        if required_consecutive_breaches < 1:
            raise ValueError("required_consecutive_breaches must be >= 1")
        if comparator not in {">", ">=", "<", "<="}:
            raise ValueError(f"unsupported comparator: {comparator}")
        self.detector_id = detector_id
        self.threshold = float(threshold)
        self.comparator = comparator
        self.required_consecutive_breaches = int(required_consecutive_breaches)
        self._consecutive_breaches = 0

    @property
    def consecutive_breaches(self) -> int:
        return self._consecutive_breaches

    def _is_breach(self, value: float) -> bool:
        v = float(value)
        t = self.threshold
        if self.comparator == ">":
            return v > t
        if self.comparator == ">=":
            return v >= t
        if self.comparator == "<":
            return v < t
        return v <= t

    def observe(self, value: float) -> DetectorDecision:
        if self._is_breach(value):
            self._consecutive_breaches += 1
        else:
            self._consecutive_breaches = 0
        return DetectorDecision(
            fired=self._consecutive_breaches >= self.required_consecutive_breaches,
            detector_id=self.detector_id,
            breach_count=self._consecutive_breaches,
            threshold=self.required_consecutive_breaches,
        )


def build_section2_detectors() -> dict[str, object]:
    """Build default section-2 detector primitives from recovery matrix policy."""

    return {
        # gateway down: 2 consecutive failed probes
        "gateway.down": ConsecutiveFailureGate("gateway.down", required_failures=2),
        # executor stall: 2 consecutive stale-heartbeat checks
        "executor.stall": ConsecutiveFailureGate("executor.stall", required_failures=2),
        # stale lane/session: 1 threshold breach by default (stale age > 10m)
        "session.stale_lane": ThresholdGate(
            "session.stale_lane", threshold=600, comparator=">", required_consecutive_breaches=1
        ),
        # cron miss: lateness > 2x interval threshold check
        "cron.miss": ThresholdGate("cron.miss", threshold=2.0, comparator=">", required_consecutive_breaches=1),
        # ingestion lag: sustained breach gate (default 2 consecutive checks)
        "ingestion.lag": ThresholdGate(
            "ingestion.lag", threshold=1.0, comparator=">", required_consecutive_breaches=2
        ),
        # exporter stale: exporter age > 10m (single breach)
        "dashboard.exporter_stale": ThresholdGate(
            "dashboard.exporter_stale", threshold=600, comparator=">", required_consecutive_breaches=1
        ),
    }
