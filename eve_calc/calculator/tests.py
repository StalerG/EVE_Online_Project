import asyncio
import json
import tempfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from calculator import sde_helper, views
from calculator.constants import HUBS
from calculator.management.commands import update_prices, update_stations
from calculator.models import (
    CalculationPreset,
    MarketPrice,
    Station,
    StockItem,
)
from calculator.sde_helper import get_recipe as sde_get_recipe


def make_price(
    *,
    region_id,
    type_id,
    location_id,
    sell=None,
    station_name="",
    region_name="Test",
    buy=None,
):
    station, _ = Station.objects.get_or_create(
        location_id=location_id,
        defaults={"name": station_name},
    )
    if station_name and station.name != station_name:
        station.name = station_name
        station.save()
    return MarketPrice.objects.create(
        region_id=region_id,
        type_id=type_id,
        location=station,
        sell=sell,
        buy=buy,
        region_name=region_name,
    )


class GetBestPricesTests(TestCase):
    def setUp(self):
        make_price(region_id=10000002, type_id=1001, location_id=60000001, sell=9.99, station_name="Expensive")
        make_price(region_id=10000002, type_id=1001, location_id=60000002, sell=3.70, station_name="Cheapest in Jita")
        make_price(region_id=10000002, type_id=1001, location_id=60000003, sell=None, station_name="No sell")
        make_price(region_id=10000002, type_id=1001, location_id=60000004, sell=0, station_name="Zero")
        make_price(region_id=10000042, type_id=1001, location_id=60000005, sell=2.10, station_name="Cheapest overall")
        make_price(region_id=10000042, type_id=1002, location_id=60000006, sell=50)

    def test_region_price_is_minimum_sell_in_that_region(self):
        best = views.get_best_prices([1001], region_id=10000002)

        self.assertEqual(list(best), [1001])
        self.assertEqual(best[1001]["price"], 3.70)
        self.assertEqual(best[1001]["station_name"], "Cheapest in Jita")
        self.assertEqual(best[1001]["region_id"], 10000002)

    def test_global_price_is_minimum_across_regions(self):
        best = views.get_best_prices([1001, 1002])

        self.assertEqual(best[1001]["price"], 2.10)
        self.assertEqual(best[1001]["region_id"], 10000042)
        self.assertEqual(best[1002]["price"], 50)

    def test_missing_type_is_not_returned(self):
        self.assertEqual(views.get_best_prices([999999]), {})
        self.assertEqual(views.get_best_prices([]), {})

    def test_station_name_is_stored_once_and_shared(self):
        price = MarketPrice.objects.get(
            region_id=10000002, type_id=1001, location_id=60000002
        )
        self.assertEqual(price.location.name, "Cheapest in Jita")
        self.assertEqual(price.station_name, "Cheapest in Jita")
        self.assertNotIn(
            "station_name", [field.name for field in MarketPrice._meta.concrete_fields]
        )

        Station.objects.filter(location_id=60000002).update(name="Renamed")
        best = views.get_best_prices([1001], region_id=10000002)
        self.assertEqual(best[1001]["station_name"], "Renamed")


