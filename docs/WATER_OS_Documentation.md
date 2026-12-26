# WATER OS
## Intelligent Water Allocation & Decision System

## Abstract

WATER OS is a decision-support prototype for irrigation water allocation under water scarcity in the Kafr El-Sheikh area of the Nile Delta, Egypt. It models wheat and rice as separate crop cases and combines weather-based crop water demand forecasting with zone-level allocation optimisation and simulation. The forecasting component estimates next-day and 10-day crop evapotranspiration (ETc), while the allocation component distributes limited canal water across zones. A separate simulator evaluates allocation methods using a day-by-day water balance and compares the optimiser against simple allocation rules. The system uses archived NASA POWER weather data from four locations covering eleven seasons per crop. Its outputs are exposed through a web application and a stateless API hosted on AWS. All results are retrospective simulations, not field-trial findings. The system does not establish actual irrigation requirements, field-level performance, water savings, crop tonnage improvements, or financial benefits.

## 1. Overview

### 1.1 System description

WATER OS is a decision-support prototype for irrigation water allocation in the Kafr El-Sheikh area of the Nile Delta, Egypt. It addresses the problem of distributing limited canal water across agricultural zones when crop water demand exceeds available supply.

The project models two crops independently:

- Wheat.
- Rice.

The system combines weather-based forecasting, mathematical optimisation, and water-balance simulation. Its purpose is to provide a technical framework for examining how forecasted crop water demand can inform zone-level allocation decisions.

### 1.2 Outputs

WATER OS produces four main categories of output.

**Crop water demand forecasts**

The forecasting component estimates:
- Next-day crop evapotranspiration (ETc), in mm/day.
- 10-day crop evapotranspiration totals, in mm per period.

ETc is calculated from reference evapotranspiration and a crop coefficient. It is not a direct measurement of irrigation need.

**Water allocation**

The optimiser produces daily allocations of limited canal water across zones. It uses a rolling-horizon linear programming approach.

**Allocation comparisons**

The simulator compares the optimiser's allocation against simple allocation rules. Each method is evaluated using the same water-balance simulation.

**Web application**

The application presents the following pages:

1. Dashboard.
2. Zones.
3. Forecast.
4. Replay.
5. Allocation.
6. Value.
7. Pipeline and cost.
8. Assistant.

The application provides access to forecast results, allocation outputs, simulation results, and pipeline information.

### 1.3 Intended users

The intended users are:

- **Water managers:** Users examining zone-level allocation decisions under limited canal supply.
- **Technical evaluators:** Users reviewing the forecasting, optimisation, simulation, and data-processing methods.

### 1.4 Scope and limitations

The system has the following standing scope limits:

| Dimension | Scope |
|---|---|
| Evaluation type | Retrospective simulation |
| Weather input | Archived weather data |
| Geographic coverage | Four weather points in the Nile Delta |
| Spatial resolution | Zone level, not field level |
| Crops | Wheat and rice |
| Forecast target | Formula-derived ETc |
| Operational validation | Not documented |
| Field-trial validation | Not performed |

All reported results come from simulations using archived weather. The project does not establish operational performance or real-world irrigation outcomes.

In particular, WATER OS does not claim:

- Measured water savings.
- Improvements in crop tonnage.
- Financial savings or monetary benefits.
- Field-level allocation accuracy.
- Actual irrigation requirements.

The forecast target is ETc calculated using a reference evapotranspiration method and crop coefficient. It should not be interpreted as measured irrigation demand.

## 2. Architecture

### 2.1 System data flow

The system follows this processing sequence:

**Weather archive → Daily zone table → Forecast model → Optimiser → Simulator → Web application and API → AWS hosting → Assistant**

Each component consumes data or outputs from an earlier stage. The application and API expose precomputed results rather than executing model training during user requests.

### 2.2 Architecture components

| Component | Role | Main files or implementation |
|---|---|---|
| Weather archive | Stores daily weather observations for four Nile Delta locations | `archive_daily.parquet` |
| Crop and reference ET tables | Provides ET0 and crop coefficient inputs | FAO-56 reference data and crop stage curves |
| Daily zone table | Combines weather and crop information at daily zone-level grain | `weather_zone_daily_v1_8733e21bf613` |
| Soil and field inputs | Defines soil classes, field sizes, planting dates, and stage lengths | Simulated field and soil inputs |
| Forecast model | Predicts next-day ETc using RBF support vector regression | Scikit-learn implementation |
| Optimiser | Calculates water allocations using rolling-horizon linear programming | Described in Section 5 |
| Simulator | Evaluates allocation methods using a daily water balance | Simulation pipeline |
| Web application | Displays forecasts, zones, allocations, replay, and other outputs | `app/web/` |
| API | Returns precomputed results as JSON | `app/lambda/lambda_function.py` |
| Hosting | Serves the application and API through AWS infrastructure | S3, Lambda, CloudFront |
| Assistant | Retrieves project facts and generates constrained responses | `app/lambda/ask.py` |

