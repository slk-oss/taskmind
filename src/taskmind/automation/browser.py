from playwright.sync_api import Page, Playwright, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from robot.libraries.BuiltIn import BuiltIn
from robot.api import logger
from robot.api.deco import keyword, library


@library(scope="TEST")
class CrmBrowser:
    def __init__(self) -> None:
        self.driver: Playwright | None = None
        self.page: Page

    @keyword("Open CRM")
    def open_crm(self, url: str) -> None:
        self.driver = sync_playwright().start()
        browser = self.driver.chromium.launch()
        self.page = browser.new_page()
        self.page.goto(url)

    @keyword("Fill Field")
    def fill_field(self, locator: str, value: str) -> None:
        self.page.locator(locator).fill(value)

    @keyword("Click Element")
    def click_element(self, locator: str) -> None:
        target = self.page.locator(locator)
        try:
            target.wait_for(state="attached", timeout=5000)
        except PlaywrightTimeout:
            if target.count() != 0:
                raise
            if (locator == "css=#open-contracts"
                    and BuiltIn().get_variable_value("${CONTRACTS_FALLBACK}") == "enabled"):
                target = self.page.get_by_role("button", name="Открыть договоры", exact=True)
                count = target.count()
                if count != 1:
                    raise AssertionError(f"Fallback matched {count} buttons; expected one")
                logger.info("Using contracts role/name fallback")
            else:
                logger.info("TASKMIND_LOCATOR_ABSENT")
                raise AssertionError(f"Element not found: {locator}") from None
        target.click(timeout=5000)

    @keyword("Verify Contracts")
    def verify_contracts(self, client_id: str) -> None:
        screen = self.page.locator("#contracts-screen")
        expect(screen).to_be_visible()
        expect(screen.locator(".client-id")).to_have_text(client_id)
        contract = screen.locator("li").first
        expect(contract).to_be_visible()
        logger.info(f"Verified contracts for {client_id}: {contract.inner_text()}", also_console=True)

    @keyword("Close CRM")
    def close_crm(self) -> None:
        if self.driver is not None:
            self.driver.stop()
