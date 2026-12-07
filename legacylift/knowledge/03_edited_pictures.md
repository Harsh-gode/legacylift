# Guide: Edited Pictures (Report Formats)

> Migration guide written for the LegacyLift project.

Edited pictures format numbers for printing. Moving a number into an edited field produces text.

## Symbols
- `9` always prints a digit.
- `Z` prints a digit, or a space for a leading zero.
- `,` prints a comma, or a space when it sits inside a run of suppressed leading zeros.
- `.` prints the decimal point; the number is aligned on it.
- Leading `-` repeated (`---,--9.99`) is a *floating* minus sign: it prints immediately left of the first
  significant digit for negative values and a space for positive values. The first `-` only ever holds the sign.
- A trailing `-` (`ZZZ9.99-`) prints `-` after negative values and a space after positive ones.

## Examples
| Picture | Value | Printed |
|---|---|---|
| `ZZ,ZZ9.99` | 1234.5 | ` 1,234.50` |
| `ZZ,ZZ9.99` | 5 | `     5.00` |
| `---,--9.99` | -1234.5 | ` -1,234.50` |
| `---,--9.99` | -5 | `     -5.00` |
| `ZZZ9.99-` | -12.5 | `  12.50-` |

## Migration advice
Reports and downstream file formats often depend on these exact layouts. Reproduce them byte for byte first
(LegacyLift's `Edited` type does this), then move presentation concerns to the API or UI layer in a later,
separately tested change. Moving a value into an edited field truncates extra decimals, like any other move.
