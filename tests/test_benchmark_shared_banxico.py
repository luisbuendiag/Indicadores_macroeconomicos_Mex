import json
from datetime import datetime
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import shared_banxico as bench
from sources.base import SourceResult


class SharedBanxicoFallbackTests(TestCase):
    def setUp(self):
        self.calendar = self.enterContext(patch.object(bench, "load_calendar", return_value=[
            {"clave": "REMESAS", "fecha_iso": "2026-12-01", "periodo_referencia": "Octubre 2026"}
        ]))
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        health = Path(self.temp.name) / "health.json"
        health.write_text(json.dumps({"data_error": False, "data_checked_at": "2026-12-01T18:00:00Z"}))
        self.enterContext(patch.object(bench, "HEALTH", health))
        self.config = {"banxico": {key: {"serie": key} for key in bench.KEYS}}
        self.direct = Mock(return_value=SourceResult(True, {key: {"oficial": key} for key in bench.KEYS}))
        self.report = {}

    def call(self):
        return bench.fetch({}, self.config, self.direct, self.report)

    def test_invalid_receipt_and_interrupted_download_use_official_routes(self):
        for error in [ValueError("SHA-256"), IncompleteRead(b"")]:
            with self.subTest(error=type(error).__name__), patch.object(bench, "load_release", side_effect=error):
                self.direct.reset_mock()
                result = self.call()
                self.direct.assert_called_once_with(self.config)
                self.assertEqual(result.data, self.direct.return_value.data)
                self.assertEqual(self.report["rutas"], dict.fromkeys(bench.KEYS, "Banxico directo"))

    def test_outdated_and_future_receipts_return_to_official_sources(self):
        for stamp in ("2000-01-01T12:00:00Z", "2099-01-01T20:00:00Z"):
            def invalid(*, check_receipt):
                check_receipt({"data_checked_at": stamp})
                self.fail("el recibo fuera del corte pasó la validación")
            with self.subTest(stamp=stamp), patch.object(bench, "load_release", side_effect=invalid):
                self.direct.reset_mock()
                self.call()
                self.direct.assert_called_once_with(self.config)

    def test_partial_fallback_is_not_marked_as_confirmed(self):
        self.direct.return_value = SourceResult(True, {"TIPOCAMBIO": {"oficial": True}}, ["remesas pendientes"])
        with patch.object(bench, "load_release", side_effect=TimeoutError()):
            result = self.call()
        self.assertEqual(set(result.data), {"TIPOCAMBIO"})
        self.assertEqual(self.report["pendientes"], ["REMESAS"])
        self.assertEqual(self.report["rutas"]["REMESAS"], "última edición institucional")
        self.assertEqual(result.warnings, ["remesas pendientes"])

    def test_one_rejected_series_does_not_repeat_the_other_query(self):
        snapshot = {"indicators": {"REMESAS": {"observations": [{"values": [1]}], "last_observation": "Oct 26"}}}
        receipt = {"release_id": "edición", "data_checked_at": "2026-12-02T18:00:00Z"}
        decisions = {"TIPOCAMBIO": {"decision": "conservar"}, "REMESAS": {"decision": "adoptar"}}
        with patch.object(bench, "load_release", return_value=(snapshot, receipt)), \
             patch.object(bench, "simulate", return_value=decisions):
            result = self.call()
        self.direct.assert_called_once_with({"banxico": {"TIPOCAMBIO": {"serie": "TIPOCAMBIO"}}})
        self.assertEqual(result.data["REMESAS"]["observations"], [{"values": [1]}])
        self.assertEqual(self.report["pendientes"], [])

    def test_retry_after_an_outage_recovers_both_series(self):
        snapshot = {"indicators": {key: {**dict.fromkeys(bench.SERIES_FIELDS[key], [{"values": [1]}]),
                                          "last_observation": "Oct 26"} for key in bench.KEYS}}
        receipt = {"release_id": "recuperada", "data_checked_at": "2026-12-02T18:00:00Z"}
        decisions = {k: {"decision": "equivalente", "corte": "2026-12-01" if k == "TIPOCAMBIO" else "Oct 26"} for k in bench.KEYS}
        with patch.object(bench, "load_release", side_effect=[TimeoutError(), (snapshot, receipt)]), \
             patch.object(bench, "simulate", return_value=decisions):
            now = datetime.fromisoformat("2026-12-02T09:17:00-06:00")
            bench.fetch({}, self.config, self.direct, self.report, now=now)
            self.report = {}
            bench.fetch({}, self.config, self.direct, self.report, now=now)
        self.direct.assert_called_once()
        self.assertEqual(self.report["rutas"], dict.fromkeys(bench.KEYS, "captura compartida"))
        self.assertEqual(self.report["release_id"], "recuperada")

    def test_morning_fix_requires_official_check_after_the_window_opens(self):
        snapshot = {"indicators": {
            "TIPOCAMBIO": {"observations": [{"values": [1]}], "observations_mensual": [1], "last_observation": "2026-12-02"},
            "REMESAS": {"observations": [{"values": [1]}], "last_observation": "Oct 26"}}}
        receipt = {"release_id": "matutina", "data_checked_at": "2026-12-03T12:27:03+00:00"}
        for hour, expected in ((11, []), (12, ["TIPOCAMBIO"])):
            decisions = {key: {"decision": "equivalente", "corte": ind["last_observation"]}
                         for key, ind in snapshot["indicators"].items()}
            with self.subTest(hour=hour), patch.object(bench, "load_release", return_value=(snapshot, receipt)), \
                 patch.object(bench, "simulate", return_value=decisions):
                self.direct.reset_mock()
                now = datetime.fromisoformat(f"2026-12-03T{hour}:30:00-06:00")
                bench.fetch({}, self.config, self.direct, self.report, now=now)
                queried = list(self.direct.call_args.args[0]["banxico"]) if self.direct.called else []
                self.assertEqual(queried, expected)
                self.assertEqual(self.report["rutas"]["REMESAS"], "captura compartida")

    def test_manual_reversal_by_series_and_full_return_to_banxico(self):
        day = "2026-12-03"
        snap = {"indicators": {
            "TIPOCAMBIO": {"observations": [{"values": [1]}], "observations_mensual": [1], "last_observation": day},
            "REMESAS": {"observations": [{"values": [2]}], "last_observation": "Oct 26"}}}
        receipt = {"release_id": "edicion", "data_checked_at": day + "T18:00:00Z"}

        def decisions(*args, keys):
            return {key: {"decision": "equivalente", "corte": snap["indicators"][key]["last_observation"]}
                    for key in keys}

        now = datetime.fromisoformat("2026-12-03T12:15:00-06:00")
        for forced in (["TIPOCAMBIO"], ["REMESAS"], list(bench.KEYS)):
            with self.subTest(forced=forced), patch.object(bench, "simulate", side_effect=decisions), \
                 patch.object(bench, "load_release", return_value=(snap, receipt)) as release:
                self.direct.reset_mock()
                bench.fetch({}, self.config, self.direct, self.report, now=now, enabled=set(bench.KEYS) - set(forced))
                self.assertEqual(set(self.direct.call_args.args[0]["banxico"]), set(forced))
                self.assertEqual(release.call_count, int(len(forced) == 1))
                for key in bench.KEYS:
                    route = "Banxico directo" if key in forced else "captura compartida"
                    self.assertEqual(self.report["rutas"][key], route)


    def test_overdue_monthly_release_falls_back_only_for_remittances(self):
        now = datetime.fromisoformat("2026-12-04T13:10:00-06:00")
        fix_cut, rem_cut = "2026-12-04", "Sep 26"
        snap = {"indicators": {
            "TIPOCAMBIO": {"observations": [{"values": [1]}], "observations_mensual": [1], "last_observation": fix_cut},
            "REMESAS": {"observations": [{"values": [2]}], "last_observation": rem_cut}}}
        receipt = {"release_id": "nueva", "data_checked_at": "2026-12-04T18:26:00Z"}
        for calendar in (self.calendar.return_value, []):
            self.calendar.return_value = calendar
            decisions = {key: {"decision": "equivalente", "corte": item["last_observation"]}
                         for key, item in snap["indicators"].items()}
            with self.subTest(calendar=calendar), patch.object(bench, "load_release", return_value=(snap, receipt)), \
                 patch.object(bench, "simulate", return_value=decisions):
                self.direct.reset_mock()
                bench.fetch({}, self.config, self.direct, self.report, now=now)
                self.assertEqual(list(self.direct.call_args.args[0]["banxico"]), ["REMESAS"])
                self.assertEqual(self.report["rutas"]["TIPOCAMBIO"], "captura compartida")


    def test_full_config_keeps_rates_reserves_and_other_series_on_official_route(self):
        config = {"banxico": {**self.config["banxico"], "TASA": {"serie": "t"}, "RESERVAS": {"serie": "r"}}}
        observations = [{"period": "2026-12-04", "values": [19.5]}]
        fix = {"last_observation": "2026-12-04", "observations": observations, "observations_mensual": []}
        self.direct.return_value = SourceResult(True, {k: {"oficial": k} for k in ("TASA", "RESERVAS", "REMESAS")})
        with patch.object(bench, "shared_decisions", return_value=(
                {"indicators": {"TIPOCAMBIO": fix}}, {"TIPOCAMBIO": {"decision": "adoptar"}})):
            result = bench.fetch({}, config, self.direct, self.report, enabled=["TIPOCAMBIO"])
        self.assertEqual(set(self.direct.call_args.args[0]["banxico"]), {"TASA", "RESERVAS", "REMESAS"})
        self.assertEqual(set(result.data), set(config["banxico"]))
        self.assertEqual(result.data["TIPOCAMBIO"]["api_meta"]["ultimo_valor"], 19.5)
        self.assertEqual(self.report["pendientes"], [])
