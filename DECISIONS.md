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
- **The lender gets no upside.** When a car is worth more than the residual and the customer buys it, the lender receives the residual only.
- **Two kinds of used-value uncertainty.** Market-wide moves hit every car and do not average out. Car-to-car variation does average out, but still matters because customers return the cars that are worth less.
- **Lease-end support covers actual shortfalls on returned cars,** up to the subvention. With upfront support, the OEM pays the present value at signing and the lender keeps the risk.

## Cash vs. residual

- **Offers are compared at the same monthly payment.** Residual support is sized as `cash x (1/term + MF) / (1/term - MF)`, where MF is the money factor.
- **Both offers use the same random scenarios** (10,000 draws, fixed seed), so the gap between them is not sampling noise.
- **Equal payment does not mean equal offers.** Residual support raises the customer's buyout price. The model does not include any effect of this on sales.
- **The crossover and used-value break-even test one market level at a time.** They switch off market-wide and default uncertainty. They can therefore disagree with the averages over all scenarios. At the 48-month starting values, cash is cheaper if used values land as expected, but residual support is slightly better on average.

## Results that may look wrong but are not

- **A higher total-loss rate can raise lender profit.** Insurance and gap recovery repay most of the balance early, so those cars never reach a residual loss at lease end.
- **Worst-5% figures for lender and OEM do not add up to the combined figure.** Each has its own worst scenarios.
- **Break-evens can show "None in range".** At the 60-month starting values, for example, no base residual or used-value change within the search range brings profit to zero.

## Starting values

Values marked with `*` in the app are placeholders, not estimates. The return table is described below. The rest come from `auto_abs_lease/finding.md`, with these limits:

| Value | Limit |
|---|---|
| Contract residual by term | Median for each term |
| Residual enhancement, 8.2 points of MSRP | Measured across all terms, but applied to each one |
| Default rate, 1.4% | Probably low: some repossessions are not coded as such |
| Total-loss rate, 3.4% | Probably high: it covers all "other" terminations |

**Replace the ABS rate, volatilities and expected market value before relying on any result.** These are placeholders. Expected market value starts equal to the base residual, about 14% below the contract residual at 36 months. In the lease data, the typical gap ranged from 16% below (2017) to 24% above (2021), and was 6% below in 2026.

## Return table

Built by `scripts/build_return_curve.py` from the lease ABS master dataset of 2026-10-11.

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

**Why not the sale price on bought cars?** It is the buyout price, not a market value. **Why not `uvpm`?** It has no input for market conditions over time.

**Limits**

- **Behavior may keep changing.** With market value equal to the contract residual, 70% of customers returned the car in 2017-20, 44% in 2021-22 and 37% in 2023-26. Within 2023-26 it ranged from 21% (2023) to 45% (2025).
- **Makers differ.** With market value equal to the contract residual, 2023-26 return rates were 55% for Ford, 35% for GM, 27% for Nissan and 8% for Toyota. Toyota was 50% across all years, and the reason for its drop has not been checked; it could be a change in reporting.
- **Bought cars are probably undervalued,** because sale prices exist only for returned cars. If bought cars were really worth 5% more, the return rate at equal value would be 51% instead of 37%.
- **Uncoded terminations are ignored.** Accounts without a termination code may behave differently.

**Effect on the 36-month starting deal, $2,000 incentive**

| Return table | Expected lender profit | Residual support vs. cash, combined |
|---|---|---|
| Old placeholder | -$1,124 | $408 better |
| **2023-26 (used)** | **-$1,258** | **$270 better** |
| All years | -$1,250 | $234 better |
| 2017-20 | -$1,188 | $2 worse |
| 2023-26, Ford only | -$1,250 | $155 better |
| 2023-26, GM only | -$1,235 | $335 better |
| 2023-26, Nissan only | -$1,269 | $278 better |
| 2023-26, Toyota only | -$815 | $794 better |
| 2023-26, bought cars worth 5% more | -$1,318 | $205 better |

Apart from Toyota, lender profit barely depends on the choice of table. The cash vs. residual answer does.

## App structure

- **Screens live in `screens/`, not `pages/`.** Streamlit treats a folder named `pages/` as its own page list. In the app tests this skipped `app.py` on each rerun, so sidebar changes were ignored and 28 tests failed.
- **Screens contain no finance logic.** All calculations are in `lease_engine/`, so they can be tested and reused without the app.

## Left out of version 1

- **Would add first:** APR subvention, and links to `uvpm` and `termination_model`.
- **Breaks the 1-1 match:** early payoffs and pull-aheads.
- **Not modeled:** excess mileage and wear, sales-volume lift, taxes, ABS tranches and triggers.
- **Not in the app:** multi-vehicle program grids, saved scenarios, live S3 data.
