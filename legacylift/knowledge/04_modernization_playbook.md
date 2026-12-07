# Playbook: Incremental Modernization of Legacy Banking Programs

> Playbook written for the LegacyLift project.

## 1. Inventory and triage
List every program with its size, complexity, dependencies and business owner. Score migration readiness:
small, well-tested programs with few dependencies go first. High-complexity programs with deep nesting and
many shared fields need more characterization tests before anyone touches them.

## 2. Capture behaviour before changing anything
The legacy program is the specification. Generate characterization tests (also called golden-master tests)
by running the existing program on many inputs and recording its outputs - including outputs that look wrong.
Measure branch coverage: untested branches are untested business rules.

## 3. Extract and document business rules
Turn conditions and calculations into plain-language rules with line references, reviewed by the business
owner. Undocumented rules are the main risk in any migration.

## 4. Translate, then verify by equivalence
Produce the modern code and run it against the same tests. Accept only byte-identical results. Every difference
is either a translation bug or a legacy defect; legacy defects are logged and fixed later as explicit,
approved changes, never silently during translation.

## 5. Strangler pattern rollout
Expose the migrated logic as a service (for example a FastAPI endpoint) behind the same interface. Run old and
new in parallel on production traffic (shadow mode) and compare outputs before switching traffic over,
one program or one product line at a time.

## 6. Known defect patterns to report, not silently fix
- silent high-order truncation when a result exceeds the field size
- loop counters whose PIC is too small (wrap-around, infinite loops)
- unsigned fields that silently drop negative signs
- validation that only checks some inputs
