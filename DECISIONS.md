# Decisions

Why the simulator works the way it does, and where its results should not be trusted.

## Scope

- **One model for pricing and residual risk.** Both teams see the same assumptions, so they cannot disagree because of different tools.
- **Three views: lender, OEM, combined.** Incentives are income to the lender and a cost to the OEM. A program can look good from one side only.
- **The OEM view is incentive cost only.** The OEM's margin on the vehicle is left out, so the combined view compares offers. It does not say whether the OEM makes money.
- **Python and Streamlit.** This matches `auto_abs_dashboard` and lets `uvpm` and `termination_model` plug in later. A browser-only app would be faster to use but could not run those models.

## Funding

- **1-1 duration match.** ABS debt amortizes with the lease and has the same maturity. There is no refinancing or interest-rate risk in the results.
- **ABS debt is sized on the lower of base and contract residual.** Investors do not lend against residual support.
- **Everything is discounted at the ABS rate.** Payments from the OEM to the lender then cancel in the combined view.
- **The headline is profit after a capital charge.** The lender funds the part ABS does not, and must earn the required return on it. Net profit before this charge is also shown.

## Used values, returns and residual losses

- **Return rates depend on severity,** which is market value divided by contract residual, minus 1. The table is interpolated between rows and held flat beyond the first and last rows.
- **No upside when the customer buys.** The lender receives the residual only.
- **A gain when a car worth more than its residual is returned.** This is rare: about 6% to 8% of customers do it when the car is worth at least 20% more. The gain is market value less residual, and the Risk screen shows it as a positive result per returned car.
- **Gains are capped at 30% of the contract residual** (`MAX_RETURN_GAIN` in `lease_engine/profit.py`). The return table pools everything beyond 30%, so it says little about cars above that. Without the cap, the "Above 30%" group averaged $12,100 per returned car at 36 months, and single simulated cars earned up to 178% of the residual. With it, the most is $7,420. The cap is a judgment, not an estimate: compare it with actual sale proceeds on cars returned above their residual. Losses are not capped.
- **Two kinds of used-value uncertainty.** Market-wide moves come from the forecast below. They hit every car and do not average out. Car-to-car variation does average out, but still matters because customers return the cars that are worth less.
- **Lease-end support covers actual shortfalls on returned cars,** up to the subvention. With upfront support, the OEM pays the present value at signing and the lender keeps the risk.

## Cash vs. residual

- **Offers are compared at the same monthly payment.** Residual support is sized as `cash x (1/term + MF) / (1/term - MF)`, where MF is the money factor.
- **Both offers use the same random scenarios** (10,000 draws, fixed seed), so the gap between them is not sampling noise.
- **Equal payment does not mean equal offers.** Residual support raises the customer's buyout price. The model does not include any effect of this on sales.
- **The crossover and used-value break-even test one market level at a time.** They measure used values against the trend line, with market-wide and default uncertainty switched off. They can therefore disagree with the averages over all scenarios.

## Results that may look wrong but are not

- **A higher total-loss rate can raise lender profit.** Insurance and gap recovery repay most of the balance early, so those cars never reach a residual loss at lease end.
- **Worst-5% figures for lender and OEM do not add up to the combined figure.** Each has its own worst scenarios.
- **Break-evens can show "None in range".** No value of that input within the search range brings profit to zero.

## Starting values

Values marked with `*` in the app are placeholders, not estimates. The residuals, used-value forecast and return table are described below. MSRP, default rate and total-loss rate come from `auto_abs_lease/finding.md`, with these limits:

| Value | Limit |
|---|---|
| MSRP, $40,150 | Median across all years and makers. New leases are higher: about $45,000 at 36 months |
| Default rate, 1.4% (60 months only) | Probably low: some repossessions are not coded as such |
| Total-loss rate, 3.4% (60 months only) | Probably high: it covers all "other" terminations |

**Replace the funding inputs (ABS rate, advance rate and required return) before relying on any result.** These are placeholders, as are default volatility and its correlation with used values.

## Residuals

Built by `scripts/build_residuals.py` from the lease ABS master dataset of 2026-10-11. Each value is the median for Nissan, GM, Ford and Toyota leases written since January 2025, including leases that are still active.