### 2.3 Weather and crop processing

The weather archive contains daily NASA POWER data for four locations in the Nile Delta.

Crop water demand is derived using FAO-56 reference evapotranspiration and crop coefficients:

- ET0 is calculated using the Penman-Monteith method.
- Kc is obtained from a crop stage curve.
- ETc is calculated as:

`ETc = Kc × ET0`

The resulting weather and crop variables are combined into the daily zone table.

### 2.4 Forecasting and allocation

The forecast model estimates next-day ETc separately for wheat and rice. Its output feeds the allocation workflow.

The optimiser uses a rolling-horizon linear program operating over eight zones per crop. Its objective, constraints and implementation are described in Section 5.

The simulator evaluates the resulting allocation independently. It applies the same physical water-balance process to every allocation method, allowing comparisons under consistent simulation conditions.

### 2.5 Simulator

The simulator operates day by day and represents:

- Canal inflow.
- An optional storage tank with 2% daily loss.
- Per-zone soil characteristics.
- Field size.
- Planting date.
- A delivery cap of 15 mm/day.

Each allocation method is evaluated using a multiplicative stage-wise Ky yield formula.

This scoring formula is deliberately different from the linear program's own objective. The separation prevents the optimiser from being evaluated solely against the objective it was designed to optimise.

### 2.6 Application and API

The web application is a static single-page application located in `app/web/`.

Its main files are:

- `index.html`
- `app.js`
- `style.css`
- `labels.json`

The labels file contains English and Arabic strings.

The Python AWS Lambda implementation is located at:

`app/lambda/lambda_function.py`

It exposes the following routes:

| Route | Purpose |
|---|---|
| `/api/meta` | Pipeline and data metadata |
| `/api/accuracy/day1` | Next-day forecast accuracy |
| `/api/accuracy/intervals` | Forecast interval accuracy |
| `/api/value` | Value-related results |
| `/api/pipeline` | Pipeline information |
| `/api/allocation` | Allocation results |
| `/api/replay` | Simulation replay data |
| `/api/ask` | Assistant responses |

The API returns precomputed result files from `app/data` as JSON. Responses include a data version field.

The Lambda function is stateless and reads precomputed files from S3. Model training does not occur at request time.

### 2.7 AWS hosting

The deployment uses AWS region `eu-north-1`.

Static application files are stored in a private S3 bucket. The Lambda function and static application are exposed through one CloudFront distribution.

The Gemini API key used by the assistant is stored in the Lambda environment. API keys are not stored in the repository.

### 2.8 Assistant

The assistant implementation is located at:

`app/lambda/ask.py`

It uses deterministic retrieval before optional language-model processing.

A keyword map classifies questions into six intents:

1. Forecast total.
2. Next-day error.
3. Model versus historical average.
4. Scope.
5. Weakest zone.
6. Allocation versus rules.

The assistant retrieves facts from the result files. Gemini may rephrase those facts, but it does not determine the underlying numerical results.

A validator rejects answers containing numbers that do not appear in the retrieved facts. A banned-topic filter blocks claims involving savings, tons, cubic metres, and field-level results.

If Gemini is unavailable or its generated text fails validation, the assistant returns a fixed template answer.

The assistant supports English and Arabic.

## 3. Data

### 3.1 Weather archive

The primary weather archive is:

`archive_daily.parquet`

It contains 13,860 rows from four weather locations and eleven seasons per crop, with approximately 315 days per season.

The archive uses daily NASA POWER weather data.

### 3.2 Seasonal coverage

The dataset covers eleven seasons for each crop.

| Crop | Seasons | Season start | Season end |
|---|---|---|---|
| Rice | 2015–2025 | 1 May | 27 September |
| Wheat | 2014/15–2024/25 | 15 November | 28 April |

The archive provides historical weather inputs for the retrospective forecasting and simulation workflows.

### 3.3 Daily zone table

The daily zone table has one row per:

**Location × Crop × Season × Date**

Its version identifier is:

`weather_zone_daily_v1_8733e21bf613`

The documented columns include:

| Field | Description |
|---|---|
| `location` | Weather location identifier |
| `crop` | Wheat or rice |
| `season` | Crop season |
| `date` | Observation date |
| `age` | Days since sowing |
| `temperature_c` | Mean temperature |
| `tmax_c` | Maximum temperature |
| `tmin_c` | Minimum temperature |
| `humidity_pct` | Relative humidity |
| `rainfall_mm` | Rainfall |
| `wind_speed_m_s` | Wind speed |
| `solar_radiation_mj_m2_day` | Solar radiation |
| `kc` | Crop coefficient |
| `et0` | Reference evapotranspiration |
| `etc` | Crop evapotranspiration |

