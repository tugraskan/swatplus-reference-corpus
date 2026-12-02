---
icon: hourglass-start
---

# 1:1.2.4 Hourly Solar Radiation

SWAT+ does not calculate hourly solar radiation. All radiation calculations use the daily solar radiation, $$H_{day}$$ ([Section 1:1.2.3](1-1.2.3-daily-solar-radiation.md)).

### Source Code Implementation

The code still contains part of an hourly method: each day, [`cli_clgen`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L102-L118) calculates `frad`, the fraction of the day's radiation in each time step. It is described here so that readers of the code know what it is and that it has no effect: no routine reads `frad`, so it does not change results.

`frad` is the cosine of the zenith angle ([equation 1:1.1.3](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)) at the middle of each step, divided by its sum over the daylight steps. Multiplied by the daily solar radiation, these fractions would give hourly solar radiation. The number of steps per day comes from [step](../../../../introduction-1/simulation-settings/time.sim/step.md) in `time.sim` ([Table 1:1-1](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)), and the step midpoints, with solar noon at 12:00, are correct only with 24 steps per day.

### Changes from SWAT 2009

- SWAT 2009 calculates hourly solar radiation by multiplying the daily solar radiation by the fraction of the day's radiation falling in each hour (equations 1:1.2.8–1:1.2.10). SWAT+ does not calculate hourly solar radiation, so these equations were removed and the remaining equations in Section 1:1.2 were renumbered.
