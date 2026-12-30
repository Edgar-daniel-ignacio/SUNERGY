# SUNERGY project adapter

Use this optional reference for refactoring across SUNERGY boundaries.
[Project rules](../../../../AGENTS.md) and the [task catalogue](../../../../docs/README.md)
own the workflow and discovery routes. Keep the original Spanish identifiers when
tracing a change across implementations.

## Interpret the investigation

Resolve a stage or function in the [original index](../../../../docs/legacy/index.json).
Inspect the definition **and its callers** at the revision under review. Some
branches replace an argument or return a different shape for a second module.
A missing index entry alone cannot establish absence.

The [author's labels](../../../../docs/legacy/README.md#5-cuánto-se-puede-confiar-en-cada-frase)
need context. `medido` may refer to a static count and `verificado` to source
inspection. Check the tool, artifact and scope. `propuesta` describes a design
option and `indeterminable` leaves a question open. A chapter can mix observed
contracts with intended ones. Check the [coverage for that stage](../../../../docs/legacy_backend_coverage.md#capability-to-implementation-coverage)
before claiming a branch executes or still lacks a capture.

## Review a transformation

- **Capture.** Some helpers delete CSVs in the working directory or rewrite
  uploaded workbooks. Inspect imports and side effects before isolating a run.
  Check the actual environment, including PySAM for CEC fitting.
- **Refactor.** Identify the [producer and consumer](../../../../docs/architecture.md#current-owners).
  Check units, ordering, intermediate records and failure paths on both sides.
  Update the operation and its flow together when behavior changes.
- **Model changes.** Trace coefficient units, material, reference conditions,
  equations, grids, correction methods and RNG state through the applicable
  [assumptions](../../../../docs/assumptions.md). Keep the original and
  corrected versions distinguishable.
- **Compare.** Apply the [project comparator](../../../../docs/reproduction.md#comparison-policy).
  Portable helpers can check artifact integrity. Synthetic comparator data
  exercise the test harness. Running original code on synthetic inputs can
  establish bounded compatibility but cannot establish measurement accuracy.
