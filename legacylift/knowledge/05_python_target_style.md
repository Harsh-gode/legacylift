# Guide: Target Python Style for Migrated Programs

> Guide written for the LegacyLift project.

## Contract
Every migrated module exposes `run(inputs: list[str]) -> list[str]`: the ACCEPT lines in, the DISPLAY lines
out, so it can be tested against the legacy program line by line. Wrap it in a FastAPI endpoint for production
use.

## Rules
- Money and rates use `decimal.Decimal` everywhere, created from strings: `Decimal("0.0350")`.
- Keep the PIC behaviour explicit with small field types (`Num(9, 2, signed=True)`, `Alnum(20)`,
  `Edited("ZZ,ZZ9.99")`) that implement truncation, ROUNDED and print formats in one place.
- Use business names: `is_senior_citizen()` rather than `flag == "R"`, `overdraft_fee()` rather than `p_1000()`.
- Keep a comment or docstring with the original paragraph name and line numbers for traceability.
- Only the standard library is allowed in migrated business logic (decimal, math, dataclasses, typing).
- No I/O inside business logic: no files, network, environment variables or global state.
- Do not "fix" legacy behaviour during translation; flag it in comments for a later, approved change.