class CalculateViewTests(TestCase):
    RECIPE = {
        "name": "Test Ship",
        "output_quantity": 1,
        "activity_time": 3600,
        "materials": [
            {"type_id": 1001, "quantity": 10},
            {"type_id": 1002, "quantity": 2},
        ],
    }

    def setUp(self):
        make_price(region_id=10000002, type_id=1001, location_id=60000001, sell=9.99, station_name="Expensive", region_name="The Forge")
        make_price(region_id=10000002, type_id=1001, location_id=60000002, sell=3.70, station_name="Cheapest Jita", region_name="The Forge")
        make_price(region_id=10000002, type_id=1001, location_id=60000003, sell=None, buy=1.0, station_name="No sell", region_name="The Forge")
        make_price(region_id=10000002, type_id=1002, location_id=60000004, sell=500, station_name="Jita 1002", region_name="The Forge")
        make_price(region_id=10000042, type_id=1001, location_id=60000005, sell=2.10, station_name="Hek 1001", region_name="Metropolis")
        make_price(region_id=10000042, type_id=1002, location_id=60000006, sell=100, station_name="Hek 1002", region_name="Metropolis")

        recipe_patch = patch("calculator.views.get_recipe", return_value=self.RECIPE)
        name_patch = patch(
            "calculator.views.get_name", side_effect=lambda tid: f"Item {tid}"
        )
        recipe_patch.start()
        name_patch.start()
        self.addCleanup(recipe_patch.stop)
        self.addCleanup(name_patch.stop)

    def _get_json(self, **params):
        params.setdefault("format", "json")
        response = self.client.get(reverse("calculate"), params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    @staticmethod
    def _material(data, type_id):
        return next(m for m in data["materials"] if m["type_id"] == type_id)

    def test_jita_uses_cheapest_sell_across_stations_in_region(self):
        data = self._get_json(type_id=1001, hub="jita")

        self.assertTrue(data["recipe_found"])
        self.assertTrue(data["price_complete"])
        self.assertEqual(data["production_time"], 3600)
        self.assertEqual(data["settings"]["te"], 0)
        self.assertEqual(data["missing_prices"], [])

        tritanium = self._material(data, 1001)
        self.assertEqual(tritanium["unit_price"], 3.70)
        self.assertEqual(tritanium["jita_price"], 3.70)
        self.assertEqual(tritanium["best_price"], 2.10)
        self.assertEqual(tritanium["best_station"], "Hek 1001")
        self.assertEqual(tritanium["best_other_price"], 2.10)
        self.assertEqual(tritanium["best_other_station"], "Hek 1001")
        self.assertEqual(tritanium["best_other_region"], "Metropolis")
        self.assertEqual(tritanium["total"], 37.0)

        second = self._material(data, 1002)
        self.assertEqual(second["unit_price"], 500)
        self.assertEqual(second["best_other_price"], 100)
        self.assertEqual(second["best_other_station"], "Hek 1002")
        self.assertEqual(second["total"], 1000.0)

        self.assertEqual(data["total"], 1037.0)
        self.assertEqual(data["known_total"], 1037.0)

    def test_te_reduces_production_time(self):
        data = self._get_json(type_id=1001, hub="jita", te=20)

        self.assertEqual(data["settings"]["te"], 20)
        self.assertAlmostEqual(data["production_time"], 2880.0)
        self.assertEqual(data["time_calc"]["base_time"], 3600)
        self.assertEqual(data["time_calc"]["te"], 20)
        self.assertAlmostEqual(data["time_calc"]["production_time"], 2880.0)
        self.assertAlmostEqual(data["time_calc"]["saved_time"], 720.0)
        self.assertEqual(data["reactions"], [])
        self.assertEqual(data["planetary_products"], [])

    def test_other_hub_uses_its_region_prices_and_jita_minimum(self):
        data = self._get_json(type_id=1001, hub="hek")

        first = self._material(data, 1001)
        self.assertEqual(first["unit_price"], 2.10)
        self.assertEqual(first["jita_price"], 3.70)
        self.assertEqual(first["best_price"], 2.10)
        self.assertEqual(first["best_other_price"], 3.70)
        self.assertEqual(first["best_other_station"], "Cheapest Jita")
        self.assertEqual(first["best_other_region"], "The Forge")
        self.assertEqual(first["total"], 21.0)

        second = self._material(data, 1002)
        self.assertEqual(second["unit_price"], 100)
        self.assertEqual(second["jita_price"], 500)
        self.assertEqual(second["total"], 200.0)

        self.assertEqual(data["total"], 221.0)

    def test_missing_price_marks_total_incomplete(self):
        make_price(
            region_id=10000042, type_id=1003, location_id=60000007,
            sell=1.50, station_name="Hek 1003", region_name="Metropolis",
        )
        recipe = {
            "name": "Partial Ship",
            "output_quantity": 1,
            "materials": [
                {"type_id": 1001, "quantity": 10},
                {"type_id": 1003, "quantity": 5},
            ],
        }

        with patch("calculator.views.get_recipe", return_value=recipe):
            data = self._get_json(type_id=1003, hub="jita")

        self.assertTrue(data["recipe_found"])
        self.assertFalse(data["price_complete"])
        self.assertIsNone(data["total"])
        self.assertEqual(data["known_total"], 37.0)
        self.assertEqual(data["missing_prices"], [1003])

        missing = self._material(data, 1003)
        self.assertIsNone(missing["unit_price"])
        self.assertIsNone(missing["jita_price"])
        self.assertIsNone(missing["total"])
        self.assertEqual(missing["best_other_price"], 1.50)
        self.assertEqual(missing["best_other_station"], "Hek 1003")
        self.assertEqual(missing["best_price"], 1.50)

    def test_missing_recipe_has_no_total(self):
        with patch("calculator.views.get_recipe", return_value=None):
            data = self._get_json(type_id=999999)

        self.assertFalse(data["recipe_found"])
        self.assertFalse(data["price_complete"])
        self.assertIsNone(data["total"])
        self.assertIsNone(data["production_time"])
        self.assertEqual(data["known_total"], 0.0)
        self.assertEqual(data["materials"], [])
        self.assertEqual(data["missing_prices"], [])

    def test_invalid_type_id_returns_400_instead_of_500(self):
        for value in ("abc", "0", "-5", "1.5"):
            with self.subTest(value=value):
                response = self.client.get(
                    reverse("calculate"), {"type_id": value, "format": "json"}
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"], "invalid_type_id")

        response = self.client.get(reverse("calculate"), {"type_id": "abc"})
        self.assertEqual(response.status_code, 400)


class SdeHelperTests(TestCase):
    def test_unknown_product_returns_none(self):
        self.assertIsNone(sde_get_recipe(999999999))


class UpdatePricesCommandTests(TestCase):
    def setUp(self):
        for type_id in (34, 35, 36):
            make_price(
                region_id=HUBS["jita"],
                type_id=type_id,
                location_id=60000000 + type_id,
                sell=1.0,
                station_name=f"Station {type_id}",
            )

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.errors_file = Path(tmp.name) / "price_errors.json"

        self.stats = {
            hub_name: {"ok": 0, "empty": 0, "skipped": 0, "errors": []}
            for hub_name in HUBS
        }
        self.materials_patch = patch(
            "calculator.management.commands.update_prices.get_all_price_type_ids",
            return_value=[34, 35, 36],
        )
        self.materials_patch.start()
        self.addCleanup(self.materials_patch.stop)

    def _run(self, **options):
        stdout = StringIO()
        with patch.object(update_prices, "ERRORS_FILE", self.errors_file):
            call_command(
                "update_prices",
                hubs="",
                max_age=0,
                stdout=stdout,
                **options,
            )
        return stdout.getvalue()

    @patch.object(update_prices.Command, "_process_all", new_callable=AsyncMock)
    def test_only_errors_keeps_healthy_prices_and_uses_per_hub_ids(self, process_all):
        self.errors_file.write_text(
            json.dumps({"jita": [36], "amarr": [35]}), encoding="utf-8"
        )
        process_all.return_value = self.stats

        self._run(only_errors=True)

        jita_region = HUBS["jita"]
        self.assertEqual(
            MarketPrice.objects.filter(region_id=jita_region).count(), 3
        )

        types_by_hub = next(
            arg for arg in process_all.call_args.args
            if isinstance(arg, dict) and isinstance(arg.get("jita"), list)
        )
        self.assertEqual(types_by_hub["jita"], [36])
        self.assertEqual(types_by_hub["amarr"], [35])
        self.assertEqual(types_by_hub["hek"], [])

        # После успешной добивки пустой файл ошибок удаляется.
        self.assertFalse(self.errors_file.exists())

    @patch.object(update_prices.Command, "_process_all", new_callable=AsyncMock)
    def test_full_update_still_removes_stale_types(self, process_all):
        make_price(
            region_id=HUBS["jita"],
            type_id=999,
            location_id=60000999,
            sell=1.0,
            station_name="Stale station",
        )
        process_all.return_value = self.stats

        self._run(only_errors=False)

        jita_region = HUBS["jita"]
        self.assertFalse(
            MarketPrice.objects.filter(
                region_id=jita_region, type_id=999
            ).exists()
        )
        self.assertEqual(
            MarketPrice.objects.filter(region_id=jita_region).count(), 3
        )


class SaveHubPricesTests(TransactionTestCase):
    def test_prices_are_linked_to_station_and_its_name_is_preserved(self):
        Station.objects.create(location_id=60000001, name="Existing Station")
        orders = [
            SimpleNamespace(location_id=60000001, system_id=30000142, price=10.0, is_buy_order=False),
            SimpleNamespace(location_id=60000001, system_id=30000142, price=9.0, is_buy_order=True),
            SimpleNamespace(location_id=60000002, system_id=30000144, price=5.0, is_buy_order=False),
        ]

        with patch.object(
            update_prices, "get_system_info", return_value=("Jita", "The Forge")
        ):
            asyncio.run(update_prices._save_hub_prices(10000002, 34, orders))

        existing = MarketPrice.objects.get(
            region_id=10000002, type_id=34, location_id=60000001
        )
        self.assertEqual(existing.sell, 10.0)
        self.assertEqual(existing.buy, 9.0)
        self.assertEqual(existing.location.name, "Existing Station")
        self.assertEqual(existing.station_name, "Existing Station")

        new = MarketPrice.objects.get(
            region_id=10000002, type_id=34, location_id=60000002
        )
        self.assertEqual(new.sell, 5.0)
        self.assertIsNotNone(new.location)
        self.assertEqual(new.location.name, "")


class FakeResponse:
    def __init__(self, data=None, headers=None, status=200):
        self._data = data if data is not None else []
        self.headers = headers or {}
        self.status = status

    async def json(self):
        return self._data

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeSession:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"method": "GET", "url": url, "params": dict(params or {})})
        if not self._responses:
            raise AssertionError("Лишний запрос к ESI")
        return self._responses.pop(0)

    def post(self, url, json=None, params=None, timeout=None):
        self.calls.append({
            "method": "POST",
            "url": url,
            "json": json,
            "params": dict(params or {}),
        })
        if not self._responses:
            raise AssertionError("Лишний запрос к ESI")
        return self._responses.pop(0)