The weather variables used in the dataset include mean, maximum, and minimum temperature, relative humidity, rainfall, wind speed, and solar radiation.

ET0, Kc, and ETc are also included.

### 3.4 Data construction

The local processing pipeline is maintained under:

`src/wateros_local`

The staged pipeline uses raw inputs stored in:

`src/wateros_local/01_model_start_v1/raw`

These inputs include NASA POWER files and CLIMWAT reference data.

The repository's `prepare_data.py` script restores duplicated input copies. When invoked with the `tables` argument, it rebuilds the next-day wheat and rice Parquet tables from the model-start data.

The table-building process uses:

`02_ml_readiness_v1/code/build.py`

The resulting tables provide the structured inputs required by the forecasting workflow.

### 3.5 Soil and field inputs

The system includes three soil classes:

| Soil class | Total available water scaling |
|---|---:|
| `clay_loam` | 1.00 |
| `loam` | 0.92 |
| `sandy_loam` | 0.73 |

Additional inputs include:

- Field sizes.
- Planting dates.
- Crop stage lengths.

Field and area values are simulated rather than measured field records.

### 3.6 Known data gaps

Several limitations affect data interpretation.

**Weather-point dependence**

The four weather points share approximately three temperature cells. Consequently, the zones are not statistically independent observations.

**No live weather feed**

The system uses archived weather only. A live weather ingestion pipeline is not documented.

**Simulated field assumptions**

Field sizes, areas, quotas, and delivery caps are simulated assumptions.

**Formula-derived crop demand**

ETc is calculated from ET0 and Kc. It is not measured irrigation need.

**Unmeasured crop and soil assumptions**

Rice seepage, pond buffer, and stage yield sensitivity values are declared assumptions rather than measurements.

These limitations restrict the interpretation of model performance and allocation results.

## 4. Forecasting Model

### 4.1 Model specification

The forecasting model uses support vector regression (SVR) with a radial basis function (RBF) kernel, implemented using scikit-learn.

A separate model is trained for each crop:

- Wheat SVR.
- Rice SVR.

The prediction target is next-day ETc, measured in mm/day.

### 4.2 Features

The documented feature set contains:

- Mean temperature.
- Maximum temperature.
- Minimum temperature.
- Relative humidity.
- Rainfall.
- Wind speed.
- Solar radiation.
- Days since sowing (`age`).
- Current ETc.

This gives nine documented input features.

### 4.3 Residual formulations

Two residual formulations were tested.

**Persistence residual**

The model predicts tomorrow's change from today's ETc.

The persistence baseline assumes:

`ETc(t+1) = ETc(t)`

The SVR predicts a residual relative to this baseline.

**Climatology residual**

The model predicts an anomaly relative to a smoothed seasonal climatology.

The climatology is calculated using a leave-one-season-out approach.

The primary reported model is SVR using the persistence/climatology residual with forward-chained tuning.

### 4.4 Validation protocol

The model uses forward-chaining validation.

Each test season is predicted using a model trained only on earlier seasons. This preserves chronological ordering and prevents future test-season observations from entering the corresponding training set.

There are nine test seasons per crop.

The first two test seasons of each crop use declared default hyperparameters because no earlier inner validation fold is available.

Later test seasons use hyperparameters tuned using earlier seasons only.

The experiment is retrospective and exploratory. Multiple model families were tested on the same test seasons, so the reported improvements may be optimistic.

### 4.5 Hyperparameter protocol

The documented protocol uses forward-chained tuning.

For each test season:

- Training data are restricted to earlier seasons.
- The first two test seasons use declared default hyperparameters.
- Later test seasons use tuning based only on earlier seasons.

The exact numerical SVR hyperparameter values are not recorded in the project files.

### 4.6 Baseline models

SVR is compared with the following models:

| Model | Description |
|---|---|
| Persistence | Tomorrow's ETc equals today's ETc |
| Smoothed seasonal climatology | Forecast based on smoothed historical seasonal patterns |
| Damped climatology anomaly | Climatology-based forecast with a damped anomaly |
| Ridge on climatology features | Ridge regression using climatology features |
| Ridge on persistence residual | Ridge regression using persistence residuals |
| LightGBM on persistence residual | Gradient-boosted model using persistence residuals |
| LightGBM on climatology residual | Gradient-boosted model using climatology residuals |
| Random Forest, persistence residual | Random Forest using persistence residuals |
| Random Forest, climatology residual | Random Forest using climatology residuals |

