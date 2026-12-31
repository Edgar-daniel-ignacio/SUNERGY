---
title: Evidence provenance and limits
role: Source authority, availability and the scope of scientific and empirical claims
retrieve_when: Selecting evidence or making a scientific, empirical or provenance claim
read_scope: Relevant source record and its limitations; follow the named operation if needed
authority: Source assessment, not a model specification or approval
verify: Inspect original artifacts and exact source references; do not infer validity from prose or fit
---

# Evidence provenance and limits

The collaborator's [curated investigation](legacy/README.md) is the
primary map of legacy intent, functionality and dependencies. The [audit and coverage map](legacy_backend_coverage.md)
checks its consequential claims against source. [Assumptions](assumptions.md) owns
operation-level interpretation and scientific support; this file owns the strength
and availability of the evidence itself.

## What each source can establish

| Source | Establishes | Does not establish |
|---|---|---|
| Frozen legacy implementation and [hash inventory](evidence/legacy_inventory.json) | Exact preserved code and statically observable operations. | Author intent, successful execution of every branch, historical environment or scientific correctness. |
| Collaborator investigation and `index.json` | Original-author understanding, detailed locators, implicit contracts, observed design intent and proposals. The current audit validates the index and qualifies specific claims. | A source-review label does not mean the entire application ran; absent benchmark tools limit reproduction of reported duplication metrics. |
| [Supplied thesis-derived summary](evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md) and [copy provenance](evidence/provenance.json) | The report and methods as described by the supplied secondary account; unchanged bytes and attribution. | The original thesis, raw observations, an executable specification, or agreement with the current source where methods differ. |
| Independent legacy captures | Original-function results for named inputs, source/environment/solver identities and returned boundaries. See [reproduction](reproduction.md). | Full dashboard/annual reproduction, platform-invariant numbers, physical accuracy or empirical validation. |
| Primary formulations and technical documentation | Equation definitions, units, applicability and library semantics within their stated scope; linked in the relevant assumption entry. | Validation of SUNERGY's mixed coefficient/fit chains or campaign conclusions without the original data. |

Code, author intent, scientific formulation and measured observations answer
different questions. When they conflict, retain both accounts, identify the exact
branch/conditions and state what would resolve the difference. Do not choose an
accepted assumption by document age, majority agreement or a second call to the
same library.

## Supplied report and empirical envelope

The supplied summary attributes its source to Edgar Daniel Ignacio Domínguez
Zamora, *Simulación, Corrección y Validación de Curvas I–V de Módulos Fotovoltaicos*,
UNAM, 28 May 2025. Attribution is taken from that summary; the original report/PDF
is not present in this checkout. Preserve the supplied file's bytes; metadata and
routing live in its provenance record and [catalogue](README.md).

The summary describes 30 outdoor I–V curves from one previously used Solartec
250 W, 60-cell polycrystalline specimen. The collaborator reports inspecting a
30-curve workbook, IDs with gaps and varying irradiance/sensor temperatures.
Those original records are not supplied here. The accounts differ in duration
and the description of environmental homogeneity; neither can currently be
replayed or independently confirmed from original measurements.

The reported campaign concerns module I–V simulation/correction, not annual yield,
full PV systems or finance. Reported percentage errors, confidence labels and
manufacturer tolerances are not software-reproduction limits or general product
accuracy guarantees. Source-algorithm differences—including bootstrap sample rules
and effective correction temperature—must be resolved before attributing current
outputs to what the report evaluated. See EV-01 in [assumptions](assumptions.md).

## D-02 fit and source evidence

#to-review — The reference fit misses the supplied short-circuit current. The candidate datasheet also conflicts with all three preset temperature coefficients.

