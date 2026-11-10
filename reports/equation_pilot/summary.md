# Equation pilot: summary

Literature release literature-20261029-final; 100 papers (95 random, 5 seeded with known equations).

## Counts
- Pages read: 1522
- Pages the rules flagged as holding equations: 242 (16%)
- Rule misses: 3 of 40 randomly probed unflagged pages had a process equation
- Flagged pages read from the page image as well as the text: 242 (OCR failed: 0)
- Model replies that were not valid JSON: 0
- Equations found: 628 ({'process': 92, 'method': 133, 'empirical_fit': 91, 'definition': 207, 'statistic': 89, 'unit_conversion': 4, 'other': 12})
- Equations marked unreadable after OCR: 0
- Random papers with at least one non-statistic equation: 62 of 95
- Unique equations after merging duplicates: 595
- Labels: {'new': 211, 'in_code_not_docs': 3, 'check': 2, 'variant': 50, 'unclear': 4, 'have': 34, 'not_model_relevant': 93, 'empirical_fit': 34, 'method': 75, 'statistic': 85, 'unit_conversion': 4}

## Duplicate merging
- {"seconds": 25.5, "equations": 628, "exact_merges": 9, "candidate_pairs": 61, "auto_merged_pairs": 2, "pairs_judged": 55, "pairs_not_judged_over_cap": 0, "verdicts": {"same": 37, "different": 8, "variant": 10}, "judge_seconds": 22.3, "clusters": 595}

## Known-answer check (seeded papers)
- seed: MUSLE: work 8679 (2022) Quantifying the Impacts of Land Use and Cover Change (LUCC) and Climate Change on Discharg -> 2 equations, labels {'have': 2}
  - p4 watershed hydrologic cycle (water balance): `SW_t = SW_0 + \sum_{i=1}^t (R_i - Q_i - ET_i - P_i - QR_i)` -> have gb-eq-6a37888cc0a0
  - p4 sediment yield (MUSLE): `sed = 11.8 \cdot (Q_{surf} \cdot q_{peak} \cdot area_{hru})^{0.56} \cdot K_{USLE} \cdot C_{USLE} \cdot P_{USLE} \cdot LS` -> have gb-eq-772466543d4e
- seed: SCS curve number: work 13689 (2023) Integrated modeling of land degradation dynamics and insights on the possible future manag -> 3 equations, labels {'have': 3}
  - p5 accumulated runoff: `Q_{surf} = \frac{\left(R_{day} - 0.2S\right)^2}{\left(R_{day} + 0.8S\right)}` -> have 2:1.1.3
  - p5 retention parameter: `S = 25.4 \left(\frac{1000}{CN} - 10\right)` -> have 2:1.1.2
  - p5 sediment yield: `SY = 11.8 \times \left(Q_{surf} \times Q_{peak} \times area_{hru}\right)^{0.56} \times K \times C \times P \times LS \ti` -> have gb-eq-772466543d4e
- seed: Penman-Monteith: work 237 (1989) Operational Estimates of Reference Evapotranspiration -> 41 equations, labels {'variant': 17, 'have': 9, 'new': 12, 'statistic': 1, 'method': 1, 'check': 1}
  - p1 vapor flux density: `\lambda ET = \frac{\Delta(R_n - G) + \rho c_p (e_a - e_d)/r_a}{\Delta + \gamma (1 + r_c/r_a)}` -> variant [2:2.2.2]
  - p1 daily average reference ET: `\lambda ET = \frac{\Delta(R_n - G) + 86400 \rho c_p (e_a - e_d)/r_a}{\Delta + \gamma (1 + r_c/r_a)}` -> variant [2:2.2.1]
  - p2 aerodynamic resistance to heat transfer: `r_{a} = \frac{\left[ \ln\left(\frac{z_{m} - d}{z_{om}}\right) \right] \left[ \ln\left(\frac{z_{h} - d}{z_{oh}}\right) \r` -> have 2:2.2.3
  - p2 roughness length for momentum transfer: `z_{om} = 0.123h_{c}` -> have 2:2.2.4
  - p2 roughness length for vapor and heat transfer: `z_{oh} = 0.0123h_{c}` -> variant [2:2.2.6]
  - p2 zero plane displacement height: `d = 0.67h_{c}` -> have 2:2.2.7
  - p2 bulk stomatal resistance: `r_{c} = \frac{r_{1}}{0.5 \text{ LAI}}` -> have 2:2.2.8
  - p2 leaf area index for clipped grass: `\text{LAI} = 24h_{c}` -> variant [2:2.2.21]
  - p2 : `\text{LAI} = 5.5 + 1.5 \times \ln(h_{c})` -> variant [2:2.2.21]
  - p2 reference evapotranspiration: `\lambda \text{ET} = \frac{\Delta(R_{n} - G) + \gamma 6.43 f(u)(e_{a} - e_{d})}{\Delta + \gamma}` -> variant [2:2.2.2]
- seed: Hargreaves: work 14113 (2017) Comparison of potential evapotranspiration estimation methods in stream flow modeling usin -> 4 equations, labels {'statistic': 3, 'new': 1}
  - p5 coefficient of determination (R2): `R^2 = \left[ \frac{\sum_{i=1}^n (Q_i - \bar{Q})(\hat{Q}_i - \hat{\bar{Q}})}{\sqrt{\sum_{i=1}^n (Q_i - \bar{Q})^2} \sqrt{` -> statistic 
  - p5 Nash-Sutcliffe efficiency (NS): `E_{NS} = 1 - \frac{\sum_{i=1}^n (Q_i - \hat{Q}_i)^2}{\sum_{i=1}^n (Q_i - \bar{Q})^2}` -> statistic 
  - p5 percent bias (PBIAS): `PBIAS = \frac{\sum (Q_i - \hat{Q}_i)}{\sum (Q_i)} (100)` -> statistic 
  - p5 potential evapotranspiration (ET0): `ET_0 = 0.0023(T_m + 17.8)(\sqrt{T_{max}} - T_{min})R_a` -> new 