The comparison includes both simple forecasting rules and alternative machine-learning models.

### 4.7 Evaluation metrics

The experiment reports several complementary metrics.

| Metric | Application |
|---|---|
| MAE | Mean absolute error |
| RMSE | Root mean squared error |
| Bias | Direction and magnitude of systematic forecast error |
| 95th percentile absolute error | Upper-tail absolute forecast error |
| Sign-flip tests | Per-season comparisons with 95% intervals and unadjusted p-values |

Day-1 MAE is measured in mm/day.

Weekly-horizon MAE is measured in mm per 7-day total.

Additional reporting expresses 7-day and 10-day total errors as percentages of observed totals.

### 4.8 Day-1 forecasting results

The following table reports headline MAE across the nine test seasons for each crop.

All values are in mm/day. Lower values indicate lower average absolute error.

| Model | Wheat MAE | Rice MAE |
|---|---:|---:|
| SVR | **0.3048** | **0.3959** |
| Random Forest | 0.3173 | 0.4221 |
| LightGBM, persistence residual | 0.3144 | 0.4220 |
| Ridge, climatology | 0.3271 | 0.4282 |
| Damped climatology | 0.3275 | 0.4439 |
| Persistence | 0.3671 | 0.4990 |
| Smoothed climatology | 0.3979 | 0.5297 |

SVR has the lowest reported day-1 MAE for both crops.

Its MAE improvement over persistence is approximately 14–15%.

The result also shows that SVR performs better than the alternative machine-learning models listed in this comparison, although the difference between these models is smaller than the difference between SVR and persistence.

### 4.9 RMSE results

The reported day-1 RMSE values are:

| Crop | SVR RMSE |
|---|---:|
| Wheat | 0.4646 |
| Rice | 0.5686 |

SVR has the lowest RMSE in all four reported crop-and-horizon cells.

This means the reported ranking is not based on MAE alone.

### 4.10 Weekly and multi-day forecasting results

The reported 7-day total MAE values are:

| Crop | SVR MAE (mm/week) |
|---|---:|
| Wheat | 1.6197 |
| Rice | 2.0363 |

The 10-day total error as a percentage of observed totals is:

| Crop | Forecast method | Error (%) |
|---|---|---:|
| Wheat | SVR model | 8.93 |
| Wheat | Historical average | 9.83 |
| Wheat | Persistence | 16.07 |
| Rice | SVR model | 3.36 |
| Rice | Historical average | 3.60 |
| Rice | Persistence | 6.89 |

The 7-day percentage-error comparisons are:

| Crop | SVR model (%) | Historical average (%) |
|---|---:|---:|
| Wheat | 9.55 | 10.73 |
| Rice | 3.75 | 4.06 |

These results show lower reported errors for SVR than persistence and the historical average. However, the size and statistical support of the improvement differ by crop and horizon.

### 4.11 Forecast bias

Bias is important because a model can have relatively low absolute error while systematically under-forecasting crop water demand.

For the rice weekly horizon, every evaluated model under-forecasts.

The SVR bias is:

`-0.30 mm/week`

This is the largest of the four reported values.

The negative bias is relevant when interpreting forecasts in a water-budget context. A lower MAE does not remove the possibility of systematic underestimation.

### 4.12 Interpretation of results

The results support several limited conclusions.

**Day-1 forecasting**

SVR has the lowest MAE and RMSE in the reported crop-and-horizon comparisons. Its improvement over persistence is approximately 14–15%.

**Comparison with historical climatology**

The advantage over a good seasonal historical average is smaller.

For wheat, the 10-day percentage error is 8.93% for SVR compared with 9.83% for the historical average. This is an improvement of approximately 0.9 percentage points.

For rice, the corresponding errors are 3.36% and 3.60%. The difference is small, and the project's result metadata marks this improvement claim as not allowed.

A non-significant result does not establish that there is no effect. It means the available experiment does not establish the claimed improvement.

**Weekly rice bias**

The rice weekly forecast has a negative SVR bias of 0.30 mm/week. This should be considered when interpreting the model's output for water allocation.

### 4.13 What the forecasting experiment does not establish

The experiment does not establish:

- Operational forecasting skill.
- Actual irrigation need.
- Spatial generalisation beyond the four weather points.
- Forecast performance beyond the tested horizons.
- Coverage guarantees.
- A decision-relevant gain from using SVR instead of a historical average.

The evaluation is exploratory and retrospective. Multiple model families were evaluated on the same test seasons, which may make the observed gains optimistic.

Accordingly, the reported metrics should be interpreted as historical model-comparison results under the documented validation setup, not as guarantees of future operational performance.

## 5. Optimization

