import unittest
from datetime import date

from network_quality_pipeline import (
    MaintainabilityEvidence,
    ObservabilityEvidence,
    RefusalEvidence,
    aggregate_network_quality,
)


class NetworkQualityPipelineTests(unittest.TestCase):
    def base_refusal(self) -> RefusalEvidence:
        return RefusalEvidence(
            artifact_id="artifact",
            sample_size=30,
            refusal_rate=0.03,
            duplicate_refusal_rate=0.01,
            calibration_pass=True,
            last_observed_at=date(2026, 5, 10),
        )

    def base_maintainability(self) -> MaintainabilityEvidence:
        return MaintainabilityEvidence(
            artifact_id="artifact",
            maintainability_index=0.82,
            public_docs_present=True,
            reproducible_fixture_count=2,
            stale_days=2,
        )

    def base_observability(self) -> ObservabilityEvidence:
        return ObservabilityEvidence(
            artifact_id="artifact",
            telemetry_coverage=0.88,
            unresolved_blocker_count=0,
            risk_level="low",
            last_signal_at=date(2026, 5, 11),
        )

    def test_route_ready_when_all_thresholds_clear(self) -> None:
        verdict = aggregate_network_quality(
            self.base_refusal(),
            self.base_maintainability(),
            self.base_observability(),
        )
        self.assertEqual(verdict["verdict"], "route_ready")
        self.assertEqual(verdict["reason_codes"], ["ALL_THRESHOLDS_CLEAR"])

    def test_duplicate_risk_precedes_general_hold_review(self) -> None:
        refusal = self.base_refusal()
        duplicate_refusal = RefusalEvidence(
            **{**refusal.__dict__, "duplicate_refusal_rate": 0.31, "refusal_rate": 0.20}
        )
        verdict = aggregate_network_quality(
            duplicate_refusal,
            self.base_maintainability(),
            self.base_observability(),
        )
        self.assertEqual(verdict["verdict"], "duplicate_risk")
        self.assertIn("DUPLICATE_REFUSAL_PATTERN", verdict["reason_codes"])

    def test_stale_artifact_precedes_duplicate_risk(self) -> None:
        refusal = self.base_refusal()
        duplicate_refusal = RefusalEvidence(
            **{**refusal.__dict__, "duplicate_refusal_rate": 0.22}
        )
        maintainability = self.base_maintainability()
        stale_maintainability = MaintainabilityEvidence(
            **{**maintainability.__dict__, "stale_days": 60}
        )
        verdict = aggregate_network_quality(
            duplicate_refusal,
            stale_maintainability,
            self.base_observability(),
        )
        self.assertEqual(verdict["verdict"], "stale_artifact")
        self.assertIn("ARTIFACT_STALE", verdict["reason_codes"])

    def test_observability_blocked_has_top_precedence(self) -> None:
        observability = self.base_observability()
        blocked_observability = ObservabilityEvidence(
            **{**observability.__dict__, "unresolved_blocker_count": 1, "risk_level": "high"}
        )
        verdict = aggregate_network_quality(
            self.base_refusal(),
            self.base_maintainability(),
            blocked_observability,
        )
        self.assertEqual(verdict["verdict"], "observability_blocked")
        self.assertIn("OBSERVABILITY_BLOCKER_OPEN", verdict["reason_codes"])


if __name__ == "__main__":
    unittest.main()
