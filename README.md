# US Veterinary Health Market Dashboard

A Streamlit dashboard covering market size, clinic ownership, competitors, search trends and news.

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

The news page needs a [NewsAPI](https://newsapi.org) key, set as `NEWS_API_KEY` in the environment or in
`.streamlit/secrets.toml`. Google Trends data comes from `pytrends`, which is unofficial and no longer maintained,
so that page may sometimes have no data.

## Data

| File | What it is |
|---|---|
| `all_us_clinics.csv` | Raw clinic list. Never edited. |
| `scripts/build_clinics.py` | Cleans the raw list. All rules are here. |
| `data/clinics_clean.csv` | What the app reads. Generated: don't edit by hand. |
| `data/build_report.json` | How many rows each rule changed or removed. |
| `market_data.py` | Hand-entered market figures and their sources. |

After changing the raw list or a rule:

```
pip install -r requirements-dev.txt
python scripts/build_clinics.py
pytest
```

### Ownership evidence

| Value | Meaning |
|---|---|
| Company list | No Google or OpenStreetMap ID, so the row appears to come from the owner's own location list |
| Brand match | The clinic's website or name carries the owner's brand |
| Name match only | An owner was assigned in the raw data, but nothing else in the row supports it |
| No owner found | Probably independent |

State boundaries come from [us-atlas](https://github.com/topojson/us-atlas) (US Census Bureau data).
