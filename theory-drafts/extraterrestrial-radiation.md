# 👽 1:1.2.1 Extraterrestrial Radiation

The radiant energy from the sun is practically the only source of energy that impacts climatic processes on earth. The solar constant, $$I_{SC}$$, is the rate of total solar energy at all wavelengths incident on a unit area exposed normally to rays of the sun at a distance of 1 AU from the sun. Quantifying this value has been the object of numerous studies through the years. Kopp and Lean (2011) report 1360.8 ± 0.5 W m⁻² for the 2008 solar minimum, lower than earlier values, and state that the difference is not a change in the sun's output. Prša et al. (2016) report a solar cycle 23 mean of 1361 ± 0.5 W m⁻², and IAU 2015 Resolution B3 adopts 1361 W m⁻² as a nominal value:

$$I_{SC} = 1361\ W\ m^{-2} = 4.900\ MJ\ m^{-2}\ h^{-1}$$

On any given day, the extraterrestrial irradiance (rate of energy) on a surface normal to the rays of the sun is $$I_{SC}E_0$$. To calculate the irradiance on a horizontal surface, $$I_0$$,

$$I_0 = I_{SC}E_0\cos\theta_z$$                                                                                                                       1:1.2.1

where $$E_0$$ is the eccentricity correction factor of the earth's orbit ([equation 1:1.1.1](../sun-earth-relationships/distance-between-earth-and-sun.md)), $$\cos\theta_z$$ is defined in [equation 1:1.1.3](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md), and $$I_0$$ has the same units as the solar constant, $$I_{SC}$$. Allen et al. (2006, Eq. 1) give the same relationship, with $$1/d^2$$, the inverse square of the relative earth-sun distance, in place of $$E_0$$.

The amount of energy falling on a horizontal surface during a day is given by

$$H_0 = \int_{-\omega_s/\omega}^{+\omega_s/\omega} I_0dt = 2 \int_0^{\omega_s/\omega} I_0dt$$                                                                                                                            1:1.2.2

where $$H_0$$ is the extraterrestrial daily irradiation $$(MJ m^{-2} d^{-1})$$ and $$t$$ is the solar hour ([equation 1:1.1.3](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)). Sunrise is at $$t=+\omega_s/\omega$$ and sunset at $$t=-\omega_s/\omega$$ ([equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)); because they occur at equal times before and after solar noon, the integral is twice the integral from solar noon to sunrise. Assuming that $$E_0$$ remains constant during the one day time step, converting the time $$dt$$ to the hour angle and solving the integral gives

$$H_0 = \frac{24}{\pi} I_{SC}E_0[\omega_s\sin\delta \sin\phi+\cos\delta\cos\phi\sin\omega_s] = 37.43E_0[\omega_s\sin\delta \sin\phi+\cos\delta\cos\phi\sin\omega_s]$$                                                                 1:1.2.3

where $$I_{SC}$$ is the solar constant (4.900 $$MJ m^{-2} h^{-1}$$), $$E_0$$ is the eccentricity correction factor of the earth's orbit, $$\omega_s$$ is the hour angle at sunrise and sunset, defined by [equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md), $$\delta$$ is the solar declination in radians, and $$\phi$$ is the geographic latitude in radians. The factor $$24/\pi$$ is $$2/\omega$$, where $$\omega$$ is the angular velocity of the earth's rotation ($$0.2618 rad  h^{-1}$$), and 37.43 is the product of the constants. Allen (1996, Eq. 18) gives the same daily total, written as a daily average rate in W m⁻² instead of a daily amount.

### Source Code Implementation

**Equation 1:1.2.1.** SWAT+ does not calculate $$I_0$$ as a separate value. It calculates $$E_0$$ each day as [`dd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L73) ([equation 1:1.1.1](../sun-earth-relationships/distance-between-earth-and-sun.md)).

**Equation 1:1.2.2.** This equation leads to equation 1:1.2.3. The code has no integration step; it uses the result.

**Equation 1:1.2.3.** SWAT+ does not calculate $$H_0$$ directly. Equation 1:1.2.3 and the maximum possible radiation, [equation 1:1.2.4](1-1.2.2-solar-radiation-under-cloudless-skies.md), differ only in their coefficient, so SWAT+ calculates $$H_0$$ by multiplying the maximum possible radiation, `solradmx`, by 37.59/30. SWAT+ uses an older value of the solar constant, 1367 W m⁻² (4.921 MJ m⁻² h⁻¹), so its coefficient is $$4.921 \times 24/\pi = 37.59$$ instead of 37.43, and its values of $$H_0$$ are about 0.4% higher than equation 1:1.2.3 gives. The solar constant is not stored separately.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L264) is:

```fortran
ramm = w%solradmx  * 37.59 / 30.
```

The result, `ramm`, is used only in the [Hargreaves potential evapotranspiration equation](../../../section-2-hydrology/chapter-2-2-evapotranspiration/2-2.2-potential-evapotranspiration/2-2.2.3-hargreaves-method.md).

| Term | Source-code value | Origin |
| --- | --- | --- |
| $$E_0$$ | [`dd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L73) | Calculated each day in `cli_clgen` ([equation 1:1.1.1](../sun-earth-relationships/distance-between-earth-and-sun.md)) |
| $$\delta$$, solar declination | [`sd`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L70) | Calculated each day in `cli_clgen` ([equation 1:1.1.2](../sun-earth-relationships/solar-declination.md)) |
| $$\phi$$, latitude | [`latsin`, `latcos`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_initwgn.f90#L123-L125) | Calculated once from `latitude`, in `cli_initwgn` |
| $$\sin\delta\sin\phi$$ and $$\cos\delta\cos\phi$$ | [`ys`, `yc`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L92-L93) | Calculated each day in `cli_clgen` |
| $$\omega_s$$, hour angle at sunrise and sunset | [`h`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/cli_clgen.f90#L81-L87) | Calculated each day in `cli_clgen` ([equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)) |
| $$H_0$$ | [`ramm`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L264) | Calculated from `solradmx` where the Hargreaves equation needs it |
| $$I_{SC}$$ and $$24/\pi$$ | Included in `37.59` (uses 1367 W m⁻²) | Fixed in the code |
| $$I_0$$ | None | Not calculated |

### Changes from SWAT 2009

- Replaced the solar constant adopted by the Commission for Instruments and Methods of Observation in 1981, 1367 W m⁻², with the current measured value, 1361 W m⁻². The coefficient in equation 1:1.2.3 (formerly 1:1.2.6) changes from 37.59 to 37.43. SWAT+ still uses 1367 W m⁻².
- Replaced the sunrise and sunset times with the hour angle at sunrise and sunset, $$\omega_s$$ ([equation 1:1.1.4](../sun-earth-relationships/solar-noon-sunrise-sunset-and-daylength.md)).
- Kept only the equations needed to explain the calculation, and renumbered them. Former equation 1:1.2.1 is merged into former 1:1.2.2, now 1:1.2.1; former 1:1.2.3 is now 1:1.2.2; former 1:1.2.4, the same integral written in hour angle, was removed; former 1:1.2.5 and 1:1.2.6 are combined as 1:1.2.3. The equations on the rest of Section 1:1.2 are renumbered to follow.
- Added published sources for equations 1:1.2.1 and 1:1.2.3.
- Added how SWAT+ calculates and uses $$H_0$$.
