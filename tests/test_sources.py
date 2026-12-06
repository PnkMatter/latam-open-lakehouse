from datetime import date

import httpx
import pytest
import respx

from latam_lakehouse.catalog import load_catalog
from latam_lakehouse.http import make_client
from latam_lakehouse.sources import bcb, fred, ibge

CATALOG = {i.indicator_id: i for i in load_catalog()}


# --- BCB -------------------------------------------------------------------


def test_bcb_windows_never_exceed_ten_years():
    ws = bcb.windows(date(2000, 1, 1), date(2026, 12, 6))
    assert ws[0] == (date(2000, 1, 1), date(2009, 12, 31))
    assert ws[-1][1] == date(2026, 12, 6)
    for start, end in ws:
        assert end < bcb._add_years(start, 10)
    # windows are contiguous, no gaps or overlaps
    for (_, prev_end), (next_start, _) in zip(ws, ws[1:], strict=False):
        assert (next_start - prev_end).days == 1


def test_bcb_windows_handle_leap_day():
    ws = bcb.windows(date(2016, 2, 29), date(2027, 1, 1))
    assert ws[0] == (date(2016, 2, 29), date(2026, 2, 27))


@respx.mock
def test_bcb_fetch_parses_rows_and_skips_empty_windows():
    url = bcb.BASE_URL.format(code="433")
    route = respx.get(url)
    route.side_effect = [
        httpx.Response(404, json={"erro": {"detail": "Value(s) not found"}}),
        httpx.Response(200, json=[{"data": "01/01/2026", "valor": "0.33"}]),
    ]
    with make_client() as client:
        result = bcb.fetch(client, CATALOG["br_ipca_monthly"], date(2010, 1, 1), date(2026, 3, 1))
    assert [(r.period_raw, r.value_raw) for r in result.records] == [("01/01/2026", "0.33")]
    assert route.call_count == 2


@respx.mock
def test_bcb_fetch_raises_on_client_errors_other_than_404():
    respx.get(bcb.BASE_URL.format(code="433")).mock(return_value=httpx.Response(400))
    with make_client() as client, pytest.raises(httpx.HTTPStatusError):
        bcb.fetch(client, CATALOG["br_ipca_monthly"], date(2026, 1, 1), date(2026, 3, 1))


# --- IBGE ------------------------------------------------------------------

SIDRA_PAYLOAD = [
    {
        "V": "Valor",
        "D1C": "Brasil (Código)",
        "D2C": "Variável (Código)",
        "D3C": "Trimestre (Código)",
    },
    {"V": "1.4", "D1C": "1", "D2C": "6564", "D3C": "202504"},
    {"V": "0.3", "D1C": "1", "D2C": "6564", "D3C": "202601"},
    {"V": "0.9", "D1C": "1", "D2C": "6564", "D3C": "202602"},
]


def test_ibge_period_column_is_found_from_header():
    assert ibge.period_column(SIDRA_PAYLOAD[0]) == "D3C"


def test_ibge_period_start_quarter_and_month():
    assert ibge.period_start("202602", "yyyyqq") == date(2026, 4, 1)
    assert ibge.period_start("202602", "yyyymm") == date(2026, 2, 1)


@respx.mock
def test_ibge_fetch_skips_header_and_filters_by_date():
    ind = CATALOG["br_gdp_qoq"]
    respx.get(ibge.BASE_URL.format(path=ind.source_code)).mock(
        return_value=httpx.Response(200, json=SIDRA_PAYLOAD)
    )
    with make_client() as client:
        result = ibge.fetch(client, ind, date(2026, 1, 1), date(2026, 12, 31))
    assert [r.period_raw for r in result.records] == ["202601", "202602"]


# --- FRED ------------------------------------------------------------------


@respx.mock
def test_fred_fetch_keeps_missing_marker_raw():
    respx.get(fred.BASE_URL).mock(
        return_value=httpx.Response(
            200, text="observation_date,DGS10\n2026-11-26,4.12\n2026-11-27,.\n2026-11-28,4.10\n"
        )
    )
    with make_client() as client:
        result = fred.fetch(
            client, CATALOG["us_treasury_10y"], date(2026, 11, 1), date(2026, 11, 30)
        )
    assert [(r.period_raw, r.value_raw) for r in result.records] == [
        ("2026-11-26", "4.12"),
        ("2026-11-27", "."),
        ("2026-11-28", "4.10"),
    ]


@respx.mock
def test_transient_errors_are_retried(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)  # tenacity backoff without waiting
    route = respx.get(fred.BASE_URL)
    route.side_effect = [
        httpx.Response(503),
        httpx.Response(200, text="observation_date,FEDFUNDS\n2026-11-01,3.88\n"),
    ]
    with make_client() as client:
        result = fred.fetch(client, CATALOG["us_fed_funds"], date(2026, 1, 1), date(2026, 12, 31))
    assert len(result.records) == 1
    assert route.call_count == 2
