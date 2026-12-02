---
icon: goal-net
---

# 1:1.2.5 Daily Net Radiation

Net radiation requires the determination of both incoming and reflected short-wave radiation and net long-wave or thermal radiation. Expressing net radiation in terms of the net short-wave and long-wave components gives:

$$H_{net} = (1-\alpha) H_{day} + H_b$$                                                                                                                              1:1.2.5

where $$H_{net}$$ is the net radiation ($$MJ m^{-2} d^{-1}$$), $$H_{day}$$ is the short-wave solar radiation reaching the ground ($$MJ m^{-2} d^{-1}$$), $$\alpha$$ is the short-wave reflectance or albedo, and $$H_b$$ is the net incoming long-wave radiation ($$MJ m^{-2} d^{-1}$$).

### 1:1.2.5.1 Net Short-Wave Radiation

Net short-wave radiation is defined as $$(1-\alpha) H_{day}$$. SWAT+ calculates a daily value for albedo as a function of the soil type, plant cover, and snow cover. When the snow water equivalent is greater than 0.5 mm,

$$\alpha=0.8$$                                                                                                                                                                   1:1.2.6

When the snow water equivalent is less than 0.5 mm and no plants are growing in the HRU,

$$\alpha=\alpha_{soil}$$                                                                                                                                                                1:1.2.7

where $$\alpha_{soil}$$ is the soil albedo. When plants are growing and the snow water equivalent is less than 0.5 mm,

$$\alpha=\alpha_{plant} (1-cov_{sol})+\alpha_{soil} cov_{sol}$$                                                                                                           1:1.2.8

where $$\alpha_{plant}$$ is the plant albedo (set at 0.23), and $$cov_{sol}$$ is the soil cover index. The soil cover index is calculated:

$$cov_{sol}=exp(-5.0\times10^{-5}\cdot CV)$$                                                                                                                 1:1.2.9

where $$CV$$ is the aboveground biomass and residue ($$kg ha^{-1}$$).

### 1:1.2.5.2 Net Long-Wave Radiation

Long-wave radiation is emitted from an object according to the radiation law, $$\varepsilon \sigma T_K^{4}$$, where $$\varepsilon$$ is the emissivity. Net long-wave radiation is calculated using a modified form of this law (Jensen et al., 1990):

$$H_b=f_{cld} (\varepsilon_a -\varepsilon_{vs}) \sigma T_K^{4}$$                                                                                                                                 1:1.2.10

where $$H_b$$ is the net long-wave radiation ($$MJ m^{-2} d^{-1}$$), $$f_{cld}$$ is a factor to adjust for cloud cover, $$\varepsilon_a$$ is the atmospheric emittance, $$\varepsilon_{vs}$$ is the vegetative or soil emittance, $$\sigma$$ is the Stefan-Boltzmann constant ($$4.899\times10^{-9} MJ m^{-2} K^{-4} d^{-1}$$), and $$T_K$$ is the mean air temperature in Kelvin (273.15 + $$\degree C$$). The Stefan-Boltzmann constant has the exact SI value $$5.670374419\times10^{-8} W m^{-2} K^{-4}$$ (NIST, 2024); multiplied by 86 400 seconds per day, this gives the value above.

Wright and Jensen (1972) developed the following expression for the cloud cover adjustment factor, $$f_{cld}$$:

$$f_{cld}=a \frac{H_{day}}{H_{MX}}+b$$                                                                                                                                                  1:1.2.11

where $$a$$ and $$b$$ are constants, $$H_{day}$$ is the solar radiation reaching the ground surface on a given day ($$MJ m^{-2}d^{-1}$$), and $$H_{MX}$$ is the maximum possible solar radiation to reach the ground surface on a given day ($$MJ m^{-2}d^{-1}$$) ([equation 1:1.2.4](1-1.2.2-solar-radiation-under-cloudless-skies.md)).

The two emittances in equation 1:1.2.10 may be combined into a single term, the net emittance $$\varepsilon'$$. The net emittance is calculated using an equation developed by Brunt (1932):

$$\varepsilon'=\varepsilon_a-\varepsilon_{vs}=-(a_1+b_1 \sqrt{e})$$                                                                                                                 1:1.2.12

where $$a_1$$ and $$b_1$$ are constants and $$e$$ is the vapor pressure on a given day ($$kPa$$). The calculation of $$e$$ is given in [Chapter 1:2](../../chapter-1-2-atmospheric-water/1-2.3-water-vapor.md).

