# LOANEMI - business rules

## Purpose
LOANEMI - EQUATED MONTHLY INSTALMENT FOR RETAIL LOANS EMI = P * R * (1+R)**N / ((1+R)**N - 1) (1+R)**N IS BUILT WITH A LOOP - THE ORIGINAL COMPILER HAD NO EXPONENT SUPPORT FOR FRACTIONAL BASES.

## Inputs
1. WS-PRINCIPAL - number, 9 digits + 2 decimals (line 25).
2. WS-ANNUAL-RATE - number, 2 digits + 2 decimals (line 27).
3. WS-MONTHS - number, 3 digits (line 29).

## Business rules
1. **Validation** in 0000-MAIN: `IF (WS-PRINCIPAL = 0 OR WS-MONTHS = 0) THEN MOVE "REJECTED: INVALID INPUT" TO WS-STATUS; DISPLAY WS-STATUS; STOP RUN` (line 31)
2. **Decision** in 0000-MAIN: `IF WS-ANNUAL-RATE = 0 THEN DIVIDE -> WS-EMI = WS-PRINCIPAL / WS-MONTHS ELSE PERFORM 1000-CALC-EMI` (line 36)
3. **Calculation** in 0000-MAIN: `WS-EMI = WS-PRINCIPAL / WS-MONTHS (rounded half-up)` (line 37)
4. **Calculation** in 0000-MAIN: `WS-TOTAL = WS-EMI * WS-MONTHS (truncated)` (line 41)
5. **Calculation** in 0000-MAIN: `WS-INTEREST = (WS-TOTAL - WS-PRINCIPAL) (truncated)` (line 42)
6. **Calculation** in 1000-CALC-EMI: `WS-MONTHLY-RATE = WS-ANNUAL-RATE / 1200 (truncated)` (line 51)
7. **Calculation** in 1000-CALC-EMI: `WS-FACTOR = WS-FACTOR * (1 + WS-MONTHLY-RATE) (truncated)` (line 54)
8. **Calculation** in 1000-CALC-EMI: `WS-EMI = WS-PRINCIPAL * WS-MONTHLY-RATE * WS-FACTOR / (WS-FACTOR - 1) (rounded half-up)` (line 56)

## Outputs
- `WS-STATUS` (line 33)
- `"MONTHLY EMI   : " WS-OUT-AMT` (line 44)
- `"TOTAL PAYABLE : " WS-OUT-AMT` (line 46)
- `"TOTAL INTEREST: " WS-OUT-AMT` (line 48)

## Known defects in the legacy program
- WS-INTEREST (PIC 9(11)V99) silently loses digits or sign at line 42; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['1.00', '1.40', '3']`.
- WS-OUT-AMT (PIC ZZZ,ZZZ,ZZ9.99) silently loses digits or sign at line 45; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['999999999.99', '0.01', '9']`.
- The program never terminates for some inputs (loop near line 54), typically a loop counter whose PIC is too small wraps around to zero. Example inputs: `['8946879.26', '3.71', '999']`.

## Notes for the migration
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: COBOL Numeric Semantics in Python - ROUNDED means half away from zero [01_numeric_semantics#3]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
- Guide: Mapping COBOL Control Flow to Python - PERFORM variants [02_control_flow#3]
- Playbook: Incremental Modernization of Legacy Banking Programs - 4. Translate, then verify by equivalence [04_modernization_playbook#4]
