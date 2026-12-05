from __future__ import annotations

import subprocess
import unittest

from tests.e2e.test_mvp_uc01_uc04 import build_cleanup_sql, run_db_cleanup


class CleanupHelperTest(unittest.TestCase):
    def test_build_cleanup_sql_rejects_invalid_session_code(self) -> None:
        with self.assertRaises(ValueError):
            build_cleanup_sql(["SCH-abc123; DROP TABLE test_sessions;--"])

    def test_build_cleanup_sql_accepts_valid_codes(self) -> None:
        sql = build_cleanup_sql(["SCH-a1b2c3d4e5f6"])
        self.assertIn("'SCH-a1b2c3d4e5f6'", sql)

    def test_run_db_cleanup_uses_env_and_raises_on_failure(self) -> None:
        calls: list[list[str]] = []

        def fake_runner(cmd, **_kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr="psql failed")

        with self.assertRaises(RuntimeError):
            run_db_cleanup(
                ["SCH-a1b2c3d4e5f6"],
                env={"POSTGRES_USER": "custom_user", "POSTGRES_DB": "custom_db"},
                runner=fake_runner,
            )

        self.assertEqual(len(calls), 1)
        self.assertIn("custom_user", calls[0])
        self.assertIn("custom_db", calls[0])


if __name__ == "__main__":
    unittest.main()
