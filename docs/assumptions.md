---
title: Modeling choices and transformation register
role: Operation-level meanings, conversions, assumptions, support and unresolved decisions
retrieve_when: Changing parameter interpretation, an equation, defaults, fitting or time and RNG semantics
read_scope: Named operation and its direct source and implementation dependencies
authority: Explicit compatibility decisions and pending scientific interpretation; not blanket model approval
verify: Check exact source branch, units, primary formulation and independent evidence for the proposed change
---

# Modeling choices and transformation register

Each operation records meaning/units, source behavior, modeling interpretation,
owner and verification limits. The [legacy audit](legacy_backend_coverage.md) owns
cross-chapter findings; [architecture](architecture.md) owns component/configuration
placement. The [evidence assessment](evidence.md) distinguishes author reports,
source execution, scientific formulations and observations. No entry is an accepted
scientific default merely because it is documented. Use the
[scientific index](mapas/ontologia.json) to find these IDs by stage and branch.

## IV-01 — Source coefficients and reference conditions

**Meaning and source.** Nameplate current/voltage are A/V; source alpha, beta and
deltha are labeled percent/°C. `IV_R:4268–4307` fits with
`alpha_fit = alpha_source/100*Isc`, `beta_fit = beta_source/100*Voc` and unconverted
power coefficient deltha. It then supplies the raw alpha number to De Soto,
which expects A/°C. These effective values must remain distinct. [Versioned CEC
fit documentation](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.ivtools.sdm.fit_cec_sam.html)
defines the absolute alpha/beta and percent gamma inputs.

