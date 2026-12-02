# 🌄 1:1.1.3 Solar Noon, Sunrise, Sunset, and Daylength

The angle between the line from an observer on the earth to the sun and a vertical line extending upward from the observer is called the zenith angle, $$\theta_z$$ (Figure 1:1-1). Solar noon occurs when this angle is at its minimum value for the day.

![Figure 1:1-1 Diagram illustrating zenith angle](../../../../.gitbook/assets/Figure_1.png)

For a given geographical position, the relationship between the sun and a horizontal surface on the earth's surface is:

$$\cos\theta_z = \sin\delta\sin\phi + \cos\delta \cos\phi\cos\omega t$$                                                                                                       1:1.1.3

where $$\delta$$ is the solar declination in radians, $$\phi$$ is the geographic latitude in radians, $$\omega$$ is the angular velocity of the earth's rotation (0.2618 rad $$h^{-1}$$ or 15˚ $$h^{-1}$$), and t is the solar hour. $$t$$ equals zero at solar noon, is a positive value in the morning, and is a negative value in the evening. The combined term $$\omega t$$ is referred to as the hour angle. The same relationship appears in Allen et al. (2006, Eq. 4), whose hour angle is negative in the morning.

Sunrise and sunset occur at equal times before and after solar noon, when the sun is on the horizon ($$\theta_z=90\degree$$, so $$\cos\theta_z=0$$). Rearranging the above equation gives the size of the hour angle at sunrise and sunset, $$h$$:

$$h = \cos^{-1}[-\tan\delta \tan\phi]$$                                                                                                                1:1.1.4

Allen et al. (2006, Eq. 8) and Allen (1996, Eq. 19a) give the same angle as the sunset hour angle.

Total daylength, $$T_{DL}$$ is calculated:

$$T_{DL} = 2h/\omega$$                                                                                                              1:1.1.6

At latitudes above $$66.5\degree$$or below $$-66.5\degree$$, the absolute value of \[ $$-\tan\delta \tan\phi$$ ] can exceed 1 and the above equation cannot be used. When this happens, there is either no sunrise (winter) or no sunset (summer) and $$T_{DL}$$ must be assigned a value of 0 or 24 hours, respectively.

To determine the minimum daylength that will occur during the year, equation 1:1.1.6 is solved with the solar declination set to $$-23.5\degree$$ (-0.4102 radians) for the northern hemisphere or $$+23.5\degree$$ (0.4102 radians) for the southern hemisphere.

The SWAT+ input variables used directly in the calculations reviewed in Section 1:1.1 are given in Table 1:1-1.

Table 1:1-1: SWAT+ input variables that are used in earth-sun relationship calculations.

| Definition | Source Name | Input Name | Input File |
| --- | --- | --- | --- |
| Latitude of the weather generator station (degrees). | lat | latitude | [weather-wgn.cli](../../../../introduction-1/climate/weather-wgn.cli/) |
| Time step of the simulation. | step | step | [time.sim](../../../../introduction-1/simulation-settings/time.sim/step.md) |

### Source Code Implementation

