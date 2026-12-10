# us-market-brief

![tests](https://github.com/Tungvaraporn-k/us-market-brief/actions/workflows/tests.yml/badge.svg)

A morning brief of the US stock market for readers in Thailand. Every morning after a US trading day (Tuesday–Saturday, 08:30 Bangkok time), GitHub Actions fetches the latest closing prices of the major US indices from the official [FRED API](https://fred.stlouisfed.org/docs/api/fred/), computes the daily change, and saves the result as JSON.

## Example output

```
Trading date: 2026-12-03 (latest session: 2026-12-04)
S&P 500             7,405.98  +0.06%
Nasdaq Composite   24,773.02  +0.34%
Dow Jones          51,156.87  -0.20%
```

```json
{
  "source": "FRED",
  "generated_at": "2026-12-07T15:45:10+00:00",
  "expected_session": "2026-12-04",
  "trading_date": "2026-12-03",
  "rows": [
    {
      "name": "S&P 500",
      "date": "2026-12-03",
      "close": 7405.98,
      "previous_date": "2026-12-02",
      "previous_close": 7401.26,
      "change_points": 4.72,
      "change_percent": 0.06
    },
    "... Nasdaq Composite, Dow Jones ..."
  ],
  "errors": []
}
```

## How it works

```
08:30 Bangkok (GitHub Actions schedule)
        │
        ▼
last_closed_session()   which US session closed last? (16:00 New York, skip weekends)
        │
        ▼
fetch_observations()    call FRED for each index (network only)
        │
        ▼
build_report()          use the latest date that ALL indices have,
                        one failing index does not stop the others
        │
        ▼
build_row()             skip holidays ("."), compute change in points and %
        │
        ▼
us_market_brief_result.json   { source, expected_session, trading_date, rows, errors }
```

## Design decisions

- **Correct trading day across time zones.** The report is made in Bangkok, the market closes in New York. `last_closed_session()` converts the time and goes back over weekends. Holidays are handled by the data itself: FRED returns `"."` for days with no trading.
- **All indices use the same date.** FRED updates each series at a different time. In the first real run, S&P 500 was one day behind Nasdaq and Dow. The report now uses the latest date that every index has, so the numbers can always be compared.
- **Errors are collected, not fatal.** If one index fails (network, HTTP error, not enough data), it is written to `errors` and the others still run. The script exits with code 1 so the GitHub Actions run is marked as failed.
- **The API key never leaks.** The key is read from `.env` locally and from GitHub Secrets in Actions. Network errors are re-raised without the original message, because that message contains the request URL with the key.
- **Testable without internet.** Network code (`fetch_observations`) is separate from logic (`build_row`, `build_report`). Tests pass a fake `fetch` function into `build_report`, so they need no API key.

## Getting started

```bash
pip install -r requirements.txt
cp .env.example .env          # then put your free FRED API key in .env
python market_brief.py        # prints the brief and writes us_market_brief_result.json
python -m pytest              # 8 offline tests
```

Get a free API key at <https://fred.stlouisfed.org/docs/api/api_key.html>.

## Project structure

| Path | What it is |
|---|---|
| `market_brief.py` | The program |
| `test_market_brief.py` | Offline tests (pytest) |
| `.github/workflows/tests.yml` | CI: run tests on every push |
| `.github/workflows/daily.yml` | Run the brief every morning after a US trading day |
| `notebooks/build_step_by_step.ipynb` | How the code was built, one step at a time |

## Roadmap

- [x] Major US indices from FRED with trading-day and time zone handling
- [x] Error handling and offline tests
- [x] CI and scheduled daily runs with GitHub Actions
- [ ] Market indicators: VIX, US 10Y yield, US dollar, oil (same function, more FRED series)
- [ ] Russell 2000 and sector ETFs (need a data source other than FRED)
- [ ] HTML report published with GitHub Pages

## Disclaimer

For educational purposes only. Not investment advice. Data: FRED, Federal Reserve Bank of St. Louis.

## License

[MIT](LICENSE)
