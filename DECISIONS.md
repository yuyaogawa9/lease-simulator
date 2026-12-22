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
- **The crossover and used-value break-even test one market level at a time.** They switch off market-wide and default uncertainty. They can therefore disagree slightly with the averages over all scenarios.

## Results that may look wrong but are not

- **A higher total-loss rate can raise lender profit.** Insurance and gap recovery repay most of the balance early, so those cars never reach a residual loss at lease end.
- **Worst-5% figures for lender and OEM do not add up to the combined figure.** Each has its own worst scenarios.
- **Break-evens can show "None in range".** At the 60-month starting values, for example, no base residual or used-value change within the search range brings profit to zero.

## Starting values

Values marked with `*` in the app are placeholders, not estimates. The rest come from `auto_abs_lease/finding.md`, with these limits:

| Value | Limit |
|---|---|
| Contract residual by term | Median for each term |
| Residual enhancement, 8.2 points of MSRP | Measured across all terms, but applied to each one |
| Default rate, 1.4% | Probably low: some repossessions are not coded as such |
| Total-loss rate, 3.4% | Probably high: it covers all "other" terminations |

**Replace the ABS rate, volatilities and return table before relying on any result.** These are placeholders.

## App structure

- **Screens live in `screens/`, not `pages/`.** Streamlit treats a folder named `pages/` as its own page list. In the app tests this skipped `app.py` on each rerun, so sidebar changes were ignored and 28 tests failed.
- **Screens contain no finance logic.** All calculations are in `lease_engine/`, so they can be tested and reused without the app.

## Left out of version 1

- **Would add first:** APR subvention, and links to `uvpm` and `termination_model`.
- **Breaks the 1-1 match:** early payoffs and pull-aheads.
- **Not modeled:** excess mileage and wear, sales-volume lift, taxes, ABS tranches and triggers.
- **Not in the app:** multi-vehicle program grids, saved scenarios, live S3 data.