class StationNamesFetchTests(TestCase):
    def test_npc_and_structure_ids_are_classified(self):
        self.assertTrue(update_stations.is_public_station_id(60003760))
        self.assertFalse(update_stations.is_public_station_id(1044752365771))
        self.assertTrue(
            update_stations.is_placeholder_station_name("Jita Station", "Jita")
        )
        self.assertFalse(
            update_stations.is_placeholder_station_name(
                "Jita IV - Moon 4 - Caldari Navy Assembly Plant", "Jita"
            )
        )

    def test_fetches_full_names_from_esi_names_endpoint(self):
        session = FakeSession([FakeResponse([
            {"category": "station", "id": 60003760,
             "name": "Jita IV - Moon 4 - Caldari Navy Assembly Plant"},
            {"category": "station", "id": 60008494,
             "name": "Amarr VIII (Oris) - Emperor Family Academy"},
        ])])

        names, errors = asyncio.run(
            update_stations.fetch_npc_station_names([60003760, 60008494], session)
        )

        self.assertEqual(names[60003760], "Jita IV - Moon 4 - Caldari Navy Assembly Plant")
        self.assertEqual(names[60008494], "Amarr VIII (Oris) - Emperor Family Academy")
        self.assertEqual(errors, {})
        self.assertEqual(len(session.calls), 1)
        call = session.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], update_stations.NAMES_URL)
        self.assertEqual(call["json"], [60003760, 60008494])
        self.assertEqual(call["params"], {"datasource": "tranquility"})

    def test_splits_large_id_lists_into_batches(self):
        session = FakeSession([
            FakeResponse([{"id": 60003760, "name": "Full name 1"}]),
            FakeResponse([{"id": 60008494, "name": "Full name 2"}]),
        ])

        with patch.object(update_stations, "NAMES_BATCH_SIZE", 1):
            names, errors = asyncio.run(
                update_stations.fetch_npc_station_names([60003760, 60008494], session)
            )

        self.assertEqual(len(session.calls), 2)
        self.assertEqual(session.calls[0]["json"], [60003760])
        self.assertEqual(session.calls[1]["json"], [60008494])
        self.assertEqual(names, {60003760: "Full name 1", 60008494: "Full name 2"})
        self.assertEqual(errors, {})

    def test_missing_name_is_reported_as_error(self):
        session = FakeSession([FakeResponse([
            {"id": 60003760, "name": "Full name"},
        ])])

        names, errors = asyncio.run(
            update_stations.fetch_npc_station_names([60003760, 60008494], session)
        )

        self.assertIn(60003760, names)
        self.assertIn(60008494, errors)

    def test_retries_after_504(self):
        session = FakeSession([
            FakeResponse(status=504),
            FakeResponse([{"id": 60003760, "name": "Full name"}]),
        ])

        names, errors = asyncio.run(
            update_stations.fetch_npc_station_names(
                [60003760], session, retries=2, delay=0
            )
        )

        self.assertEqual(len(session.calls), 2)
        self.assertEqual(names, {60003760: "Full name"})
        self.assertEqual(errors, {})


