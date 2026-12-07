# SAVINT - business rules

## Purpose
SAVINT  - SAVINGS ACCOUNT INTEREST WITH TDS WRITTEN 1998, LAST CHANGED 2011 (SENIOR CITIZEN TDS LIMIT) INPUT : ACCOUNT TYPE (S=STANDARD, R=RETIRED/SENIOR) BALANCE, DAYS

## Inputs
1. WS-IN-TYPE - text, 1 char (line 32). Allowed values: R.
2. WS-BALANCE - number, 9 digits + 2 decimals (line 33).
3. WS-DAYS - number, 3 digits (line 35).

## Business rules
1. **Decision** in 2000-FIND-RATE: `EVALUATE TRUE: WHEN WS-BALANCE <= 100000 -> MOVE 0.0270 TO WS-RATE; WHEN WS-BALANCE <= 1000000 -> MOVE 0.0300 TO WS-RATE; OTHER -> MOVE 0.0350 TO WS-RATE` (line 38)
2. **Decision** in 2000-FIND-RATE: `IF SENIOR-CITIZEN THEN ADD -> WS-RATE = (WS-RATE + 0.0050); MOVE 50000 TO WS-TDS-LIMIT` (line 46)
3. **Calculation** in 2000-FIND-RATE: `WS-RATE = (WS-RATE + 0.0050) (truncated)` (line 47)
4. **Calculation** in 3000-CALC-INTEREST: `WS-INTEREST = WS-BALANCE * WS-RATE * WS-DAYS / 365 (rounded half-up)` (line 51)
5. **Decision** in 3000-CALC-INTEREST: `IF WS-INTEREST > WS-TDS-LIMIT THEN COMPUTE -> WS-TDS = WS-INTEREST * 0.10 ELSE MOVE 0 TO WS-TDS` (line 53)
6. **Calculation** in 3000-CALC-INTEREST: `WS-TDS = WS-INTEREST * 0.10 (rounded half-up)` (line 54)
7. **Calculation** in 3000-CALC-INTEREST: `WS-NET = (WS-INTEREST - WS-TDS) (truncated)` (line 58)

## Outputs
- `"RATE        : " WS-OUT-RATE` (line 61)
- `"INTEREST    : " WS-OUT-AMT` (line 63)
- `"TDS         : " WS-OUT-AMT` (line 65)
- `"NET CREDIT  : " WS-OUT-AMT` (line 67)

## Known defects in the legacy program
- WS-INTEREST (PIC 9(7)V99) silently loses digits or sign at line 51; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['R', '999999999.99', '999']`.

## Notes for the migration
- Guide: Mapping COBOL Control Flow to Python - 88-level condition names [02_control_flow#5]
- Guide: Mapping COBOL Control Flow to Python - IF and EVALUATE [02_control_flow#4]
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: COBOL Numeric Semantics in Python - ROUNDED means half away from zero [01_numeric_semantics#3]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