| Term | Contract residual, % of MSRP | Base residual, % of MSRP | Leases |
|---|---|---|---|
| 24 months | 70.0% | 59.5% | 58,243 |
| 36 months | 61.6% | 53.7% | 494,005 |
| 39 months | 61.0% | 51.7% | 207,048 |
| 48 months | 52.0% | 44.0% | 49,310 |
| 60 months | 37.4% | 37.4% | 30 |

- **Recent leases, because residuals have risen.** The earlier starting value, 57% at 36 months, was a median across all years and makers. Combined with current market values, it made the starting deal look better than it should: the expected lender loss would be $355 instead of $909 (both from before gains were capped).
- **The subvention is the gap between the two medians.** It is not the median of each lease's own gap.
- **The 60-month values are weak.** They rest on 30 leases, almost all Toyota and none with residual support.
- **Makers differ.** The 36-month contract residual was 58% for Ford, 62% for GM and Nissan, and 67% for Toyota.

## Used-value forecast

Built by `scripts/build_forecast.py` from the lease ABS master dataset of 2026-10-11, for the same makers as the return table. It is now used only at 60 months; at other terms the starting value, forecast line and range all come from `uvpm` (see "Vehicles"). The saved history and percentiles are in `data/`; they contain no lease records.

| Term | Market value today | Middle outcome | 90% range | Contract residual | Chance below contract |
|---|---|---|---|---|---|
| 24 months | 61.3% | 59.8% | 51% to 84% | 70.0% | 79% |
| 36 months | 56.8% | 55.6% | 45% to 82% | 61.6% | 68% |
| 39 months | 55.6% | 52.5% | 42% to 78% | 61.0% | 73% |
| 48 months | 50.6% | 50.1% | 38% to 79% | 52.0% | 56% |
| 60 months (weak) | 42.9% | 43.0% | 31% to 70% | 37.4% | 27% |

Values are % of MSRP for the average car, before the change to `uvpm`. "Market value today" is what a car coming off a lease of that term is worth now.

**Method**

1. **Index.** Build a monthly used-value index from auction prices, for the same model and age and a fixed mix of makers. It runs from April 2017 to August 2026.
2. **Starting point.** Take the average value of 36-month leases that ended in the latest 12 months, 59.5%, and move it by the index to the average of June-August 2026, which is 4.6% lower. Three months are used because August alone has few sales. Other terms are scaled from 36 months using how sale prices differ by term for the same model and market.
3. **Simulation.** Join randomly chosen 12-month stretches of the index into 100,000 paths of 60 months. The average change for each calendar month is removed first, so neither the past trend nor the yearly price cycle counts as risk.
4. **Engine.** Save the percentiles for each month. The engine's 10,000 scenarios draw from them, including for repossessions and total losses during the term.
5. **Season.** Add the yearly price cycle back to every percentile. For each calendar month, take the median change in the index, remove the average so no trend is left, and add the months up. `lease_engine/forecast.py` does this from the saved history.

**Choices**

- **Season: a March peak about 6.5% above the December low.** The median is used so the 2021 spring boom does not set the pattern. Leaving out 2020-22 and using averages gives almost the same result, 5.6%. The season is not scaled by the forecast width.
- **The season changes profit only when a lease ends in a different month from the forecast start.** Terms of 24, 36, 48 and 60 months end in August, where the forecast starts. A 39-month lease ends in November, when values are typically 4.1% lower, which raises its expected lender loss from about $965 to $1,258.
- **No trend.** Nine years dominated by one spike cannot support a trend estimate, so it is an input that starts at 0%. Used values fell about 4% a year over the latest three years.
- **History is replayed, not fitted to a bell curve.** Most large moves were increases. A symmetric curve either overstates the falls or misses the upside. Car-to-car variation, 9.9%, is still a bell curve: it is the spread of 2023-26 auction prices for the same model and age.
- **The middle outcome is below the average outcome.** The 2021 spike gives the forecast a long upper tail: at 36 months the middle is 55.6% and the average is 59.0%.

**Limits**

