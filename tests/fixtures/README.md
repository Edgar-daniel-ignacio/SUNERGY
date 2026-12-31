# Selected fixtures only

`legacy/capture_status.json` indexes the independent IV_R and Faiman/NOCT **point**
captures for offline replay. The thermal capture guide describes its original
scope. Its Sandia availability statement predates the [modern selectors 1–4](../../backend/src/sunergy/thermal.py).
That point reference still covers only Faiman and NOCT.

The [stage index](../../docs/mapas/ontologia.json) links the separate `meta.json`
files for the annual comparisons, S0 and S8 callbacks. The mapped TMY input and
the CEC extract have their own provenance. The existing CEC snapshot has
unconfirmed redistribution rights. Neither asset contains field validation results.

For point references, new captures require `CaptureManifest` from `sunergy.regression`, reviewed
source/input/output hashes, provenance, redistribution rights, and documented
per-quantity tolerances. Capture independently from the chosen legacy function;
never generate expected values using the new implementation.

Only intentionally reviewed files in this directory are candidates for tracking.
Do not place private uploads, credentials, original user measurements, full
catalogs, or generated runs here. Synthetic data in backend unit tests checks
comparison plumbing and is never scientific evidence. The original-source outputs
here are valid software reproduction references only for their declared boundaries;
see [reproduction](../../docs/reproduction.md) for replay, tolerances and gaps.
