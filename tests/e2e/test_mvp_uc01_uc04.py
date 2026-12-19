from __future__ import annotations

import json
import os
import re
import subprocess
import unittest
import urllib.request
from typing import Callable, Mapping
from uuid import uuid4

from playwright.sync_api import Page, sync_playwright

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:5173").rstrip("/")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
_SESSION_CODE_RE = re.compile(r"^SCH-[a-f0-9]+$")
_USERNAME_RE = re.compile(r"^[a-z0-9._-]+$")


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


def run_user_cleanup(
    usernames: list[str],
    env: Mapping[str, str] | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> None:
    if not usernames:
        return
    for name in usernames:
        if not _USERNAME_RE.fullmatch(name):
            raise ValueError(f"Invalid username for cleanup: {name!r}")
    names_sql = ", ".join(f"'{u}'" for u in usernames)
    sql = (
        f"DELETE FROM saved_protocols WHERE subject_id IN "
        f"(SELECT id FROM subjects WHERE user_id IN (SELECT id FROM users WHERE username IN ({names_sql}))); "
        f"DELETE FROM test_sessions WHERE subject_id IN "
        f"(SELECT id FROM subjects WHERE user_id IN (SELECT id FROM users WHERE username IN ({names_sql}))); "
        f"DELETE FROM subjects WHERE user_id IN (SELECT id FROM users WHERE username IN ({names_sql})); "
        f"DELETE FROM users WHERE username IN ({names_sql});"
    )
    env_map = env if env is not None else os.environ
    pg_user = env_map.get("POSTGRES_USER", "schulte")
    pg_db = env_map.get("POSTGRES_DB", "schulte")
    result = runner(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", pg_user, "-d", pg_db, "-c", sql],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"E2E user cleanup failed (exit {result.returncode}): {result.stderr.strip()}"
        )


class MvpAcceptanceE2ETest(unittest.TestCase):
    created_sessions: list[str]
    created_usernames: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.created_sessions = []
        cls.created_usernames = []
        cls._playwright = sync_playwright().start()
        launch_kwargs: dict = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        cls._browser = cls._playwright.chromium.launch(**launch_kwargs)

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            if hasattr(cls, "_browser"):
                cls._browser.close()
        finally:
            if hasattr(cls, "_playwright"):
                cls._playwright.stop()

        if os.environ.get("E2E_CLEANUP_DB", "1") == "1":
            try:
                run_db_cleanup(cls.created_sessions)
            finally:
                run_user_cleanup(cls.created_usernames)

    def _new_monitored_page(self) -> tuple[Page, list[str], list[str], list[str]]:
        context = self._browser.new_context()
        page = context.new_page()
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

    def _login(self, page: Page, username: str, password: str) -> None:
        page.get_by_test_id("login-view").wait_for()
        page.get_by_test_id("login-username").fill(username)
        page.get_by_test_id("login-password").fill(password)
        page.get_by_test_id("login-submit-btn").click()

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

    def test_full_auth_admin_patient_uc01_to_uc04_and_admin_review(self) -> None:
        patient_username = f"e2e_{uuid4().hex[:8]}"
        patient_password = "PassInitial1"
        patient_new_password = "PassUpdated2"
        patient_display_name = "Тестовый Пациент Е2Е"
        self.created_usernames.append(patient_username)

        page, console_errors, page_errors, failed_responses = self._new_monitored_page()
        try:
            # 1. Unauthenticated access shows login screen only; wrong password shows error
            page.goto(BASE_URL, wait_until="networkidle")
            page.get_by_test_id("login-view").wait_for()
            self.assertEqual(page.get_by_test_id("nav-test").count(), 0)

            self._login(page, ADMIN_USERNAME, "wrong-password")
            page.get_by_test_id("login-error").wait_for()
            self.assertIn("Неверный логин или пароль", page.get_by_test_id("login-error").inner_text())

            # 2. Admin logs in, creates patient with generated/known password, copies, logs out
            self._login(page, ADMIN_USERNAME, ADMIN_PASSWORD)
            page.get_by_test_id("admin-patients-view").wait_for()
            page.get_by_test_id("create-patient-toggle-btn").click()
            page.get_by_test_id("create-display-name").fill(patient_display_name)
            page.get_by_test_id("create-username").fill(patient_username)
            page.get_by_test_id("create-password").fill(patient_password)
            page.get_by_test_id("create-patient-submit-btn").click()

            creds_card = page.get_by_test_id("created-credentials-card")
            creds_card.wait_for()
            self.assertIn(patient_username, creds_card.inner_text())
            self.assertIn(patient_password, creds_card.inner_text())
            subject_code = (
                page.locator(f'[data-testid^="patient-row-"]')
                .filter(has_text=patient_username)
                .get_attribute("data-testid")
                .replace("patient-row-", "")
            )
            page.get_by_test_id("logout-btn").click()
            page.get_by_test_id("login-view").wait_for()

            # 3. Patient logs in, sees empty history, tests abort at Table 4, completes 5 tables + saves
            self._login(page, patient_username, patient_password)
            page.get_by_test_id("test-intro").wait_for()
            self.assertIn(patient_display_name, page.get_by_test_id("user-badge").inner_text())

            page.get_by_test_id("nav-history").click()
            page.get_by_test_id("history-empty").wait_for()
            self.assertIn("История пуста", page.get_by_test_id("history-empty").inner_text())

            page.get_by_test_id("nav-test").click()
            page.get_by_test_id("start-test-btn").click()
            page.get_by_test_id("test-active").wait_for()
            aborted_code = page.locator(".session-code-chip").inner_text().strip()
            self.created_sessions.append(aborted_code)

            self._complete_table(page, 1, wrong_click_num=2)
            # Switch tabs mid-test -> active session persists
            page.get_by_test_id("current-table").filter(has_text="Таблица 2 из 5").wait_for()
            page.get_by_test_id("nav-history").click()
            page.get_by_test_id("history-view").wait_for()
            page.get_by_test_id("nav-test").click()
            page.get_by_test_id("current-table").filter(has_text="Таблица 2 из 5").wait_for()

            self._complete_table(page, 2)
            self._complete_table(page, 3)
            page.get_by_test_id("current-table").filter(has_text="Таблица 4 из 5").wait_for()
            page.get_by_test_id("abort-test-btn").click()

            page.get_by_test_id("result-view").wait_for()
            self.assertEqual(page.get_by_test_id("result-status").inner_text().strip(), "Прерван")
            self.assertEqual(page.get_by_test_id("measurements-table").locator("tbody tr").count(), 3)
            self.assertTrue(page.get_by_test_id("aborted-save-notice").is_visible())
            self.assertTrue(page.get_by_test_id("indices-unavailable-badge").is_visible())
            self.assertIn("Недоступны", page.get_by_test_id("indices-unavailable-badge").inner_text())

            # Full 5 tables
            page.get_by_test_id("new-test-btn").click()
            page.get_by_test_id("start-test-btn").click()
            page.get_by_test_id("test-active").wait_for()
            completed_code = page.locator(".session-code-chip").inner_text().strip()
            self.created_sessions.append(completed_code)

            self._complete_table(page, 1, wrong_click_num=5)
            self._complete_table(page, 2)
            self._complete_table(page, 3, wrong_click_num=10)
            self._complete_table(page, 4)
            self._complete_table(page, 5)

            page.get_by_test_id("result-view").wait_for()
            self.assertEqual(page.get_by_test_id("result-status").inner_text().strip(), "Завершён")
            self.assertEqual(page.get_by_test_id("total-errors").inner_text().strip(), "2")
            result_indices = page.get_by_test_id("indices-block")
            self.assertNotIn("Доступны", result_indices.inner_text())
            self.assertEqual(page.get_by_test_id("indices-unavailable-badge").count(), 0)
            self.assertEqual(page.get_by_test_id("indices-reason").count(), 0)
            self.assertNotIn("Недоступно", result_indices.inner_text())

            # Save protocol (UC-03) and idempotent repeat save
            page.get_by_test_id("save-protocol-btn").click()
            page.get_by_test_id("save-confirmation").wait_for()
            self.assertIn("Результат сохранён", page.get_by_test_id("save-confirmation").inner_text())

            with page.expect_response(
                lambda r: r.url.endswith("/api/protocols") and r.request.method == "POST"
            ) as repeat_resp_info:
                page.get_by_test_id("save-protocol-btn").click()
            self.assertEqual(repeat_resp_info.value.status, 200)
            self.assertFalse(repeat_resp_info.value.json()["created"])

            page.get_by_test_id("open-history-btn").click()
            page.get_by_test_id("history-view").wait_for()
            row = page.get_by_test_id(f"protocol-item-{completed_code}")
            row.wait_for()
            row.click()
            page.get_by_test_id("protocol-detail").wait_for()
            self.assertIn(completed_code, page.get_by_test_id("protocol-detail").inner_text())
            history_indices = page.get_by_test_id("protocol-detail").get_by_test_id("indices-block")
            self.assertNotIn("Доступны", history_indices.inner_text())
            self.assertEqual(page.get_by_test_id("indices-unavailable-badge").count(), 0)

            page.get_by_test_id("logout-btn").click()
            page.get_by_test_id("login-view").wait_for()

            # 4. Admin views patient's saved protocol, verifies logout right alignment & all-results summary tab, archives patient
            self._login(page, ADMIN_USERNAME, ADMIN_PASSWORD)
            page.get_by_test_id("admin-patients-view").wait_for()
            logout_box = page.get_by_test_id("logout-btn").bounding_box()
            nav_box = page.locator(".nav-tabs").bounding_box()
            topbar_box = page.locator(".topbar-inner").bounding_box()
            self.assertIsNotNone(logout_box)
            self.assertIsNotNone(nav_box)
            self.assertIsNotNone(topbar_box)
            self.assertGreaterEqual(logout_box["x"], nav_box["x"] + nav_box["width"])
            self.assertGreaterEqual(
                logout_box["x"] + logout_box["width"],
                topbar_box["x"] + topbar_box["width"] - 32,
            )

            page.get_by_test_id(f"open-patient-results-btn-{subject_code}").click()
            page.get_by_test_id("admin-results-view").wait_for()

            admin_proto_row = page.get_by_test_id(f"admin-protocol-item-{completed_code}")
            admin_proto_row.wait_for()
            admin_proto_row.click()
            page.get_by_test_id("admin-protocol-detail").wait_for()
            self.assertIn(completed_code, page.get_by_test_id("admin-protocol-detail").inner_text())
            admin_indices = page.get_by_test_id("admin-protocol-detail").get_by_test_id("indices-block")
            self.assertNotIn("Доступны", admin_indices.inner_text())
            self.assertEqual(page.get_by_test_id("indices-unavailable-badge").count(), 0)
            self.assertNotIn("Недоступно", admin_indices.inner_text())

            # Switch to "Все результаты" summary & averaging tab
            page.get_by_test_id("admin-nav-all-results").click()
            page.get_by_test_id("admin-all-results-view").wait_for()
            page.get_by_test_id("admin-summary-table").wait_for()
            summary_table_text = page.get_by_test_id("admin-summary-table").inner_text()
            self.assertIn(patient_display_name, summary_table_text)
            self.assertNotIn("—", page.get_by_test_id("avg-er").inner_text())
            self.assertNotIn("—", page.get_by_test_id("avg-vr").inner_text())
            self.assertNotIn("—", page.get_by_test_id("avg-pu").inner_text())

            page.get_by_test_id("summary-patient-filter").select_option(subject_code)
            page.get_by_test_id("avg-protocols-count").filter(has_text="Протоколов: 1").wait_for()
            page.get_by_test_id("summary-open-protocol-btn").first.click()
            page.get_by_test_id("admin-all-protocol-detail").wait_for()
            self.assertIn(completed_code, page.get_by_test_id("admin-all-protocol-detail").inner_text())
            page.get_by_test_id("summary-back-to-list-btn").click()
            page.get_by_test_id("admin-summary-table").wait_for()

            page.get_by_test_id("admin-nav-patients").click()
            page.get_by_test_id(f"archive-patient-btn-{subject_code}").click()
            page.get_by_test_id(f"archive-patient-btn-{subject_code}").filter(has_text="Восстановить").wait_for()
            page.get_by_test_id("logout-btn").click()

            # Archived patient cannot log in
            self._login(page, patient_username, patient_password)
            page.get_by_test_id("login-error").wait_for()
            self.assertIn("архивирована", page.get_by_test_id("login-error").inner_text().lower())

            # Admin restores and resets password
            self._login(page, ADMIN_USERNAME, ADMIN_PASSWORD)
            page.get_by_test_id("admin-patients-view").wait_for()
            page.get_by_test_id(f"archive-patient-btn-{subject_code}").click()
            page.get_by_test_id(f"archive-patient-btn-{subject_code}").filter(has_text="Архивировать").wait_for()
            page.get_by_test_id(f"reset-password-btn-{subject_code}").click()
            page.get_by_test_id("reset-password-input").fill(patient_new_password)
            page.get_by_test_id("reset-password-form").locator("button[type='submit']").click()
            page.get_by_test_id("created-credentials-card").wait_for()
            page.get_by_test_id("logout-btn").click()

            # Patient logs in with new password
            self._login(page, patient_username, patient_new_password)
            page.get_by_test_id("test-intro").wait_for()

            unexpected_console = [
                msg
                for msg in console_errors
                if "status of 401 (Unauthorized)" not in msg and "status of 403 (Forbidden)" not in msg
            ]
            self.assertEqual(unexpected_console, [], f"Unexpected console errors: {unexpected_console}")
            self.assertEqual(page_errors, [], f"Page errors: {page_errors}")
            # Expected 401/403 responses from /api/auth/me (unauthenticated boot) and invalid/archived login tests
            unexpected_http = [
                r
                for r in failed_responses
                if not (
                    (r.startswith("401 ") and ("/api/auth/me" in r or "/api/auth/login" in r))
                    or (r.startswith("403 ") and "/api/auth/login" in r)
                )
            ]
            self.assertEqual(unexpected_http, [], f"Unexpected HTTP errors: {unexpected_http}")
        finally:
            page.context.close()


if __name__ == "__main__":
    unittest.main()
