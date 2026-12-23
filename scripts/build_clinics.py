"""Build data/clinics_clean.csv from the raw all_us_clinics.csv.

Run from anywhere:  python scripts/build_clinics.py

The raw file is never modified. Every correction is one of the rules below, and
data/build_report.json records how many rows each rule touched.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "all_us_clinics.csv"
OUT = ROOT / "data" / "clinics_clean.csv"
REPORT = ROOT / "data" / "build_report.json"
STATES = Path(__file__).with_name("us-states-10m.json")

# How strongly a row's owner is supported.
LISTED = "Company list"        # no Google/OSM id: appears to come from the owner's own location list
BRAND = "Brand match"          # the clinic's website or name carries the owner's brand
NAME_ONLY = "Name match only"  # an owner was assigned, but nothing in the row supports it
NONE = "No owner found"

# Different spellings (or the investor's name) used for one operator.
OWNER_ALIASES = {
    "VCA": "VCA Animal Hospitals",
    "L. Catterton": "Sploot Veterinary Care",  # all 16 rows are splootvets.com
    "Small Door": "Small Door Veterinary",
    "Lovet Pet Health Care": "Lovet",
    "Rare Breed Veterinary Partners": "Rarebreed Veterinary Partners",
    "Mission Veterinary Partners": "Mission Pet Health",
    "Shore Capital Partners": "Mission Pet Health",
    "VetStrategy": "Vet Strategy",
}
PARENT_ALIASES = {
    "Mars": "Mars Inc.",
    "Mars, Incorporated": "Mars Inc.",
    "JAB Holding Company": "JAB Holdings",
    "Ethos/NVA": "JAB Holdings",
    "Public IPO IVPR": "Public (IVPR)",
    "Public IPO": "Public (IVPR)",
    "North": "North Castle Partners",
    # These say what kind of owner it is, not who it is.
    "Private Equity": None,
    "Venture Capital": None,
    "Various": None,
}
# Generic phrases that were treated as if they were companies.
NOT_COMPANIES = {"Animal Emergency Service", "Pet Emergency Center"}

# owner -> (website domains, pattern in clinic name)
BRANDS = {
    "Banfield Pet Hospital": (["banfield.com"], r"\bbanfield\b"),
    "VCA Animal Hospitals": (["vcahospitals.com"], r"\bvca\b"),
    "BluePearl": (["bluepearlvet.com"], r"\bblue ?pearl\b"),
    "Thrive Pet Healthcare": (["thrivepetcare.com"], r"\bthrive pet\b"),
    "Veterinary Emergency Group": (["veg.com", "veg.vet"], r"^veterinary emergency group\b|^veg\b"),
    "MedVet": (["medvet.com"], r"\bmedvet\b"),
    "Petfolk": (["petfolk.com"], r"\bpetfolk\b"),
    "GoodVets": (["goodvets.com"], r"\bgoodvets\b"),
    "CityVet": (["cityvet.com"], r"^cityvet\b"),
    "Bond Vet": (["bondvet.com"], r"\bbond vet\b"),
    "Modern Animal": (["modernanimal.com"], r"\bmodern animal\b"),
    "Heart + Paw": (["heartandpaw.com"], r"\bheart ?(?:\+|and|&) ?paw\b"),
    "Small Door Veterinary": (["smalldoorvet.com"], r"\bsmall door\b"),
    "Sploot Veterinary Care": (["splootvets.com"], r"\bsploot\b"),
    "Lovet": (["lovet.com"], r"\blovet\b"),
    "PetSmart Veterinary": (["pvshospitals.com"], r"\bpetsmart veterinary\b"),
    "VIP Petcare": (["vippetcare.com"], r"\bvip petcare\b"),
    "VetIQ Petcare": (["vetiqpetcare.com"], r"\bvetiq\b"),
    "WellHaven Pet Health": (["wellhaven.com"], r"\bwellhaven\b"),
    "Ethos Veterinary Health": (["sagecenters.com", "ethosvet.com"], r"\bethos\b"),
    "Animal Dermatology Clinic": (["animaldermatology.com"], r"\banimal dermatology clinic\b"),
    "UrgentVet": (["urgentvet.com"], r"^urgentvet\b"),
    "Vetco (Petco)": (["petco.com"], r"^vetco\b"),
}
# Chains the raw file labelled Independent: (parent, ownership type)
NEW_OWNERS = {
    "UrgentVet": (None, "Corporate Chain"),
    "Vetco (Petco)": ("Petco", "Corporate Chain"),
}
# "Emergency/Specialty" is a service, not an ownership type; it is now its own column.
TYPE_BY_OWNER = {
    "BluePearl": "Corporate Chain",  # Mars, like Banfield and VCA
    "VCA Animal Hospitals": "Corporate Chain",
    "Veterinary Emergency Group": "Corporate Chain",
    "MedVet": "Private Equity",
    "Sage Veterinary Centers": "Private Equity",
    "Sploot Veterinary Care": "Venture Capital",
}

VET_WORD = (
    r"vet|animal h|clinic|hospital|dvm|vmd|medic|doctor|\bdr\b|spay|neuter|wellness|surg|"
    r"equine|care|health|emerg|referral|banfield|vca|\bcat\b"
)
SERVICE_ONLY = r"groom|boarding|kennel|daycare|resort|pet hotel|cemeter|feed &|pet supply|bakery"
RETAIL = r"^(?:petsmart|petco|tractor supply co\.?|petshotel .*)$"
HUMAN = (
    r"\bveterans?\b(?!.*(?:animal|pet|veterinar))|\bu\.?s\.?vets\b|\bva (?:clinic|medical|health)\b|"
    r"^(?:biscayne|columbus|fort wayne|myrtle beach)? ?vet center$"
)
SCHOOL = r"\bvet tech\b|institute of animal technology|medical institute - |career college|community college|public relations|^veterinary medical college$"
PERSON = r"\b(?:dvm|vmd|d\.v\.m|v\.m\.d)\b|^dr\.? "
EMERGENCY = r"emergenc|\bER\b|specialt|specialist|referral|critical care|urgent|24[ /-]?(?:h|7)"
EMERGENCY_OWNERS = {"BluePearl", "Veterinary Emergency Group", "MedVet", "Ethos Veterinary Health", "UrgentVet"}

MERGE_KM = 0.5


def km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(h))


def domain(url) -> str:
    if not isinstance(url, str) or not url.strip():
        return ""
    return urlparse(url if "//" in url else "//" + url).netloc.lower().removeprefix("www.").split(":")[0]


def on_domain(dom: str, brand: str) -> bool:
    """True for the domain or a subdomain. 'jerseycityvet.com' is not 'cityvet.com'."""
    return dom == brand or dom.endswith("." + brand)


def brand_of(name: str, dom: str) -> str | None:
    """The chain whose website the clinic uses; failing that, a chain named in the clinic's name."""
    for owner, (domains, _) in BRANDS.items():
        if any(on_domain(dom, d) for d in domains):
            return owner
    if not dom:  # with a website of its own, a similar name proves nothing
        for owner, (_, pattern) in BRANDS.items():
            if re.search(pattern, name, re.I):
                return owner
    return None


