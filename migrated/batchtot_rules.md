# BATCHTOT - business rules

## Purpose
BATCHTOT - END-OF-DAY TRANSACTION BATCH CONTROL TOTALS INPUT : RECORD COUNT, THEN FOR EACH RECORD: TYPE (D/C), AMOUNT

## Inputs
1. WS-COUNT - number, 3 digits (line 26).
2. WS-TYPE - text, 1 char (line 34). Allowed values: C, D.
3. WS-AMOUNT - number, 9 digits + 2 decimals (line 35).

## Business rules
1. **Calculation** in 0000-MAIN: `WS-NET = (WS-TOT-CREDIT - WS-TOT-DEBIT) (truncated)` (line 29)
2. **Calculation** in 1000-PROCESS-RECORD: `WS-READ = (WS-READ + 1) (truncated)` (line 33)
3. **Decision** in 1000-PROCESS-RECORD: `IF IS-DEBIT THEN ADD -> WS-TOT-DEBIT = (WS-TOT-DEBIT + WS-AMOUNT); IF WS-AMOUNT > WS-MAX-DEBIT ... ELSE IF IS-CREDIT ...` (line 37)
4. **Calculation** in 1000-PROCESS-RECORD: `WS-TOT-DEBIT = (WS-TOT-DEBIT + WS-AMOUNT) (truncated)` (line 38)
5. **Decision** in 1000-PROCESS-RECORD: `IF WS-AMOUNT > WS-MAX-DEBIT THEN MOVE WS-AMOUNT TO WS-MAX-DEBIT` (line 39)
6. **Decision** in 1000-PROCESS-RECORD: `IF IS-CREDIT THEN ADD -> WS-TOT-CREDIT = (WS-TOT-CREDIT + WS-AMOUNT) ELSE ADD -> WS-REJECTED = (WS-REJECTED + 1)` (line 43)
7. **Calculation** in 1000-PROCESS-RECORD: `WS-TOT-CREDIT = (WS-TOT-CREDIT + WS-AMOUNT) (truncated)` (line 44)
8. **Calculation** in 1000-PROCESS-RECORD: `WS-REJECTED = (WS-REJECTED + 1) (truncated)` (line 46)
9. **Decision** in 1000-PROCESS-RECORD: `IF WS-AMOUNT > 200000 AND NOT WS-TYPE = "X" THEN ADD -> WS-HIGH-VALUE = (WS-HIGH-VALUE + 1)` (line 49)
10. **Calculation** in 1000-PROCESS-RECORD: `WS-HIGH-VALUE = (WS-HIGH-VALUE + 1) (truncated)` (line 50)

## Outputs
- `"RECORDS      : " WS-OUT-CNT` (line 54)
- `"TOTAL DEBIT  : " WS-OUT-AMT` (line 56)
- `"TOTAL CREDIT : " WS-OUT-AMT` (line 58)
- `"NET MOVEMENT : " WS-OUT-AMT` (line 60)
- `"LARGEST DEBIT: " WS-OUT-AMT` (line 62)
- `"HIGH VALUE   : " WS-OUT-CNT` (line 64)
- `"REJECTED     : " WS-OUT-CNT` (line 66)

## Known defects in the legacy program
- None observed in the characterization tests.

## Notes for the migration
- Guide: Mapping COBOL Control Flow to Python - 88-level condition names [02_control_flow#5]
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
- Guide: Mapping COBOL Control Flow to Python - PERFORM variants [02_control_flow#3]
- Guide: COBOL Numeric Semantics in Python - Unsigned fields lose the sign [01_numeric_semantics#5]