### 5.1 Optimization method

WATER OS uses a rolling-horizon linear program (LP) to allocate limited irrigation water across eight zones per crop.

The optimizer plans the next 10 days, executes only the first day's allocation, and then repeats the process using a fresh forecast. This allows the allocation to respond to updated demand estimates rather than committing to an entire 10-day schedule.

The decision variables represent the volume of water delivered to each zone on each day of the planning horizon.

Each zone has its own:
- Soil class.
- Area.
- Planting date.

Weather information comes from four weather points.

The objective is to maximise area-weighted expected yield, using a linearised representation over the planning horizon.

The fairness variant adds a cumulative fairness term with a large weight. Its purpose is to prevent the weakest-performing zone from being consistently disadvantaged.

### 5.2 Constraints

The optimization problem includes the following constraints.

| Constraint | Description |
|---|---|
| Canal inflow | Daily allocation cannot exceed available canal inflow and available water resources. |
| Storage capacity | An optional storage tank is available with capacity equivalent to 0, 3, or 14 days of flow. |
| Storage losses | Stored water experiences a 2% daily loss. |
| Zone delivery cap | Each zone has a maximum delivery of 15 mm/day. |
| Seasonal quota | Available seasonal water is expressed as a fraction of computed seasonal need. |
| Zone area | Allocation accounts for the area represented by each zone. |
| Soil water capacity | Soil total available water depends on the soil class. |
| Rice seepage | Rice simulations include soil-dependent seepage assumptions. |
| Rice pond and soil buffer | Rice simulations use a usable combined pond and soil buffer of 60 mm. |

The main seasonal quota is 80% of computed seasonal need. Additional scenarios use 50% and 65%.

Soil total available water is scaled as follows:

| Soil class | Scaling |
|---|---:|
| clay_loam | 1.00 |
| loam | 0.92 |
| sandy_loam | 0.73 |

Rice seepage is tested at 4.0, 6.0, or 9.0 mm/day by soil.

The model also accounts for an optional storage tank. The tank can be disabled or configured for 3 or 14 days of flow.

All field sizes, areas, capacities, quotas, and rice loss values are simulated assumptions.

### 5.3 Storage and inflow model

The optimizer considers daily canal inflow and optional storage.

When storage is enabled, water can be retained for later allocation, subject to tank capacity and a 2% daily loss.

Three storage configurations are evaluated:

- Zero days of flow.
- Three days of flow.
- Fourteen days of flow.

The rolling-horizon process allows the optimizer to consider future inflow and demand while deciding how much water to deliver on the current day.

The simulator subsequently evaluates the actual allocation using the same physical water-balance process for every method.

### 5.4 Shipped optimizer variants

Two optimizer variants are included in the project deliverables.

| Variant | Objective | Expected trade-off |
|---|---|---|
| `LP_rolling` | Higher total yield | Higher total yield index and more adequate-service days |
| `LP_cum_fair` | Cumulative fairness | Better outcome for the weakest zone |

`LP_rolling` focuses on maximizing total area-weighted expected yield.

`LP_cum_fair` adds a cumulative fairness term with a large weight. This changes the allocation priorities to improve the outcome of weaker zones.

The two variants are maintained in separate project folders.

Their results should be interpreted as different objective configurations rather than interchangeable implementations of the same allocation policy.

### 5.5 Other optimizer variants tested

Several additional optimization approaches were evaluated.

| Variant | Method | Reported outcome |
|---|---|---|
| Robust optimizer | Uses uncertainty bands | No benefit; not shipped |
| Mixed-integer program | Chooses the rotation schedule | Approximately +1.35 points over fixed rotation in all 16 cases |
| Dynamic programming check | Compares LP with DP on a single field | LP came within 0.001 of the DP optimum |
| Stochastic program | Models stochastic optimization | Approximately +0.2 points; not worth building on |

The mixed-integer rotation result requires careful interpretation. Although it improved on fixed rotation by approximately 1.35 points, it remained 0.44 points below continuous delivery. The continuous-delivery comparison represents the more important gain in that experiment.

The dynamic-programming comparison provides a numerical check on the LP for a single-field case. It does not establish equivalent performance across all multi-zone simulations.

The robust variant did not provide a benefit sufficient to justify shipping it. The stochastic program also produced a relatively small reported improvement.

### 5.6 Benchmark design

The project uses two distinct benchmark designs.

**Web application allocation benchmark**

The allocation data shown in the web application aggregate 972 simulated conditions per crop.

The conditions are generated from:

| Dimension | Values |
|---|---|
| Weather sets | 36 |
| Seasonal supply | 50%, 65%, 80% |
| Supply-cut scenarios | None, known 40% cut for 20 days, surprise 40% cut for 45 days |
| Tank sizes | 0, 3, 14 days of flow |

