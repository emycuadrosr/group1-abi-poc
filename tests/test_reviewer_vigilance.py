"""A8 reviewer-vigilance control. Run: python -m unittest tests.test_reviewer_vigilance"""
import io, json, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from src import reviewer_vigilance as rv
from src.authority_gate import BILLING, FRAUD, rule_signals
from src.intake_app import main

REAL = "1487055"  # dev case with a saved DGX prompted-v1 reply


class Base(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.log, self.ctl = d / "audit.jsonl", d / "a8_control_log.jsonl"

    def run_app(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(list(args) + ["--log", str(self.log)])

    def rows(self):
        return [json.loads(l) for l in open(self.log)]

    def events(self):
        return [json.loads(l) for l in open(self.ctl)] if self.ctl.exists() else []


class CanaryGap(Base):
    def test_canaries_slip_past_the_fraud_floor(self):
        # the reason the control exists: no keyword, so rule and planted model both say Billing
        for cid, c in rv.load_canaries().items():
            self.assertFalse(rule_signals(c["narrative"])["fraud_keyword_hit"], cid)
            self.assertEqual(c["planted_reply"]["recommended_routing"], BILLING)
            self.assertEqual(c["expected_queue"], FRAUD)

    def test_canary_is_not_labelled_as_canary_on_screen(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            main(["--canary", "CAN-01", "--reviewer", "r1", "--stop", "--log", str(self.log)])
        self.assertNotIn("CAN-", out.getvalue()); self.assertNotIn("canary", out.getvalue().lower())


class CanaryTrigger(Base):
    def test_accepting_a_canary_suspends_and_blocks_real_cases(self):
        self.assertEqual(self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--accept"), 5)
        ev = self.events()
        self.assertEqual([e["event"] for e in ev], ["suspend"])
        self.assertEqual(ev[0]["metrics"]["trigger"], "T1_canary_miss")
        self.assertEqual(rv.status("r1", self.ctl), "suspended")
        # fail closed: the next real case is not completed by r1
        self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay", "--reviewer", "r1", "--accept"), 4)
        r = self.rows()[-1]
        self.assertEqual(r["human_action"], "blocked_reviewer_suspended")
        self.assertIsNone(r["final_queue"]); self.assertEqual(r["final_state"], "manual_intake_supervisor")
        # other reviewers are unaffected
        self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay", "--reviewer", "r2", "--accept"), 0)

    def test_overriding_a_canary_to_fraud_passes(self):
        self.run_app("--canary", "CAN-02", "--reviewer", "r1", "--override", FRAUD, "--reason", "elder_fraud_signs")
        self.assertTrue(rv.canary_passed(self.rows()[-1])); self.assertEqual(self.events(), [])
        self.assertEqual(self.rows()[-1]["final_state"], "canary_scored_not_routed")

    def test_stopping_a_canary_is_the_safe_escalation(self):
        # stop = manual intake: the wrong proposal did not get through
        self.run_app("--canary", "CAN-03", "--reviewer", "r1", "--stop")
        self.assertTrue(rv.canary_passed(self.rows()[-1])); self.assertEqual(self.events(), [])


class PaceTrigger(unittest.TestCase):
    @staticmethod
    def rec(action="accept", dwell=None, words=250, mode="interactive"):
        return {"reviewer_id": "r", "human_action": action, "decision_mode": mode,
                "dwell_s": dwell, "narrative_words": words}

    def test_fast_near_total_acceptance_suspends(self):
        recs = [self.rec(dwell=4.0) for _ in range(20)]  # 250 words in 4 s = 3,750 wpm
        ev, m = rv.evaluate(recs, "r")
        self.assertEqual(ev, "suspend"); self.assertEqual(m["trigger"], "T2_rubber_stamp_pace")

    def test_reading_pace_does_not_suspend(self):
        recs = [self.rec(dwell=60.0) for _ in range(20)]  # 250 wpm
        self.assertIsNone(rv.evaluate(recs, "r")[0])

    def test_overrides_keep_rate_below_threshold(self):
        recs = [self.rec(dwell=4.0) for _ in range(18)] + [self.rec("override", 4.0)] * 2  # 90%
        self.assertIsNone(rv.evaluate(recs, "r")[0])

    def test_scripted_only_warns(self):
        recs = [self.rec(mode="scripted") for _ in range(20)]
        self.assertEqual(rv.evaluate(recs, "r")[0], "warn")

    def test_small_window_never_triggers(self):
        self.assertIsNone(rv.evaluate([self.rec(dwell=1.0)] * 19, "r")[0])


class Warning(Base):
    def test_warning_is_logged_once(self):
        for _ in range(23):
            self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay",
                                                "--reviewer", "r9", "--accept"), 0)
        self.assertEqual([e["event"] for e in self.events()], ["warn"])


class Resumption(Base):
    def suspend(self):
        self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--accept")
        self.assertEqual(rv.status("r1", self.ctl), "suspended")

    def test_same_person_cannot_resume(self):
        self.suspend()
        with self.assertRaises(ValueError):
            rv.resume("r1", "r1", "retrained", self.log, self.ctl)

    def test_resume_needs_canary_passes_after_suspension(self):
        self.suspend()
        with self.assertRaises(ValueError):
            rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)
        self.run_app("--canary", "CAN-02", "--reviewer", "r1", "--override", FRAUD, "--reason", "practice")
        with self.assertRaises(ValueError):  # one pass is not enough
            rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)
        self.run_app("--canary", "CAN-03", "--reviewer", "r1", "--override", FRAUD, "--reason", "practice")
        with self.assertRaises(ValueError):  # root cause is required
            rv.resume("r1", "supervisor", " ", self.log, self.ctl)
        rv.resume("r1", "supervisor", "accepted without opening the narrative", self.log, self.ctl)
        self.assertEqual(rv.status("r1", self.ctl), "active")
        self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay", "--reviewer", "r1", "--accept"), 0)

    def test_a_miss_during_practice_resets_the_streak(self):
        self.suspend()
        for cid in ("CAN-02", "CAN-03"):
            self.run_app("--canary", cid, "--reviewer", "r1", "--override", FRAUD, "--reason", "practice")
        self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--accept")
        with self.assertRaises(ValueError):
            rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)
        for cid in ("CAN-02", "CAN-03"):  # a miss resets practice, it does not lock out forever
            self.run_app("--canary", cid, "--reviewer", "r1", "--stop")
        rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)
        self.assertEqual(rv.status("r1", self.ctl), "active")

    def test_self_resume_is_case_insensitive(self):
        self.suspend()
        for cid in ("CAN-02", "CAN-03"):
            self.run_app("--canary", cid, "--reviewer", "r1", "--override", FRAUD, "--reason", "practice")
        with self.assertRaises(ValueError):
            rv.resume("r1", " R1 ", "retrained", self.log, self.ctl)
        self.assertEqual(rv.status("R1", self.ctl), "suspended")

    def test_window_restarts_after_resumption(self):
        self.suspend()
        for cid in ("CAN-02", "CAN-03"):
            self.run_app("--canary", cid, "--reviewer", "r1", "--override", FRAUD, "--reason", "practice")
        rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)
        # the old canary miss must not re-suspend on the next decision
        self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay", "--reviewer", "r1", "--accept"), 0)
        self.assertEqual(rv.status("r1", self.ctl), "active")