SWAT+ uses the coefficient values proposed by Doorenbos and Pruitt (1977), $$a=0.9$$, $$b=0.1$$, $$a_1=0.34$$ and $$b_1=-0.139$$, which give:

$$H_b=-[0.9 \frac{H_{day}}{H_{MX}}+0.1] [0.34-0.139\sqrt{e}] \sigma T_K^4$$                                                                                     1:1.2.13

where the terms are as in equations 1:1.2.10–1:1.2.12. Allen et al. (1989, Eq. 22) give the same form of net long-wave radiation, with the cloud cover factor in the form of equation 1:1.2.11 and with the average of the fourth powers of the daily maximum and minimum temperatures in place of $$T_K^4$$.

Table 1:1-3: SWAT+ input variables used in net radiation calculations.

| Definition | Source Name | Input Name | Input File |
| --- | --- | --- | --- |
| $$\alpha_{soil}$$: Moist soil albedo. | alb | alb | [soils.sol](../../../../introduction-1/soils/soils.sol/alb.md) |
| Observed daily maximum temperature ($$\degree C$$). | ts | tmpmax | [*.tmp](../../../../introduction-1/climate/tmp.cli-and-temperature-data-files.md) |
| Observed daily minimum temperature ($$\degree C$$). | ts2 | tmpmin | [*.tmp](../../../../introduction-1/climate/tmp.cli-and-temperature-data-files.md) |
| Observed daily solar radiation ($$MJ m^{-2}d^{-1}$$). | ts | slr | [*.slr](../../../../introduction-1/climate/slr.cli-and-solar-radiation-data-files.md) |
| Observed daily relative humidity (fraction). | ts | hmd | [*.hmd](../../../../introduction-1/climate/hmd.cli-and-humidity-data-files.md) |

### Source Code Implementation

**Equation 1:1.2.5.** SWAT+ calculates net radiation each day for each HRU in `et_pot`, for the [Priestley-Taylor](../../../section-2-hydrology/chapter-2-2-evapotranspiration/2-2.2-potential-evapotranspiration/2-2.2.2-priestley-taylor-method.md) and [Penman-Monteith](../../../section-2-hydrology/chapter-2-2-evapotranspiration/2-2.2-potential-evapotranspiration/2-2.2.1-penman-monteith-method/README.md) methods ([pet](../../../../introduction-1/basin-1/codes.bsn/pet.md) in `codes.bsn`); the other methods do not use net radiation. For potential evapotranspiration, the net short-wave radiation uses a fixed albedo of 0.23, or 0.8 when the snow water equivalent is more than 0.5 mm, instead of the daily albedo from equations 1:1.2.6–1:1.2.9.

The [Fortran calculation of the net short-wave radiation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L121-L125) for the Priestley-Taylor method is:

```fortran
if (hru(j)%sno_mm <= .5) then
  ralb = w%solrad * (1.0 - 0.23)
else
  ralb = w%solrad * (1.0 - 0.8)
end if
```

and the [net radiation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L143) is:

```fortran
rn_pet = ralb + rout
```