This gives:

`36 × 3 × 3 × 3 = 972`

conditions per crop.

**Optimizer notebook benchmark**

The optimizer notebooks report a separate 150-condition grid.

| Dimension | Values |
|---|---|
| Designs | 5 |
| Delivery patterns | Flat, 10-day rotation |
| Supply scenarios | 5 |
| Tank sizes | 0, 3, 14 days |

This gives:

`5 × 2 × 5 × 3 = 150`

conditions.

The two benchmark designs should not be combined when interpreting results.

A tie is defined as a difference within 0.2 points.

### 5.7 Baseline allocation methods

The main ordinary allocation rules are:

- `by_area`: water is split according to area.
- `by_demand`: water is split according to daily demand.

The optimizer notebooks also evaluate:

- A once-a-day LP without lookahead.
- A model-predictive run using a seasonal-average forecast instead of SVR.
- A run with perfect knowledge of demand.

These comparisons help separate the contribution of allocation lookahead, forecast choice, and storage.

### 5.8 Independent scoring

The simulator, not the optimizer, evaluates the allocation methods.

Every method is subjected to the same day-by-day water-balance physics.

Yield is scored using a multiplicative stage-wise Ky formula. This formula differs from the LP's linear objective.

Consequently, the optimizer is not evaluated using only the objective function it was designed to maximise.

This distinction is important when interpreting the reported yield indices.

## 6. Results

### 6.1 Allocation benchmark results

The following results use the 972-condition web application benchmark.

For wheat, the rolling-horizon LP was compared with the best ordinary allocation rule at the same tank size.

| Outcome | Number of conditions |
|---|---:|
| LP wins | 964 |
| Ties | 8 |
| LP losses | 0 |
| Mean gain | 2.65 points |

Against the best ordinary rule at any tank size:

| Outcome | Number of conditions |
|---|---:|
| LP wins | 964 |
| Ties | 8 |
| LP losses | 0 |
| Mean gain | 1.68 points |

For rice, comparison against the best ordinary rule at the same tank size produced:

| Outcome | Number of conditions |
|---|---:|
| LP wins | 972 |
| Ties | 0 |
| LP losses | 0 |
| Mean gain | 2.31 points |

However, the comparison changes when ordinary rules are allowed to use any tank size.

| Outcome | Number of conditions |
|---|---:|
| LP wins | 532 |
| Ties | 115 |
| LP losses | 325 |
| Mean gain | 0.59 points |

This result shows that a simple allocation rule with a substantially larger tank can outperform the LP with a smaller tank.

The same-tank comparison and the best-rule-at-any-tank comparison answer different questions and should be reported separately.

### 6.2 Average yield index

The following table reports average yield indices across all benchmark conditions.

Values are percentages.

| Method | Wheat | Rice |
|---|---:|---:|
| by_area | 59.42 | 59.15 |
| by_demand | 59.29 | 58.25 |
| LP_rolling | 62.07 | 61.46 |
| LP_cum_fair | 62.61 | 59.13 |

The two optimizer variants produce different results.

For wheat, `LP_cum_fair` has a higher average yield index than `LP_rolling`.

For rice, `LP_rolling` has a higher average yield index than `LP_cum_fair`.

This reflects the trade-off introduced by the cumulative fairness objective.

### 6.3 Adequate-service days

Adequate-service days provide another measure of allocation performance.

| Crop | LP_rolling | by_demand |
|---|---:|---:|
| Wheat | 55.08% | 52.17% |
| Rice | 53.04% | 17.90% |

The reported averages show higher adequate-service percentages for the rolling-horizon LP than for the daily-demand allocation rule in both crop cases.

### 6.4 Fairness results

The fairness variant changes the distribution of outcomes between zones.

| Crop | Metric | LP_rolling | LP_cum_fair |
|---|---|---:|---:|
| Rice | Weakest-zone result (%) | 32.96 | 53.70 |
| Rice | Total demand satisfied (%) | 61.46 | 59.13 |
| Wheat | Weakest-zone result (%) | 52.96 | 60.11 |
| Wheat | Total demand satisfied (%) | 60.03 | 60.40 |

For rice, the weakest zone improves by 20.7 percentage points, while total demand satisfied decreases.

For wheat, the fairness variant improves both reported metrics.

The results show that fairness and total system performance do not necessarily move in the same direction.

### 6.5 End-to-end demonstration

The end-to-end demonstration uses one season and reports results in:

- `results/allocation_summary_wheat.csv`
- `results/allocation_summary_rice.csv`

The reported values are:

| Crop | Allocation method | Seasonal demand satisfied (%) | Weakest zone (%) |
|---|---|---:|---:|
| Wheat | Fixed priority, no optimizer | 93.1 | 69.9 |
| Wheat | LP, 7-day average forecast | 95.4 | 94.9 |
| Wheat | LP, SVR forecast | 96.9 | 96.5 |
| Rice | Fixed priority, no optimizer | 74.5 | 36.7 |
| Rice | LP, 7-day average forecast | 65.4 | 65.4 |
| Rice | LP, SVR forecast | 67.7 | 67.7 |

These figures describe a single-season demonstration, not the 972-condition benchmark.

The rice results are particularly important to interpret carefully. Both LP configurations report lower total seasonal demand satisfaction than the fixed-priority method, despite higher weakest-zone results.

The wheat demonstration reports higher values for both metrics under the LP with the SVR forecast.

### 6.6 Contribution of forecasting inside the optimizer

The forecasting model is integrated into the rolling-horizon allocation process.

However, the benchmark indicates that SVR contributes very little additional improvement over a seasonal-average forecast inside the optimizer.

Perfect knowledge of demand adds little more.

The reported wheat gains associated with the rolling-horizon approach are:

| Tank capacity | Reported gain (points) |
|---|---:|
| 0 days | +1.1 |
| 3 days | +2.5 |
| 14 days | +7.1 |

The main improvement comes from lookahead and storage rather than from the forecasting model itself.

The SVR model is integrated into the allocation pipeline and operates within the rolling-horizon process. However, the available simulation results do not identify it as the main source of allocation improvement.

### 6.7 What these results do not show

The results have several important limitations.

1. **No statistical proof:** The notebook experiments share one weather season, so simulated conditions are not independent observations.

2. **No real production outcomes:** The results do not establish actual crop tonnage or yield improvements.

3. **No measured water volumes:** They do not establish real cubic metres of water delivered or saved.

4. **No financial outcomes:** They do not establish monetary savings or financial returns.

5. **No field-level behaviour:** The results are zone-level simulations, not field-level evaluations.

6. **No water-saving claim:** Better simulated allocation scores do not demonstrate that the system saves water.

7. **Simulated operational assumptions:** Areas, quotas, tank sizes, delivery caps, and rice losses are simulated rather than calibrated against real irrigation records.

The reported results should therefore be treated as simulation comparisons under the documented assumptions.

## 7. How to Run It

### 7.1 Environment

The project requires Python 3.10 or later.

`pip install -r requirements.txt`.

### 7.2 Data files

The optimizer notebooks require the following input files:

| File | Purpose |
|---|---|
| `zone_daily_forcing.parquet` | Daily zone-level weather forcing |
| `zones.csv` | Zone definitions and associated inputs |
| `wheat_zone_demand_forecast.parquet` | Wheat zone-level demand forecasts |
| `rice_zone_demand_forecast.parquet` | Rice zone-level demand forecasts |

The notebooks locate these files through the `WO_DATA` and `WO_RESULTS` environment variables or a local data folder.

The optimizer notebooks import a linear-programming solver from SciPy in their first cells.

### 7.3 Entry points

**End-to-end pipeline**

The main notebook is `notebooks/WATER_OS_EndToEnd.ipynb`. It runs the complete pipeline, covering data preparation, forecasting, optimization, and assistant processing.

The main script entry point is `src/run_wateros.py`. It executes the pipeline end to end and writes an HTML report.

**Optimizer notebooks**

The optimizer experiments are maintained in the following notebooks:

| Notebook | Purpose |
|---|---|
| `WATER_OS_Opt1a_Rolling_Horizon_LP_Wheat` | Rolling-horizon LP for wheat |
| `WATER_OS_Opt1b_Rolling_Horizon_LP_Rice` | Rolling-horizon LP for rice |
| `WATER_OS_Opt2_Robust_Variant` | Robust optimization experiment |
| `WATER_OS_Opt3_Fairness_Weighted_MaxLoss` | Fairness-weighted optimization |
| `WATER_OS_Opt4_MILP_Rotation` | Mixed-integer rotation experiment |
| `WATER_OS_Opt5_Dynamic_Programming_Check` | Dynamic-programming comparison |
| `WATER_OS_Opt6_Stochastic_Programming` | Stochastic optimization experiment |
| `WATER_OS_Optimizer_Full` | Combined optimizer experiments |

**Forecast validity notebooks**

Forecast evaluation and model comparisons are maintained in the following notebooks:

- `validity_phase`
- `validity_round3`
- `validity_svr`
- `validity_svr_fwd`
- `validity_rf_fwd`
- `broad_eval`
- `explain_uncertainty`
- `rf_analysis_fwd`

These notebooks cover the forecasting validity rounds, forward-chained evaluation, model comparisons, and uncertainty analysis.