- seed: Manning: work 3598 (2015) PARAMETERIZATION GUIDELINES AND CONSIDERATIONS FOR HYDROLOGIC MODELS -> 6 equations, labels {'empirical_fit': 2, 'have': 3, 'new': 1}
  - p2 number of citations: `citations = 0.20e^{2.29x}` -> empirical_fit 
  - p2 number of articles: `articles = 0.28e^{2.09x}` -> empirical_fit 
  - p7 dry soil bulk density: `\rho_b = M_s V_t^{-1}` -> have 2:3.1.1
  - p7 porosity: `\phi = 1 - (V_s V_t^{-1})` -> have 7:4.2.3
  - p7 porosity: `\phi = 1 - (\rho_b \rho_s^{-1})` -> have 2:3.1.3
  - p8 unsaturated hydraulic conductivity (Gardner's equation): `K(\psi) = e^{-\alpha\psi}` -> new 

## Time per stage (seconds)

- sample: {'seconds': 13.3, 'papers': 100}
- pages: {'seconds': 4.2, 'pages': 1522}
- detect: {'seconds': 3.3, 'flagged': 242, 'probes': 40}
- extract: {'seconds': 1472.6, 'pages_sent': 282, 'chandra_ocr': 242, 'gemma_extract': 282}
- dedupe: {'seconds': 25.5, 'equations': 628, 'exact_merges': 9, 'candidate_pairs': 61, 'auto_merged_pairs': 2, 'pairs_judged': 55, 'pairs_not_judged_over_cap': 0, 'verdicts': {'same': 37, 'different': 8, 'variant': 10}, 'judge_seconds': 22.3, 'clusters': 595}
- compare: {'seconds': 3845.1, 'clusters': 595, 'labels': {'variant': 53, 'have': 30, 'new': 211, 'statistic': 85, 'method': 75, 'check': 3, 'not_model_relevant': 93, 'unit_conversion': 4, 'empirical_fit': 34, 'unclear': 4, 'in_code_not_docs': 3}, 'numeric_results': {'not_comparable': 444, 'identical': 28, 'proportional': 3, 'different': 38}, 'relabelled_by_numeric': {'have->variant': 3, 'have->check': 3, 'new->in_code_not_docs': 3, 'variant->have': 1}, 'numeric_seconds': 2601.7, 'code_checks': 150, 'references': 993}
- report: {'seconds': 1.0}

Model time per paper at this concurrency: 53 s. Straight-line scaling to 14,126 papers: 210 hours (pair judging grows faster than linearly with more equations, so treat this as a floor).

## Sample of equations labelled new (for spot checks)

- [2 paper(s)] crop evapotranspiration: `ET_c = K_c \times ET_0` (1144 p5: COMPARISON OF SDI, LEPA, AND SPRAY IRRIGATION PERFORMANCE FOR GRAIN SORGHUM)
- [2 paper(s)] normalized difference vegetation index (NDVI): `NDVI = (NIR - RED) / (NIR + RED)` (3326 p4: Traits of surface water pollution under climate and land use changes: A remote se)
- [1 paper(s)] wind function: `f(u) = (a_w + b_w u_2)` (237 p3: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] asymptotic value of a_w: `a_w = 0.4 + 1.4 \exp[-([J-173]/58)^2]` (237 p3: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] asymptotic value of b_w: `b_w = \{0.007 + 0.004 \exp[-([J-243]/80)^2]\} (86.4)` (237 p3: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] wind speed at 2 m height: `W_2 = W_{z_m} \frac{\ln\left(\frac{2 - d}{z_{\text{om}}}\right)}{\ln\left(\frac{z_m - d}{z_{\text{om}}}\right)}` (237 p3: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] regression equation for 1982 Kimberly Penman: `E_{t_{method}} = 1.05 E_{t_{LYS}}` (237 p6: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] regression equation for FAO-24 Corrected Penman: `E_{t_{method}} = 1.22 E_{t_{LYS}}` (237 p6: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] regression equation for Penman-Monteith: `E_{t_{method}} = 1.00 E_{t_{LYS}}` (237 p6: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] albedo: `\alpha = 0.29 + 0.06 \sin[(J + 96)/57.3]` (237 p11: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] empirical coefficient a_1: `a_1 = 0.26 + 0.1 e^{-[0.0154(J - 180)]^2}` (237 p11: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] average daily soil heat flux: `G = (T_a - T_p) c_s` (237 p11: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] virtual temperature: `T_v = \frac{T}{1 - 0.378 \frac{e_d}{P}}` (237 p12: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] atmospheric density: `\rho = \frac{1000 P}{T'_v R}` (237 p12: Operational Estimates of Reference Evapotranspiration)
- [1 paper(s)] capillary drive: `H_c = \frac{\int_0^{\tau_n} K(\tau) d\tau}{K_s}` (378 p2: CHARACTERISTICS OF MACROPORE TRANSPORT STUDIED WITH THE ARS ROOT ZONE WATER QUALIT)
