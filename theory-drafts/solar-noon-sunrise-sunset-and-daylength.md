# 🌄 1:1.1.3 Solar Noon, Sunrise, Sunset, and Daylength

The angle between the line from an observer on the earth to the sun and a vertical line extending upward from the observer is called the zenith angle, $$\theta_z$$ (Figure 1:1-1a). Solar noon occurs when this angle is at its minimum value for the day.

<figure><img src="../../../../.gitbook/assets/Figure_1-1-1.svg" alt="Diagram of the zenith angle, and of the hour angle at sunrise and sunset seen from above the North Pole"><figcaption><p>Figure 1:1-1: (a) Zenith angle, <span class="math">\theta_z</span>. (b) Hour angle at sunrise and sunset, <span class="math">\omega_s</span>, seen from above the North Pole.</p></figcaption></figure>

For a given geographical position, the relationship between the sun and a horizontal surface on the earth's surface is:

$$\cos\theta_z = \sin\delta\sin\phi + \cos\delta \cos\phi\cos\omega t$$                                                                                                       1:1.1.3

where $$\delta$$ is the solar declination in radians, $$\phi$$ is the geographic latitude in radians, $$\omega$$ is the angular velocity of the earth's rotation (0.2618 rad $$h^{-1}$$ or 15˚ $$h^{-1}$$), and t is the solar hour. $$t$$ equals zero at solar noon, is a positive value in the morning, and is a negative value in the evening. The combined term $$\omega t$$ is referred to as the hour angle. The same relationship appears in Allen et al. (2006, Eq. 4), whose hour angle is negative in the morning.

Sunrise and sunset occur at equal times before and after solar noon, when the sun is on the horizon ($$\theta_z=90\degree$$, so $$\cos\theta_z=0$$). Setting $$\cos\theta_z$$ to zero in equation 1:1.1.3 and solving gives the hour angle at sunrise and sunset, $$\omega_s$$ (Figure 1:1-1b):

$$\omega_s = \cos^{-1}[-\tan\delta \tan\phi]$$                                                                                                                1:1.1.4

The hour angle is $$+\omega_s$$ at sunrise and $$-\omega_s$$ at sunset. Allen et al. (2006, Eq. 8) and Allen (1996, Eq. 19a) give the same angle, which they call the sunset hour angle.

Total daylength, $$T_{DL}$$ is calculated:

$$T_{DL} = 2\omega_s/\omega$$                                                                                                              1:1.1.5

At latitudes above $$66.5\degree$$ or below $$-66.5\degree$$, the absolute value of \[ $$-\tan\delta \tan\phi$$ ] can exceed 1 and equations 1:1.1.4 and 1:1.1.5 cannot be used. When this happens, there is either no sunrise (winter) or no sunset (summer) and $$T_{DL}$$ must be assigned a value of 0 or 24 hours, respectively.

To determine the minimum daylength that will occur during the year, equation 1:1.1.5 is solved with the solar declination set to $$-23.5\degree$$ (-0.4102 radians) for the northern hemisphere or $$+23.5\degree$$ (0.4102 radians) for the southern hemisphere.

The SWAT+ input variables used in the calculations reviewed in Section 1:1.1 are given in Table 1:1-1.

Table 1:1-1: SWAT+ input variables that are used in earth-sun relationship calculations.

| Definition | Source Name | Input Name | Input File |
| --- | --- | --- | --- |
| Latitude of the weather generator station (degrees). | lat | latitude | [weather-wgn.cli](../../../../introduction-1/climate/weather-wgn.cli/) |
| Time step of the simulation. | step | step | [time.sim](../../../../introduction-1/simulation-settings/time.sim/step.md) |

### Source Code Implementation

SWAT+ evaluates these relationships in `cli_clgen`, which is [called each day for every weather station](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/climate_control.f90#L91-L93). Latitude is converted to `latsin` and `latcos` [once](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L123-L125), when the weather generator data are read.

**Equation 1:1.1.3.** SWAT+ does not use this equation on its own. It uses two forms derived from it. Set to zero, it gives the hour angle at sunrise and sunset, equation 1:1.1.4, below. Added up from sunrise to sunset, it gives the maximum possible solar radiation in [Section 1:1.2](../solar-radiation/1-1.2.2-solar-radiation-under-cloudless-skies.md); for that, the code calculates the equation's two terms each day as [`ys` and `yc`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L93). The routine also evaluates the full equation [once per time step](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L104-L118), using the number of steps per day set by `step` in `time.sim`, to form `frad`, but no other routine reads `frad`, so that calculation does not affect results.

**Equation 1:1.1.4.** SWAT+ calculates $$\omega_s$$ each day as `h` and uses it directly in the daylength and radiation calculations. When $$-\tan\delta\tan\phi$$ is outside the range from -1 to 1, the code sets `h` to 0 (no sunrise) or 3.1416 (no sunset).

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

`latsin / latcos` is $$\tan\phi$$ and `sd` is $$\delta$$, so `sdlat` is $$-\tan\delta\tan\phi$$, and `h = Acos(sdlat)` is equation 1:1.1.4, with `h` as $$\omega_s$$.

**Equation 1:1.1.5.** SWAT+ calculates daylength as `7.6394 * h`, where 7.6394 is the value of $$2/\omega$$. The polar values of `h` give 0 or 24 hours. Daylength is used only in the plant dormancy test, where it is compared with the minimum daylength below.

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
| $$\sin\delta\sin\phi$$ and $$\cos\delta\cos\phi$$ | [`ys`, `yc`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L93) | Calculated each day in `cli_clgen`, for the radiation equations in [Section 1:1.2](../solar-radiation/1-1.2.2-solar-radiation-under-cloudless-skies.md) |
| $$\omega t$$, hour angle | [`hr_angle`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L109) | Calculated each time step in `cli_clgen`; the number of steps comes from `step` |
| $$\cos\theta_z$$ | [`cosrho(ii)`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L110) | Calculated each time step in `cli_clgen` |
| $$\omega_s$$, hour angle at sunrise and sunset | [`h`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L81-L87) | Calculated each day in `cli_clgen` |
| $$T_{DL}$$, daylength | [`daylength`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L88) | Calculated each day in `cli_clgen` |
| Minimum daylength | [`daylmn`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L133) | Calculated once for each station in `cli_initwgn` |
| $$\omega$$ | `0.2618`, included in `7.6394` | Fixed in the code |

### Changes from SWAT 2009

- Replaced the sunrise time and sunset time equations with one equation for the hour angle at sunrise and sunset, $$\omega_s$$, which is what SWAT+ calculates. The sunset time equation (1:1.1.5) was removed, and the daylength equation, formerly 1:1.1.6, is now 1:1.1.5 and is written in terms of $$\omega_s$$.
- Latitude comes from the weather generator station, not the subbasin.
- Added the simulation time step to Table 1:1-1.
- Redrew Figure 1:1-1 and added a second panel showing the hour angle at sunrise and sunset.
- Added published sources for equations 1:1.1.3 and 1:1.1.4.
- Added how SWAT+ uses these equations, including that its per-step calculation of equation 1:1.1.3 does not affect results.