class FetchOrdersTests(TestCase):
    @staticmethod
    def _order(location_id, price, is_buy_order=False):
        return {
            "location_id": location_id,
            "system_id": 30000142,
            "price": price,
            "is_buy_order": is_buy_order,
        }

    def test_collects_orders_from_all_pages(self):
        session = FakeSession([
            FakeResponse(
                [self._order(1, 5.0), self._order(1, 4.0, True)],
                {"X-Pages": "3"},
            ),
            FakeResponse([self._order(2, 6.0)], {"X-Pages": "3"}),
            FakeResponse([self._order(3, 7.0)], {"X-Pages": "3"}),
        ])

        orders = asyncio.run(
            update_prices.fetch_orders_async(10000002, 34, session)
        )

        self.assertEqual(
            [call["params"]["page"] for call in session.calls], [1, 2, 3]
        )
        self.assertTrue(
            all(
                call["params"]["type_id"] == 34
                and call["params"]["order_type"] == "all"
                for call in session.calls
            )
        )
        self.assertEqual([order.price for order in orders], [5.0, 4.0, 6.0, 7.0])
        self.assertEqual(orders[1].location_id, 1)
        self.assertTrue(orders[1].is_buy_order)

    def test_single_page_without_header(self):
        session = FakeSession([FakeResponse([self._order(1, 5.0)])])

        orders = asyncio.run(
            update_prices.fetch_orders_async(10000002, 34, session)
        )

        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0]["params"]["page"], 1)
        self.assertEqual(len(orders), 1)

    def test_retries_504_on_the_same_page(self):
        session = FakeSession([
            FakeResponse(status=504),
            FakeResponse([self._order(1, 5.0)], {"X-Pages": "2"}),
            FakeResponse([self._order(2, 6.0)], {"X-Pages": "2"}),
        ])

        orders = asyncio.run(
            update_prices.fetch_orders_async(
                10000002, 34, session, retries=2, delay=0
            )
        )

        self.assertEqual(
            [call["params"]["page"] for call in session.calls], [1, 1, 2]
        )
        self.assertEqual([order.location_id for order in orders], [1, 2])

    def test_404_returns_empty_list(self):
        session = FakeSession([FakeResponse(status=404)])

        orders = asyncio.run(
            update_prices.fetch_orders_async(10000002, 34, session)
        )

        self.assertEqual(orders, [])