- **It can only repeat what happened since 2017.** A fall worse than any in that period cannot appear. Use the trend or the forecast width to test one.
- **Backtest.** Forecasts made with only the data available at the time held 81% of actual 36-month outcomes inside the 90% range (37 starting months, August 2020 to August 2023). Every miss was above the range, from the 2021 boom. These periods overlap heavily, so this is weak evidence.
- **The history is short.** It covers about three separate 36-month periods, so the width of the range is itself uncertain.
- **The lease is assumed to start in August 2026,** the last month of data. The starting value is the June-August average, which is seasonally about 0.6% above August alone; this is not adjusted.
- **Makers differ,** in both level and movement. The 36-month average over the latest 12 months was 56% for Ford, 60% for GM and Nissan, and 64% for Toyota.
- **Prices come from returned cars only,** which probably understates the 2021-22 peak, when few cars were returned.
- **The 60-month values are weak.** They rest on 360 sales, nearly all of them Nissans sold in 2018-20. The 60-month deal starts out near break-even, but do not rely on it.

**Effect on the 36-month starting deal, $2,000 incentive**

| Forecast | Chance below contract | Expected lender profit | Lender's worst 5% average | Residual support vs. cash, combined |
|---|---|---|---|---|
| **No trend (used)** | **68%** | **-$930** | **-$4,046** | **$602 better** |
| Up 4% a year | 46% | -$256 | -$2,378 | $1,065 better |
| Down 4% a year | 81% | -$2,011 | -$5,668 | $177 better |
| Half the width | 77% | -$606 | -$1,975 | $660 better |
| 1.5 times the width | 64% | -$1,330 | -$5,945 | $566 better |
| Starting from the 12-month average, 59.5% | 61% | -$620 | -$3,385 | $787 better |

## Return, default and total-loss rates

