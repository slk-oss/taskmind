import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from taskmind.automation.feedback import Attempt, classify, run_case


class FeedbackTests(unittest.TestCase):
    def failure(self, name, arg="", marker="", detail=""):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            root = ET.Element("robot")
            test = ET.SubElement(ET.SubElement(root, "suite"), "test")
            kw = ET.SubElement(test, "kw", name=name)
            ET.SubElement(kw, "arg").text = arg
            ET.SubElement(kw, "msg", level="INFO").text = marker
            ET.SubElement(kw, "status", status="FAIL").text = detail
            ET.SubElement(test, "status", status="FAIL")
            ET.ElementTree(root).write(output)
            return classify(output, 1)

    def test_only_contracts_lookup_with_explicit_marker_is_retryable(self):
        for arg, marker, expected in [
            ("css=#open-contracts", "TASKMIND_LOCATOR_ABSENT", "locator_absent"),
            ("css=#client-search", "TASKMIND_LOCATOR_ABSENT", "run_error"),
            ("css=#open-contracts", "", "run_error"),
        ]:
            with self.subTest(arg=arg, marker=marker):
                result = self.failure("Click Element", arg, marker, "Timeout")
                self.assertEqual(result.reason, expected)

    def test_wrong_id_and_setup_failure_do_not_retry(self):
        for name, detail, reason in [
            ("Verify Contracts", "Locator expected to have text 'CRM-101'\nActual value: CRM-202",
             "verification_failed"),
            ("Open CRM", "Browser closed", "run_error"),
        ]:
            with self.subTest(name=name):
                attempt = self.failure(name, detail=detail)
                self.assertEqual(attempt.reason, reason)
                execute = Mock(return_value=attempt)
                self.assertEqual(run_case(execute), ("failed", [attempt]))
                execute.assert_called_once_with(False)

    def test_repeated_lookup_failure_stops_after_one_retry(self):
        execute = Mock(return_value=Attempt("Click Element", "locator_absent"))
        status, attempts = run_case(execute)
        self.assertEqual((status, len(attempts)), ("failed", 2))
        self.assertEqual([call.args for call in execute.call_args_list], [(False,), (True,)])

    def test_pass_requires_completed_verification(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            output.write_text('<robot><suite><test><status status="PASS"/></test></suite></robot>')
            self.assertEqual(classify(output, 0).reason, "run_error")
            output.unlink()
            self.assertEqual(classify(output, 1).reason, "run_error")

    def test_fallback_click_requires_unique_exact_role_and_name(self):
        try:
            from taskmind.automation.browser import CrmBrowser, PlaywrightTimeout
        except ModuleNotFoundError as error:
            if error.name not in {"playwright", "robot"}:
                raise
            self.skipTest("requires generation dependencies")

        for count in (0, 1, 2):
            with self.subTest(count=count), patch("taskmind.automation.browser.BuiltIn") as builtin:
                builtin.return_value.get_variable_value.return_value = "enabled"
                browser = CrmBrowser()
                browser.page = Mock()
                primary = browser.page.locator.return_value
                primary.wait_for.side_effect = PlaywrightTimeout("missing")
                primary.count.return_value = 0
                fallback = browser.page.get_by_role.return_value
                fallback.count.return_value = count
                if count == 1:
                    browser.click_element("css=#open-contracts")
                    fallback.click.assert_called_once()
                else:
                    with self.assertRaisesRegex(AssertionError, f"matched {count}"):
                        browser.click_element("css=#open-contracts")
                    fallback.click.assert_not_called()
                browser.page.get_by_role.assert_called_once_with(
                    "button", name="Открыть договоры", exact=True
                )
