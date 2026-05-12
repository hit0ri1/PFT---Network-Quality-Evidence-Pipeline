# PFT - Network Quality Evidence Pipeline

Compact, read-only Python composition layer for combining sanitized refusal,
maintainability, and observability evidence into one network-quality review
signal.

The pipeline is intentionally a thin aggregator over public-artifact evidence.
It is not a task router, reward engine, validator scorer, live issuance tool, or
state mutation path.

## Normalized Inputs

The entry point accepts three local JSON fixture files:

- Refusal evidence: `artifact_id`, `sample_size`, `refusal_rate`,
  `duplicate_refusal_rate`, `calibration_pass`, `last_observed_at`
- Maintainability evidence: `artifact_id`, `maintainability_index`,
  `public_docs_present`, `reproducible_fixture_count`, `stale_days`
- Observability evidence: `artifact_id`, `telemetry_coverage`,
  `unresolved_blocker_count`, `risk_level`, `last_signal_at`

Only sanitized local fixture data is included. No private task data, live
validator state, rewards data, credentials, or mutable network calls are used.

## Run

```powershell
python network_quality_pipeline.py --case route_ready
python network_quality_pipeline.py --case hold_review
python network_quality_pipeline.py --case observability_blocked
```

You can also pass explicit local fixture paths:

```powershell
python network_quality_pipeline.py `
  --refusal fixtures/route_ready/refusal.json `
  --maintainability fixtures/route_ready/maintainability.json `
  --observability fixtures/route_ready/observability.json
```

The command emits one composite network-quality JSON verdict with confidence,
contributing factors, and reason codes suitable for downstream Hive Mind review.

## Verdicts

- `route_ready`: evidence is current, observable, maintainable, and low-risk.
- `hold_review`: one or more review inputs are below readiness thresholds.
- `duplicate_risk`: refusal evidence indicates likely duplicate or repeated
  request patterns.
- `stale_artifact`: maintainability or signal freshness has aged beyond the
  review window.
- `observability_blocked`: missing telemetry or unresolved observability
  blockers prevent route readiness.

Verdict precedence is deterministic:

`observability_blocked` -> `stale_artifact` -> `duplicate_risk` ->
`hold_review` -> `route_ready`.

## Scope Controls

This repository is read-only by design:

- no writes to fixture files during execution
- no network access
- no live task issuance
- no reward decisions
- no validator-state mutation
- no persistent scoring registry
