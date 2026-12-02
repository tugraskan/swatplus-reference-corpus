---
icon: sun-haze
---

# 1:1.2.2 Solar Radiation under Cloudless Skies

When solar radiation enters the earth's atmosphere, a portion of the energy is removed by scattering and absorption. The amount of energy lost is a function of the transmittance of the atmosphere, the composition and concentration of the constituents of air at the location, the path length the radiation travels through the air column, and the radiation wavelength.

Due to the complexity of the process and the detail of the information required to accurately predict the amount of radiant energy lost while passing through the atmosphere, SWAT+ makes a broad assumption that roughly 20% of the extraterrestrial radiation is lost while passing through the atmosphere under cloudless skies. Using this assumption, the maximum possible solar radiation,  $$H_{MX}$$, at a particular location on the earth's surface is calculated as:

$$H_{MX} = 0.8H_0 = 29.94E_0[\omega_s\sin\delta \sin\phi+\cos\delta\cos\phi\sin\omega_s]$$                                                                   1:1.2.4

where the maximum possible solar radiation, $$H_{MX}$$, is the amount of radiation reaching the earth's surface under a clear sky  ($$MJ m^{-2} d^{-1}$$), $$H_0$$ is the extraterrestrial daily irradiation, and the other terms are as in [equation 1:1.2.3](1-1.2.1-extraterrestrial-radiation.md). Allen (1996, Eq. 2) instead estimates clear-sky radiation as a fraction of extraterrestrial radiation that increases with elevation, $$z$$ (m): $$0.75 + 2\times10^{-5}z$$, which is 0.75 at sea level and 0.8 at an elevation of 2500 m.

### Source Code Implementation

**Equation 1:1.2.4.** SWAT+ calculates $$H_{MX}$$ in `cli_clgen`, which is [called each day for every weather station](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/climate_control.f90#L91-L93). SWAT+ uses an older value of the solar constant, 1367 W m⁻², so its coefficient is $$0.8 \times 37.59 = 30.07$$, rounded to 30, instead of 29.94, and its values of $$H_{MX}$$ are about 0.2% higher than equation 1:1.2.4 gives.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L94) is:

```fortran
ys = wgn_pms(iwgn)%latsin * Sin(sd)
yc = wgn_pms(iwgn)%latcos * Cos(sd)
wst(iwst)%weat%solradmx = 30. * dd * (h * ys + yc * Sin(h))
```

`dd` is $$E_0$$, `h` is $$\omega_s$$, and `ys` and `yc` are $$\sin\delta\sin\phi$$ and $$\cos\delta\cos\phi$$. The result, `solradmx`, is used to calculate $$H_0$$ for the Hargreaves equation ([equation 1:1.2.3](1-1.2.1-extraterrestrial-radiation.md)), in the daily solar radiation generator ([Section 1:1.2.3](1-1.2.3-daily-solar-radiation.md)), in the cloud cover factor of the net radiation ([Section 1:1.2.5](1-1.2.5-daily-net-radiation.md)) and stream temperature ([Section 1:1.3.4](../1-1.3-temperature/1-1.3.4-water-temperature.md)) calculations, and in the Hargreaves equation for LTE HRUs.

| Term | Source-code value | Origin |
| --- | --- | --- |
| $$E_0$$ | [`dd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L73) | Calculated each day in `cli_clgen` ([equation 1:1.1.1](../sun-earth-relationships/distance-between-earth-and-sun.md)) |
| $$\delta$$, solar declination | [`sd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) | Calculated each day in `cli_clgen` ([equation 1:1.1.2](../sun-earth-relationships/solar-declination.md)) |
| $$\phi$$, latitude | [`latsin`, `latcos`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L123-L125) | Calculated once from `latitude`, in `cli_initwgn` |
| $$\sin\delta\sin\phi$$ and $$\cos\delta\cos\phi$$ | [`ys`, `yc`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L93) | Calculated each day in `cli_clgen` |
| $$\omega_s$$, hour angle at sunrise and sunset | [`h`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L81-L87) | Calculated each day in `cli_clgen` ([equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)) |
| $$H_{MX}$$ | [`solradmx`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L94) | Calculated each day in `cli_clgen` |
| 0.8, $$I_{SC}$$ and $$24/\pi$$ | Included in `30.` (uses 1367 W m⁻²) | Fixed in the code |

### Changes from SWAT 2009

- Corrected "adsorption" to "absorption".
- Equation 1:1.2.7 is now 1:1.2.4, because equations in [Section 1:1.2.1](1-1.2.1-extraterrestrial-radiation.md) were combined.
- Wrote the equation as $$0.8H_0$$, and changed its coefficient from 30.0 to 29.94 to follow the current measured solar constant ([Section 1:1.2.1](1-1.2.1-extraterrestrial-radiation.md)). SWAT+ still uses 30.
- Replaced the hour angle at sunrise, $$\omega T_{SR}$$, with $$\omega_s$$ ([equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)).
- Added a published estimate of clear-sky radiation for comparison.
- Added how SWAT+ calculates and uses $$H_{MX}$$.