**Specimen.** The [supplied account](evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md#L367)
and [frozen S0 input](../tests/fixtures/legacy/s0/s0_placa_temixco.json)
agree on a 250 W, 60-cell polycrystalline module, Voc/Vmp 37.85/30.12 V and
Isc/Imp 8.65/8.30 A. A [Solartec S60PC-250 sheet, p. 2](https://www.construction21.org/data/sources/users/32918/ede-30-ficha-teicnica-paneles-fotovoltaicos.pdf#page=2)
on a third-party site matches those ratings. Its alpha, beta and gamma are
+0.062, −0.330 and −0.45 %/°C. The preset has +0.01, −0.31 and −0.50 %/°C.
The sheet would give 0.005363 A/°C. Obtain the specimen label, applicable
revision and original coefficient source before substituting any values.

**Fit.** At 1000 W/m² and 25 °C the [Windows IV_R capture](../tests/fixtures/legacy/iv_r/captured/outputs.json#L1-L50)
records 8.65 A supplied, 8.828371 A fitted photocurrent and 8.823865 A
terminal Isc. The last differs from the first by +0.173865 A (+2.01%) even
though Pmp is 249.996 W. The [alternate module](../tests/fixtures/legacy/iv_r/captured_alternate/outputs.json#L1-L50)
returns its specified 10.6 A to displayed precision. Compare each terminal
quantity with its own rating before judging a fit.

[pvlib 0.13.1](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/ivtools/sdm/cec.py#L76-L93)
calls PySAM `6parsolve`. [PySAM 7.1.0 uses SSC 303](https://nrel-pysam.readthedocs.io/en/v7.1.0/version_changes/7.1.0.html).
Its [retry loop](https://github.com/NatLabRockies/ssc/blob/2025.4.16.r1.ssc.303/shared/6par_solve.h#L518-L528)
can raise Isc by 1% up to five times and restore the input afterward.
`8.65 × 1.01 × 1.01 = 8.823865` is consistent with two retries. The capture
does not log the count. The [IV-05 comparison](assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
checks translation against the same library. It cannot validate the fit.

**Provenance of model D-02.** The [preset literals](../legacy/Input_File_DIV_Mac_Informe.py#L989-L991)
trace to `34f5aab`, the earliest local revision of the helper under `Edi_GIu/`.
The [panel defaults](../legacy/GIU_Final_Presetacion.py#L92-L102) and
[arguments discarded by the preset](../legacy/GIU_Final_Presetacion.py#L675-L679)
do not identify the specimen or the origin of the coefficients.
In the [hash-checked CEC extract](../tests/fixtures/legacy/cec/meta.json), none of
20,538 manufacturer/model entries matched the Solartec name as a whole word
or contained S60PC. None of 20,518 finite coefficient triples matched the
preset exactly. Twenty rows lacked a complete numeric triple.
[Two JA Solar entries](../tests/fixtures/legacy/cec/catalog.csv#L6470-L6471)
share all five ratings and 60 cells. These matches cannot identify the module.

**Controlled refit.** With pvlib 0.13.1 and PySAM 7.1.0 on Windows x64, the
[16 combinations](../plans/archive/010_alpha_sc.md#L103-L134) crossed monoSi
and polySi with the two values of each coefficient above. All returned
8.823865 A at STC to six decimals. Within each case, increasing the Isc input
by 1% once and then twice with absolute alpha fixed reproduced the same six
fit parameters exactly. The solver did not expose the internal retry count.

For polySi, the preset and candidate sheet both gave 249.996 W at STC.
At 980.7964 W/m² and 66.5619 °C they gave 194.7244 and 198.6242 W respectively.
The sheet's [first SSC equation](https://github.com/NatLabRockies/ssc/blob/2025.4.16.r1.ssc.303/shared/6par_solve.h#L89-L102)
had a reported residual of +0.173957 A at 8.65 A and magnitude below 10⁻¹² A
at 8.823865 A. This residual and the +0.173865 A terminal difference measure
different quantities.

#to-review — The candidate coefficients change hot-point power while the
terminal Isc mismatch persists. Neither set has specimen-specific validation.

#to-review — The [constrained STC experiment](assumptions.md#iv-06--constrained-stc-fit)
recovers 8.65 A, 37.85 V and 250 W by construction with the original preset.
It predicts 8.153395 A and 30.662074 V at maximum power, departing from
the supplied values by −0.146605 A and +0.542074 V. Holding the CEC ideality
voltage and shunt resistance fixed is a modeling choice. This experiment
neither identifies the panel nor establishes the solver's internal retries.
Recheck all five quantities against independent measurements before adoption.

<details>
<summary>Why an exact five-parameter De Soto fit also needs review</summary>

Treat the printed ratings as exact in [pvlib's five equations](https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/ivtools/sdm/desoto.py#L185-L215).
Take positive Io, Rsh and modified ideality factor a (V), and Rs ≥ 0.
At maximum power the internal voltage is below Voc, so Rs < (Voc−Vmp)/Imp.
From short circuit to maximum power the internal voltage therefore rises by
at least `d = Vmp − (Isc−Imp)(Voc−Vmp)/Imp = 29.7940 V`.
The MPP slope requires internal diode-plus-shunt conductance ≥ Imp/Vmp there.
Going back by x volts that conductance is at least its MPP value times
`exp(−x/a)` because shunt conductance is constant. Integration requires
`Isc−Imp ≥ (Imp/Vmp) a (1−exp(−d/a))`.

At T = 298.15 K and T₂ = T + 2 K, `Voc₂ = Voc + 2 beta`. Photocurrent
increases while open-circuit shunt current falls, so diode current must rise.
With `a₂ = a T₂/T` this requires `a > (Voc−Voc₂ T/T₂) / ln(Io₂/Io)`.
Using IV-02 bandgap defaults gives ln(Io₂/Io) ≈ 0.333991 and a > 1.45307 V.
The previous lower bound increases with a and already exceeds 0.4004 A,
whereas the supplied Isc−Imp is 0.35 A. This excludes an exact physical
solution under these assumptions. Rounded ratings, different coefficient
sources and CEC's fitting rules require separate assessment.

</details>

## Availability and unresolved evidence

Available: frozen source, the curated author investigation, the supplied secondary
summary, selected manual/synthetic-input original-source captures, and primary
references for specific formulations. Windows/Linux x86-64 same-platform I–V
comparisons exist; cross-platform numerical invariance and other environments are
not established. Current implementation/capture scope belongs in [coverage](legacy_backend_coverage.md).

The [Temixco input](../tests/fixtures/legacy/tmy/raw/meta.json) includes the
request and a timestamped CSV mapped by pvlib. The [CEC extract](../tests/fixtures/legacy/cec/meta.json)
contains 20,538 module records from one sheet. Redistribution rights remain unconfirmed.
The checkout lacks the raw HTTP response, original catalogue and measurement workbooks,
measurement permissions, uncertainty and module linkage, the original thesis or report,
and the historical runtime environment.

#to-review — The earlier availability statement omitted the mapped weather records
and catalogue extract. Neither supplies the missing originals or measurement evidence.

The retained platform-comparison report is a limited developer diagnostic. Its
selected MPP stationarity target is not a collaborator-approved accuracy standard
or a universal scientific acceptance gate. Keep its unmet observation visible;
use it only for that numerical investigation, not as a normal modeling input or
production prerequisite.