class PriceMapsTests(TestCase):
    def setUp(self):
        make_price(region_id=10000002, type_id=1001, location_id=60000001, sell=9.99, station_name="Expensive")
        make_price(region_id=10000002, type_id=1001, location_id=60000002, sell=3.70, station_name="Jita min")
        make_price(region_id=10000042, type_id=1001, location_id=60000005, sell=2.10, station_name="Hek min")
        make_price(region_id=10000042, type_id=1002, location_id=60000006, sell=50)

    def test_single_scan_returns_hub_jita_and_global_maps(self):
        hub, jita, best = views.get_price_maps([1001, 1002], 10000042, 10000002)

        self.assertEqual(hub[1001]["price"], 2.10)
        self.assertEqual(jita[1001]["price"], 3.70)
        self.assertEqual(best[1001]["price"], 2.10)
        self.assertEqual(hub[1002]["price"], 50)
        self.assertEqual(best[1002]["price"], 50)
        self.assertNotIn(1002, jita)

    def test_jita_hub_reuses_same_region(self):
        hub, jita, _best = views.get_price_maps([1001], 10000002, 10000002)
        self.assertEqual(hub[1001]["price"], 3.70)
        self.assertEqual(jita[1001]["price"], 3.70)

    def test_empty_types(self):
        self.assertEqual(views.get_price_maps([], 10000002, 10000002), ({}, {}, {}))
        self.assertEqual(
            views.get_price_maps([], 10000002, 10000002, include_alt=True),
            ({}, {}, {}, {}),
        )

    def test_alt_map_returns_only_prices_outside_selected_hub(self):
        hub, _jita, best, alt = views.get_price_maps(
            [1001, 1002], 10000042, 10000002, include_alt=True
        )

        # Хаб Hek: лучшая цена вне хаба — Jita 3.70, глобальный минимум — Hek 2.10.
        self.assertEqual(hub[1001]["price"], 2.10)
        self.assertEqual(best[1001]["price"], 2.10)
        self.assertEqual(alt[1001]["price"], 3.70)
        self.assertEqual(alt[1001]["station_name"], "Jita min")
        self.assertNotIn(1002, alt)

        hub, _jita, best, alt = views.get_price_maps(
            [1001, 1002], 10000002, 10000002, include_alt=True
        )

        # Хаб Jita: цена 1002 есть только в Hek, поэтому вне хаба она и лучшая.
        self.assertEqual(hub[1001]["price"], 3.70)
        self.assertEqual(best[1001]["price"], 2.10)
        self.assertEqual(alt[1001]["price"], 2.10)
        self.assertEqual(alt[1001]["station_name"], "Hek min")
        self.assertNotIn(1002, hub)
        self.assertEqual(alt[1002]["price"], 50)


