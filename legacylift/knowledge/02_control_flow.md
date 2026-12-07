# Guide: Mapping COBOL Control Flow to Python

> Migration guide written for the LegacyLift project.

## Paragraphs become functions
Each paragraph (a name in Area A followed by a period) maps to a function or method. Keep the paragraph name in
the docstring so auditors can trace modern code back to the original.

## Fall-through
When a COBOL program is not inside a PERFORM, execution falls from the end of one paragraph into the next one.
Most well-structured programs end the main paragraph with `STOP RUN`, so fall-through never happens. A faithful
translation still runs the paragraphs in order inside `run()` and stops when `STOP RUN` is reached.

## PERFORM variants
- `PERFORM 1000-CALC` calls the paragraph once.
- `PERFORM 1000-CALC 5 TIMES` becomes `for _ in range(5)`.
- `PERFORM 1000-CALC UNTIL WS-READ >= WS-COUNT` tests **before** each iteration: `while not (condition)`.
- `PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > N ... END-PERFORM` sets the counter, tests, runs the body, then
  increments. The counter keeps its PIC: a `PIC 9(3)` counter wraps from 999 to 000, so a loop up to 999 never
  ends. This is a real defect pattern in legacy code.

## IF and EVALUATE
`IF ... ELSE ... END-IF` maps directly. A period ends every open IF, which is a classic source of bugs when code
is edited. `EVALUATE TRUE` with `WHEN condition` maps to `if/elif/else`; `EVALUATE WS-YEARS` with
`WHEN 1 THRU 2` maps to range checks `1 <= years <= 2`. Only the first matching WHEN runs.

## 88-level condition names
`88 SENIOR-CITIZEN VALUE "R".` under a field defines a named boolean. Translate to a function or property
`is_senior_citizen()` - keep the business name, it is documentation.

## STOP RUN and GOBACK
End the program. In Python raise a dedicated exception caught by `run()`, or return early from a top-level
function.

## Text comparisons
Alphanumeric comparisons pad the shorter operand with spaces, so a `PIC X(5)` field containing "AB" equals the
literal "AB". Compare `ljust`-padded strings or strip trailing spaces consistently.