def load_states():
    from shapely.geometry import MultiPolygon, Polygon

    topo = json.loads(STATES.read_text())
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        pts = np.cumsum(np.array(arc), axis=0)
        arcs.append([(x * sx + tx, y * sy + ty) for x, y in pts])

    def ring(ids):
        out = []
        for i in ids:
            pts = arcs[i] if i >= 0 else arcs[~i][::-1]
            out.extend(pts if not out else pts[1:])
        return out

    abbr = dict(zip(
        "01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 "
        "40 41 42 44 45 46 47 48 49 50 51 53 54 55 56 60 66 69 72 78".split(),
        "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH "
        "OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY AS GU MP PR VI".split()))
    geoms, codes = [], []
    for g in topo["objects"]["states"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        geoms.append(MultiPolygon([Polygon(ring(p[0]), [ring(h) for h in p[1:]]) for p in polys]).buffer(0))
        codes.append(abbr[g["id"]])
    return geoms, codes


def assign_states(df: pd.DataFrame) -> pd.Series:
    """State containing each clinic's coordinates; blank if it is outside the US and its territories."""
    from shapely import STRtree, points

    geoms, codes = load_states()
    idx, dist = STRtree(geoms).query_nearest(
        points(df["lon"].to_numpy(), df["lat"].to_numpy()), max_distance=0.15, return_distance=True, all_matches=False)
    best: dict[int, tuple[float, str]] = {}
    for row, state, d in zip(idx[0], idx[1], dist):
        if row not in best or d < best[row][0]:
            best[row] = (d, codes[state])
    return pd.Series([best.get(i, (0, ""))[1] for i in range(len(df))], index=df.index)


def address_state(address: pd.Series) -> pd.Series:
    return address.str.extract(r"\b([A-Z]{2}),? +\d{4,5}(?:-\d{4})?(?:,? *(?:USA|United States.*))?\s*$")[0]


def cluster(df: pd.DataFrame) -> list[int]:
    """Group rows within MERGE_KM that share a phone number or a clinic name."""
    parent = list(range(len(df)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    lat, lon = df["lat"].to_numpy(), df["lon"].to_numpy()
    keys = defaultdict(list)
    for i, (phone, core) in enumerate(zip(df["_phone"], df["_core"])):
        if len(phone) == 10:
            keys["p" + phone].append(i)
        if core:
            keys["n" + core].append(i)
    for rows in keys.values():
        for a, i in enumerate(rows):
            for j in rows[a + 1:]:
                if km(lat[i], lon[i], lat[j], lon[j]) <= MERGE_KM:
                    parent[find(i)] = find(j)
    return [find(i) for i in range(len(df))]


def build(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = raw.copy()
    n: Counter = Counter()
    df["name"] = df["name"].str.strip()
    df["_dom"] = df["website"].map(domain)
    df["_phone"] = df["phone"].fillna("").str.replace(r"\D", "", regex=True).str[-10:]
    df["_core"] = (df["name"].str.lower().str.split(":").str[0]
                   .str.replace(r"\(#\d+\)", "", regex=True)
                   .str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip())
    df["_person"] = df["name"].str.contains(PERSON, case=False, regex=True)
    listed = df["place_id"].isna()

    # --- location -------------------------------------------------------------
    flipped = df["lon"].between(65, 125) & address_state(df["address"]).notna()
    df.loc[flipped, "lon"] *= -1
    n["longitude_sign_fixed"] = int(flipped.sum())
    df["state"] = assign_states(df)

    # --- rows that are not US veterinary clinics ------------------------------
    name = df["name"]
    has = lambda p: name.str.contains(p, case=False, regex=True)  # noqa: E731
    reason = pd.Series("", index=df.index)
    reason[has(SERVICE_ONLY) & ~has(VET_WORD) & ~listed & (df["owner"] == "Independent")] = "grooming_boarding_or_supply"
    reason[has(SCHOOL)] = "school_or_office"
    reason[has(RETAIL)] = "pet_store"
    human = df["_dom"].map(lambda d: on_domain(d, "va.gov") or on_domain(d, "vets.gov")) | (has(HUMAN) & ~listed)
    reason[human] = "human_veterans_services"
    reason[df["state"] == ""] = "outside_us"
    df["_reason"] = reason
    excluded = {k: int(v) for k, v in reason[reason != ""].value_counts().items()}
    df = df[reason == ""].copy()
    listed = listed[df.index]

    # --- ownership ------------------------------------------------------------
    df["parent_company"] = df["parent_company"].replace(PARENT_ALIASES)
    before = df["owner"].copy()
    df["owner"] = df["owner"].replace(OWNER_ALIASES)
    n["owner_spellings_merged"] = int((before != df["owner"]).sum())

    generic = df["owner"].isin(NOT_COMPANIES)
    df.loc[generic, "owner"] = "Independent"
    n["generic_phrase_was_owner"] = int(generic.sum())

    # A site such as jerseycityvet.com only *ends with* cityvet.com.
    fake_cityvet = (df["owner"] == "CityVet") & (df["_dom"] != "") & ~df["_dom"].map(lambda d: on_domain(d, "cityvet.com"))
    df.loc[fake_cityvet, "owner"] = "Independent"
    n["cityvet_false_matches"] = int(fake_cityvet.sum())

    brand = pd.Series([brand_of(a, b) for a, b in zip(df["name"], df["_dom"])], index=df.index, dtype=object)
    reassign = brand.notna() & (brand != df["owner"]) & ~listed
    n["independent_was_a_chain"] = int((reassign & (df["owner"] == "Independent")).sum())
    n["wrong_chain_corrected"] = int((reassign & (df["owner"] != "Independent")).sum())
    df.loc[reassign, "owner"] = brand[reassign]

    evidence = pd.Series(NAME_ONLY, index=df.index)
    evidence[brand.notna() & (brand == df["owner"])] = BRAND
    evidence[listed] = LISTED
    evidence[df["owner"] == "Independent"] = NONE
    df["ownership_evidence"] = evidence

    # One parent and one type per owner, taken from the raw file's most common value.
    def commonest(s):
        s = s.dropna()
        return s.mode().iat[0] if len(s) else None

    known = df[~reassign & (df["owner"] != "Independent")]
    parents = known.groupby("owner")["parent_company"].agg(commonest).to_dict()
    types = known.groupby("owner")["ownership_type"].agg(commonest).to_dict()
    for owner, (p, t) in NEW_OWNERS.items():
        parents[owner], types[owner] = p, t
    types.update(TYPE_BY_OWNER)
    parents["Independent"] = types["Independent"] = "Independent"
    df["parent_company"] = df["owner"].map(parents)
    df["ownership_type"] = df["owner"].map(types)

    # --- one row per clinic ---------------------------------------------------
    df = df.reset_index(drop=True)
    df["_group"] = cluster(df)
    df["_rank"] = df["ownership_evidence"].map({LISTED: 0, BRAND: 1, NAME_ONLY: 2, NONE: 2})
    df["_nosite"] = df["_dom"] == ""
    df["_len"] = df["name"].str.len()
    df = df.sort_values(["_group", "_rank", "_person", "_nosite", "_len", "name"], kind="stable")
    fill = ["address", "phone", "website"]
    df[fill] = df.groupby("_group")[fill].transform("bfill")
    clean = df.drop_duplicates("_group").copy()
    n["duplicate_listings_merged"] = len(df) - len(clean)

    clean["is_emergency_specialty"] = (
        clean["name"].str.contains(EMERGENCY, case=False, regex=True) | clean["owner"].isin(EMERGENCY_OWNERS))
    cols = ["name", "address", "state", "lat", "lon", "phone", "website", "owner", "parent_company",
            "ownership_type", "ownership_evidence", "is_emergency_specialty"]
    clean = clean.sort_values(["state", "name", "lat", "lon"])[cols].reset_index(drop=True)
    clean[["lat", "lon"]] = clean[["lat", "lon"]].round(6)

    report = {
        "raw_rows": len(raw), "clean_rows": len(clean),
        "excluded": excluded, "corrections": dict(n),
        "ownership_evidence": {k: int(v) for k, v in clean["ownership_evidence"].value_counts().items()},
    }
    return clean, report


def main():
    clean, report = build(pd.read_csv(RAW))
    OUT.parent.mkdir(exist_ok=True)
    clean.to_csv(OUT, index=False)
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
