"""Hand-entered market figures. Every number here carries its source; update both together."""

APPA_STATS = "https://americanpetproducts.org/industry-trends-and-stats"
APPA_2026 = "https://americanpetproducts.org/news/u.s.-pet-industry-reaches-158-billion-in-2025-poised-for-continued-growth-in-2026"
ORBITAL = "https://www.withorbital.com/data/largest-veterinary-chains-in-the-us/"

# APPA "Vet Care & Product Sales", US, billions of dollars.
# 2020 is derived: APPA reported 2021 as $34.3B, up 8.9%.
VET_SPENDING = {2019: 29.3, 2020: 31.5, 2021: 34.3, 2022: 35.9, 2023: 38.3, 2024: 39.8, 2025: 41.4}
VET_SPENDING_PROJECTED = {2025}

# APPA National Pet Owners Survey, millions of US households with a dog.
DOG_HOUSEHOLDS = {"2021-22": 69.0, "2023-24": 65.1, "2024": 68.0, "2025": 71.0}

PET_HOUSEHOLDS_M = {2024: 94, 2025: 95}
US_PRACTICES = 32_000  # AVMA 2024 count, as cited by Orbital

# No source could be found for this split. Replace it or remove it.
SEGMENTS_UNSOURCED = {"Clinical visits": 35, "Diagnostics": 25, "Therapeutics": 20, "Preventive care": 12, "Other": 8}

COMPETITORS = [
    {"Company": "Antech Diagnostics", "Focus": "Diagnostics", "Parent": "Mars Inc.", "Founded": 1986, "Status": "Acquired", "Notes": "Veterinary diagnostics lab network; began within VCA, named Antech in 1996"},
    {"Company": "IDEXX Laboratories", "Focus": "Diagnostics & Software", "Parent": "Public (IDXX)", "Founded": 1983, "Status": "Public", "Notes": "Vet diagnostics and practice software"},
    {"Company": "Zoetis", "Focus": "Pharmaceuticals", "Parent": "Public (ZTS)", "Founded": 1952, "Status": "Public", "Notes": "Began as Pfizer's animal health division; separate public company since 2013"},
    {"Company": "Petriage", "Focus": "AI Triage", "Parent": "Independent", "Founded": 2015, "Status": "Startup", "Notes": "AI-powered pet symptom checker"},
    {"Company": "Vetcove", "Focus": "Supply Chain", "Parent": "Independent", "Founded": 2015, "Status": "Startup", "Notes": "Online marketplace for vet supplies"},
    {"Company": "Pawp", "Focus": "Telehealth", "Parent": "Independent", "Founded": 2019, "Status": "Startup", "Notes": "24/7 digital pet clinic"},
    {"Company": "Whistle", "Focus": "Wearables", "Parent": "Tractive", "Founded": 2012, "Status": "Discontinued", "Notes": "Sold by Mars to Tractive in July 2025; devices stopped working 31 August 2025"},
    {"Company": "Scratchpay", "Focus": "Financing", "Parent": "Independent", "Founded": 2016, "Status": "Startup", "Notes": "Payment plans for veterinary care"},
]
