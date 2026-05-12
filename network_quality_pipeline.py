#!/usr/bin/env python3
"""Read-only network-quality evidence aggregator.

This module composes sanitized local refusal, maintainability, and
observability evidence into one deterministic Hive Mind review signal. It does
not issue tasks, make reward decisions, score validators, call networks, or
mutate state.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping


TODAY = date(2026, 5, 12)
DEFAULT_CASE = "route_ready"
VALID_CASES = ("route_ready", "hold_review", "observability_blocked")


@dataclass(frozen=True)
class RefusalEvidence:
    artifact_id: str
    sample_size: int
    refusal_rate: float
    duplicate_refusal_rate: float
    calibration_pass: bool
    last_observed_at: date


@dataclass(frozen=True)
class MaintainabilityEvidence:
    artifact_id: str
    maintainability_index: float
    public_docs_present: bool
    reproducible_fixture_count: int
    stale_days: int


@dataclass(frozen=True)
class ObservabilityEvidence:
    artifact_id: str
    telemetry_coverage: float
    unresolved_blocker_count: int
    risk_level: str
    last_signal_at: date


def _load_json(path: Path) -> Mapping[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain one JSON object")
    return payload


def _parse_date(value: Any, field: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 date string")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 date string") from exc


def _require_number(payload: Mapping[str, Any], field: str) -> float:
    value = payload.get(field)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{field} must be numeric")
    return float(value)


def _require_int(payload: Mapping[str, Any], field: str) -> int:
    value = payload.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{field} must be an integer")
    return value


def _require_bool(payload: Mapping[str, Any], field: str) -> bool:
    value = payload.get(field)
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean")
    return value


def _require_str(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _bounded_ratio(value: float, field: str) -> float:
    if value < 0.0 or value > 1.0:
        raise ValueError(f"{field} must be between 0.0 and 1.0")
    return value


def load_refusal(path: Path) -> RefusalEvidence:
    payload = _load_json(path)
    return RefusalEvidence(
        artifact_id=_require_str(payload, "artifact_id"),
        sample_size=_require_int(payload, "sample_size"),
        refusal_rate=_bounded_ratio(_require_number(payload, "refusal_rate"), "refusal_rate"),
        duplicate_refusal_rate=_bounded_ratio(
            _require_number(payload, "duplicate_refusal_rate"),
            "duplicate_refusal_rate",
        ),
        calibration_pass=_require_bool(payload, "calibration_pass"),
        last_observed_at=_parse_date(payload.get("last_observed_at"), "last_observed_at"),
    )


def load_maintainability(path: Path) -> MaintainabilityEvidence:
    payload = _load_json(path)
    return MaintainabilityEvidence(
        artifact_id=_require_str(payload, "artifact_id"),
        maintainability_index=_bounded_ratio(
            _require_number(payload, "maintainability_index"),
            "maintainability_index",
        ),
        public_docs_present=_require_bool(payload, "public_docs_present"),
        reproducible_fixture_count=_require_int(payload, "reproducible_fixture_count"),
        stale_days=_require_int(payload, "stale_days"),
    )


def load_observability(path: Path) -> ObservabilityEvidence:
    payload = _load_json(path)
    risk_level = _require_str(payload, "risk_level").lower()
    if risk_level not in {"low", "medium", "high", "critical"}:
        raise ValueError("risk_level must be low, medium, high, or critical")
    return ObservabilityEvidence(
        artifact_id=_require_str(payload, "artifact_id"),
        telemetry_coverage=_bounded_ratio(
            _require_number(payload, "telemetry_coverage"),
            "telemetry_coverage",
        ),
        unresolved_blocker_count=_require_int(payload, "unresolved_blocker_count"),
        risk_level=risk_level,
        last_signal_at=_parse_date(payload.get("last_signal_at"), "last_signal_at"),
    )


def _days_since(day: date) -> int:
    return max(0, (TODAY - day).days)


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _factor(name: str, status: str, value: Any, threshold: str, reason_code: str) -> Dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "value": value,
        "threshold": threshold,
        "reason_code": reason_code,
    }


def aggregate_network_quality(
    refusal: RefusalEvidence,
    maintainability: MaintainabilityEvidence,
    observability: ObservabilityEvidence,
) -> Dict[str, Any]:
    artifact_ids = {refusal.artifact_id, maintainability.artifact_id, observability.artifact_id}
    if len(artifact_ids) != 1:
        raise ValueError("all evidence inputs must reference the same artifact_id")

    factors: List[Dict[str, Any]] = []
    reason_codes: List[str] = []

    refusal_age = _days_since(refusal.last_observed_at)
    observability_age = _days_since(observability.last_signal_at)

    def add_factor(name: str, failed: bool, value: Any, threshold: str, reason_code: str) -> None:
        factors.append(_factor(name, "risk" if failed else "ok", value, threshold, reason_code))
        if failed:
            reason_codes.append(reason_code)

    add_factor(
        "refusal_rate",
        refusal.refusal_rate > 0.15,
        refusal.refusal_rate,
        "<= 0.15",
        "REFUSAL_RATE_HIGH",
    )
    add_factor(
        "duplicate_refusal_rate",
        refusal.duplicate_refusal_rate >= 0.20,
        refusal.duplicate_refusal_rate,
        "< 0.20",
        "DUPLICATE_REFUSAL_PATTERN",
    )
    add_factor(
        "refusal_calibration",
        not refusal.calibration_pass,
        refusal.calibration_pass,
        "true",
        "REFUSAL_CALIBRATION_FAILED",
    )
    add_factor(
        "maintainability_index",
        maintainability.maintainability_index < 0.70,
        maintainability.maintainability_index,
        ">= 0.70",
        "MAINTAINABILITY_LOW",
    )
    add_factor(
        "public_docs_present",
        not maintainability.public_docs_present,
        maintainability.public_docs_present,
        "true",
        "PUBLIC_DOCS_MISSING",
    )
    add_factor(
        "reproducible_fixture_count",
        maintainability.reproducible_fixture_count < 1,
        maintainability.reproducible_fixture_count,
        ">= 1",
        "REPRO_FIXTURE_MISSING",
    )
    add_factor(
        "artifact_freshness",
        maintainability.stale_days > 45 or refusal_age > 45 or observability_age > 45,
        {
            "maintainability_stale_days": maintainability.stale_days,
            "refusal_age_days": refusal_age,
            "observability_age_days": observability_age,
        },
        "<= 45 days",
        "ARTIFACT_STALE",
    )
    add_factor(
        "telemetry_coverage",
        observability.telemetry_coverage < 0.75,
        observability.telemetry_coverage,
        ">= 0.75",
        "TELEMETRY_COVERAGE_LOW",
    )
    add_factor(
        "observability_blockers",
        observability.unresolved_blocker_count > 0,
        observability.unresolved_blocker_count,
        "0",
        "OBSERVABILITY_BLOCKER_OPEN",
    )
    add_factor(
        "observability_risk_level",
        observability.risk_level in {"high", "critical"},
        observability.risk_level,
        "low or medium",
        "OBSERVABILITY_RISK_HIGH",
    )

    if any(code in reason_codes for code in ("OBSERVABILITY_BLOCKER_OPEN", "OBSERVABILITY_RISK_HIGH")):
        verdict = "observability_blocked"
    elif "ARTIFACT_STALE" in reason_codes:
        verdict = "stale_artifact"
    elif "DUPLICATE_REFUSAL_PATTERN" in reason_codes:
        verdict = "duplicate_risk"
    elif reason_codes:
        verdict = "hold_review"
    else:
        verdict = "route_ready"

    risk_count = len(reason_codes)
    evidence_strength = min(
        1.0,
        0.35
        + min(refusal.sample_size, 50) / 100
        + min(maintainability.reproducible_fixture_count, 3) * 0.05
        + observability.telemetry_coverage * 0.20,
    )
    confidence = round(_clamp(evidence_strength - (risk_count * 0.07)), 2)

    return {
        "artifact_id": refusal.artifact_id,
        "verdict": verdict,
        "confidence": confidence,
        "reason_codes": reason_codes or ["ALL_THRESHOLDS_CLEAR"],
        "contributing_factors": factors,
        "scope": {
            "read_only": True,
            "live_task_issuance": False,
            "reward_decision": False,
            "validator_state_mutation": False,
        },
        "generated_at": datetime.combine(TODAY, datetime.min.time(), tzinfo=timezone.utc).isoformat(),
    }


def _case_paths(case_name: str) -> Dict[str, Path]:
    fixture_dir = Path(__file__).resolve().parent / "fixtures" / case_name
    return {
        "refusal": fixture_dir / "refusal.json",
        "maintainability": fixture_dir / "maintainability.json",
        "observability": fixture_dir / "observability.json",
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Emit one composite network-quality JSON verdict.")
    parser.add_argument("--case", choices=VALID_CASES, default=DEFAULT_CASE, help="sanitized fixture case")
    parser.add_argument("--refusal", type=Path, help="local refusal evidence JSON")
    parser.add_argument("--maintainability", type=Path, help="local maintainability evidence JSON")
    parser.add_argument("--observability", type=Path, help="local observability evidence JSON")
    return parser


def _resolve_paths(args: argparse.Namespace) -> Dict[str, Path]:
    defaults = _case_paths(args.case)
    return {
        "refusal": args.refusal or defaults["refusal"],
        "maintainability": args.maintainability or defaults["maintainability"],
        "observability": args.observability or defaults["observability"],
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    paths = _resolve_paths(args)

    verdict = aggregate_network_quality(
        refusal=load_refusal(paths["refusal"]),
        maintainability=load_maintainability(paths["maintainability"]),
        observability=load_observability(paths["observability"]),
    )
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
