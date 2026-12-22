from lib_metrics import _sic_metrics


def test_sic_precision_y_sentido():
    for change, text, direction in [
        (-0.001409, "0.00 puntos", "flat"),
        (0.00499, "0.00 puntos", "flat"),
        (0, "0.00 puntos", "flat"),
        (None, "—", "flat"),
        (0.005, "+0.01 puntos", "up"),
        (-0.005, "−0.01 puntos", "down"),
    ]:
        ind = {"observations": [
            {"period": "Sep 26", "values": [100.013461, 100.66, change, change, -0.028, 0.63]},
            {"period": "Oct 26", "values": [None, 100.62058, None, None, -0.044286, 0.46]},
        ]}
        result = _sic_metrics(ind, {})
        k = result["kpi"]
        assert k["varMag"] == change
        assert k["dir"] == direction
        assert k["varText"] == k["coincidente"]["difMensualText"] == text
        assert result["yoy"]["text"] == text
        assert k["ultimoFmt"] == "100.01 puntos"
        assert k["adelantado"]["difMensualText"] == "−0.04 puntos"
        assert k["adelantado"]["periodo"] == "Oct 26"
        sentence = result["resumen"][0]
        if change is None:
            assert "no está disponible" in sentence
        elif change == 0:
            assert "sin cambio" in sentence
        elif direction == "flat":
            assert "inferior a 0.005" in sentence