[rr_model](https://github.com/yuyaogawa9/rr_model), a competing-risk model of how leases end, runs inside the app for each deal. The rates follow the term, vehicle, MSRP, residuals, net cap cost and average credit score. The simulator then applies the return curve to every scenario.

**Method**

- **What the rates mean.** The return rate is for leases that reach maturity, at each severity. Default and total-loss rates are lifetime rates before any early return or payoff, which is how the simulator uses them.
- **Customers are a mix, not one average customer.** `data/customers.csv` splits recent leases of each model and term into 10 credit score bands, each with 3 levels of the share of MSRP financed. Defaults come mostly from low scores with a high share financed, so one average customer would understate them. "Average vehicle" uses the customers of every vehicle, weighted by leases.
- **Average credit score** moves every customer's score by the same amount, within 300 to 900.
- **Price.** The starting selling price is a placeholder, so customers keep the share of MSRP financed on recent leases. A change to the deal's net cap cost moves them all from there.
- **The default rate is capped at 13.7%.** This is the highest lifetime rate of any model and term with at least 1,000 leases (48-month Chevrolet Cruze), measured before early returns and payoffs. Among the starting deals it affects only the 48-month Equinox EV, where the model gives 27%. Low credit scores can also reach it. Rates entered by hand are not capped.
- **Checked against real leases.** Before the cap, over the 232 vehicle and term combinations, weighted by leases, the starting deals give 2.0% default, 1.0% total loss and 36.5% returned at equal value. Scoring real leases of the same vehicles gives 2.1%, 1.0% and 36.6%. This check was made before the December 2026 retraining.

**Limits**

- **Behavior is assumed to go back to its 2017-26 average.** This was the most accurate choice in `rr_model`'s backtest, but for 36-month leases at equal value it gives about 23% for Toyota and 35% for Nissan, against 5% and 50% today. To test today's behavior, tick "Enter my own rates".
- **Credit score effects are associations.** They come from who leased in the past, not from an experiment.
- **60 months is not covered.** It keeps the earlier table below and the earlier default and total-loss rates.
- **Long terms are weaker.** Few 48-month leases have finished, above all electric ones.
- **Cash vs. residual uses the sidebar deal's rates for both offers.** Who defaults does not change with the offer; the return rate still does, through severity.

**Effect on the average starting deal, $2,000 incentive**

| Term | Expected lender profit, before | After | Residual support vs. cash, before | After |
|---|---|---|---|---|
| 24 months | -$1,092 | -$1,116 | $643 better | $546 better |
| 36 months | -$930 | -$920 | $602 better | $642 better |
| 39 months | -$1,258 | -$1,207 | $475 better | $614 better |
| 48 months | -$682 | -$768 | $719 better | $705 better |

This table was made before market values came from `uvpm`; see "Vehicles" for that effect. Other tables in this document were made with the earlier rates and values.

## Earlier return table

Used at 60 months only. Built by `scripts/build_return_curve.py` from the lease ABS master dataset of 2026-10-11.

**Method**

1. Keep leases that ended between 3 months before and 6 months after scheduled maturity. `terminationIndicator` 2 is a return and 1 is a buyout. This leaves 2.3 million leases that ended in 2017-26.
2. Estimate each car's auction value from its MSRP, make, model, age, and the market for that make in that quarter. The estimate is fitted on returned cars and used for returned and bought cars alike.
3. For the 865,000 leases that ended in 2023-26, take the share returned at each level of market value relative to contract residual. The end rows include everything beyond them.

On returned cars held out of the fit, the average error was about $1,660, or 8%, with almost no bias in any year.

**Why 2023-26 only?** Customers returned far more cars in earlier years, and 2021-22 used values were unusual. Recent behavior is the better guide for pricing new leases. Market values are still estimated from sales in all years.

**Makers used:** Nissan/Infiniti, GM, Ford/Lincoln and Toyota. Left out:

- **VW/Audi:** 44% of cars coded as returned sold for almost exactly the contract residual, against about 11% for other makers. The code appears to include buyouts.
- **Mercedes-Benz:** never uses the return code.
- **BMW:** too few coded terminations.

**Why not the sale price on bought cars?** It is the buyout price, not a market value. **Why not `uvpm`?** This table was built before `uvpm` had a market index. It now has one, and sets the market value of individual vehicles (below); the return table has not been rebuilt with it.

**Limits**

- **Behavior may keep changing.** With market value equal to the contract residual, 70% of customers returned the car in 2017-20, 44% in 2021-22 and 37% in 2023-26. Within 2023-26 it ranged from 21% (2023) to 45% (2025).
- **Makers differ.** With market value equal to the contract residual, 2023-26 return rates were 55% for Ford, 35% for GM, 27% for Nissan and 8% for Toyota. Toyota was 50% across all years. Its drop is real customer behavior, not a reporting change: the project owner confirmed it against the Toyota Financial Services investor presentation.
- **Bought cars are probably undervalued,** because sale prices exist only for returned cars. If bought cars were really worth 5% more, the return rate at equal value would be 51% instead of 37%.
- **Uncoded terminations are ignored.** Accounts without a termination code may behave differently.

**Effect on the 36-month starting deal, $2,000 incentive**

These figures are from before gains were capped and the season was added. The table in use now gives -$930 and $602 better; the others need the ABS dataset to rerun.

| Return table | Expected lender profit | Residual support vs. cash, combined |
|---|---|---|
| **2023-26 (used)** | **-$909** | **$579 better** |
| All years | -$862 | $537 better |
| 2017-20 | -$310 | $141 better |
| 2023-26, Ford only | -$752 | $449 better |
| 2023-26, GM only | -$932 | $650 better |
| 2023-26, Nissan only | -$965 | $602 better |
| 2023-26, Toyota only | -$624 | $995 better |
| 2023-26, bought cars worth 5% more | -$995 | $544 better |

A table with more returns can show a smaller loss. When a car is worth more than its contract residual, the lender keeps the gain (up to the cap) if it is returned, but not if it is bought.

## Residual loss by month

`lease_engine/residual_loss.py`, shown at the bottom of the Risk screen. It covers the residual result only; lender profit and Cash vs. residual still settle every return and buyout at maturity.

- **Method.** Each of the 10,000 used-value paths, with 21 points of car-to-car variation, runs through `rr_model`'s monthly chances of a return, buyout, default or total loss. Chances are computed once per deal at 23 severities for every month, then interpolated.
- **Early returns are measured against the contract residual,** because the customer is assumed to pay the remaining payments. Gains have the same 30% cap as elsewhere.
- **Leases still open at maturity are settled then.** Some really end up to six months later.
- **The average vehicle uses 200 sampled customers,** weighted by leases.

| 36 months, no incentive, dollars per lease signed | Expected, all at maturity | By month | Worst 5% average, all at maturity | By month |
|---|---|---|---|---|
| Average vehicle | -$1,843 | -$1,347 | -$6,132 | -$4,893 |
| Ford F-150 | -$4,420 | -$3,932 | -$12,857 | -$11,650 |
| Toyota Camry | -$1,697 | -$1,310 | -$5,643 | -$4,571 |
| Nissan Rogue AWD | -$2,561 | -$1,720 | -$6,964 | -$5,416 |

Losses are smaller by month because many customers buy the car early, and those cars never reach a residual loss.

**Stress test.** Used values fall evenly to 10%, 20% or 30% below the forecast over 12 months and stay there. It is a what-if with no probability attached. For the average 36-month vehicle, a 20% fall raises the loss from $988 to $4,874 per lease and returns from 52% to 84%. In the simulation, 3% of paths end that low.

## Vehicles

Built by `scripts/build_vehicles.py` from the lease ABS master dataset of 2026-12-22, and priced by `uvpm`.

- **What a vehicle changes:** MSRP, selling price, base residual, subvention, today's market value, and the `rr_model` rates. Everything else stays at the average vehicle's starting value.
- **Residuals and MSRP** are medians for that model and term, on leases written since January 2025. Models need 100 leases of a term to be listed, so there are none at 60 months.
- **Market value** is the `uvpm` value of that model at the end of the lease term, sold in August 2026, when the used-value forecast starts. The forecast from there is described below.
- **The forecast line follows the maker.** It is `uvpm`'s path for that vehicle: the maker's price level closes 5% of the gap to its own average each month, plus the season. Over 36 months from August 2026 this is about +3% for Toyota, +1% for Ford, -2% for GM and Nissan. Electric vehicles are one group and stay level, because they have no full market cycle yet. The trend in the sidebar is added on top.
- **This beat a flat line in a backtest.** From 13 to 17 starting months per maker since August 2020, the middle line missed the maker's actual price level by 7% on average after 36 months, against 14% for a flat line. The periods overlap and the index was estimated once on all the data, so treat this as support, not proof.
- **The history line is the maker's price index,** applied to the vehicle. It starts when the maker has enough sales: 2017 for Ford and GM, 2018 for Toyota and Nissan, 2020 for electric vehicles. Nissan's prices before October 2018 are about a third of normal in the filings and are left out. Months with few sales, mostly Toyota and electric vehicles in 2021-23, are noisy.
- **The range comes from `uvpm`'s market index, as month-by-month paths.** A surprise is the part of each month's index not explained by the month before, when gaps to the average close by 2% a month. The simulation joins randomly chosen 12-month stretches of past surprises since October 2018, lets each one fade by 2% a month and applies them on `uvpm`'s logit scale. Every maker uses the same stretches, so they move together. "Average vehicle" weights the makers by leases.
- **Each maker replays its own surprises, except electric vehicles.** Backtest on the index, 36 months ahead, target 90%, for every starting month with 30 months of history (from late 2019 for Ford and GM to mid-2022 for electric). The score is the width plus a penalty for misses; lower is better:

  | Range | Four makers: inside | Score | Electric: inside | Score |
  |---|---|---|---|---|
  | Shared, no return to average (before) | 78% | 1.91 | 88% | 1.45 |
  | Own, 5% return | 78% | 1.67 | 6% | 5.16 |
  | Own, 2% return (used for the four makers) | 78% | 1.77 | 12% | 5.55 |
  | Shared, 5% return | 78% | 1.68 | 69% | 1.45 |

  Electric vehicles therefore use the average maker's surprises with no return to average, close to the first row.
- **The return to average is what narrows the range, and the backtest cannot check the downside.** Every miss for the four makers was above the range, from the 2021 boom. No starting month was followed by a slump deeper than the range. For the average 36-month vehicle with a $2,000 rebate:

  | Gap closed each month | Middle 90% (% of MSRP) | Expected lender profit | Worst 5% average |
  |---|---|---|---|
  | Before this change | 45% to 82% | -$889 | -$4,027 |
  | 5%, as in `uvpm` | 50% to 73% | -$563 | -$1,966 |
  | 3% | 48% to 75% | -$650 | -$2,689 |
  | 2% (used) | 47% to 76% | -$730 | -$3,296 |
  | 0% | 42% to 82% | -$1,028 | -$5,267 |

  2% is a judgment (`SHOCK_PERSISTENCE` in `lease_engine/forecast.py`): 5% scored slightly better, but made slumps look too mild for a risk tool. The middle of the forecast still follows `uvpm`'s 5%. Raise the forecast width to test a harsher case.
- **`uvpm`'s own ranges are not used.** They are too narrow beyond a year.
- **"Average vehicle" is the average of all vehicles,** weighted by recent leases, for today's value, history and forecast. It is close to the separate auction estimate in "Used-value forecast": 58.5%, 57.4%, 54.8% and 53.1% of MSRP at 24, 36, 39 and 48 months, against 61.3%, 56.8%, 55.6% and 50.6%.
- **The average 24-month car is worth less than its base residual** (58.5% against 59.5%). Recent 24-month leases are heavy in F-150s and Equinox EVs, which hold value poorly. This makes the 24-month deal look worse than before.
- **Values during the lease,** which set the loss on repossessions and total losses, are `uvpm`'s value at the car's age that month, from month 12. `uvpm` does not cover newer cars, so months 1 to 11 fall smoothly from the selling price, less first-day depreciation, to the month-12 value. A change to market value or used values moves every month from 12 on by the same percentage.
- **60 months uses neither model.** There are too few recent leases. The app shows a warning.

**Effect of using `uvpm` for the average vehicle and during the lease, $2,000 incentive**

| Term | Expected lender profit, before | After | Residual support vs. cash, before | After |
|---|---|---|---|---|
| 24 months | -$1,116 | -$1,658 | $546 better | $341 better |
| 36 months | -$920 | -$886 | $642 better | $661 better |
| 39 months | -$1,207 | -$1,246 | $614 better | $584 better |
| 48 months | -$768 | -$567 | $705 better | $906 better |

**Effect of retraining both models without the wrong early Nissan prices (December 2026), $2,000 incentive**

| Term | Returned at equal value, before | After | Expected lender profit, before | After | Residual support vs. cash, before | After |
|---|---|---|---|---|---|---|
| 24 months | 51.3% | 53.3% | -$1,658 | -$1,627 | $341 better | $341 better |
| 36 months | 36.7% | 41.8% | -$886 | -$896 | $661 better | $612 better |
| 39 months | 26.1% | 34.3% | -$1,246 | -$1,332 | $584 better | $462 better |
| 48 months | 44.8% | 44.1% | -$567 | -$560 | $906 better | $916 better |

Nissan drives the change. The wrong prices made 2017-18 Nissans look far below their residuals, so `rr_model` had learned too low a willingness to return them. Prices barely moved.

**Limits**

- **The car-to-car spread is the same for every vehicle.** Electric vehicles are probably riskier than shown.
- **Electric vehicles:** past `uvpm` forecasts were 5 to 11 points too high beyond a year. The app shows a warning.
- **The "Actual" line on the Risk chart is not that model's own price history.** Two vehicles from the same maker have nearly the same shape.
- **Names come from the filings,** so some are cut short, such as "TOYOTA COROLLA CR" for Corolla Cross.

## App structure

- **Screens live in `screens/`, not `pages/`.** Streamlit treats a folder named `pages/` as its own page list. In the app tests this skipped `app.py` on each rerun, so sidebar changes were ignored and 28 tests failed.
- **Screens contain no finance logic.** All calculations are in `lease_engine/`, so they can be tested and reused without the app.

## Left out of version 1

- **Would add first:** APR subvention.
- **Breaks the 1-1 match:** early payoffs and pull-aheads.
- **Not modeled:** excess mileage and wear, sales-volume lift, taxes, ABS tranches and triggers.
- **Not in the app:** multi-vehicle program grids, saved scenarios, live S3 data.
