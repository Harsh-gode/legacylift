# FDMATUR - business rules

## Purpose
FDMATUR - FIXED DEPOSIT MATURITY, QUARTERLY COMPOUNDING INTEREST IS ROUNDED TO THE PAISA EVERY QUARTER (BANK RULE)

## Inputs
1. WS-PRINCIPAL - number, 9 digits + 2 decimals (line 24).
2. WS-YEARS - number, 2 digits (line 26).
3. WS-SENIOR - text, 1 char (line 28). Allowed values: Y.

## Business rules
1. **Decision** in 0000-MAIN: `EVALUATE WS-YEARS: WHEN 0 -> DISPLAY "REJECTED: MINIMUM TENURE IS 1 YEAR"; STOP RUN; WHEN 1 THRU 2 -> MOVE 6.80 TO WS-RATE; WHEN 3 THRU 4 -> MOVE 7.00 TO WS-RATE; OTHER -> MOVE 6.50 TO WS-RATE` (line 29)
2. **Decision** in 0000-MAIN: `IF IS-SENIOR THEN ADD -> WS-RATE = (WS-RATE + 0.50)` (line 40)
3. **Calculation** in 0000-MAIN: `WS-RATE = (WS-RATE + 0.50) (truncated)` (line 41)
4. **Calculation** in 0000-MAIN: `WS-QUARTERS = WS-YEARS * 4 (truncated)` (line 43)
5. **Calculation** in 0000-MAIN: `WS-TOTAL-INT = (WS-AMOUNT - WS-PRINCIPAL) (truncated)` (line 46)
6. **Calculation** in 1000-QUARTER: `WS-Q-INTEREST = WS-AMOUNT * WS-RATE / 400 (rounded half-up)` (line 55)
7. **Calculation** in 1000-QUARTER: `WS-AMOUNT = (WS-AMOUNT + WS-Q-INTEREST) (truncated)` (line 56)

## Outputs
- `"REJECTED: MINIMUM TENURE IS 1 YEAR"` (line 31)
- `"RATE (P.A.)   : " WS-OUT-RATE` (line 48)
- `"MATURITY VALUE: " WS-OUT-AMT` (line 50)
- `"TOTAL INTEREST: " WS-OUT-AMT` (line 52)

## Known defects in the legacy program
- WS-OUT-AMT (PIC ZZZ,ZZZ,ZZ9.99) silently loses digits or sign at line 49; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['999999999.99', '29', 'Y']`.
- WS-OUT-AMT (PIC ZZZ,ZZZ,ZZ9.99) silently loses digits or sign at line 51; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['999999999.99', '29', 'Y']`.
- WS-Q-INTEREST (PIC 9(9)V99) silently loses digits or sign at line 55; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['999999999.99', '99', 'Y']`.

## Notes for the migration
- Guide: Mapping COBOL Control Flow to Python - 88-level condition names [02_control_flow#5]
- Guide: Mapping COBOL Control Flow to Python - IF and EVALUATE [02_control_flow#4]
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: COBOL Numeric Semantics in Python - ROUNDED means half away from zero [01_numeric_semantics#3]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
