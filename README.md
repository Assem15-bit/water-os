# WATER OS

A decision-support prototype for irrigation water in the Kafr El-Sheikh Delta, Egypt. It forecasts crop water demand for the next days and tests how to share limited water across zones, for rice and wheat.

Everything here is a simulation on archived weather. It is not a field trial, and it makes no claim about water savings, crop tonnage or money. Results are zone-level (one weather point per zone), not field-level.

Live demo: https://d1z32dlgug594e.cloudfront.net

## What it does

1. **Forecasting.** Weather from NASA POWER feeds a model that predicts crop water demand (ETc, in mm per day). The primary model is an RBF support vector regression (SVR) on the residual from persistence or climatology. For later days of the ten-day window it uses the historical average adjusted by today's anomaly.
2. **Allocation.** A rolling-horizon linear program decides each day how much water each zone gets, using the forecast and the reservoir level, and re-plans every day. A second variant favors fairness so the weakest zone is not left behind.
3. **Honest evaluation.** Models are tuned and tested by forward chaining: trained only on earlier seasons and tested on later ones. The optimizer is compared with simple rules (equal split, split by area, split by demand) under the same reservoir size.

## Main results

All numbers come from the simulation. Details are in `results/` and `app/data/`.

- Next-day error (MAE, mm per day, 9 test seasons): SVR 0.3048 for wheat and 0.3959 for rice, against persistence at 0.3671 and 0.4990. See `results/RESULTS.md`.
- Ten-day total error as a percent of the observed total: wheat 8.93 for the model, 9.83 for the historical average. Rice 3.36 for the model, 3.60 for the historical average. For wheat the model is better. For rice the edge is small and **not proven**.
- Optimizer against the best simple rule at the same reservoir size (972 conditions per crop): wheat 964 wins, 8 ties, 0 losses. Rice 972 wins.
- Against the best simple rule at any reservoir size, rice shows 532 wins, 115 ties and 325 losses. The optimizer loses to a rule with a larger reservoir in some conditions.
- Fairness variant, averaged over all conditions: for rice the weakest unit gets 53.7 percent instead of 33.0 percent, and total demand satisfied drops from 61.5 to 59.1 percent. For wheat the fairness variant is better on both (weakest unit 60.1 against 53.0 percent, demand satisfied 60.4 against 60.0 percent).

## Repository layout

| Path | Content |
|---|---|
| `notebooks/` | End-to-end pipeline, the optimizer notebooks (rolling-horizon LP for wheat and rice, robust, fairness, MILP rotation, dynamic programming check, stochastic) and the validity rounds for the forecast models. |
| `src/` | Scripts used for the analysis, and `wateros_local/` with the data preparation, model benchmark, rolling evaluation and Assistant test code. |
| `results/` | Result tables in CSV and the written summary `RESULTS.md`. |
| `app/web/` | Static web app: dashboard, zones, forecast, replay, allocation, value, pipeline and cost, and the Assistant. English and Arabic. |
| `app/lambda/` | Python Lambda that serves the API. `ask.py` is the Assistant: code picks the facts, a language model only phrases them, and a validator rejects any answer whose numbers are not in the results. |
| `app/data/` | Precomputed result files the API reads. |
| `requirements.txt` | Python packages for the notebooks and scripts. |

## Running the analysis

```
pip install -r requirements.txt
jupyter notebook notebooks/WATER_OS_EndToEnd.ipynb
```

Each notebook lists its own imports at the top. The optimizer notebooks need a linear programming solver, which they import in their first cells.

## Deployment

The demo runs on AWS in the eu-north-1 region: static files in a private S3 bucket and a Lambda function, both behind one CloudFront distribution. The Lambda reads `app/data/` from S3. The Assistant calls the Gemini API with a key stored only in the Lambda environment. No keys are in this repository.

Estimated running cost is a few cents per month at most. This is an estimate and was not checked against a bill.

## Assistant

The Assistant answers questions about the results in English and Arabic. If the model is unavailable or its answer fails validation, it returns a fixed answer built from the same facts. It does not answer with savings, tons, or field-level claims.

## Limitations

- Simulation on archived weather, not live data and not a field trial.
- Target is ETc computed from a formula (Kc times ET0), not measured irrigation need.
- Four weather points that share about three temperature cells, so zones are not independent.
- Rice ten-day forecast is not shown to beat the historical average.
- Allocation settings (reservoir sizes, losses, demand caps) are simulated assumptions.

## Data

Daily weather from NASA POWER. Crop coefficients and ET0 follow FAO-56. Raw inputs used by the local pipeline are in `src/wateros_local/01_model_start_v1/raw/`.
