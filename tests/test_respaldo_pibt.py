"""Respaldo del piloto ante indisponibilidad de la captura pública."""
import json
import unittest
from datetime import datetime
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from shared_pibt import choose


class RespaldoPIBT(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "estado.json"
        self.path.write_text(json.dumps({"data_error": False}))
        self.noon = datetime.fromisoformat("2026-12-02T12:00:00-06:00")

    def test_antes_del_mediodia_no_descarga(self):
        loader = Mock(side_effect=AssertionError("descarga inesperada"))
        data, reason = choose({}, [], self.path, now=self.noon.replace(hour=11, minute=59), loader=loader)
        self.assertIsNone(data)
        self.assertIn("INEGI directo", reason)
        loader.assert_not_called()

    def test_descarga_interrumpida_al_mediodia(self):
        loader = Mock(side_effect=IncompleteRead(b"", 30))
        data, reason = choose({}, [], self.path, now=self.noon, loader=loader)
        self.assertIsNone(data)
        self.assertIn("INEGI directo", reason)
        loader.assert_called_once()

    def test_estado_local_sin_estructura(self):
        self.path.write_text("null")
        loader = Mock()
        data, reason = choose({}, [], self.path, now=self.noon, loader=loader)
        self.assertIsNone(data)
        self.assertIn("INEGI directo", reason)
        loader.assert_not_called()

    def test_trimestre_en_letras_al_llegar_la_publicacion(self):
        rows = [{"period": "3T-26", "values": [1]}]
        ind = dict(key="PIBSEC", last_observation="3T-26", columns=["nivel"],
                   unidad="índice", frecuencia="Trimestral", ajuste_estacional="Original",
                   fuente="INEGI", observations=rows, boletin_validado=True)
        data = {"indicators": {"PIBSEC": ind, "PIB": {"pibt": {"observations": rows}}}}
        self.path.write_text(json.dumps({"data_error": False, "data_checked_at": self.noon.isoformat()}))
        receipt = {"data_checked_at": self.noon.isoformat(), "release_id": "prueba"}

        def loader(*, check_receipt):
            check_receipt(receipt)
            return data, receipt

        item = {"clave": "PIBSEC", "periodo_referencia": "Cuarto trimestre de 2026"}
        for fecha, esperado in (("2026-12-03", ind), ("2026-12-02", None)):
            with self.subTest(fecha=fecha):
                chosen, _ = choose(data, [dict(item, fecha_iso=fecha)], self.path, now=self.noon, loader=loader)
                self.assertIs(chosen, esperado)