The Penman-Monteith method [repeats the whole calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L154-L178), including the long-wave lines below. It also calculates a second net radiation, `rn`, with the daily albedo, and uses it for maximum plant transpiration. [`et_act`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_act.f90#L111-L119), which runs next, replaces maximum plant transpiration with a value calculated from leaf area index and potential evapotranspiration, so `rn` has no effect except on the rare days when canopy evaporation leaves between 0 and $$10^{-6}$$ mm of potential evapotranspiration.

**Equations 1:1.2.6–1:1.2.9.** SWAT+ calculates the daily albedo, `albday`, in `albedo`, which is [called each day for each HRU](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/hru_control.f90#L245). It treats plants as growing when the leaf area index is above zero, and adds 0.1 kg ha⁻¹ to $$CV$$. In practice, the daily albedo is used only for [soil temperature](../1-1.3-temperature/1-1.3.3-soil-temperature.md); potential evapotranspiration uses the fixed albedo described above.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/albedo.f90#L21-L34) is:

```fortran
cej = -5.e-5
cover = pl_mass(j)%ab_gr_com%m + pl_mass(j)%rsd_tot%m
eaj = Exp(cej * (cover + .1))   !! equation 2.2.16 in SWAT manual

if (hru(j)%sno_mm <= .5) then
  albday = soil(j)%ly(1)%alb
  if (pcom(j)%lai_sum > 0.) albday = .23 * (1. - eaj) + soil(j)%ly(1)%alb * eaj
else
  albday = 0.8
end if
```

**Equations 1:1.2.10–1:1.2.13.** SWAT+ calculates the net long-wave radiation with equation 1:1.2.13, using $$4.9\times10^{-9}$$ for $$\sigma$$, about 0.02% higher than the exact value. The vapor pressure, $$e$$, is the [saturation vapor pressure at the mean air temperature times the relative humidity](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L106-L107). When $$H_{MX}$$ is zero, as in polar night, the cloud cover factor is set to zero.

The [Fortran calculation](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L130-L140) for the Priestley-Taylor method is:

```fortran
rbo = -(0.34 - 0.139 * Sqrt(ed))
if (w%solradmx < 1.e-4) then
  rto = 0.
else
  rto = 0.9 * (w%solrad / w%solradmx) + 0.1
end if
rout = rbo * rto * 4.9e-9 * (tk**4)
```

LTE HRUs calculate Priestley-Taylor potential evapotranspiration from the net short-wave radiation only, with an albedo of 0.23 and no long-wave term ([`hru_lte_control`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/hru_lte_control.f90#L166-L174)).

| Term | Source-code value | Origin |
| --- | --- | --- |
| $$H_{net}$$ | [`rn_pet`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L143); [`rn`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L177) | Calculated each day for each HRU in `et_pot`; `rn_pet` uses the fixed albedo, and `rn`, Penman-Monteith only, uses the daily albedo |
| $$H_{day}$$ | `w%solrad` | Read or generated each day ([Section 1:1.2.3](1-1.2.3-daily-solar-radiation.md)) |
| $$\alpha$$ | [`albday`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/albedo.f90#L27-L33); `0.23` or `0.8` in `et_pot` | `albday` calculated each day in `albedo`; the fixed values are used for `rn_pet` |
| $$\alpha_{soil}$$ | `soil(j)%ly(1)%alb` | Input (Table 1:1-3), top soil layer |
| $$\alpha_{plant}$$ | `.23` | Fixed in the code |
| $$cov_{sol}$$ | [`eaj`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/albedo.f90#L23) | Calculated each day in `albedo` |
| $$CV$$ | [`cover`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/albedo.f90#L22) | Aboveground biomass plus residue |
| $$H_b$$ | [`rout`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L140) | Calculated each day for each HRU in `et_pot` |
| $$f_{cld}$$ | [`rto`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L133-L137) | Calculated each day for each HRU in `et_pot` |
| $$H_{MX}$$ | `w%solradmx` | Calculated each day in `cli_clgen` ([equation 1:1.2.4](1-1.2.2-solar-radiation-under-cloudless-skies.md)) |
| $$\varepsilon'$$ | [`rbo`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L130) | Calculated each day for each HRU in `et_pot` |
| $$e$$ | [`ed`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L107) | Calculated from mean air temperature and relative humidity |
| $$T_K$$ | [`tk`](https://github.com/swat-model/swatplus/blob/6f515368525e7d84089ae0f9d33f4c9115de5679/src/et_pot.f90#L93) | Mean air temperature plus 273.15 |
| $$\sigma$$ | `4.9e-9` | Fixed in the code |
| $$a$$, $$b$$, $$a_1$$, $$b_1$$ | `0.9`, `0.1`, `0.34`, `-0.139` | Fixed in the code |

### Changes from SWAT 2009

- Removed equation 1:1.2.11, the same balance as equation 1:1.2.12 written with flux directions; equation 1:1.2.17, the radiation law, which is now in the text; and equation 1:1.2.21, which combines equations 1:1.2.18–1:1.2.20. The remaining equations are renumbered 1:1.2.5–1:1.2.13.
- Wrote the cloud cover factor (equation 1:1.2.11, formerly 1:1.2.19) as $$aH_{day}/H_{MX}+b$$ instead of $$aH_{day}/H_{MX}-b$$, as in Allen et al. (1989, Eq. 22) and matching the signs of the coefficients; SWAT+ uses $$a=0.9$$ and $$b=0.1$$.
- Updated the Stefan-Boltzmann constant from $$4.903\times10^{-9}$$ to the exact SI value, $$4.899\times10^{-9} MJ m^{-2} K^{-4} d^{-1}$$ (NIST, 2024).
- Removed Table 1:1-3, the experimental coefficients for other regions. SWAT+ uses only the Doorenbos and Pruitt (1977) values, which are fixed in the code. The input table is now Table 1:1-3.
- Added relative humidity to the input table, because it is used to calculate the vapor pressure, and corrected the source names.
- Added how SWAT+ calculates net radiation, including that potential evapotranspiration uses a fixed albedo and that the daily albedo is used only for soil temperature.
