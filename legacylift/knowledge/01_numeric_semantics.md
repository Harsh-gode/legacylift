# Guide: COBOL Numeric Semantics in Python

> Migration guide written for the LegacyLift project.

## PICTURE clauses are types
`PIC S9(7)V99` is a signed fixed-point number with 7 integer digits and 2 decimal places. `V` is an *implied*
decimal point: it is not stored or displayed. `PIC 9(3)` is an unsigned integer from 0 to 999. `PIC X(10)` is a
10-character text field. Map every numeric field to `decimal.Decimal`, never to `float`: binary floating point
cannot represent 0.10 exactly and will produce paisa-level differences in money calculations.

## Truncation is the default, not rounding
When a result has more decimal places than the target field, COBOL **truncates** the extra digits (towards zero)
unless the statement says `ROUNDED`. `COMPUTE WS-FEE = 10.239` stores 10.23 in a `9(5)V99` field.
In Python use `quantize(Decimal("0.01"), rounding=ROUND_DOWN)`.

## ROUNDED means half away from zero
`COMPUTE WS-FEE ROUNDED = 10.235` stores 10.24, and -10.235 becomes -10.24. This is `ROUND_HALF_UP` in Python's
decimal module (which rounds half away from zero). Do **not** use Python's built-in `round()` on a Decimal, which uses
banker's rounding (half to even) and would give 10.24 for 10.235 but 10.22 for 10.225.

## High-order truncation happens silently
If a result has more integer digits than the field allows, COBOL drops the leading digits with no error
(unless `ON SIZE ERROR` is coded). Storing 1234 in `PIC 9(3)` gives 234. Equivalence tests must preserve this
behaviour first; fixing it is a separate, deliberate business change that must be signed off.

## Unsigned fields lose the sign
Moving -5 into an unsigned `PIC 9(3)` field stores 5. Signed fields need `S` in the picture.

## Intermediate precision
COBOL evaluates arithmetic expressions with high intermediate precision and only truncates or rounds when the
final value is stored in the target field. Compute the whole expression with Decimal (precision 60) and apply the
target field's rules once, at assignment.

## NUMVAL
`FUNCTION NUMVAL(text)` converts text such as "  -1234.50 " to a number. Leading or trailing minus signs are
accepted. LegacyLift treats unparseable text as 0.