SWAT+ evaluates these relationships each day for every weather station in [`cli_clgen`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/climate_control.f90#L93). Latitude is converted to `latsin` and `latcos` [once](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L123-L125), when the weather generator data are read.

**Equation 1:1.1.3.** The daylength and radiation calculations use the solved form of this equation: `ys` and `yc` are its two terms. SWAT+ also evaluates the equation directly once per time step, with $$t$$ at the middle of the step, to form `frad`, the fraction of the day's radiation in each step. No other routine reads `frad`, so this per-step calculation does not currently affect simulated results. The hour-angle expression falls at the step midpoints only with 24 steps per day.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L111) is:

```fortran
ys = wgn_pms(iwgn)%latsin * Sin(sd)
yc = wgn_pms(iwgn)%latcos * Cos(sd)

hr_angle = (12.5 - Real(ii)) * 0.2618 * time%dtm / 60.   !!0.2618 rad/hr
cosrho(ii) = ys + yc * Cos(hr_angle)
if (cosrho(ii) <= 0.) cosrho(ii) = 0.
```

The `cosrho` line is equation 1:1.1.3, with `cosrho` as $$\cos\theta_z$$, `ys` as $$\sin\delta\sin\phi$$, `yc` as $$\cos\delta\cos\phi$$, and `hr_angle` as $$\omega t$$. The last line is a rule added by the code: a value at or below zero means the Sun is below the horizon, so it is set to zero.

**Equation 1:1.1.4.** SWAT+ calculates $$h$$ each day and uses it directly in the daylength and radiation calculations. When $$-\tan\delta\tan\phi$$ is outside the range from -1 to 1, the code sets $$h$$ to 0 (no sunrise) or 3.1416 (no sunset).

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L79-L87) is:

```fortran
sdlat = -wgn_pms(iwgn)%latsin * Tan(sd) / wgn_pms(iwgn)%latcos

if (sdlat > 1.) then    !! sdlat will be >= 1. if latitude exceeds +/- 66.5 deg in winter
  h = 0.
elseif (sdlat >= -1.) then
  h = Acos(sdlat)
else
  h = 3.1416         !! latitude exceeds +/- 66.5 deg in summer
endif
```

`latsin / latcos` is $$\tan\phi$$ and `sd` is $$\delta$$, so `sdlat` is $$-\tan\delta\tan\phi$$, and `h = Acos(sdlat)` is equation 1:1.1.4.

**Equation 1:1.1.6.** SWAT+ calculates daylength as $$7.6394h$$, where 7.6394 is the value of $$2/\omega$$. The polar values of $$h$$ give 0 or 24 hours.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L88) is:

```fortran
wst(iwst)%weat%daylength = 7.6394 * h
```

**Minimum daylength.** SWAT+ calculates this once for each weather generator station. The coefficient 0.4348 is the value of $$\tan(23.5\degree)$$, and using the absolute value of $$\tan\phi$$ covers both hemispheres. The result, `daylmn`, is used to decide [when plants enter](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/pl_dormant.f90#L29) and [leave](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/pl_dormant.f90#L79) dormancy.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L131-L133) is:

```fortran
x1 = .4348 * Abs(lattan)
if (x1 < 1.) x2 = Acos(x1)
wgn_pms(iwgn)%daylmn = 7.6394 * x2
```

| Term | Source-code value | Origin |
| --- | --- | --- |
| $$\phi$$, latitude | [`latsin`, `latcos`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L123-L125) | Calculated once from `latitude`, in `cli_initwgn` |
| $$\delta$$, solar declination | [`sd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) | Calculated each day in `cli_clgen` |
| $$\omega t$$, hour angle | [`hr_angle`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L109) | Calculated each time step in `cli_clgen` |
| $$\cos\theta_z$$ | [`cosrho(ii)`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L110) | Calculated each time step in `cli_clgen` |
| $$h$$, hour angle at sunrise and sunset | [`h`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L81-L87) | Calculated each day in `cli_clgen` |
| $$T_{DL}$$, daylength | [`daylength`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L88) | Calculated each day in `cli_clgen` |
| Minimum daylength | [`daylmn`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L133) | Calculated once for each station in `cli_initwgn` |
| $$\omega$$ | `0.2618`, included in `7.6394` | Fixed in the code |

### Changes from SWAT 2009

- Replaced the sunrise time and sunset time equations with one equation for the hour angle, $$h$$, which is what SWAT+ calculates. Equation 1:1.1.5 is no longer used, and equation 1:1.1.6 is written in terms of $$h$$.
- Latitude comes from the weather generator station, not the subbasin.
- Added the simulation time step to Table 1:1-1.
- Added how SWAT+ uses these equations, including that the per-step fractions are not used.
