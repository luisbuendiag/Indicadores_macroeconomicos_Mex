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
