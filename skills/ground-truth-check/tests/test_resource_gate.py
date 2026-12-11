"""resource-gate contract, exercised through the real CLI (stdlib unittest, no mocks)."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "bin" / "resource-gate.py"
NOW = "2026-01-01T12:00:00Z"


def contract(system="ok", burn="ok", branches=None, generated="2026-01-01T11:55:00Z",
             interval=600):
    return {
        "meta": {"generated": generated, "interval_sec": interval},
        "system": {"status": system,
                   "branches": {k: {"status": v} for k, v in
                                (branches or {"cpu": "ok", "memory": "ok", "disk": "ok"}).items()}},
        "burn_down": {"status": burn},
    }


class ResourceGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def run_gate(self, payload=None, raw=None, path=None, extra=()):
        target = path or self.dir / "contract.json"
        if raw is not None:
            target.write_text(raw, encoding="utf-8")
        elif payload is not None:
            target.write_text(json.dumps(payload), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--contract", str(target), "--now", NOW, *extra],
            capture_output=True, text=True, check=False)
        out = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc.returncode, out

    def test_all_ok_is_full(self):
        rc, out = self.run_gate(contract())
        self.assertEqual((rc, out["posture"], out["fresh"], out["age_sec"]), (0, "full", True, 300))
        self.assertEqual(out["reasons"], [])

    def test_informational_component_does_not_degrade(self):
        rc, out = self.run_gate(contract(branches={"cpu": "ok", "network": "informational"}))
        self.assertEqual((rc, out["posture"]), (0, "full"))

    def test_warn_is_light(self):
        rc, out = self.run_gate(contract(system="warn", branches={"cpu": "ok", "agentic_tools": "warn"}))
        self.assertEqual((rc, out["posture"]), (0, "light"))
        self.assertIn("system.branches.agentic_tools: warn", out["reasons"])

    def test_component_crit_is_read_only(self):
        rc, out = self.run_gate(contract(system="warn", branches={"cpu": "ok", "disk": "crit"}))
        self.assertEqual((rc, out["posture"]), (3, "read-only"))
        self.assertIn("system.branches.disk: crit", out["reasons"])

    def test_burn_down_crit_is_read_only_even_with_free_disk(self):
        rc, out = self.run_gate(contract(burn="crit", branches={"disk": "ok"}))
        self.assertEqual((rc, out["posture"]), (3, "read-only"))
        self.assertIn("burn_down: crit", out["reasons"])

    def test_system_crit_with_components_ok_is_read_only(self):
        rc, out = self.run_gate(contract(system="crit"))
        self.assertEqual((rc, out["posture"]), (3, "read-only"))

    def test_stale_contract_is_unavailable_even_if_ok(self):
        rc, out = self.run_gate(contract(generated="2026-01-01T11:00:00Z"))
        self.assertEqual((rc, out["posture"], out["fresh"]), (4, "unavailable", False))
        self.assertTrue(any("stale" in r for r in out["reasons"]))

    def test_max_age_override(self):
        rc, out = self.run_gate(contract(generated="2026-01-01T11:00:00Z"), extra=("--max-age-sec", "7200"))
        self.assertEqual((rc, out["posture"]), (0, "full"))

    def test_future_generated_is_unavailable(self):
        rc, out = self.run_gate(contract(generated="2026-01-01T12:10:00Z"))
        self.assertEqual((rc, out["posture"], out["fresh"]), (4, "unavailable", False))
        self.assertTrue(any("future" in r for r in out["reasons"]))

    def test_invalid_json_is_unavailable(self):
        rc, out = self.run_gate(raw="{not json")
        self.assertEqual((rc, out["posture"]), (4, "unavailable"))

    def test_missing_file_is_unavailable(self):
        rc, out = self.run_gate(path=self.dir / "absent.json")
        self.assertEqual((rc, out["posture"]), (4, "unavailable"))

    def test_missing_system_is_unavailable(self):
        payload = contract()
        del payload["system"]
        rc, out = self.run_gate(payload)
        self.assertEqual((rc, out["posture"]), (4, "unavailable"))

    def test_unknown_status_fails_closed(self):
        rc, out = self.run_gate(contract(branches={"cpu": "green"}))
        self.assertEqual((rc, out["posture"]), (4, "unavailable"))

    def test_usage_error_exits_2(self):
        proc = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 2)
        bad_now = subprocess.run(
            [sys.executable, str(SCRIPT), "--contract", "x", "--now", "yesterday"],
            capture_output=True, text=True, check=False)
        self.assertEqual(bad_now.returncode, 2)

    def test_non_finite_interval_is_unavailable(self):
        # R1/R2: Infinity let a stale contract pass as full; NaN crashed with rc=1.
        for interval in (float("inf"), float("nan")):
            payload = contract(generated="2025-01-01T00:00:00Z", interval=interval)
            rc, out = self.run_gate(payload)
            self.assertEqual((rc, out["posture"]), (4, "unavailable"), interval)

    def test_non_finite_max_age_flag_is_usage_error(self):
        # Fresh contract: without the flag it is "full", so rc 2 can only come from the flag.
        rc, out = self.run_gate(contract())
        self.assertEqual((rc, out["posture"]), (0, "full"))
        for value in ("inf", "nan", "-inf"):
            rc, out = self.run_gate(contract(), extra=("--max-age-sec", value))
            self.assertEqual((rc, out), (2, None), value)

    def test_non_string_status_is_unavailable(self):
        # G1: list/object used to raise TypeError (rc 1).
        for status in (["ok"], {"a": 1}, 7, None):
            for where in ("system", "burn_down", "component"):
                payload = contract()
                if where == "component":
                    payload["system"]["branches"]["cpu"]["status"] = status
                else:
                    payload[where]["status"] = status
                rc, out = self.run_gate(payload)
                self.assertEqual((rc, out["posture"]), (4, "unavailable"), (where, status))

    def test_stale_reason_states_a_true_comparison(self):
        # G2: age 1200.5s vs max 1200s used to print "age 1200s > max 1200s".
        rc, out = self.run_gate(contract(generated="2026-01-01T11:39:59.500Z"))
        self.assertEqual((rc, out["posture"]), (4, "unavailable"))
        self.assertIn("contract stale: age 1201s > max 1200s", out["reasons"])

    def test_missing_empty_or_non_object_branches_is_unavailable(self):
        for branches in (None, {}, []):
            payload = contract()
            if branches is None:
                del payload["system"]["branches"]
            else:
                payload["system"]["branches"] = branches
            rc, out = self.run_gate(payload)
            self.assertEqual((rc, out["posture"]), (4, "unavailable"), branches)


if __name__ == "__main__":
    unittest.main()
