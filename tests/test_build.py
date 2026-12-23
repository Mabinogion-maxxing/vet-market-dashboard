import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_clinics as b  # noqa: E402


@pytest.fixture(scope="module")
def built():
    return b.build(pd.read_csv(b.RAW))


def test_committed_file_matches_the_script(built):
    pd.testing.assert_frame_equal(built[0].reset_index(drop=True), pd.read_csv(b.OUT), check_dtype=False)


def test_every_raw_row_is_accounted_for(built):
    _, r = built
    assert r["raw_rows"] == r["clean_rows"] + sum(r["excluded"].values()) + r["corrections"]["duplicate_listings_merged"]


@pytest.mark.parametrize("dom,brand,expected", [
    ("cityvet.com", "cityvet.com", True), ("locations.vippetcare.com", "vippetcare.com", True),
    ("jerseycityvet.com", "cityvet.com", False), ("allpetco.com", "petco.com", False)])
def test_brand_domains_match_whole_labels(dom, brand, expected):
    assert b.on_domain(dom, brand) is expected


def test_clean_rows_are_us_clinics(built):
    df, _ = built
    assert df["state"].str.fullmatch("[A-Z]{2}").all()
    assert not df["website"].fillna("").str.contains(r"//(?:www\.)?(?:[\w-]+\.)*va\.gov").any()
    assert df["name"].str.contains("Veterans Memorial Drive Animal Hospital").any()  # a real vet clinic


def test_one_parent_and_type_per_owner(built):
    df, _ = built
    assert (df.fillna("").groupby("owner")[["parent_company", "ownership_type"]].nunique() == 1).all().all()
    assert set(df.loc[df["owner"] == "BluePearl", "ownership_type"]) == {"Corporate Chain"}


def _row(**kw):
    base = dict(name="Oak Vet", address="1 A St, Austin, TX 78701", lat=30.27, lon=-97.74, phone="(512) 555-0100",
                website="", owner="Independent", parent_company="Independent", ownership_type="Independent",
                owner_approx_clinics=1, place_id="x", search_city="Austin, TX")
    return {**base, **kw}


def test_duplicates_merge_only_when_close():
    df, _ = b.build(pd.DataFrame([
        _row(place_id="a"), _row(place_id="b", name="Oak Vet: Smith Jo DVM"),
        _row(place_id="c", name="Elm Vet", lat=30.40)]))
    assert sorted(df["name"]) == ["Elm Vet", "Oak Vet"]


def test_company_list_beats_independent_when_merging():
    df, _ = b.build(pd.DataFrame([
        _row(place_id="a"),
        _row(place_id=None, owner="NVA", parent_company="JAB Holdings", ownership_type="Private Equity")]))
    assert df["owner"].tolist() == ["NVA"]
