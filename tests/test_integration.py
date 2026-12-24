"""Runs the integration in Home Assistant against a stand-in for the cloud. See run.sh."""
import asyncio
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry
from homeassistant.setup import async_setup_component

REPO = Path(__file__).parent.parent
sys.path.insert(0, str(REPO))

from custom_components.wonderfree.const import REGIONS  # noqa: E402

TSL = [
    {"id": 1, "code": "battery_percentage", "name": "Battery", "subType": "R", "dataType": "INT",
     "specs": {"min": "0", "max": "100", "step": "1", "unit": "%"}},
    {"id": 2, "code": "ac_switch", "name": "AC", "subType": "RW", "dataType": "BOOL",
     "specs": [{"dataType": "BOOL", "name": "on", "value": "true"}]},
    {"id": 3, "code": "volume", "name": "Volume", "subType": "RW", "dataType": "INT",
     "specs": {"min": "0", "max": "9", "step": "1", "unit": "dB"}},
    {"id": 4, "code": "mode", "name": "Mode", "subType": "RW", "dataType": "ENUM",
     "specs": [{"dataType": "ENUM", "name": "Eco", "value": "0"}, {"dataType": "ENUM", "name": "Max", "value": "1"}]},
    {"id": 6, "code": "high_frequency_reporting", "name": "\u9ad8", "subType": "RW", "dataType": "ENUM",
     "specs": [{"dataType": "ENUM", "name": "off", "value": "0"}]},
    {"id": 5, "code": "ac_data", "name": "AC data", "subType": "R", "dataType": "STRUCT",
     "specs": [{"id": 1, "code": "ac1_output_voltage", "name": "AC1 Voltage", "dataType": "INT",
                "specs": {"min": "0", "max": "300", "step": "1", "unit": "V"}},
               {"id": 2, "code": "never_sent", "name": "Never sent", "dataType": "INT", "specs": {}}]},
]
DATA = {"region": "EU", "email": "a@example.com", "password": "x", "pk": "pk1", "dk": "dk1", "device_name": "Station"}


class Cloud:
    def __init__(self) -> None:
        self.down = False
        self.refuse = False
        self.values = [
            {"resourceCode": "battery_percentage", "dataType": "INT", "resourceValce": "95"},
            {"resourceCode": "ac_switch", "dataType": "BOOL", "resourceValce": "true"},
            {"resourceCode": "ac_data", "dataType": "STRUCT", "resourceValce": '{"ac1_output":"320","ac1_output_voltage":"230"}'},
            {"resourceCode": "volume", "dataType": "INT", "resourceValce": "4"},
            {"resourceCode": "mode", "dataType": "ENUM", "resourceValce": "1"},
        ]
        self.lifetime = 7200
        self.logins = 0
        self.commands: list[dict] = []
        self.ws_tokens: list[str] = []
        self.sockets: list[web.WebSocketResponse] = []
        app = web.Application()
        app.router.add_get("/ws", self.websocket)
        app.router.add_route("*", "/{path:.*}", self.http)
        self.server = TestServer(app)

    async def http(self, request: web.Request) -> web.Response:
        if self.down:
            raise web.HTTPServiceUnavailable
        match request.path.rsplit("/", 1)[1]:
            case "emailPwdLogin":
                self.logins += 1
                token = {"token": f"token{self.logins}", "expirationTime": int(time.time()) + self.lifetime}
                data = {"accessToken": token, "refreshToken": token}
            case "productTSL":
                data = {"properties": TSL}
            case "getDeviceBusinessAttributes":
                data = {"customizeTslInfo": self.values}
            case "batchControlDevice":
                self.commands += json.loads((await request.json())["data"])
                data = {"failureList": [{"data": {}, "msg": "device offline"}] if self.refuse else []}
            case _:
                data = {}
        return web.json_response({"code": 200, "data": data})

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for msg in ws:
            cmd = json.loads(msg.data)
            if cmd["cmd"] == "login":
                self.ws_tokens.append(cmd["data"]["token"])
                await ws.send_json({"cmd": "login_resp", "data": {"code": 1}})
                self.sockets.append(ws)
        return ws


class IntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.cloud = Cloud()
        await self.cloud.server.start_server()
        url = str(self.cloud.server.make_url("")).rstrip("/")
        region = patch.dict(REGIONS["EU"], api_base=url, ws_url=f"{url}/ws")
        region.start()
        self.addCleanup(region.stop)

        config = tempfile.mkdtemp()
        Path(config, "custom_components").symlink_to(REPO / "custom_components")
        self.hass = hass = core.HomeAssistant(config)
        loader.async_setup(hass)
        hass.config.skip_pip = True
        hass.config_entries = config_entries.ConfigEntries(hass, {})
        await bootstrap.async_load_base_functionality(hass)
        await async_setup_component(hass, "network", {})
        await hass.async_start()

    async def asyncTearDown(self) -> None:
        await self.hass.async_stop(force=True)
        await self.cloud.server.close()

    async def add_entry(self) -> config_entries.ConfigEntry:
        entry = config_entries.ConfigEntry(
            data=DATA, discovery_keys={}, domain="wonderfree", minor_version=1, options={},
            source="user", subentries_data=None, title="Station", unique_id=None, version=1)
        await self.hass.config_entries.async_add(entry)
        await self.until(lambda: entry.state is not config_entries.ConfigEntryState.SETUP_IN_PROGRESS)
        return entry

    async def until(self, condition) -> None:
        async with asyncio.timeout(5):
            while not condition():
                await asyncio.sleep(0.02)

    def state(self, entity_id: str) -> str:
        return self.hass.states.get(entity_id).state

    def coordinator(self, entry: config_entries.ConfigEntry):
        return self.hass.data["wonderfree"][entry.entry_id]

    async def test_values_and_updates(self) -> None:
        entry = await self.add_entry()
        self.assertEqual(self.state("sensor.station_battery"), "95")
        self.assertEqual(self.state("switch.station_ac_output"), "on")
        self.assertEqual(self.state("sensor.station_ac_output_power"), "320")

        await self.until(lambda: self.cloud.sockets)
        await self.cloud.sockets[0].send_json({"cmd": "message", "data": {"type": "MATTR", "data": {
            "kv": {"battery_percentage": 94, "ac_data": {"ac1_output": 300}}}}})
        await self.until(lambda: self.state("sensor.station_battery") == "94")
        self.assertEqual(self.state("sensor.station_ac_output_power"), "300")

    async def test_entities_from_schema(self) -> None:
        await self.add_entry()
        number = self.hass.states.get("number.station_volume")
        self.assertEqual((number.state, number.attributes["max"], number.attributes["unit_of_measurement"]),
                         ("4.0", 9, "dB"))
        select = self.hass.states.get("select.station_mode")
        self.assertEqual((select.state, select.attributes["options"]), ("Max", ["Eco", "Max"]))
        voltage = self.hass.states.get("sensor.station_ac1_voltage")
        self.assertEqual((voltage.state, voltage.attributes["unit_of_measurement"]), ("230", "V"))
        self.assertIsNone(self.hass.states.get("sensor.station_never_sent"))

    async def push(self, **values: object) -> None:
        await self.until(lambda: self.cloud.sockets)
        await self.cloud.sockets[0].send_json(
            {"cmd": "message", "data": {"type": "MATTR", "data": {"kv": values}}})
        await asyncio.sleep(0.1)

    async def test_remaining_time(self) -> None:
        charge, discharge = "sensor.station_remaining_charge_time", "sensor.station_remaining_discharge_time"
        with patch("custom_components.wonderfree.coordinator._REMAINING_TIME_SETTLES_SECONDS", 0.4):
            await self.add_entry()
            await self.push(ac_input=640, remain_time=6, remain_charging_time=6)
            await self.until(lambda: self.state(charge) == "6")
            self.assertEqual(self.state(discharge), "unknown")
            # The time to full still arrives after charging has stopped
            await self.push(ac_input=0, remain_time=7, remain_charging_time=7)
            self.assertEqual((self.state(charge), self.state(discharge)), ("unknown", "unknown"))
            await self.push(remain_time=300, remain_charging_time=300)
            await self.until(lambda: self.state(discharge) == "300")
            self.assertEqual(self.state(charge), "unknown")

    async def test_settings_have_no_second_sensor(self) -> None:
        registry = entity_registry.async_get(self.hass)
        registry.async_get_or_create("sensor", "wonderfree", "pk1_dk1_mode", suggested_object_id="old_mode")
        await self.add_entry()
        self.assertIsNone(registry.async_get("sensor.old_mode"))
        self.assertIsNone(self.hass.states.get("sensor.station_mode"))

    async def test_live_updates_are_renewed(self) -> None:
        with patch("custom_components.wonderfree.coordinator._SILENCE_WATCHDOG_SECONDS", 0.3):
            entry = await self.add_entry()
            target = {"entity_id": "switch.station_live_updates"}
            await self.hass.services.async_call("switch", "turn_on", target, blocking=True)
            self.assertEqual(self.state("switch.station_live_updates"), "on")

            async def sent_while_data_flows() -> int:
                self.cloud.commands.clear()
                for _ in range(10):
                    self.coordinator(entry)._handle_ws_data({"battery_percentage": "95"})
                    await asyncio.sleep(0.1)
                return self.cloud.commands.count({"high_frequency_reporting": "3"})

            self.assertGreaterEqual(await sent_while_data_flows(), 2)
            await self.hass.services.async_call("switch", "turn_off", target, blocking=True)
            self.assertEqual(await sent_while_data_flows(), 0)

    async def test_keep_usb_on(self) -> None:
        keep, usb = {"entity_id": "switch.station_keep_usb_on"}, {"entity_id": "switch.station_usb_output"}

        async def commands_after(**values: object) -> list[dict]:
            self.cloud.commands.clear()
            await self.push(**values)
            return list(self.cloud.commands)

        with (patch("custom_components.wonderfree.coordinator._KEEP_ON_RETRY_SECONDS", 0.3),
              patch("custom_components.wonderfree.coordinator._KEEP_ON_RENEW_SECONDS", 1)):
            await self.add_entry()
            on = [{"usb_switch": "true"}]
            self.assertEqual(await commands_after(usb_switch=False), [])
            await self.hass.services.async_call("switch", "turn_on", keep, blocking=True)
            await self.until(lambda: self.cloud.commands == on)
            self.assertEqual(await commands_after(usb_switch=False), [], "asked again too soon")
            await asyncio.sleep(0.3)
            self.assertEqual(await commands_after(usb_switch=False), on)
            await asyncio.sleep(0.3)
            self.assertEqual(await commands_after(usb_switch=True), [])
            await asyncio.sleep(1)
            self.assertEqual(await commands_after(usb_switch=True), on, "not renewed")
            await asyncio.sleep(0.3)
            self.assertEqual(await commands_after(usb_switch=False, battery_percentage=19), [])
            self.assertEqual(await commands_after(battery_percentage=20), on)

            await asyncio.sleep(0.3)
            self.cloud.refuse = True
            self.assertEqual(await commands_after(usb_switch=False), on)
            self.cloud.refuse = False
            self.assertEqual(self.state("switch.station_keep_usb_on"), "on")

            await self.hass.services.async_call("switch", "turn_off", usb, blocking=True)
            self.assertEqual(self.state("switch.station_keep_usb_on"), "off")
            await asyncio.sleep(0.3)
            self.assertEqual(await commands_after(usb_switch=False), [])

    async def test_refused_command(self) -> None:
        await self.add_entry()
        target = {"entity_id": "switch.station_ac_output"}
        self.cloud.refuse = True
        with self.assertRaisesRegex(HomeAssistantError, "device offline"):
            await self.hass.services.async_call("switch", "turn_off", target, blocking=True)
        self.assertEqual(self.state("switch.station_ac_output"), "on")
        self.cloud.refuse = False
        await self.hass.services.async_call("switch", "turn_off", target, blocking=True)
        self.assertEqual(self.state("switch.station_ac_output"), "off")

    async def test_value_is_kept_when_cloud_has_none(self) -> None:
        entry = await self.add_entry()
        self.cloud.values = [{"resourceCode": "battery_percentage", "dataType": "INT", "resourceValce": None}]
        await self.coordinator(entry).async_refresh()
        self.assertEqual(self.state("sensor.station_battery"), "95")
        self.assertEqual(self.state("switch.station_ac_output"), "on")

    async def test_unavailable_while_cloud_is_down(self) -> None:
        entry = await self.add_entry()
        self.cloud.down = True
        await self.coordinator(entry).async_refresh()
        self.assertEqual(self.state("sensor.station_battery"), "unavailable")
        self.cloud.down = False
        await self.coordinator(entry).async_refresh()
        self.assertEqual(self.state("sensor.station_battery"), "95")

    async def test_retries_when_cloud_is_down_at_startup(self) -> None:
        self.cloud.down = True
        entry = await self.add_entry()
        self.assertIs(entry.state, config_entries.ConfigEntryState.SETUP_RETRY)

    async def test_startup_is_not_held_up(self) -> None:
        await self.add_entry()
        async with asyncio.timeout(3):
            await self.hass.async_block_till_done()

    async def test_reconnect_renews_expired_login(self) -> None:
        entry = await self.add_entry()
        await self.until(lambda: self.cloud.ws_tokens)
        self.coordinator(entry).api._token_expiry = 0
        await self.coordinator(entry)._ws.force_reconnect()
        await self.until(lambda: len(self.cloud.ws_tokens) == 2)
        self.assertEqual(self.cloud.ws_tokens, ["token1", "token2"])

    async def test_existing_entry_gets_unique_id(self) -> None:
        entry = await self.add_entry()
        self.assertEqual(entry.unique_id, "pk1_dk1")

    async def test_unload(self) -> None:
        entry = await self.add_entry()
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))

    async def test_same_device_cannot_be_added_twice(self) -> None:
        from custom_components.wonderfree import config_flow

        async def devices(_api) -> list[dict]:
            return [{"productKey": "pk1", "deviceKey": "dk1", "deviceName": "Station"}]

        with patch.object(config_flow.QuectelApi, "get_device_list", devices):
            results = [
                await self.hass.config_entries.flow.async_init(
                    "wonderfree", context={"source": "user"},
                    data={"region": "EU", "email": "a@example.com", "password": "x"})
                for _ in range(2)
            ]
        self.assertEqual([str(r["type"]) for r in results], ["create_entry", "abort"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
