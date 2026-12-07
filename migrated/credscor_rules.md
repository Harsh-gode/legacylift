# CREDSCOR - business rules

## Purpose
CREDSCOR - RETAIL CREDIT TIER AND PRE-APPROVED LIMIT FOIR = FIXED OBLIGATIONS TO INCOME RATIO

## Inputs
1. WS-INCOME - number, 7 digits + 2 decimals (line 35).
2. WS-EXISTING-EMI - number, 7 digits + 2 decimals (line 37).
3. WS-YEARS-WITH-BANK - number, 2 digits (line 39).
4. WS-MISSED - number, 2 digits (line 41).
5. WS-SALARY-ACCT - text, 1 char (line 43). Allowed values: Y.

## Business rules
1. **Validation** in 0000-MAIN: `IF WS-INCOME = 0 THEN DISPLAY "DECISION: DECLINED - NO INCOME"; STOP RUN` (line 27)
2. **Calculation** in 2000-SCORE: `WS-FOIR = WS-EXISTING-EMI * 100 / WS-INCOME (rounded half-up)` (line 45)
3. **Decision** in 2000-SCORE: `EVALUATE TRUE: WHEN WS-FOIR < 30 -> ADD -> WS-SCORE = (WS-SCORE + 25); WHEN WS-FOIR < 50 -> ADD -> WS-SCORE = (WS-SCORE + 10); OTHER -> SUBTRACT -> WS-SCORE = (WS-SCORE - 20)` (line 47)
4. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE + 25) (truncated)` (line 49)
5. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE + 10) (truncated)` (line 51)
6. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE - 20) (truncated)` (line 53)
7. **Decision** in 2000-SCORE: `IF WS-YEARS-WITH-BANK >= 5 THEN ADD -> WS-SCORE = (WS-SCORE + 15) ELSE IF WS-YEARS-WITH-BANK >= 2 ...` (line 55)
8. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE + 15) (truncated)` (line 56)
9. **Decision** in 2000-SCORE: `IF WS-YEARS-WITH-BANK >= 2 THEN ADD -> WS-SCORE = (WS-SCORE + 5)` (line 58)
10. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE + 5) (truncated)` (line 59)
11. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE - WS-MISSED * 12) (truncated)` (line 62)
12. **Decision** in 2000-SCORE: `IF HAS-SALARY-ACCT THEN ADD -> WS-SCORE = (WS-SCORE + 10)` (line 63)
13. **Calculation** in 2000-SCORE: `WS-SCORE = (WS-SCORE + 10) (truncated)` (line 64)
14. **Decision** in 3000-DECIDE: `EVALUATE TRUE: WHEN WS-SCORE >= 90 -> MOVE "A" TO WS-TIER; MOVE 20 TO WS-MULTIPLIER; WHEN WS-SCORE >= 70 -> MOVE "B" TO WS-TIER; MOVE 12 TO WS-MULTIPLIER; WHEN WS-SCORE >= 50 -> MOVE "C" TO WS-TIER; MOVE 6 TO WS-MULTIPLIER; OTHER -> MOVE "D" TO WS-TIER; MOVE 0 TO WS-MULTIPLIER` (line 67)
15. **Calculation** in 3000-DECIDE: `WS-LIMIT = WS-INCOME * WS-MULTIPLIER (truncated)` (line 81)

## Outputs
- `"DECISION: DECLINED - NO INCOME"` (line 28)
- `"FOIR %  : " WS-OUT-FOIR` (line 84)
- `"SCORE   : " WS-OUT-SCORE` (line 85)
- `"TIER    : " WS-TIER` (line 86)
- `"LIMIT   : " WS-OUT-AMT` (line 88)

## Known defects in the legacy program
- WS-FOIR (PIC 9(3)V99) silently loses digits or sign at line 45; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['0.01', '7.36', '3', '14', 'Y']`.
- WS-SCORE (PIC S9(3)) silently loses digits or sign at line 62; COBOL truncates without error unless ON SIZE ERROR is coded. Example inputs: `['1.00', '0.00', '20', '99', 'Y']`.

## Notes for the migration
- Guide: Mapping COBOL Control Flow to Python - 88-level condition names [02_control_flow#5]
- Guide: Mapping COBOL Control Flow to Python - IF and EVALUATE [02_control_flow#4]
- Guide: COBOL Numeric Semantics in Python - NUMVAL [01_numeric_semantics#7]
- Guide: COBOL Numeric Semantics in Python - ROUNDED means half away from zero [01_numeric_semantics#3]
- Guide: Edited Pictures (Report Formats) - Symbols [03_edited_pictures#1]
