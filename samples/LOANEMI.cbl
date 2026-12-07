      *****************************************************************
      * LOANEMI - EQUATED MONTHLY INSTALMENT FOR RETAIL LOANS          *
      * EMI = P * R * (1+R)**N / ((1+R)**N - 1)                       *
      * (1+R)**N IS BUILT WITH A LOOP - THE ORIGINAL COMPILER HAD NO  *
      * EXPONENT SUPPORT FOR FRACTIONAL BASES.                        *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. LOANEMI.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-PRINCIPAL            PIC 9(9)V99   VALUE ZERO.
       01  WS-ANNUAL-RATE          PIC 9(2)V99   VALUE ZERO.
       01  WS-MONTHS               PIC 9(3)      VALUE ZERO.
       01  WS-MONTHLY-RATE         PIC 9V9(10)   VALUE ZERO.
       01  WS-FACTOR               PIC 9(4)V9(10) VALUE ZERO.
       01  WS-I                    PIC 9(3)      VALUE ZERO.
       01  WS-EMI                  PIC 9(9)V99   VALUE ZERO.
       01  WS-TOTAL                PIC 9(11)V99  VALUE ZERO.
       01  WS-INTEREST             PIC 9(11)V99  VALUE ZERO.
       01  WS-STATUS               PIC X(30)     VALUE SPACES.
       01  WS-OUT-AMT              PIC ZZZ,ZZZ,ZZ9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           ACCEPT WS-IN-TEXT
           COMPUTE WS-PRINCIPAL = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-ANNUAL-RATE = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-MONTHS = FUNCTION NUMVAL(WS-IN-TEXT)
           IF WS-PRINCIPAL = ZERO OR WS-MONTHS = ZERO
               MOVE "REJECTED: INVALID INPUT" TO WS-STATUS
               DISPLAY WS-STATUS
               STOP RUN
           END-IF
           IF WS-ANNUAL-RATE = ZERO
               DIVIDE WS-PRINCIPAL BY WS-MONTHS GIVING WS-EMI ROUNDED
           ELSE
               PERFORM 1000-CALC-EMI
           END-IF
           MULTIPLY WS-EMI BY WS-MONTHS GIVING WS-TOTAL
           SUBTRACT WS-PRINCIPAL FROM WS-TOTAL GIVING WS-INTEREST
           MOVE WS-EMI TO WS-OUT-AMT
           DISPLAY "MONTHLY EMI   : " WS-OUT-AMT
           MOVE WS-TOTAL TO WS-OUT-AMT
           DISPLAY "TOTAL PAYABLE : " WS-OUT-AMT
           MOVE WS-INTEREST TO WS-OUT-AMT
           DISPLAY "TOTAL INTEREST: " WS-OUT-AMT
           STOP RUN.
       1000-CALC-EMI.
           COMPUTE WS-MONTHLY-RATE = WS-ANNUAL-RATE / 1200
           MOVE 1 TO WS-FACTOR
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > WS-MONTHS
               COMPUTE WS-FACTOR = WS-FACTOR * (1 + WS-MONTHLY-RATE)
           END-PERFORM
           COMPUTE WS-EMI ROUNDED = WS-PRINCIPAL * WS-MONTHLY-RATE
               * WS-FACTOR / (WS-FACTOR - 1).
