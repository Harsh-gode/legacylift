      *****************************************************************
      * FDMATUR - FIXED DEPOSIT MATURITY, QUARTERLY COMPOUNDING        *
      * INTEREST IS ROUNDED TO THE PAISA EVERY QUARTER (BANK RULE)    *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. FDMATUR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-SENIOR               PIC X(1).
           88  IS-SENIOR           VALUE "Y".
       01  WS-PRINCIPAL            PIC 9(9)V99   VALUE ZERO.
       01  WS-YEARS                PIC 9(2)      VALUE ZERO.
       01  WS-RATE                 PIC 9(2)V99   VALUE ZERO.
       01  WS-QUARTERS             PIC 9(3)      VALUE ZERO.
       01  WS-Q                    PIC 9(3)      VALUE ZERO.
       01  WS-AMOUNT               PIC 9(11)V99  VALUE ZERO.
       01  WS-Q-INTEREST           PIC 9(9)V99   VALUE ZERO.
       01  WS-TOTAL-INT            PIC 9(11)V99  VALUE ZERO.
       01  WS-OUT-AMT              PIC ZZZ,ZZZ,ZZ9.99.
       01  WS-OUT-RATE             PIC Z9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           ACCEPT WS-IN-TEXT
           COMPUTE WS-PRINCIPAL = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-YEARS = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-SENIOR
           EVALUATE WS-YEARS
               WHEN 0
                   DISPLAY "REJECTED: MINIMUM TENURE IS 1 YEAR"
                   STOP RUN
               WHEN 1 THRU 2
                   MOVE 6.80 TO WS-RATE
               WHEN 3 THRU 4
                   MOVE 7.00 TO WS-RATE
               WHEN OTHER
                   MOVE 6.50 TO WS-RATE
           END-EVALUATE
           IF IS-SENIOR
               ADD 0.50 TO WS-RATE
           END-IF
           MULTIPLY WS-YEARS BY 4 GIVING WS-QUARTERS
           MOVE WS-PRINCIPAL TO WS-AMOUNT
           PERFORM 1000-QUARTER WS-QUARTERS TIMES
           SUBTRACT WS-PRINCIPAL FROM WS-AMOUNT GIVING WS-TOTAL-INT
           MOVE WS-RATE TO WS-OUT-RATE
           DISPLAY "RATE (P.A.)   : " WS-OUT-RATE
           MOVE WS-AMOUNT TO WS-OUT-AMT
           DISPLAY "MATURITY VALUE: " WS-OUT-AMT
           MOVE WS-TOTAL-INT TO WS-OUT-AMT
           DISPLAY "TOTAL INTEREST: " WS-OUT-AMT
           STOP RUN.
       1000-QUARTER.
           COMPUTE WS-Q-INTEREST ROUNDED = WS-AMOUNT * WS-RATE / 400
           ADD WS-Q-INTEREST TO WS-AMOUNT.
