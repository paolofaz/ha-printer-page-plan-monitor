"""Exercise the actual LEDM parser with canned XML and no printer."""
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


ROOT = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "printer_page_plan_monitor"
)
TEST_PACKAGE = "_printer_ledm_test"


class FakeResponse:
    def __init__(self, xml):
        self.xml = xml

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False

    def raise_for_status(self):
        pass

    async def text(self):
        return self.xml


class FakeSession:
    def __init__(self, entries):
        self.entries = entries

    def get(self, _url):
        markers = "".join(
            f"<p:Consumable><p:MarkerColor>{color}</p:MarkerColor>"
            f"<p:ConsumableRawPercentageLevelRemaining>{level}"
            "</p:ConsumableRawPercentageLevelRemaining></p:Consumable>"
            for color, level in self.entries
        )
        return FakeResponse(
            '<p:ProductUsage xmlns:p="urn:ledm:test">'
            "<p:SubscriptionImpressions>251</p:SubscriptionImpressions>"
            f"{markers}</p:ProductUsage>"
        )


class LEDMPrinterTests(unittest.IsolatedAsyncioTestCase):
    async def read_printer(self, entries):
        package = types.ModuleType(TEST_PACKAGE)
        package.__path__ = [str(ROOT)]
        # The client only references aiohttp for its session type annotation.
        with patch.dict(
            sys.modules,
            {TEST_PACKAGE: package, "aiohttp": types.ModuleType("aiohttp")},
        ):
            client = importlib.import_module(f"{TEST_PACKAGE}.client")
            data = await client.LEDMPrinterClient(
                FakeSession(entries), "printer.test"
            ).async_get_data()
        self.assertEqual(data.subscription_impressions, 251)
        return data

    async def test_tricolor_cartridge(self):
        data = await self.read_printer([("Black", 80), ("CyanMagentaYellow", 34)])
        self.assertEqual(data.ink_black, 80)
        self.assertEqual(data.ink_tricolor, 34)
        self.assertEqual((data.ink_cyan, data.ink_magenta, data.ink_yellow), (None,) * 3)

    async def test_separate_cartridges(self):
        data = await self.read_printer(
            [("Black", 80), ("Cyan", 8), ("Magenta", 9), ("Yellow", 10)]
        )
        self.assertEqual(
            (data.ink_black, data.ink_cyan, data.ink_magenta, data.ink_yellow),
            (80, 8, 9, 10),
        )
        self.assertIsNone(data.ink_tricolor)

    async def test_empty_tricolor_is_zero_not_unknown(self):
        data = await self.read_printer([("CyanMagentaYellow", 0)])
        self.assertEqual(data.ink_tricolor, 0)
