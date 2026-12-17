# 10 · Two-year trend outlook (2027–2028)

This phase gives the **direction** of air quality and its drivers for the next 24 months, month by month. It is not a daily AQI forecast.

Run: `python 10_trend_outlook/build_trend_outlook.py`. Outputs are in `outputs/` (`trend_outlook.json` feeds the dashboard) and `figures/trend_outlook.png`.

## Method
Each long series is averaged per month. It is then fit with an OLS model:

> value = level + month-of-year effect + slope × years

The errors are HAC (robust to autocorrelation), and the COVID lockdown months (Mar–Jun 2020) are excluded.

A slope is used for the projection only if both of these hold:
1. it is significant (p < 0.05);
2. it beats the no-trend baseline in a backtest: fit to Dec 2024, then predict Jan 2025 to the latest month.

The no-trend baseline is the seasonal-naive forecast: the latest 12 months repeated. Its 80 % band comes from past year-over-year changes.

## Result (`outputs/trend_summary.csv`)
| Series | Period | Long-term slope | Used for projection? |
|---|---|---|---|
| CAMS AQI (ozone-led, model scale) | 2022-08 → 2026-12 | +3.1 %/yr, p = 0.001 | No: fails the backtest |
| CAMS PM2.5 | 2022-08 → 2026-12 | −1.2 %/yr, p = 0.53 | No |
| Aerosol optical depth, MERRA-2 | 2017-01 → 2026-09 | +1.6 %/yr, p = 0.012 | **Yes**, a weak rise (backtest MAE 0.1326 vs 0.1335) |
| NO₂ column, Sentinel-5P | 2018-07 → 2026-11 | +1.2 %/yr, p = 0.13 | No |
| Ahmedabad CPCB AQI (regional) | 2017-01 → 2026-10 | −5.4 %/yr, p < 0.001 | No: recent years are flat |
| New vehicle registrations | 2017-01 → 2026-09 | +3.3 %/yr, p = 0.02 | No: 2026 is already at the high level |
| New electric vehicles | 2017-01 → 2026-09 | +35 %/yr, p < 0.001 | **Yes** |
| Active construction, city / Bhayli | 2017-01 → 2026-12 | city +4.3 %/yr; Bhayli U-shaped | No: cyclical, held at the 2026 level (Bhayli about 89 projects) |
| Built-up share | 2017 → 2026 | +2.8 %/yr, p < 0.001 | No: the 2025 dip fails the backtest; held at 31.6 % |
| Night-time lights | 2017-01 → 2026-09 | +6.6 %/yr, p < 0.001 | **Yes**: urban activity keeps rising |
| Temperature, rain, wind | 2017 → 2026 | none significant | No |

## What it means
- **No measurable trend in Vadodara's pollution itself.** CAMS PM2.5, NO₂ and the CAMS AQI show no trend that holds up in the 2025–26 test. The aerosol record shows a weak rise of about 1.6 % a year.
- **The pressure behind it keeps growing.** Urban activity (night lights, +6.6 %/yr), electric vehicles (fast growth) and built-up land rise, while vehicle sales and construction stay at their current high level. Weather shows no trend, so it won't offset the rise.
- **Expected 2027–28 pattern at the CPCB station** (`outputs/ground_outlook.csv`): a repeat of the 2026 seasonal pattern.
  - Moderate in Feb–Apr and Oct–Dec; the worst months are Feb (about 154) and Nov (about 131).
  - Satisfactory in Jun–Sep (monsoon).
  - The ± band per month comes from how much that month varied across 2022–26 (CAMS PM2.5).
  - January has no 2026 ground baseline (only 1 day was measured).

## Limits
- Only about 10 months of CPCB ground data exist. Ground-scale values for 2027–28 are "2026 seasonal pattern ± normal year-to-year variation", not a model of ground trends.
- Linear trends can't capture cycles such as Bhayli's construction boom and bust. The backtest rule is what stops cycles being projected as trends.
- Driver series are context: the daily driver tests in phase 9 found no forecast gain from them.
