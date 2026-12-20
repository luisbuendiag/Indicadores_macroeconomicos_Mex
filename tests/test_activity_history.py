from activity_history import fill_igae_history, fill_imai_history, revise_eopibt
from ioae_comparison import align_igae_observed


def test_history_uses_revised_gdp_and_preserves_latest_estimate():
    historical = {'period': '1T-26 P', 'values': [0.01, 0.01, None, None, None]}
    latest = {'period': '2T-26 P', 'values': [0.014, 0.022, 0.021, 0.014, 0.012]}
    previous = [None] * 13
    previous[5] = 100
    revised = previous.copy()
    revised[5], revised[6], revised[7], revised[12] = 102, 0.001, 0.019, 0.02
    indicators = {
        'PIB': {'last_observation': '2T-26 P', 'observations': [historical, latest]},
        'PIBSEC': {'observations': [{'period': '1T-25', 'values': previous},
                                    {'period': '1T-26', 'values': revised}]},
    }
    revise_eopibt(indicators)
    assert historical == {'period': '1T-26', 'values': [0.001, 0.019, 0.02, None, 0.02]}
    assert latest == {'period': '2T-26 P', 'values': [0.014, 0.022, 0.021, 0.014, 0.012]}


def test_imai_uses_like_for_like_levels_and_preserves_official_rates():
    january = {'period': 'Ene 17', 'values': [100, None, None, 110]}
    february = {'period': 'Feb 17', 'values': [105, -0.001, None, 115]}
    next_january = {'period': 'Ene 18', 'values': [103, None, None, 110]}
    fill_imai_history({'observations': [january, february, next_january]})
    assert february['values'][1] == -0.001
    assert next_january['values'][1] is None
    assert next_january['values'][2] == 0.03
    assert next_january['values'][4] == 0


def test_igae_fills_adjusted_history_and_ioae_uses_documented_comparable(monkeypatch):
    monkeypatch.setattr(
        'activity_history.banxico_sie.igae_adjusted_levels',
        lambda warnings: {'2020-07': 100, '2021-06': 100, '2021-07': 105, '2021-08': 106},
    )
    row = {'period': 'Jul 21', 'values': [125] + [None] * 9}
    latest = {'period': 'Ago 21', 'values': [124, 0.009] + [None] * 7 + [0.04]}
    igae = {'columns': [{'index': 9, 'label': 'Var. anual desest. (%)'}],
            'observations': [row, latest]}
    fill_igae_history(igae, [])
    assert row['values'][1] == row['values'][9] == 0.05
    assert latest['values'][1] == 0.009
    ioae = {'observations': [{'period': 'Jul 21', 'values': []}]}
    assert align_igae_observed(ioae, igae) == 1
    assert ioae['observations'][0]['values'][12] == 0.05
    assert ioae['observed_sources']['2021-07']['series'] == 'SR17693'


def test_emim_uses_one_edition_and_preserves_adjusted_rates():
    from activity_history import apply_emim_earnings

    import json
    from pathlib import Path
    from sources.inegi import ym_to_label

    snapshot = Path(__file__).resolve().parents[1] / 'config/emim_remuneraciones.json'
    monthly = json.loads(snapshot.read_bytes())['mensual']
    year, month = map(int, max(monthly).split('-'))
    following = f'{year + month // 12}-{month % 12 + 1:02d}'
    periods = [min(monthly), max(monthly), following]
    rows = [{'period': ym_to_label(ym, 12), 'values': [None] * 15 + [999, rate, None]}
            for ym, rate in zip(periods, [None, 0.02, 0.03])]
    ind = {'observations': rows, 'last_observation': rows[-1]['period']}
    apply_emim_earnings(ind)
    apply_emim_earnings(ind)
    for ym, row in zip(periods, rows):
        assert [row['values'][15], row['estatus_remuneraciones']] == monthly.get(ym, [999, 'Boletín (preliminar)'])
    assert [r['values'][16] for r in rows] == [None, 0.02, 0.03]
    assert 'el índice proviene del boletín y es preliminar' in ind['historico_remuneraciones']['nota']
    rows[-1]['values'][15] = None
    apply_emim_earnings(ind)
    assert rows[-1]['estatus_remuneraciones'] is None
    assert 'el índice aún no está disponible' in ind['historico_remuneraciones']['nota']


def test_sin_niveles_revisados_no_reetiquetar_estimaciones():
    row = {"period": "1T-26 P", "values": [0.1, None, None, None, None]}
    revise_eopibt({"PIB": {"last_observation": "2T-26 P", "observations": [row]}})
    assert row["period"] == "1T-26 P"


def test_valor_previo_emim_se_conserva_en_corridas_sucesivas():
    from activity_history import apply_emim_earnings
    row = {"period": "Nov 24", "values": [None]*15+[110.0, 0.1, 0.2]}
    ind = {"observations": [row]}
    apply_emim_earnings(ind)
    apply_emim_earnings(ind)
    assert ind["remuneraciones_previas"]["2024-11"] == 110.0
    assert row["values"][16:] == [0.1, 0.2]


def test_imcp_fallo_no_sustituye_una_edicion_valida(monkeypatch):
    import imcp_history
    def fail(_):
        raise ValueError("mes incompatible")
    monkeypatch.setattr(imcp_history, "fetch_for_bulletin", fail)
    old = {"observations": [{"period": "2026-09"}]}
    ind = {"imcp_history": old}
    warnings = []
    assert not imcp_history.refresh(ind, warnings)
    assert ind["imcp_history"] is old and warnings
