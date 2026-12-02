---
icon: angle
---

# 1:1.1.2 Solar Declination

The solar declination is the earth's latitude at which incoming solar rays are normal to the earth's surface. The solar declination is zero at the spring and fall equinoxes, approximately +23½° at the northern hemisphere summer solstice, and approximately -23½° at the northern hemisphere winter solstice. A simple formula to calculate solar declination from Perrin de Brichambaut (1975) is:

$$\delta = \sin^{-1} \{0.4\sin [ (2 \pi /365) (d_n - 82) ]\}$$                                                                                                       1:1.1.2

where $$\delta$$ is the solar declination reported in radians and $$d_n$$ is the day number of the year.

### Source Code Implementation

SWAT+ calculates declination each day in this same form, writing 2π/365 as 1/58.09, a rounded value. The result is used to calculate daylength and maximum possible solar radiation.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) is:

```fortran
sd = Asin(.4 * Sin((Real(time%day) - 82.) / 58.09))  !!365/2pi = 58.09
```

No term in this equation is a direct input. The day number comes from the simulation clock: the simulation starts on [day_start](../../../../introduction-1/simulation-settings/time.sim/day_start.md) in `time.sim`, and SWAT+ then counts forward one day at a time, reaching 366 in a leap year. Each later year starts at day 1. Declination depends only on the date, so latitude is not used here.

| Term | Source-code value | Origin |
| --- | --- | --- |
| $$\delta$$, solar declination | [`sd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) | Calculated each day in [`cli_clgen`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/climate_control.f90#L93) |
| $$d_n$$, day of year | [`time%day`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/time_control.f90#L159-L160) | Simulation clock; [day_start](../../../../introduction-1/simulation-settings/time.sim/day_start.md) in `time.sim` sets the first day |
| 0.4, 82, and 2π/365 | [`.4`, `82.`, and `/ 58.09`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) | Fixed in the code |

### Changes from SWAT 2009

- Named the hemisphere for the solstice values.
- Added how SWAT+ calculates and uses declination, and which terms come from inputs.