**Choice, owner and coverage.** `model.fit_legacy_iv` preserves the fitting
conversion and `solve_legacy_iv` preserves raw-alpha translation under
`legacy-iv-r-v1`. The fetcher preserves source values instead of silently repairing
them. Off-reference captured conditions expose this inconsistency; reference-only
agreement cannot validate it. [IV-05](#iv-05--cec-translation-and-the-alpha-audit)
defines a separate candidate for review.

## IV-02 — CEC extraction followed by De Soto translation

**Behavior.** IV_R forces monoSi and 25 °C for fitting, then uses five of six fitted
parameters with De Soto, omitting CEC Adjust. This hybrid is neither a complete
CEC model nor proof of the report's described extraction procedure. Source
material/reference values remain supplied metadata, not effective fit choices.
[The point profile](../backend/src/sunergy/model.py) retains the supplied module,
cases, effective fit and translation inputs and all six fit results. The annual
and correction paths use different subsets of these parameters (AN-01, EV-01).

**Formulation and limits.** [De Soto documentation](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.pvsystem.calcparams_desoto.html)
defines a_ref=n*Ns*Vth_ref in V, IL/Io in A and resistances in ohms. It translates
`IL=G/Gref*(IL_ref+alpha*(Tc-Tref))`, a with absolute temperature, constant Rs and
inverse-irradiance Rsh. EgRef=1.121eV/dEgdT=-0.0002677K⁻¹ follow the fitted CEC
parameter convention; material-specific replacement is not automatically valid.
The [CEC translation](https://pvlib-python.readthedocs.io/en/v0.13.1/_modules/pvlib/pvsystem.html#calcparams_cec)
also applies Adjust. Do not reinterpret nNsVth as a dimensionless ideality factor.

The [Dobos extraction record](https://www.osti.gov/biblio/1043759) and [De Soto
publisher record](https://www.sciencedirect.com/science/article/abs/pii/S0038092X05002410)
support their stated methods, not SUNERGY's altered chain. Full original-paper
re-derivation and independent extraction verification remain open. Captured fit
and translation agreement establishes compatibility only.

## IV-03 — Solver, grid and comparison meaning

IV_R solves with Lambert W, evaluates 100 ordered voltages from 0 through calculated
Voc, and returns curve/MPP plot data plus five error metrics. The library supplies
seven single-diode metrics; the modern response retains all seven. The error table
uses `round(100*abs(simulated-benchmark)/simulated,2)`, with simulated values in the
denominator. Benchmark values are comparison inputs, not necessarily observations.
The unused inverse grid is retained in capture evidence but omitted from the modern
returned numerical boundary.

**S6 branches.** The [S6 fit](../backend/src/sunergy/iv.py#L216-L239) uses the
IV_R reference conditions. Its [translation](../backend/src/sunergy/iv.py#L338-L355)
passes raw alpha. The [PE comparison](../backend/src/sunergy/iv.py#L598-L662)
uses the S5 model values as benchmarks, so its percentage compares two
calculations. See [the PE capture](reproduction.md#stage-comparisons) for the
difference between the supplied and effective preset power coefficients.
[VE](../backend/src/sunergy/iv.py#L866-L960) takes a separate irradiance and
temperature grid and reports five De Soto parameters. Its power temperature
coefficient defaults to −0.36 %/°C and can differ by module. The primary
[uncorrected CI](../backend/src/sunergy/iv.py#L1195-L1287) summarizes the measured
curves and simulates a reference curve at the supplied conditions.
[CI2](../backend/src/sunergy/iv.py#L1356-L1458) adds the closest annual power
match per selected thermal model. Its error denominators are the measured
endpoint current and voltage and measured maximum-power-point values.

#to-review — B-09. The opt-in [numeric profile](../backend/src/sunergy/iv.py#L1433-L1458)
takes those denominators from the validated curve as float64 and rejects
overflow. Use `calculate_ci2_iv(..., error_profile="numeric-v2")` or
`calculate_ci_iv(..., ci2_error_profile="numeric-v2")` with a second module.
The default preserves the original failure on Python floats in object columns.

The [single-diode equation](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.pvsystem.singlediode.html)
gives residual `I-IL+Io*expm1((V+I*Rs)/a)+(V+I*Rs)/Rsh` in A. The [De Soto
erratum](https://www.sciencedirect.com/science/article/pii/S0038092X06001691)
gives the MPP condition `Imp+Vmp*dI/dV=0`. Direct arithmetic can check numerical
consistency; it does not validate coefficient extraction, temperature inputs or
agreement with measurements. Comparison limits belong to capture manifests, not
manufacturer tolerances or reported campaign errors.

## IV-04 — Numerical platform identity

#to-review — IV-04 changes the earlier treatment of the MPP target: it is a limited developer diagnostic, not an approved scientific accuracy criterion.

Original Windows/Linux captures have identical effective fit inputs but small
fit/MPP-coordinate differences. `replay.iv_capture_names` chooses fixed references
by captured OS/architecture, with no numerical fallback. Source/environment
identity and unchanged quantity limits establish selected same-platform
compatibility; they do not establish platform-invariant output.

The retained [platform diagnostic](evidence/iv_r_platform_comparison.json) records
source differences and an unmet selected MPP stationarity target. That target is
an agent-selected finite-case diagnostic, not a collaborator-approved scientific
accuracy standard or a production prerequisite. Its failed observation remains
visible; neither matching it nor passing characterization tests approves the
model. Detailed experiment/native-build history belongs in the task record, not
in standing model acceptance.

## IV-05 — CEC translation and the alpha audit

#to-review — D-02 introduces a separate Part II calculation. Review the coefficient source, fit residuals and choice of CEC before any change to V1.

**Trace.** The [input form](../legacy/Input_File_DIV_Mac_Informe.py#L54-L57)
labels the [preset](../legacy/Input_File_DIV_Mac_Informe.py#L982-L1015)
coefficients in %/°C. Both [IV_R](../legacy/Input_File_DIV_Mac_Informe.py#L4268-L4307)
and [IV_sim](../legacy/Input_File_DIV_Mac_Informe.py#L5771-L5800) convert alpha
for fitting. They diverge when translating the fit to operating conditions.
V1 preserves both paths per [D-02](legacy/10-decisiones-pendientes.md#L41-L54).

| Translation | Alpha passed to De Soto for the preset (A/°C) | Interpretation |
|---|---:|---|
| Point IV_R and S6 PE | 0.01 | Raw percentage number, 11.56 times the absolute coefficient |
| S7 IV_sim | 0.000865 | Correct absolute units, omits CEC Adjust |
| `cec-sam-v1` | ≈0.00071123 | CEC effective slope after one adjustment |

**Candidate.** [calculate_cec_iv_v1](../backend/src/sunergy/iv.py#L2069-L2122)
requires a 25 °C plate and assumes a 1000 W/m² rating. Supply an ordered sequence
of `VECondition` with effective irradiance G in W/m² and cell temperature Tc
in °C. Preserve the S0 values and use the plate technology (preset polySi).
The [shared conversion](../backend/src/sunergy/model.py#L64-L78) supplies
`alpha = Isc × alpha_pct / 100` = 8.65 × 0.01 / 100 = 0.000865 A/°C,
`beta = Voc × beta_pct / 100` = −0.117335 V/°C and `gamma = −0.50` %/°C.
Fit all six CEC parameters. Translate with
`IL = (G/1000) × [IL_ref + alpha × (1 − Adjust/100) × (Tc − 25)]`.
Use the remaining IV-02 equations and Lambert W. This follows
[pvlib 0.13.1](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/pvsystem.py#L1839-L1845)
with Adjust ≈17.7766% here. Keep the actual inputs, fit, curves and signed
STC residuals for Isc, Voc, Imp, Vmp and Pmp. See [fit evidence](evidence.md#d-02-fit-and-source-evidence).

**Controlled comparison.** Hold the V1 monoSi fit and 25 °C reference fixed.
Then `IL_PE − IL_IV_sim = (G/1000) × (0.01 − 0.000865) × (Tc − 25)` A.
The table shows Pmp (W), rounded for display. The last column isolates Adjust.

| G (W/m²) | Tc (°C) | S6 PE | S7 IV_sim | CEC, same fit |
|---:|---:|---:|---:|---:|
| 211.5302 | 19.2737 | 54.2440 | 54.5783 | 54.5839 |
| 1000 | 25 | 249.9960 | 249.9960 | 249.9960 |
| 980.7964 | 66.5619 | 202.7802 | 194.8583 | 194.7244 |

The hot row gives +0.37238 A in IL and +7.9219 W in PE relative to IV_sim.
At 25 °C the slope cancels. From the root, reproduce all five
[S5 rows](../tests/fixtures/legacy/s5/resume_IV.csv), including the repeated
pair, plus synthetic STC and the separate polySi fit with the [audit test](../backend/tests/test_cec_iv.py).

```sh
uv run --locked --offline python -m pytest -q -s backend/tests/test_cec_iv.py
```

These are matched simulations before M2/M2N. S4 and the S7 temperature
inference consume only `nNsVth` from the relevant translation (AN-01, EV-01).
Changing only its alpha leaves that output unchanged. The watt difference
does not measure annual energy error or accuracy against the specimen.

## IV-06 — Constrained STC fit

#to-review — [stc-endpoints-v1](../backend/src/sunergy/stc.py) is a Part II
sensitivity study. It enforces terminal Isc, Voc and rated Pmp and leaves
Imp and Vmp free. It is restricted to 1000 W/m² and 25 °C.

Keep the unconstrained CEC result, modified ideality voltage `a` and shunt
resistance `Rsh` from IV-05. For trial series resistance `Rs` in Ω, subtract
the two endpoint equations in IV-03. With `d = Voc − Isc × Rs`, compute
`A = (Isc − d/Rsh) / (1 − exp(−d/a))`, `Io = A × exp(−Voc/a)` and
`IL = Voc/Rsh + A × (1 − exp(−Voc/a))` in A. Solve for peak power equal
to the plate rating using Brent's method on `0 ≤ Rs ≤ Voc²/(4 Pmp)`.
The upper bound follows from `V + I × Rs < Voc` at positive current.
The routine rejects infeasible fits. The [tests](../backend/tests/test_stc.py)
substitute all 100 points in the implicit equation and check the MPP slope.

```python
from sunergy.plate import build_preset_plate
from sunergy.stc import fit_stc_v1

result = fit_stc_v1(build_preset_plate())
print(result.baseline.stc_residuals, result.stc_residuals)
```

Compare the [five signed residuals](evidence.md#d-02-fit-and-source-evidence).
These parameters have no verified temperature dependence or annual application.

## IN-01 — Preset and manual module identity

`Placa_Prueba:982–1015` returns fixed 250 W/polySi/60-cell/25 °C data regardless of
arguments. A declared preset is valid functionality. Silently discarding INSERT
manual values is a separate defect. `Placa_D1/D2` retain supplied values.
[Modern S0](../backend/src/sunergy/plate.py#L300-L377) separates the preset from
manual entry. The [B-06 regression](../backend/tests/parity/test_insert_b06_parity.py)
checks this deliberate correction. The standalone IV_R request takes an explicit
module and bypasses these selectors.

## IN-02 — Catalogue NOCT versus fit reference temperature

#to-review — IN-02 adds a consequential interpretation conflict: catalogue NOCT becomes the annual electrical fit reference temperature.

Dashboard `render_content:969–1080` places `Average NOCT` in record slot 9;
`Placa_D1/D2:1017–1057` call it `temp_ref`; annual `PE:1390` passes it to CEC fitting.
Detailed IV_R instead forces 25 °C. Source field identity, nominal operating thermal
temperature and electrical fit reference temperature are distinct meanings.

[S0 reads the catalogue CSV](../backend/src/sunergy/plate.py#L463-L504) and
[maps Average NOCT to `temp_ref_c`](../backend/src/sunergy/plate.py#L378-L416)
separately from `noct_c`. The [annual fit](../backend/src/sunergy/electrical.py#L593-L610)
uses that reference. The [snapshot metadata](../tests/fixtures/legacy/cec/meta.json)
identifies the extracted sheet and source hash. The original workbook is outside
the repository and redistribution rights remain unconfirmed. Changing the fit
reference would require separate review and comparison.

The [45 °C S7 test](../backend/tests/test_iv_chain.py#L331-L388) also shows
that IV_sim fits at the plate value and translates at pvlib's default 25 °C.
The effective assumptions report both temperatures. IV-05 rejects other
references pending a separate source for the electrical rating.

## TH-01 — Sandia temperature and selector domain

#to-review — TH-01 narrows the earlier selector-failure claim to distinguish exposed UI values from direct helper inputs.

`Temperature_sandia:785–800` computes module `Tm=E*exp(a+b*wind)+Ta`, then cell
`Tc=Tm+E/1000*deltaT`, only for four accepted frame lengths. The a/b arrays contain
six entries but deltaT four. `Sandia_options:762–783` exposes selectors 1–4; direct
helper or externally supplied 5/6 need separate failure characterization. Missing
POA can fail before any temperature result.

[Sandia SAND2004-3535](https://www.osti.gov/servlets/purl/919131), pp. 17–19,
Eqs. 11–12/Table 1, supports the formulation and mounting/wind-height dependence.
Its additional deltaT values are evidence for a proposed correction, not permission
to change compatibility. The [modern implementation](../backend/src/sunergy/thermal.py#L232-L246)
uses the selected mounting parameters for module temperature and then derives
cell temperature. [Executable tests](../backend/tests/test_thermal_models_executable.py#L162-L260)
exercise selectors 1–4 and the annual input. Modern S3 validates the time index
and columns without the old four-length gate. Annual Sandia parity remains open.

## TH-02 — Faiman and simplified NOCT

The supported `thermal.calculate_thermal` point profiles retain Faiman
`T=Ta+E/(U0+U1*wind)` and legacy NOCT `T=Ta+((TNMOT-20)/800)*E`.
E is incident POA W/m², temperatures are °C and wind m/s. U0 is W/(m²K), U1 is
W/(m²K(m/s)); NOCT ignores wind. Explicit parameter inputs are not calibrated or
universal defaults. [Faiman documentation](https://pvlib-python.readthedocs.io/en/v0.13.1/reference/generated/pvlib.temperature.faiman.html)
requires wind at the coefficient-estimation height.

`thermal_contracts.py` requires ordered unique records, finite nonnegative E/wind,
physical ambient temperatures, positive explicit U0/U1 or TNMOT>20°C. These are
supported-boundary restrictions, not proof that zero U1 or every excluded value is
unphysical. The original Faiman/NOCT helpers mutate frames, return None and repeat
four times without Sandia's length predicate; modern results are immutable.
[Captures](../tests/fixtures/legacy/thermal/README.md) preserve those differences.

The four parameter cases and five synthetic points establish numerical point
coverage. The [annual Faiman comparison](../backend/tests/parity/test_faiman_g_parity.py)
separately covers the Temixco preset. Annual NOCT parity, measured temperature
agreement and site-specific coefficient suitability remain open.

## AN-01 — Annual electrical parameters and missing records

`PE:1488–1510` computes Pmax=Vmax*Imax; current already contains G/1000.
G/1000 and division by 1000/G are algebraically equal where defined, but that does
not prove equivalence of full annual branches. PE stores nNsVth[V] in AF, then
forms AF*k*Tk/q[V²] before a dimensionless logarithmic factor; it also uses a
power-coefficient field in Vmp and replaces selected nonfinite values with zero.
These require branch-specific capture and reviewed interpretation.

The [S4 kernel](../backend/src/sunergy/electrical.py#L630-L696) passes raw alpha
into De Soto but consumes only the fifth output, `nNsVth`. It computes current
separately with alpha divided by 100. `Gamma_*` is the derived V² term above,
distinct from the nameplate power coefficient in %/°C. The annual equations
use `Poa_global` directly as effective irradiance. See IN-02 for the fit reference
and WX-01 for time coverage.

**S5 selection.** By default [the summary](../backend/src/sunergy/summary.py#L332-L364)
excludes rows containing any zero or missing value after month selection. S4
retains the full series. The [curve selector](../backend/src/sunergy/summary.py#L523-L560)
uses maxima, including maximum operating voltage for the case labelled
`Temperatura Minima`. See [B-04 and B-05](implicaciones.md#L87-L102) for the
inherited voltage and label defects. Reproducing labels leaves their physical
interpretation unresolved.

#to-review — B-05. The optional [curve_conditions_frame_v2](../backend/src/sunergy/summary.py#L682-L693)
labels maximum operating voltage directly. It preserves the selected rows,
values and order across [all seven combinations](../backend/tests/test_versioned_corrections.py).
Use `summary.primary.curve_conditions_frame_v2` as PE input for this comparison.
The default `resume` and Dash labels remain unchanged.

## WX-01 — Weather, time and POA lineage

#to-review — WX-01 corrects acquisition versus downstream filtering, last-response metadata, and which geometry calculations actually feed POA.

`Clima:64–183` returns SmartNDH with source-length buckets and the last fetched
frame/metadata. TMY forces 60-minute requests; specific-year calls can request
multiple intervals. Downstream POA/Sandia/writers impose their own length gates.

#to-review — The modern SY request includes leap days, unlike the original request. This changes the records entering annual calculations.

[Modern NSRDB acquisition](../backend/src/sunergy/nsrdb.py#L346-L459) requests
TMY at 60 minutes or specific years (SY) at 60 or 30 minutes. It concatenates
the SY frames and returns sanitized metadata from the last response only.
[Weather validation](../backend/src/sunergy/weather.py#L468-L493) preserves each
TMY month's source year and requires continuous SY steps. Uploaded SY data
can also use 15 or 5 minutes. The [frozen TMY](../tests/fixtures/legacy/tmy/raw/meta.json)
contains mapped rows in local standard time. It does not supply per-year SY
provenance.

`Solar_pos:36–112` computes manual Day/EoT terms, but those values are unused or
overwritten in the returned POA chain. Actual solar zenith/azimuth and airmass
come from pvlib position, with default tilt=latitude/azimuth=180. Unused earlier
calculations can still require fields or fail. `Solar_pos_e` requires explicit
numeric orientation. [Modern S2](../backend/src/sunergy/poa.py#L62-L82) selects
automatic orientation when both angles are omitted and rejects a single
missing angle. The observed default for Temixco does not establish suitability
for other sites. Review time zones, daylight saving, index alignment and wind
height against the source observations.

## EV-01 — Measurements, correction and statistical synthesis

**Source identity.** A [local check](implicaciones.md#L13) opened the private
workbook but could not verify the module. The repository contains no original
measurement workbook or confirmed link to the module and sensors. The legacy
upload associates sheets with Info rows by position and rewrites the workbook
through pandas. The modern reader preserves the original bytes. See C-05 and
[evidence](evidence.md).

The [modern reader](../backend/src/sunergy/measurements.py#L478-L505) looks up
the Info sheet by name and resolves each curve by ID, an IV-prefixed numeric ID
or the numbered row fallback. With identity checks enabled, [R-04](../backend/src/sunergy/measurements.py#L783-L906)
checks median ratios for Voc, irradiance-scaled Isc and irradiance-scaled Pmp.
Explicit identities must match. For missing identifiers, strict mode rejects
the book. In permissive mode, explicit user confirmation can produce
`user_confirmed_unverified`. A disabled check or user confirmation cannot
establish module identity.

#to-review — Effective-temperature correction: sensor mean and reported metadata differ from the Voc-derived Tmod used in correction/simulation.

**Effective temperature.** `IV_CI_cor:5947–6015` reads Voc/Irrad1/Temp1/Temp2.
It first translates De Soto at sensor mean `(T1+T2)/2`, then forms
`delta_source=nNsVth*k*(Tmean+273.15)/q` and overwrites Tmod using Voc, beta and
log(irradiance ratio). Corrections and IV_sim consume that inferred Tmod, while
reported temperature metadata retain the sensor mean. The delta expression has
the same dimensional concern as AN-01. Preserve sensor, inferred and reported
values separately; no validated temperature correction is established.

#to-review — The method/origin and fitting paragraphs correct the earlier function mapping and distinguish measured inputs, simulated references and their fit objectives.

**Method and origin.** Both `correction_IV:7304–7534` and
`correction_IV_s:7609…` dispatch M2/M2N. The latter handles simulated curve columns,
not the normalized method alone. Measured M2N uses Temperature_coeffs, a 400–1100
fit grid and optimized/clamped k; simulated M2N omits that coefficient call, uses
a 200–1100 grid and ri_2/100. Both use a squared logarithmic irradiance term in fG.
These method/origin/fit axes cannot be merged by suffix or formula similarity.
No IEC 60891 conformity follows without exact edition/formulation/conditions.

**Fitting and evaluation.** Temperature_coeffs derives coefficients from simulated
curves. find_k_sweep fits k using measured voltage/current corrected against a
simulated STC power curve: it minimizes the standard deviation of absolute
pointwise power differences, then clamps k. This mixed fit is not held-out
measurement validation. Keep the uncalibrated result, fit inputs/objective/bounds,
parameter identities and independent evaluation status.
The `Promedio` choice aggregates result tables, not sensor-temperature selection.
The [modern S7 chain](../backend/src/sunergy/iv.py#L1980-L2066) pairs each
measured curve with a simulation at the inferred Tmod. [Temperature inference](../backend/src/sunergy/iv.py#L1753-L1801)
fits at 25 °C and passes raw alpha. [IV_sim](../backend/src/sunergy/iv.py#L1857-L1909)
fits at the plate reference temperature, converts alpha to A/°C for translation
and matches the measured point count. The [correction](../backend/src/sunergy/correction.py#L2516-L2588)
keeps measured and simulated origins separate. Held-out evaluation and
calibration against the original workbook remain open.

#to-review — S7 now records the effective alpha unit. Two other S7 operations need separate decisions on the reference condition.

For IV_sim, [effective assumptions](../backend/src/sunergy/iv.py#L394-L422)
now report `desoto_alpha_sc_a_per_c`. The key `desoto_alpha_sc_legacy_raw`
is reserved for calls that pass the unconverted number. Both paths identify
the translation temperature reference separately from the fit reference.

The [optional reference](../backend/src/sunergy/correction.py#L1262-L1288)
uses raw alpha, which affects the curve away from 25 °C. Dash now labels it
with the supplied conditions. In [measured M2N](../backend/src/sunergy/correction.py#L1168-L1189),
[Temperature_coeffs](../backend/src/sunergy/correction.py#L964-L975) divides the
Isc slope by the last simulated Isc at 70 °C. Confirm the intended denominator
before interpreting this as a nameplate coefficient.

#to-review — Statistical identity changes: current sampling differs from the report, and the returned power/spread estimators and fixed n/df need separate review.

**Bootstrap and reported method.** Legacy Bootstrap/Bootstrap2 truncate to minimum
length and draw separately for voltage/current/power using global NumPy randomness
(3,000 samples × 12). The supplied summary §4.10 reports 4,000 × 15 and 255 positions.
The returned P3 is meanV × meanI. Vstd/Istd/Pstd are 5%-trimmed means of
within-resample sample standard deviations (ddof=1), not standard deviations of
resampled means. `Comprobacion` uses those spreads with fixed n=30 / df=29 and a
95% t label. Historical algorithm linkage and statistical applicability remain
unresolved; a label is not validation of confidence coverage. Capture exact
order/lengths/RNG state and estimator before changing alignment, seed or sample
rules.

[Modern bootstrap](../backend/src/sunergy/correction.py#L1955-L2006) uses a local
MT19937 generator with default seed 0. An explicit state takes precedence.
With `seed=None` and no state it copies the global state. In
[`Simu_Med`](../backend/src/sunergy/correction.py#L2416-L2439), the simulated
branch continues from the measured branch's ending state unless explicitly
overridden. The [continuation test](../backend/tests/test_bootstrap.py#L469-L549)
compares synthetic curves with the legacy functions. The historical workbook's
random state remains unknown.
