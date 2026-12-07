# ODFEE - business rules

## Purpose
ODFEE   - OVERDRAFT CHARGES AND ACCOUNT STATUS TIER P=PLATINUM G=GOLD S=STANDARD

## Inputs
1. WS-TIER - text, 1 char (line 23). Allowed values: G, P, S.
2. WS-BALANCE - number, 9 digits + 2 decimals, signed (line 24).
3. WS-OD-LIMIT - number, 7 digits + 2 decimals (line 26).

## Business rules
1. **Validation** in 0000-MAIN: `IF NOT TIER-KNOWN THEN DISPLAY "STATUS : INVALID TIER"; STOP RUN` (line 28)
2. **Decision** in 0000-MAIN: `IF WS-BALANCE >= 0 THEN MOVE "IN CREDIT" TO WS-STATUS; MOVE 0 TO WS-FEE ELSE PERFORM 1000-OVERDRAFT-FEE` (line 32)
3. **Calculation** in 1000-OVERDRAFT-FEE: `WS-OVERDRAWN = (0 - WS-BALANCE) (truncated)` (line 45)
4. **Decision** in 1000-OVERDRAFT-FEE: `IF WS-OVERDRAWN > WS-OD-LIMIT THEN SUBTRACT -> WS-EXCESS = (WS-OVERDRAWN - WS-OD-LIMIT); COMPUTE -> WS-FEE = (500 + WS-EXCESS * 0.02); MOVE "OVER LIMIT" TO WS-STATUS ELSE COMPUTE -> WS-FEE = WS-OVERDRAWN * 0.01; IF WS-FEE < 100 ...; MOVE "OVERDRAWN" TO WS-STATUS` (line 46)
5. **Calculation** in 1000-OVERDRAFT-FEE: `WS-EXCESS = (WS-OVERDRAWN - WS-OD-LIMIT) (truncated)` (line 47)
6. **Calculation** in 1000-OVERDRAFT-FEE: `WS-FEE = (500 + WS-EXCESS * 0.02) (rounded half-up)` (line 48)
7. **Calculation** in 1000-OVERDRAFT-FEE: `WS-FEE = WS-OVERDRAWN * 0.01 (rounded half-up)` (line 51)
8. **Decision** in 1000-OVERDRAFT-FEE: `IF WS-FEE < 100 THEN MOVE 100 TO WS-FEE` (line 52)
9. **Decision** in 1000-OVERDRAFT-FEE: `EVALUATE TRUE: WHEN TIER-PLATINUM -> MOVE 0 TO WS-FEE; WHEN TIER-GOLD -> COMPUTE -> WS-FEE = WS-FEE * 0.50; OTHER -> no action` (line 57)
10. **Calculation** in 1000-OVERDRAFT-FEE: `WS-FEE = WS-FEE * 0.50 (rounded half-up)` (line 61)

## Outputs
- `"STATUS : INVALID TIER"` (line 29)
- `"BALANCE: " WS-OUT-AMT` (line 39)
- `"FEE    : " WS-OUT-AMT` (line 41)
- `"STATUS : " WS-STATUS` (line 42)

## Known defects in the legacy program
- WS-OUT-AMT (PIC ---,---,--9.99) silently loses digits or sign at line 38; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['P', '999999999.99', '1116583.71']`.
- WS-FEE (PIC 9(7)V99) silently loses digits or sign at line 48; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['P', '-999999999.99', '23096.57']`.

## Notes for the migration
- Guide: Mapping COBOL Control Flow to Python - 88-level condition names [02_control_flow#5]
- Guide: Mapping COBOL Control Flow to Python - IF and EVALUATE [02_control_flow#4]
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: COBOL Numeric Semantics in Python - ROUNDED means half away from zero [01_numeric_semantics#3]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
