# Lease profitability and risk simulator

A Streamlit app for auto lease pricing and residual value risk teams. Enter a lease deal funded by ABS and it shows:

- **Profitability:** expected lender profit, what drives it, and the break-even points
- **Risk:** a forecast of used values against the contract residual, the range of profit outcomes, the average of the worst 5%, and losses by severity
- **Cash vs. residual:** which incentive costs the lender and OEM less at the same monthly payment, and when that flips

> **Many starting values are placeholders,** marked with `*` in the app. Replace them with your own assumptions before using any result. See [DECISIONS.md](DECISIONS.md).

## Setup

Requires Python 3.11 or later. Run from this folder:

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

The app opens at http://localhost:8501.

## Using it

1. Choose a lease term. This loads starting values for that term and **resets anything you have entered**.
2. Choose a vehicle, or keep the average. This loads that model's MSRP, residuals, market value and customers, and also **resets anything you have entered**.
3. Edit the sidebar. All three screens use the same entries. Return, default and total-loss rates update with the deal and the average credit score, unless you tick **Enter my own rates**.
4. On **Cash vs. residual**, enter the incentive as a cash amount. It replaces the sidebar's rebate and subvention on that screen only, and the matching residual support is calculated for you.

## Reading the results

All amounts are dollars per lease, as present values at signing.

| Term | Meaning |
|---|---|
| Net profit | Lender profit after ABS funding cost |
| Lender profit | Net profit less the required return on the part ABS does not fund |
| OEM incentive cost | Cash rebate plus residual support paid by the manufacturer |
| Combined | Lender profit less OEM incentive cost; excludes the OEM's vehicle margin |
| Trend | Your view of the yearly change in used values; the forecast is centered on it, plus the usual seasonal pattern |
| Gain or loss per returned car | Market value less contract residual, before OEM support. Negative is a loss; gains are capped at 30% of the residual |
| Severity | Market value compared with contract residual at lease end |
| Worst 5% average | Average result across the worst 5% of scenarios |
| Base residual | Residual before any OEM support; ABS debt is sized on this |
| Contract residual | Base residual plus subvention; also the customer's buyout price |

## Tests

```bash
.venv/bin/pytest
```

## Updating the lease data

The residuals, used-value forecast and return table come from the lease ABS master dataset, which is not in this repo. To rebuild them, save the dataset as `~/lease-abs-data/processed/master_dataset.parquet`, then run:

```bash
.venv/bin/python -m scripts.build_return_curve
.venv/bin/python -m scripts.build_residuals
.venv/bin/python -m scripts.build_forecast
.venv/bin/python -m scripts.build_vehicles
```

Vehicle values and return, default and total-loss rates come from the trained models in [uvpm](https://github.com/yuyaogawa9/uvpm) and [rr_model](https://github.com/yuyaogawa9/rr_model). To use a newer model, change its commit in `requirements.txt` and install again.

Copy the printed values into `RETURN_CURVE`, `CONTRACT_RESIDUAL_PCT`, `BASE_RESIDUAL_PCT`, `STARTING_MARKET_VALUE_PCT` and `VEHICLE_VOLATILITY` in `lease_engine/presets.py`. `build_forecast` also updates the files in `data/`, so copy its values at the same time.

## Code

| Path | Purpose |
|---|---|
| `lease_engine/deal.py` | Inputs, validation, payment |
| `lease_engine/schedule.py` | Lease balance and ABS debt by month |
| `lease_engine/scenarios.py` | Random scenarios and return rates |
| `lease_engine/forecast.py` | Used-value history and forecast |
| `lease_engine/profit.py` | Cash flows, profit views, risk measures |
| `lease_engine/residual_loss.py` | Residual loss when leases end in any month, and the stress test |
| `lease_engine/compare.py` | Cash vs. residual, crossover, break-evens |
| `lease_engine/presets.py` | Starting values and the source of each one |
| `ui/` | Sidebar, charts, formatting, cached engine calls |
| `screens/` | The three screens |
| `scripts/build_return_curve.py` | Builds the earlier return table, used at 60 months only |
| `scripts/build_forecast.py` | Builds the used-value forecast from the same data |
| `scripts/build_market_value.py` | Market value by term, used by the forecast |
| `data/` | Saved used-value history and forecast |
| `scripts/build_residuals.py` | Builds the starting residuals from the same data |
| `tests/` | Engine tests and headless app tests |

Model choices and limitations are in [DECISIONS.md](DECISIONS.md).

## Updating the vehicle model

Each vehicle's market value comes from [uvpm](https://github.com/yuyaogawa9/uvpm), installed from the commit named in `requirements.txt`. To use a newer model, change that commit and reinstall.
