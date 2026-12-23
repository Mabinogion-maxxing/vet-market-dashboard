from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import requests
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def open_page(name):
    at = AppTest.from_file(APP, default_timeout=60).run()
    return at.sidebar.radio[0].set_value(name).run()


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    import streamlit as st
    st.cache_data.clear()
    monkeypatch.delenv("NEWS_API_KEY", raising=False)


@pytest.mark.parametrize("name", ["Market Overview", "Market Trends", "Clinic Map", "Competitive Landscape"])
def test_pages_render(name):
    assert not open_page(name).exception


def test_map_filters():
    at = open_page("Clinic Map")
    total = int(at.metric[0].value.replace(",", ""))
    at.multiselect[0].set_value(["TX"]).run()
    assert not at.exception and 0 < int(at.metric[0].value.replace(",", "")) < total
    at.text_input[0].set_value("no such clinic (").run()
    assert not at.exception and at.warning


def test_accepting_name_matches_moves_unconfirmed():
    at = open_page("Clinic Map")
    before = {m.label: m.value for m in at.metric}
    at.checkbox[1].set_value(True).run()
    after = {m.label: m.value for m in at.metric}
    assert before["Unconfirmed owner"] != "0" and after["Unconfirmed owner"] == "0"
    assert before["Clinics shown"] == after["Clinics shown"]


def test_news_without_key_explains():
    at = open_page("Industry News")
    assert not at.exception and "NEWS_API_KEY" in at.info[0].value


def test_news_failure_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("NEWS_API_KEY", "sekret")
    with patch("requests.get", side_effect=requests.ConnectionError("sekret")) as get:
        at = open_page("Industry News")
    assert not at.exception and at.error and "sekret" not in at.error[0].value
    assert "sekret" not in str(get.call_args.args) + str(get.call_args.kwargs["params"])


def test_news_handles_missing_fields_and_no_false_warning(monkeypatch):
    monkeypatch.setenv("NEWS_API_KEY", "k")
    body = {"articles": [{"title": None, "source": None, "publishedAt": None, "url": "javascript:x"},
                         {"title": "Vet [costs] $5 to $9", "url": "https://e.com", "description": "d"}]}
    with patch("requests.get", return_value=MagicMock(json=lambda: body)):
        at = open_page("Industry News")
    assert not at.exception and not at.warning and len(at.subheader) == 2


def test_trends_success_and_failure():
    data = pd.DataFrame({"Pointer Health": [1, 100]}, index=pd.date_range("2026-01-01", periods=2))
    with patch("pytrends.request.TrendReq") as t:
        t.return_value.interest_over_time.return_value = data
        at = open_page("Google Trends")
        assert not at.exception and not at.warning
    import streamlit as st
    st.cache_data.clear()
    with patch("pytrends.request.TrendReq", side_effect=RuntimeError("429")):
        at = open_page("Google Trends")
        assert not at.exception and at.warning
