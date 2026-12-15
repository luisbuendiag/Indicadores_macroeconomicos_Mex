"""Pruebas de scripts/build_revisions.py (D-037). No usan red."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_revisions as b  # noqa: E402


def edicion(generated, valores, extra_periodo=None):
    obs = [{"period": p, "values": list(v)} for p, v in valores]
    if extra_periodo:
        obs.append({"period": extra_periodo, "values": [0.03, 0.04]})
    return {"meta": {"generated_at": generated, "last_update_ct": generated},
            "indicators": {"IGAE": {"columns": [{"label": "Var. mensual desest. (%)", "index": 0, "fmt": "pct-frac"},
                                                 {"label": "Var. anual original (%)", "index": 1, "fmt": "pct-frac"}],
                                     "observations": obs}}}


PREVIA = edicion("2026-11-18T18:27:00+00:00", [("Jul 26", (0.010, 0.020)), ("Ago 26", (0.005, 0.015))])


class RevisionesTest(unittest.TestCase):
    def test_sin_cambios_no_hay_revision(self):
        self.assertEqual(b.revisiones(PREVIA, copy.deepcopy(PREVIA)), {})

    def test_dato_nuevo_no_es_revision(self):
        nueva = edicion("2026-11-23T18:27:00+00:00", [("Jul 26", (0.010, 0.020)), ("Ago 26", (0.005, 0.015))], "Sep 26")
        self.assertEqual(b.revisiones(PREVIA, nueva), {})

    def test_cifra_revisada(self):
        nueva = edicion("2026-11-23T18:27:00+00:00", [("Jul 26", (0.010, 0.020)), ("Ago 26", (0.006, 0.015))], "Sep 26")
        r = b.revisiones(PREVIA, nueva)["IGAE"]
        self.assertEqual(r["n"], 1)
        self.assertFalse(r["recalculo"])
        self.assertEqual(r["cambios"][0], {"periodo": "Ago 26", "columna": "Var. mensual desest. (%)",
                                           "formato": "pct-frac", "antes": 0.005, "despues": 0.006})

    def test_quitar_la_p_no_es_revision(self):
        previa = edicion("a", [("3T-26 P", (0.009, 0.032))])
        nueva = edicion("b", [("3T-26", (0.009, 0.032))])
        self.assertEqual(b.revisiones(previa, nueva), {})

    def test_ruido_de_redondeo_no_cuenta(self):
        nueva = edicion("b", [("Jul 26", (0.010 + 1e-13, 0.020)), ("Ago 26", (0.005, 0.015))])
        self.assertEqual(b.revisiones(PREVIA, nueva), {})

    def test_recalculo_de_toda_la_serie(self):
        meses = [f"{m} 2{a}" for a in range(0, 6) for m in ("Ene", "Feb", "Mar", "Abr", "May", "Jun",
                                                           "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")]
        previa = edicion("a", [(p, (0.01, 0.02)) for p in meses])
        nueva = edicion("b", [(p, (0.011, 0.02)) for p in meses])
        r = b.revisiones(previa, nueva)["IGAE"]
        self.assertEqual(r["n"], 72)
        self.assertTrue(r["recalculo"])
        self.assertEqual(r["cambios"], [])

    def test_ordena_mas_recientes_primero_y_limita(self):
        meses = [f"{m} 26" for m in ("Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago")]
        previa = edicion("a", [(p, (0.01, 0.02)) for p in meses] + [(f"{m} 25", (0.0, 0.0)) for m in
                                                                    ("Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")] * 1)
        nueva = copy.deepcopy(previa)
        for o in nueva["indicators"]["IGAE"]["observations"][:8]:
            o["values"][0] = 0.012
        r = b.revisiones(previa, nueva)["IGAE"]
        self.assertEqual(r["cambios"][0]["periodo"], "Ago 26")
        self.assertLessEqual(len(r["cambios"]), b.MAX_CAMBIOS)


class RemesasPrecisionTest(unittest.TestCase):
    @staticmethod
    def payload(key, obs):
        return {"indicators": {key: {"columns": [
            {"index": i, "label": f"Columna {i}", "fmt": fmt}
            for i, fmt in enumerate(("mdd", "pct-frac", "mdd", "pct-frac"))
        ], "observations": [{"period": p, "values": vals} for p, vals in obs]}}}

    def test_ignora_precision_ce81_pero_no_cambia_otro_indicador(self):
        before = [("Jun 26", [5472.347356, .014009, 30870.478868, .016001])]
        after = [("Jun 26", [5472.3474, .014010, 30870.4791, .016002])]
        self.assertEqual(b.revisiones(self.payload("REMESAS", before), self.payload("REMESAS", after)), {})
        self.assertEqual(b.revisiones(self.payload("IGAE", before), self.payload("IGAE", after))["IGAE"]["n"], 4)

    def test_conserva_revision_y_excluye_mes_nuevo(self):
        before = [("Sep 26", [5362.191882, .015540, 47164.009335, .021228])]
        after = [("Sep 26", [5373.4019, .017663, 47186.6261, .021718]),
                 ("Oct 26", [6068.6605, .062769, 53255.2866, .026235])]
        result = b.revisiones(self.payload("REMESAS", before), self.payload("REMESAS", after))["REMESAS"]
        self.assertEqual(result["n"], 4)
        self.assertFalse(result["recalculo"])
        self.assertEqual({c["periodo"] for c in result["cambios"]}, {"Sep 26"})


class ArchivoTest(unittest.TestCase):
    def test_conserva_historial_y_ventana(self):
        nueva = edicion("2026-11-23T18:27:00+00:00", [("Jul 26", (0.010, 0.020)), ("Ago 26", (0.006, 0.015))])
        viejo = {"ultimas": {"IGAE": {"edicion": "2026-09-01T00:00:00+00:00", "n": 3}},
                 "historial": [{"edicion": "2026-11-20T00:00:00+00:00", "indicadores": {"INPC": 2}},
                               {"edicion": "2026-09-01T00:00:00+00:00", "indicadores": {"IGAE": 3}}]}
        r = b.actualizar(viejo, PREVIA, nueva)
        self.assertEqual(r["ultimas"]["IGAE"]["edicion"], "2026-11-23T18:27:00+00:00")
        self.assertEqual([h["edicion"] for h in r["historial"]],
                         ["2026-11-23T18:27:00+00:00", "2026-11-20T00:00:00+00:00"])

    def test_main_nunca_falla(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            (raiz / "data").mkdir()
            (raiz / "data/indicadores.json").write_text("{no es json")
            self.assertEqual(b.main(["--previous", str(raiz / "falta.json"), "--root", str(raiz)]), 0)

    def test_conserva_ultimo_registro_si_falla_reemplazo(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            (raiz / "data").mkdir()
            anterior = raiz / "data/revisiones.json"
            anterior.write_text('{"ultimas": {}}')
            entrada = raiz / "data/indicadores.json"
            entrada.write_text(json.dumps(PREVIA))
            with patch.object(Path, "replace", side_effect=OSError("prueba")):
                b.main(["--previous", str(entrada), "--root", d])
            self.assertEqual(anterior.read_text(), '{"ultimas": {}}')
            self.assertEqual(set(entrada.parent.iterdir()), {entrada, anterior})

    def test_main_escribe_archivo(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            (raiz / "data").mkdir()
            nueva = edicion("2026-11-23T18:27:00+00:00", [("Jul 26", (0.010, 0.020)), ("Ago 26", (0.006, 0.015))])
            (raiz / "data/indicadores.json").write_text(json.dumps(nueva))
            (raiz / "previa.json").write_text(json.dumps(PREVIA))
            self.assertEqual(b.main(["--previous", str(raiz / "previa.json"), "--root", str(raiz)]), 0)
            r = json.loads((raiz / "data/revisiones.json").read_text())
            self.assertEqual(r["historial"][0]["indicadores"], {"IGAE": 1})


if __name__ == "__main__":
    unittest.main()
