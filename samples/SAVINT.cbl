      *****************************************************************
      * SAVINT  - SAVINGS ACCOUNT INTEREST WITH TDS                    *
      * WRITTEN 1998, LAST CHANGED 2011 (SENIOR CITIZEN TDS LIMIT)    *
      * INPUT : ACCOUNT TYPE (S=STANDARD, R=RETIRED/SENIOR)           *
      *         BALANCE, DAYS                                         *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. SAVINT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-INPUT.
           05  WS-IN-TYPE          PIC X(1).
               88  SENIOR-CITIZEN  VALUE "R".
           05  WS-IN-TEXT          PIC X(20).
       01  WS-BALANCE              PIC 9(9)V99   VALUE ZERO.
       01  WS-DAYS                 PIC 9(3)      VALUE ZERO.
       01  WS-RATE                 PIC 9V9(4)    VALUE ZERO.
       01  WS-INTEREST             PIC 9(7)V99   VALUE ZERO.
       01  WS-TDS                  PIC 9(7)V99   VALUE ZERO.
       01  WS-NET                  PIC 9(7)V99   VALUE ZERO.
       01  WS-TDS-LIMIT            PIC 9(5)      VALUE 40000.
       01  WS-OUT-AMT              PIC ZZ,ZZZ,ZZ9.99.
       01  WS-OUT-RATE             PIC Z9.9999.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ-INPUT
           PERFORM 2000-FIND-RATE
           PERFORM 3000-CALC-INTEREST
           PERFORM 4000-PRINT
           STOP RUN.
       1000-READ-INPUT.
           ACCEPT WS-IN-TYPE
           ACCEPT WS-IN-TEXT
           COMPUTE WS-BALANCE = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-DAYS = FUNCTION NUMVAL(WS-IN-TEXT).
       2000-FIND-RATE.
           EVALUATE TRUE
               WHEN WS-BALANCE <= 100000
                   MOVE 0.0270 TO WS-RATE
               WHEN WS-BALANCE <= 1000000
                   MOVE 0.0300 TO WS-RATE
               WHEN OTHER
                   MOVE 0.0350 TO WS-RATE
           END-EVALUATE
           IF SENIOR-CITIZEN
               ADD 0.0050 TO WS-RATE
               MOVE 50000 TO WS-TDS-LIMIT
           END-IF.
       3000-CALC-INTEREST.
           COMPUTE WS-INTEREST ROUNDED =
               WS-BALANCE * WS-RATE * WS-DAYS / 365
           IF WS-INTEREST > WS-TDS-LIMIT
               COMPUTE WS-TDS ROUNDED = WS-INTEREST * 0.10
           ELSE
               MOVE ZERO TO WS-TDS
           END-IF
           SUBTRACT WS-TDS FROM WS-INTEREST GIVING WS-NET.
       4000-PRINT.
           MOVE WS-RATE TO WS-OUT-RATE
           DISPLAY "RATE        : " WS-OUT-RATE
           MOVE WS-INTEREST TO WS-OUT-AMT
           DISPLAY "INTEREST    : " WS-OUT-AMT
           MOVE WS-TDS TO WS-OUT-AMT
           DISPLAY "TDS         : " WS-OUT-AMT
           MOVE WS-NET TO WS-OUT-AMT
           DISPLAY "NET CREDIT  : " WS-OUT-AMT.