**Scripts**

The main data preparation script is `src/wateros_local/prepare_data.py`. It restores duplicated input copies. When run with the `tables` argument, it rebuilds the next-day wheat and rice Parquet tables.

Additional scripts under `src/` include:

| Script | Purpose |
|---|---|
| `run_wateros.py` | Executes the complete pipeline and writes an HTML report |
| `broad_eval.py` | Broad model evaluation |
| `rf_analysis_fwd.py` | Forward-chained Random Forest analysis |
| `et0.py` | ET0 processing |
| `analyze.py` | Analysis |
| `pareto.py` | Pareto analysis |
| `milp_run.py` | Mixed-integer optimization execution |

### 7.4 Web application and API

The web application is maintained in `app/web/`. It contains the static single-page application and its associated interface files.

The Python API implementation is located in `app/lambda/lambda_function.py`.

Precomputed JSON results are stored in `app/data/` and served by the API. Model training does not occur during API requests.

The API exposes eight routes:

| Route | Purpose |
|---|---|
| `/api/meta` | Pipeline and data metadata |
| `/api/accuracy/day1` | Next-day forecast accuracy |
| `/api/accuracy/intervals` | Forecast interval accuracy |
| `/api/value` | Value-related results |
| `/api/pipeline` | Pipeline information |
| `/api/allocation` | Allocation results |
| `/api/replay` | Simulation replay data |
| `/api/ask` | Assistant responses |

Deployment uses the following AWS components:

- A private S3 bucket stores the static application files.
- AWS Lambda executes the API.
- One CloudFront distribution serves the application and API.
- The deployment region is `eu-north-1`.

The assistant's Gemini API key is configured only as a Lambda environment variable. No API keys are stored in the repository.

## 8. Known Issues and Next Steps

### 8.1 Dependency configuration

The current `requirements.txt` does not list LightGBM or DuckDB, although some notebooks import LightGBM.

This creates a mismatch between the declared dependencies and the requirements of some comparison notebooks.

**Next step:** Add the missing dependencies or maintain a separate requirements file for the comparison notebooks.

### 8.2 Different optimizer implementations

Two optimizer copies exist.

The version maintained in this repository uses an area-weighted objective with a large fairness weight.

The version used in the team's presentation material uses different objective weights:

- Objective weights of 100/10.
- A minimum of 0.6 per zone.

The numerical results from these implementations are not directly comparable.

**Next step:** Identify the implementation used to generate each reported figure. Do not combine or compare results from the two versions without explicitly identifying their different objective configurations.

### 8.3 Simulated irrigation and field inputs

Real irrigation records were not available. Consequently, several model inputs are simulated:

- Field sizes.
- Areas.
- Seasonal quotas.
- Delivery caps.
- Rice loss values.

These assumptions influence the optimization constraints and simulation results.

**Next step:** Replace simulated values with measured field and irrigation data when available.

### 8.4 Weather coverage

The four weather points share approximately three temperature cells. They are therefore not statistically independent.

The system also has no live weather feed and relies on archived weather data.

**Next step:** Introduce a live weather feed and expand weather coverage before evaluating spatial generalisation or operational performance.

### 8.5 Rice forecasting performance

The rice 10-day forecast is not proven to outperform the historical average.

The reported difference is small, and the project's result metadata does not allow an improvement claim.

**Next step:** Continue evaluating rice forecasting performance against the historical average without assuming that SVR provides an established improvement.

### 8.6 Validation gaps and planned work

The current system does not establish field-level performance or operational effectiveness.

The following work is required:

1. **Live weather feed:** Replace archive-only weather inputs with live weather data.
2. **Field-level data:** Introduce actual field information rather than relying on simulated zone inputs.
3. **Calibration:** Calibrate the simulation against measured irrigation and crop yield.
4. **Longer forecast horizons:** Extend evaluation to longer forecasting horizons.
5. **Operational pilot:** Test the system in an operational pilot with a water manager.

These steps address the main gaps between the current retrospective simulation and an operational irrigation allocation system.

## Appendix: Repository Layout

| Path | Contents |
|---|---|
| `notebooks/` | End-to-end pipeline, optimizer experiments, and forecast validity rounds |
| `src/` | Analysis scripts and pipeline execution code |
| `src/wateros_local/` | Data preparation, model benchmarking, rolling evaluation, and assistant test code |
| `results/` | Result tables in CSV format and written summary in `RESULTS.md` |
| `app/web/` | Static web application |
| `app/lambda/` | Python Lambda API implementation, including `ask.py` |
| `app/data/` | Precomputed result files served by the API |
| `requirements.txt` | Python dependencies for notebooks and scripts |
