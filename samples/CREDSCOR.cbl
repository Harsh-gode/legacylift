      *****************************************************************
      * CREDSCOR - RETAIL CREDIT TIER AND PRE-APPROVED LIMIT           *
      * FOIR = FIXED OBLIGATIONS TO INCOME RATIO                      *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. CREDSCOR.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-SALARY-ACCT          PIC X(1).
           88  HAS-SALARY-ACCT     VALUE "Y".
       01  WS-INCOME               PIC 9(7)V99   VALUE ZERO.
       01  WS-EXISTING-EMI         PIC 9(7)V99   VALUE ZERO.
       01  WS-YEARS-WITH-BANK      PIC 9(2)      VALUE ZERO.
       01  WS-MISSED               PIC 9(2)      VALUE ZERO.
       01  WS-FOIR                 PIC 9(3)V99   VALUE ZERO.
       01  WS-SCORE                PIC S9(3)     VALUE ZERO.
       01  WS-MULTIPLIER           PIC 9(2)      VALUE ZERO.
       01  WS-LIMIT                PIC 9(9)V99   VALUE ZERO.
       01  WS-TIER                 PIC X(1)      VALUE SPACE.
       01  WS-OUT-AMT              PIC ZZZ,ZZZ,ZZ9.99.
       01  WS-OUT-SCORE            PIC -ZZ9.
       01  WS-OUT-FOIR             PIC ZZ9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-READ
           IF WS-INCOME = ZERO
               DISPLAY "DECISION: DECLINED - NO INCOME"
               STOP RUN
           END-IF
           PERFORM 2000-SCORE
           PERFORM 3000-DECIDE
           STOP RUN.
       1000-READ.
           ACCEPT WS-IN-TEXT
           COMPUTE WS-INCOME = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-EXISTING-EMI = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-YEARS-WITH-BANK = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-MISSED = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-SALARY-ACCT.
       2000-SCORE.
           COMPUTE WS-FOIR ROUNDED = WS-EXISTING-EMI * 100 / WS-INCOME
           MOVE 50 TO WS-SCORE
           EVALUATE TRUE
               WHEN WS-FOIR < 30
                   ADD 25 TO WS-SCORE
               WHEN WS-FOIR < 50
                   ADD 10 TO WS-SCORE
               WHEN OTHER
                   SUBTRACT 20 FROM WS-SCORE
           END-EVALUATE
           IF WS-YEARS-WITH-BANK >= 5
               ADD 15 TO WS-SCORE
           ELSE
               IF WS-YEARS-WITH-BANK >= 2
                   ADD 5 TO WS-SCORE
               END-IF
           END-IF
           COMPUTE WS-SCORE = WS-SCORE - WS-MISSED * 12
           IF HAS-SALARY-ACCT
               ADD 10 TO WS-SCORE
           END-IF.
       3000-DECIDE.
           EVALUATE TRUE
               WHEN WS-SCORE >= 90
                   MOVE "A" TO WS-TIER
                   MOVE 20 TO WS-MULTIPLIER
               WHEN WS-SCORE >= 70
                   MOVE "B" TO WS-TIER
                   MOVE 12 TO WS-MULTIPLIER
               WHEN WS-SCORE >= 50
                   MOVE "C" TO WS-TIER
                   MOVE 6 TO WS-MULTIPLIER
               WHEN OTHER
                   MOVE "D" TO WS-TIER
                   MOVE ZERO TO WS-MULTIPLIER
           END-EVALUATE
           MULTIPLY WS-INCOME BY WS-MULTIPLIER GIVING WS-LIMIT
           MOVE WS-SCORE TO WS-OUT-SCORE
           MOVE WS-FOIR TO WS-OUT-FOIR
           DISPLAY "FOIR %  : " WS-OUT-FOIR
           DISPLAY "SCORE   : " WS-OUT-SCORE
           DISPLAY "TIER    : " WS-TIER
           MOVE WS-LIMIT TO WS-OUT-AMT
           DISPLAY "LIMIT   : " WS-OUT-AMT.
