# Downsizes and price changes in Dominick's scanner data

The story behind this project is a bowl of noodles in Vietnam that costs more and holds less. Checking that feeling takes the price of the same package over a long time, next to its size. The daily prices collected for this project cannot do that yet: the longest unbroken series is 5 days. A retailer API is no shortcut either (Kroger, for one, forbids storing its prices as a database).

So the question moves to a place where the record already exists: weekly store prices from Dominick's Finer Foods in Chicago, 1989 to 1997, for cereals, cookies and frozen entrees. The data is old, but it holds years of prices and the weight printed for each package.

Source: Dominick's data, James M. Kilts Center for Marketing, University of Chicago Booth School of Business. The data is for academic research only. The raw files stay outside this repository.

## Lighter packages

A pair counts when a later UPC from the same maker, with the same leading name, is 2 to 25 percent lighter and sells after the earlier one. Among 2,380 products with a declared weight, 8 pairs meet the rule, and the price per ounce rose in 7 of them.

The clearest one is Archway Iced Brownie: 12.5 oz became 10 oz at the same 1.89 USD, so each ounce cost 25 percent more.

![Price per ounce of Archway Iced Brownie around the change](evidence/dominicks_downsize_example.svg)

These are examples, not a rate. The pairs come from codes and names, nobody checked them against packaging, and at least one (a frozen chicken entree whose price per ounce fell) may be two different products. All 8 are in [the artifact](evidence/dominicks_downsizes.json).

## Will the price change in two weeks?

For each product and week, the model estimates the chance that the chain price two weeks later differs by more than 1 percent. It reads only that week and earlier ones. LightGBM is fitted on weeks 14 to 286, stopped early on weeks 289 to 338, and scored once on weeks 341 to 397 (March 1996 to April 1997), 42,145 rows. The price changed in 29.4 percent of them.

| Forecast | Brier score | Average precision |
| --- | --- | --- |
| LightGBM | 0.143 | 0.70 |
| Rule: is the item discounted now | 0.167 | 0.49 |
| The item's own change rate | 0.202 | 0.39 |
| Same rate for every item | 0.209 | 0.29 |

Brier score is lower when better. LightGBM improves on the best simple rule by 14.1 percent (95 percent interval 10.8 to 17.4, resampling whole weeks). The bar for calling it useful was set at 5 percent before the run. Most of its gain comes from how far the price sits below its recent high, which is the pattern of a sale ending.

## Limits

* The data is about 30 years old and covers one Chicago chain. This is a test on the past, not a forecast of current prices.
* A row exists only when the item also sold two weeks later.
* The chain price is the median over the stores that sold the item, so a change in which stores sold it can move the price.
* The comparison rules are simple ones. A richer baseline could narrow the margin.

## Reproduce

Download `wcer.zip`, `wcoo.zip`, `wfre.zip` (movement CSV) and `upccer.csv`, `upccoo.csv`, `upcfre.csv` from the [Kilts Center page](https://www.chicagobooth.edu/research/kilts/research-data/dominicks) into `data/dominicks/`, install the `ml` extra, then run:

```
python scripts/run_dominicks.py
```
