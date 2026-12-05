from __future__ import annotations

import json
import os
import re
import subprocess
import unittest
import urllib.request
from typing import Callable, Mapping

from playwright.sync_api import Page, sync_playwright

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:5173").rstrip("/")
_SESSION_CODE_RE = re.compile(r"^SCH-[a-f0-9]+$")


def api_get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_cleanup_sql(session_codes: list[str]) -> str:
    for code in session_codes:
        if not _SESSION_CODE_RE.fullmatch(code):
            raise ValueError(f"Invalid session_code for cleanup: {code!r}")
    codes_sql = ", ".join(f"'{code}'" for code in session_codes)
    return (
        f"DELETE FROM saved_protocols WHERE session_code IN ({codes_sql}); "
        f"DELETE FROM test_sessions WHERE session_code IN ({codes_sql});"
    )


def run_db_cleanup(
    session_codes: list[str],
    env: Mapping[str, str] | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> None:
    if not session_codes:
        return
    env_map = env if env is not None else os.environ
    pg_user = env_map.get("POSTGRES_USER", "schulte")
    pg_db = env_map.get("POSTGRES_DB", "schulte")
    sql = build_cleanup_sql(session_codes)
    cmd = [
        "docker",
        "compose",
        "exec",
        "-T",
        "db",
        "psql",
        "-U",
        pg_user,
        "-d",
        pg_db,
        "-c",
        sql,
    ]
    result = runner(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"E2E DB cleanup failed (exit {result.returncode}): {result.stderr.strip()}"
        )


class MvpAcceptanceE2ETest(unittest.TestCase):
    created_sessions: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.created_sessions = []
        cls._playwright = sync_playwright().start()
        cls._browser = cls._playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            if hasattr(cls, "_browser"):
                cls._browser.close()
        finally:
            if hasattr(cls, "_playwright"):
                cls._playwright.stop()

        if os.environ.get("E2E_CLEANUP_DB", "1") == "1" and cls.created_sessions:
            run_db_cleanup(cls.created_sessions)

    def _new_monitored_page(self) -> tuple[Page, list[str], list[str], list[str]]:
        page = self._browser.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        failed_responses: list[str] = []
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.on(
            "response",
            lambda resp: failed_responses.append(f"{resp.status} {resp.url}")
            if resp.status >= 400
            else None,
        )
        return page, console_errors, page_errors, failed_responses

    def _assert_no_runtime_errors(
        self,
        console_errors: list[str],
        page_errors: list[str],
        failed_responses: list[str],
    ) -> None:
        self.assertEqual(console_errors, [], f"Console errors: {console_errors}")
        self.assertEqual(page_errors, [], f"Page errors: {page_errors}")
        self.assertEqual(failed_responses, [], f"Failed HTTP responses: {failed_responses}")

    def _complete_table(
        self,
        page: Page,
        table_num: int,
        wrong_click_num: int | None = None,
    ) -> None:
        page.get_by_test_id("current-table").filter(has_text=f"Таблица {table_num} из 5").wait_for()
        self.assertTrue(page.get_by_test_id("abort-test-btn").is_enabled())

        if wrong_click_num is not None:
            page.get_by_test_id(f"cell-{wrong_click_num}").click()
            self.assertEqual(page.get_by_test_id("expected-number").inner_text().strip(), "1")
            self.assertEqual(page.get_by_test_id("table-errors").inner_text().strip(), "1")
            self.assertTrue(page.get_by_test_id("abort-test-btn").is_disabled())

        for n in range(1, 26):
            page.get_by_test_id(f"cell-{n}").click()
            if n == 1:
                self.assertTrue(page.get_by_test_id("abort-test-btn").is_disabled())

    def test_01_initial_load_and_optional_empty_history(self) -> None:
        page, console_errors, page_errors, failed_responses = self._new_monitored_page()
        try:
            page.goto(BASE_URL, wait_until="networkidle")
            badge = page.get_by_test_id("subject-badge").inner_text()
            self.assertIn("Демонстрационный испытуемый", badge)

            if os.environ.get("E2E_EXPECT_EMPTY_HISTORY") == "1":
                page.get_by_test_id("nav-history").click()
                page.get_by_test_id("history-empty").wait_for()
                self.assertIn("История пуста", page.get_by_test_id("history-empty").inner_text())

            self._assert_no_runtime_errors(console_errors, page_errors, failed_responses)
        finally:
            page.close()

    def test_02_uc01_a2_abort_on_table_4_and_tab_switch_preservation(self) -> None:
        page, console_errors, page_errors, failed_responses = self._new_monitored_page()
        try:
            page.goto(BASE_URL, wait_until="networkidle")
            page.get_by_test_id("start-test-btn").click()
            page.get_by_test_id("test-active").wait_for()
            session_code = page.locator(".session-code-chip").inner_text().strip()
            self.created_sessions.append(session_code)

            self._complete_table(page, 1, wrong_click_num=2)

            # On Table 2 before clicking: switch to History and back -> active test must persist
            page.get_by_test_id("current-table").filter(has_text="Таблица 2 из 5").wait_for()
            page.get_by_test_id("nav-history").click()
            page.get_by_test_id("history-view").wait_for()
            page.get_by_test_id("nav-test").click()

            page.get_by_test_id("current-table").filter(has_text="Таблица 2 из 5").wait_for()
            self.assertTrue(page.get_by_test_id("abort-test-btn").is_enabled())

            self._complete_table(page, 2)
            self._complete_table(page, 3)

            page.get_by_test_id("current-table").filter(has_text="Таблица 4 из 5").wait_for()
            self.assertTrue(page.get_by_test_id("abort-test-btn").is_enabled())
            page.get_by_test_id("abort-test-btn").click()

            page.get_by_test_id("result-view").wait_for()
            self.assertEqual(page.get_by_test_id("result-status").inner_text().strip(), "Прерван")
            self.assertEqual(page.get_by_test_id("measurements-table").locator("tbody tr").count(), 3)
            self.assertEqual(page.get_by_test_id("time-bar-chart").locator("rect.chart-bar").count(), 3)
            self.assertTrue(page.get_by_test_id("aborted-save-notice").is_visible())
            self.assertTrue(page.get_by_test_id("indices-reason").is_visible())

            protocols = api_get("/api/protocols")
            self.assertTrue(all(item["session_code"] != session_code for item in protocols["items"]))

            self._assert_no_runtime_errors(console_errors, page_errors, failed_responses)
        finally:
            page.close()

    def test_03_uc01_to_uc04_complete_save_idempotent_and_open_detail(self) -> None:
        page, console_errors, page_errors, failed_responses = self._new_monitored_page()
        try:
            page.goto(BASE_URL, wait_until="networkidle")
            page.get_by_test_id("start-test-btn").click()
            page.get_by_test_id("test-active").wait_for()
            session_code = page.locator(".session-code-chip").inner_text().strip()
            self.created_sessions.append(session_code)

            self._complete_table(page, 1, wrong_click_num=5)
            self._complete_table(page, 2)
            self._complete_table(page, 3, wrong_click_num=10)
            self._complete_table(page, 4)
            self._complete_table(page, 5)

            page.get_by_test_id("result-view").wait_for()
            self.assertEqual(page.get_by_test_id("result-status").inner_text().strip(), "Завершён")
            self.assertEqual(page.get_by_test_id("measurements-table").locator("tbody tr").count(), 5)
            self.assertEqual(page.get_by_test_id("total-errors").inner_text().strip(), "2")
            self.assertEqual(page.get_by_test_id("time-bar-chart").locator("rect.chart-bar").count(), 5)
            self.assertTrue(page.get_by_test_id("indices-reason").is_visible())

            # Before Save: must NOT be present in history
            protocols_before = api_get("/api/protocols")
            self.assertTrue(all(item["session_code"] != session_code for item in protocols_before["items"]))

            # Save protocol (UC-03) and check idempotency
            page.get_by_test_id("save-protocol-btn").click()
            page.get_by_test_id("save-confirmation").wait_for()
            self.assertIn("Результат сохранён", page.get_by_test_id("save-confirmation").inner_text())

            with page.expect_response(
                lambda r: r.url.endswith("/api/protocols") and r.request.method == "POST"
            ) as repeat_resp_info:
                page.get_by_test_id("save-protocol-btn").click()
            repeat_resp = repeat_resp_info.value
            self.assertEqual(repeat_resp.status, 200)
            self.assertFalse(repeat_resp.json()["created"])
            protocols_after = api_get("/api/protocols")
            matching = [item for item in protocols_after["items"] if item["session_code"] == session_code]
            self.assertEqual(len(matching), 1)

            # Open history and detail view (UC-04)
            page.get_by_test_id("open-history-btn").click()
            page.get_by_test_id("history-view").wait_for()
            row = page.get_by_test_id(f"protocol-item-{session_code}")
            row.wait_for()
            row.click()

            page.get_by_test_id("protocol-detail").wait_for()
            self.assertIn(session_code, page.get_by_test_id("protocol-detail").inner_text())
            self.assertEqual(page.get_by_test_id("measurements-table").locator("tbody tr").count(), 5)

            self._assert_no_runtime_errors(console_errors, page_errors, failed_responses)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