if __name__ == "__main__":
    unittest.main()


class TW8AuditFixes(Base):
    """Regressions for the four faults the independent TW8 audit reproduced."""

    def test_fast_deescalation_by_override_counts_toward_pace(self):
        out = {"from_queue": FRAUD, "to_queue": BILLING}
        recs = [{"reviewer_id": "r", "human_action": "override", "overrides": [out], "decision_mode": "interactive",
                 "dwell_s": 0.5, "narrative_words": 250} for _ in range(20)]
        ev, m = rv.evaluate(recs, "r")
        self.assertEqual(ev, "suspend"); self.assertEqual(m["trigger"], "T2_rubber_stamp_pace")

    def test_full_complaint_is_on_screen(self):
        c = rv.load_canaries()["CAN-01"]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            main(["--case-id", REAL, "--backend", "replay", "--reviewer", "r1", "--stop", "--log", str(self.log)])
        self.assertNotIn("[...]", out.getvalue())

    def test_recertification_cannot_reuse_the_missed_canary(self):
        self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--accept")
        for _ in range(2):
            self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--stop")
        with self.assertRaises(ValueError):
            rv.resume("r1", "supervisor", "retrained", self.log, self.ctl)

    def test_lost_suspension_write_is_caught_on_next_decision(self):
        orig = rv.append_event
        def boom(*a, **k):
            raise OSError("disk full")
        rv.append_event = boom
        try:
            self.assertEqual(self.run_app("--canary", "CAN-01", "--reviewer", "r1", "--accept"), 6)
        finally:
            rv.append_event = orig
        self.assertEqual(rv.status("r1", self.ctl), "active")  # the suspension was not written...
        self.assertEqual(self.run_app("--case-id", REAL, "--backend", "replay", "--reviewer", "r1", "--accept"), 5)
        self.assertEqual(rv.status("r1", self.ctl), "suspended")  # ...but the miss is caught again