class HubValidationTests(TestCase):
    @patch("calculator.views.get_recipe", return_value=None)
    def test_unknown_hub_falls_back_to_jita(self, _recipe):
        response = self.client.get(
            reverse("calculate"), {"format": "json", "hub": "nope"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["hub"], "jita")


class CalculatePageTests(TestCase):
    @patch("calculator.views.get_ship_list")
    @patch("calculator.views.get_recipe", return_value=None)
    def test_html_page_does_not_load_ship_list(self, _recipe, ship_list):
        response = self.client.get(reverse("calculate"))

        self.assertEqual(response.status_code, 200)
        ship_list.assert_not_called()
        self.assertContains(response, 'id="me-input"')
        self.assertContains(response, 'id="structure-select"')
        self.assertContains(response, 'id="tax-input"')

    @patch("calculator.views.get_recipe", return_value=None)
    def test_invalid_hub_in_html_falls_back_to_jita(self, _recipe):
        response = self.client.get(reverse("calculate"), {"hub": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["hub"], "jita")


class CalculationSettingsTests(TestCase):
    RECIPE = {
        "name": "Test Ship",
        "output_quantity": 2,
        "materials": [
            {"type_id": 1001, "quantity": 100, "base_price": 10.0},
        ],
    }

    def setUp(self):
        make_price(region_id=10000002, type_id=1001, location_id=60000001, sell=5.0, station_name="Jita")
        make_price(region_id=10000002, type_id=1002, location_id=60000002, sell=1000.0, station_name="Jita")
        recipe_patch = patch("calculator.views.get_recipe", return_value=self.RECIPE)
        name_patch = patch(
            "calculator.views.get_name", side_effect=lambda tid: f"Item {tid}"
        )
        recipe_patch.start()
        name_patch.start()
        self.addCleanup(recipe_patch.stop)
        self.addCleanup(name_patch.stop)

    def _json(self, **params):
        params.setdefault("format", "json")
        params.setdefault("type_id", 1002)
        params.setdefault("hub", "jita")
        response = self.client.get(reverse("calculate"), params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_default_keeps_material_cost_and_adds_per_unit_profit(self):
        data = self._json()

        self.assertEqual(data["total"], 500.0)
        self.assertEqual(data["material_cost"], 500.0)
        # SCC surcharge = EIV(100*10) * 4% = 40 (in-game)
        self.assertEqual(data["scc_surcharge"], 40.0)
        self.assertEqual(data["total_cost"], 540.0)
        self.assertEqual(data["output_quantity"], 2)
        self.assertEqual(data["per_unit_cost"], 270.0)
        self.assertEqual(data["revenue"], 2000.0)
        self.assertEqual(data["profit"], 1460.0)
        self.assertAlmostEqual(data["margin_pct"], 1460 / 540 * 100)
        material = data["materials"][0]
        self.assertEqual(material["adjusted_quantity"], 100)
        self.assertEqual(material["to_buy"], 100)

    def test_me_and_structure_reduce_quantity(self):
        # In-game: ME 10% + Azbel structure material bonus 1% (multiplicative).
        data = self._json(me=10, structure="azbel")

        material = data["materials"][0]
        # 100 * 0.90 * 0.99 = 89.1 -> 90
        self.assertEqual(material["adjusted_quantity"], 90)
        self.assertEqual(data["total"], 450.0)
        self.assertEqual(data["settings"]["structure"], "azbel")
        self.assertEqual(data["settings"]["me"], 10)

    def test_structure_and_rig_bonus_capped_at_30_percent(self):
        # In-game multiplicative: Sotiyo material role bonus 1% + rig 10%, ME 0.
        # 100 * 1.00 * 0.99 * 0.90 = 89.1 -> 90
        data = self._json(structure="sotiyo", rig_mfg=10)
        self.assertEqual(data["materials"][0]["adjusted_quantity"], 90)

    def test_job_cost_facility_tax_and_sales_tax(self):
        # EIV = base_qty(100) * base_price(10) * runs(1) = 1000 (без ME).
        # Install = 1000 * 5% = 50; Facility tax = 50 * 2% = 1; SCC = 1000 * 4% = 40.
        data = self._json(sys_mfg_idx=5, fac_tax=2, tax_rate=4.5)

        self.assertEqual(data["job_cost"], 50.0)
        self.assertEqual(data["facility_tax"], 1.0)
        self.assertEqual(data["scc_surcharge"], 40.0)
        self.assertAlmostEqual(data["total_cost"], 591.0)
        self.assertAlmostEqual(data["revenue"], 1910.0)
        self.assertAlmostEqual(data["profit"], 1319.0)
        self.assertAlmostEqual(data["margin_pct"], 1319 / 591 * 100)

    def test_stock_is_subtracted_from_purchase(self):
        StockItem.objects.create(type_id=1001, quantity=40)
        data = self._json()

        material = data["materials"][0]
        self.assertEqual(material["in_stock"], 40)
        self.assertEqual(material["to_buy"], 60)
        self.assertEqual(data["total"], 300.0)

    def test_fully_stocked_material_is_not_missing_price(self):
        StockItem.objects.create(type_id=1001, quantity=1000)
        data = self._json()

        self.assertTrue(data["price_complete"])
        self.assertEqual(data["total"], 0.0)
        self.assertEqual(data["materials"][0]["to_buy"], 0)

    def test_preset_applies_defaults(self):
        preset = CalculationPreset.objects.create(
            name="Azbel T2 rigs",
            structure="azbel",
            rig_mfg=2.4,
            sys_mfg_idx=3.0,
            fac_tax=1.0,
            tax_rate=3.0,
        )
        data = self._json(preset=preset.pk)

        # 100 * (1 - (20% + 2.4%)) = 77.6 → ceil 78.
        # In-game: Azbel mat bonus 1%, rig 2.4% (multiplicative). 100*0.99*0.976 = 96.624 -> 97
        self.assertEqual(data["materials"][0]["adjusted_quantity"], 97)
        self.assertEqual(data["settings"]["rig_mfg"], 2.4)
        self.assertEqual(data["settings"]["tax_rate"], 3.0)
        self.assertEqual(data["preset"], {"id": preset.pk, "name": "Azbel T2 rigs"})

    def test_unknown_preset_is_ignored(self):
        data = self._json(preset=999999)
        self.assertIsNone(data["preset"])
        self.assertEqual(data["settings"]["tax_rate"], 0.0)

    def test_invalid_settings_are_clamped(self):
        data = self._json(me="999", te="999", tax_rate="-5", sys_mfg_idx="abc")

        self.assertEqual(data["settings"]["me"], 10)
        self.assertEqual(data["settings"]["te"], 20)
        self.assertEqual(data["settings"]["tax_rate"], 0.0)
        self.assertEqual(data["settings"]["sys_mfg_idx"], 0.0)

    def test_adjusted_quantity_helper(self):
        self.assertEqual(views.adjusted_quantity(1, 10, 30, 10), 1)
        self.assertEqual(views.adjusted_quantity(100, 0, 0, 0), 100)
        # In-game multiplicative: 100 * 0.90 * 0.80 = 72
        self.assertEqual(views.adjusted_quantity(100, 10, 20, 0), 72)

    def test_me_fields_and_breakdown_are_exposed(self):
        data = self._json(me=5, te=10, structure="azbel")

        material = data["materials"][0]
        # In-game: 100 * 0.95 * 0.99 = 94.05 -> 95
        self.assertEqual(material["adjusted_quantity"], 95)
        self.assertAlmostEqual(material["reduction_pct"], 5.95, places=2)
        self.assertEqual(material["saved_quantity"], 5)
        mr = data["material_reduction"]
        self.assertEqual(mr["me"], 5)
        self.assertEqual(mr["structure_bonus"], 1.0)
        self.assertEqual(mr["rig_mfg"], 0.0)
        self.assertAlmostEqual(mr["total_pct"], 5.95, places=2)
        self.assertIsNone(data["time_calc"]["base_time"])
        self.assertIsNone(data["time_calc"]["production_time"])
        self.assertIsNone(data["time_calc"]["saved_time"])
        self.assertEqual(data["time_calc"]["te"], 10)


class ProductionChainTests(TestCase):
    MANUFACTURING = {
        500: {
            "blueprint_id": 1500,
            "output_quantity": 2,
            "activity_time": 600,
            "materials": [(600, 4), (700, 1)],
        },
    }
    REACTIONS = {
        700: {
            "blueprint_id": 1700,
            "output_quantity": 10,
            "activity_time": 3600,
            "materials": [(800, 5), (600, 2)],
        },
    }
    PLANETARY = {
        800: {
            "schematic_id": 1,
            "schematic_name": "Test PI",
            "output_quantity": 5,
            "cycle_time": 1800,
            "materials": [(900, 10)],
            "tier": 2,
        },
        900: {
            "schematic_id": 2,
            "schematic_name": "Raw PI",
            "output_quantity": 20,
            "cycle_time": 1800,
            "materials": [(901, 3000)],
            "tier": 1,
        },
    }

    def _chain(self, root_materials, reduction=10):
        maps_patch = patch(
            "calculator.views.get_production_maps",
            return_value=(self.MANUFACTURING, self.REACTIONS, self.PLANETARY),
        )
        name_patch = patch(
            "calculator.views.get_name", side_effect=lambda tid: f"Item {tid}"
        )
        with maps_patch, name_patch:
            return views.build_production_chain(root_materials, reduction)

    def test_reactions_and_pi_are_expanded_with_runs_and_cycles(self):
        reactions, planetary = self._chain([
            {"type_id": 500, "quantity": 6, "adjusted_quantity": 5},
        ])

        self.assertEqual(len(reactions), 1)
        reaction = reactions[0]
        self.assertEqual(reaction["type_id"], 700)
        self.assertEqual(reaction["name"], "Item 700")
        self.assertEqual(reaction["blueprint_id"], 1700)
        self.assertEqual(reaction["blueprint_name"], "Item 1700")
        self.assertEqual(reaction["quantity"], 3)
        self.assertEqual(reaction["runs"], 1)
        self.assertEqual(reaction["output_quantity"], 10)
        self.assertEqual(reaction["time_per_run"], 3600)
        self.assertEqual(reaction["total_time"], 3600)
        self.assertEqual(reaction["materials"], [
            {"type_id": 800, "name": "Item 800", "quantity": 5, "total_quantity": 5},
            {"type_id": 600, "name": "Item 600", "quantity": 2, "total_quantity": 2},
        ])

        # 800 нужно 5 → 1 цикл, 900 нужно 10 → 1 цикл; сортировка по количеству.
        self.assertEqual([row["type_id"] for row in planetary], [900, 800])
        pi_900, pi_800 = planetary
        self.assertEqual(pi_900["quantity"], 10)
        self.assertEqual(pi_900["cycles"], 1)
        self.assertEqual(pi_900["materials"][0]["name"], "Item 901")
        self.assertFalse(pi_900["materials"][0]["is_pi"])
        self.assertEqual(pi_800["tier"], 2)
        self.assertTrue(pi_800["materials"][0]["is_pi"])
        self.assertEqual(pi_800["total_time"], 1800)

    def test_empty_result_when_recipe_has_no_reactions_or_pi(self):
        reactions, planetary = self._chain([
            {"type_id": 600, "quantity": 10, "adjusted_quantity": 10},
        ])
        self.assertEqual(reactions, [])
        self.assertEqual(planetary, [])

    def test_sde_reaction_and_planetary_helpers(self):
        reaction = sde_helper.get_reaction_recipe(16672)
        self.assertEqual(reaction["name"], "Tungsten Carbide")
        self.assertEqual(reaction["output_quantity"], 10000)
        self.assertIn("Tungsten Carbide", reaction["blueprint_name"])
        self.assertIn(
            (4051, 5),
            [(m["type_id"], m["quantity"]) for m in reaction["materials"]],
        )

        schematic = sde_helper.get_planetary_schematic(3828)
        self.assertEqual(schematic["name"], "Construction Blocks")
        self.assertEqual(schematic["cycle_time"], 3600)
        self.assertTrue(schematic["materials"])
        self.assertIsNone(sde_helper.get_planetary_schematic(34))

    def test_ishtar_recipe_requires_reactions_and_planetary_products(self):
        recipe = sde_get_recipe(12005)
        with patch("calculator.views.get_recipe", return_value=recipe):
            response = self.client.get(
                reverse("calculate"),
                {"type_id": 12005, "hub": "jita", "format": "json"},
            )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["reactions"])
        self.assertTrue(data["planetary_products"])
        self.assertTrue(any(
            row["name"] == "Construction Blocks"
            for row in data["planetary_products"]
        ))
        self.assertTrue(all(row["runs"] >= 1 for row in data["reactions"]))
        self.assertTrue(all(row["materials"] for row in data["reactions"]))


class SdeShipListTests(TestCase):
    def test_ship_list_exposes_race_id_and_is_cached(self):
        ships = sde_helper.get_ship_list()

        self.assertTrue(ships)
        self.assertTrue(all("race_id" in ship for ship in ships))
        self.assertIs(sde_helper.get_ship_list(), ships)


class SaveHubPricesUpsertTests(TransactionTestCase):
    def test_existing_price_is_updated_without_duplicates(self):
        first = [SimpleNamespace(location_id=60000001, system_id=30000142, price=10.0, is_buy_order=False)]
        second = [SimpleNamespace(location_id=60000001, system_id=30000142, price=12.0, is_buy_order=False)]

        with patch.object(update_prices, "get_system_info", return_value=("Jita", "The Forge")):
            asyncio.run(update_prices._save_hub_prices(10000002, 34, first))
            asyncio.run(update_prices._save_hub_prices(10000002, 34, second))

        rows = MarketPrice.objects.filter(region_id=10000002, type_id=34, location_id=60000001)
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows.get().sell, 12.0)

    def test_player_structure_gets_structure_location_type(self):
        orders = [SimpleNamespace(
            location_id=1044752365771, system_id=30000142, price=7.5, is_buy_order=False
        )]

        with patch.object(update_prices, "get_system_info", return_value=("Jita", "The Forge")):
            asyncio.run(update_prices._save_hub_prices(10000002, 34, orders))

        row = MarketPrice.objects.get(location_id=1044752365771)
        self.assertEqual(row.location_type, "structure")
        self.assertEqual(row.sell, 7.5)
