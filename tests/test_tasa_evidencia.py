import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import build_calendar
from sources import banxico_policy, calendar_banxico

DAY = date(2026, 12, 17)
PDF = (calendar_banxico.BANXICO_PREFIX
       + "/publicaciones-y-prensa/anuncios-de-las-decisiones-de-politica-monetaria/"
         "{43236252-D06E-5231-27E8-058810A86A52}.pdf")
TITLE = "El objetivo para la Tasa de Interés Interbancaria a 1 día "
PENDING = {"referenceDate": "17/12/2026", "title": "Anuncio de la Decisión de Política Monetaria"}
OBS = [{"period": "2026-12-16", "values": [6.25]},
       {"period": "2026-12-17", "values": [6.25]}]


def event(resource=PENDING, *, published_resource=False, as_of=DAY):
    row = calendar_banxico._normalize_tasa(resource, published_resource=published_resource)
    [row] = build_calendar._map_banxico_events([row], build_calendar._load_map())
    return build_calendar._to_new_event(row, as_of)


class TasaEvidenceTest(unittest.TestCase):
    def test_calendar_awaits_comunicado_and_does_not_claim_a_pdf(self):
        row = event()
        self.assertEqual(row["status"], "por_confirmar")
        self.assertIs(row["publication_confirmed"], False)
        self.assertEqual(row["deliverables"], [])
        self.assertEqual(row["url"], calendar_banxico.TASA_PORTAL)
        self.assertEqual(event(as_of=date(2026, 12, 16))["status"], "próximo")

    def test_old_generic_published_status_is_not_a_decision_even_if_passed_directly(self):
        row = {**event(), "status": "publicado"}
        self.assertEqual(banxico_policy._tasa_events({"events": [row]}), [])
        self.assertEqual(banxico_policy.build_decisions(OBS, [row]), [])

    def test_only_the_published_section_and_official_direct_pdf_are_evidence(self):
        for bad_url in (calendar_banxico.TASA_PORTAL, PDF.replace("www.banxico.org.mx", "example.test"),
                        PDF.replace("anuncios-de-las-decisiones-de-politica-monetaria", "minutas"),
                        PDF.rsplit("/", 1)[0] + "/anuncios-politica-monetaria-t.html"):
            with self.subTest(bad_url=bad_url):
                self.assertFalse(event({**PENDING, "url": bad_url}, published_resource=True)["publication_confirmed"])
        self.assertFalse(event({**PENDING, "url": PDF})["publication_confirmed"])
        self.assertFalse(event({**PENDING, "url": PDF, "documentType": "minuta"}, published_resource=True)["publication_confirmed"])

    def test_same_day_published_resource_wins_over_placeholder_in_any_order(self):
        pending = calendar_banxico._normalize_tasa(PENDING, published_resource=False)
        confirmed = calendar_banxico._normalize_tasa({**PENDING, "url": PDF}, published_resource=True)
        self.assertEqual(build_calendar._dedup_events([pending, confirmed]), [confirmed])
        self.assertEqual(build_calendar._dedup_events([confirmed, pending]), [confirmed])
        self.assertEqual(build_calendar._legacy_status(pending, DAY), "evento")
        self.assertEqual(build_calendar._legacy_status(confirmed, DAY), "evento")

    def test_historical_flag_false_with_actual_pdf_and_no_change_remains_valid(self):
        row = event({**PENDING, "url": PDF, "title": TITLE + "se mantiene sin cambio en 6.25 por ciento"},
                    published_resource=True)
        self.assertEqual(row["status"], "publicado")
        self.assertIs(row["publication_confirmed"], True)
        decision, = banxico_policy.build_decisions(OBS, [{**row, "publication_confirmed": False}])
        self.assertEqual((decision["new_rate"], decision["decision"], decision["change_bp"]),
                         (6.25, "sin cambio", 0))
        self.assertEqual(decision["comunicado_url"], PDF)

    def test_change_keeps_distinct_announcement_and_effective_dates(self):
        for direction, title, rate, bp in (("recorte", "disminuye en 25 puntos base", 6.0, -25),
                                            ("alza", "se incrementa en 25 puntos base", 6.5, 25)):
            with self.subTest(direction=direction):
                row = event({**PENDING, "url": PDF, "title": TITLE + title}, published_resource=True)
                self.assertEqual(banxico_policy.build_decisions(OBS, [row]), [])
                decision, = banxico_policy.build_decisions(
                    OBS + [{"period": "2026-12-18", "values": [rate]}], [row])
                self.assertEqual((decision["announcement_date"], decision["effective_date"]), ("2026-12-17", "2026-12-18"))
                self.assertEqual((decision["decision"], decision["change_bp"]), (direction, bp))
                self.assertEqual(banxico_policy.build_decisions(
                    OBS + [{"period": "2027-02-12", "values": [rate]}], [row]), [])
                self.assertEqual(banxico_policy.build_decisions(
                    OBS + [{"period": "2026-12-18", "values": [6.25 + bp / 50]}], [row]), [])

    def test_generic_title_with_pdf_cannot_guess_a_no_change_decision(self):
        row = event({**PENDING, "url": PDF}, published_resource=True)
        self.assertEqual(banxico_policy.build_decisions(OBS, [row]), [])

    def test_inegi_and_reservas_require_their_own_evidence(self):
        self.assertEqual(build_calendar._new_status(
            {"indicator": "IMAI", "date": DAY, "institution": "INEGI"}, DAY), "por_confirmar")
        self.assertEqual(build_calendar._new_status(
            {"indicator": "RESERVAS", "date": DAY, "institution": "Banco de México"}, DAY), "por_confirmar")

    def test_monthly_sections_cannot_prematurely_supply_evidence(self):
        # Forma del JSON mensual de Banxico para política monetaria (parentId 1, categoryId 3).
        res = {**PENDING, "url": PDF, "title": TITLE + "se mantiene sin cambio"}
        data = {
            "webResources": {"17": [{"parentId": "1", "categoryId": "3", "resources": [res.copy()]}]},
            "webFutureResources": {"17": [{"parentId": "1", "categoryId": "3", "futureResources": [res.copy()]}]},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(calendar_banxico, "_fetch_month",
                side_effect=lambda year, month, path, offline: data if month == 12 else None):
            for offline in (True, False):
                rows, _ = calendar_banxico.fetch([2026], Path(tmp), offline=offline)
                self.assertEqual([row["publication_evidence"] for row in rows], [True, False])


if __name__ == "__main__":
    unittest.main()
