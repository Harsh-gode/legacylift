      *****************************************************************
      * ODFEE   - OVERDRAFT CHARGES AND ACCOUNT STATUS                 *
      * TIER P=PLATINUM G=GOLD S=STANDARD                             *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ODFEE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-TIER                 PIC X(1).
           88  TIER-PLATINUM       VALUE "P".
           88  TIER-GOLD           VALUE "G".
           88  TIER-KNOWN          VALUE "P" "G" "S".
       01  WS-BALANCE              PIC S9(9)V99  VALUE ZERO.
       01  WS-OD-LIMIT             PIC 9(7)V99   VALUE ZERO.
       01  WS-OVERDRAWN            PIC 9(9)V99   VALUE ZERO.
       01  WS-EXCESS               PIC 9(9)V99   VALUE ZERO.
       01  WS-FEE                  PIC 9(7)V99   VALUE ZERO.
       01  WS-STATUS               PIC X(20)     VALUE SPACES.
       01  WS-OUT-AMT              PIC ---,---,--9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           ACCEPT WS-TIER
           ACCEPT WS-IN-TEXT
           COMPUTE WS-BALANCE = FUNCTION NUMVAL(WS-IN-TEXT)
           ACCEPT WS-IN-TEXT
           COMPUTE WS-OD-LIMIT = FUNCTION NUMVAL(WS-IN-TEXT)
           IF NOT TIER-KNOWN
               DISPLAY "STATUS : INVALID TIER"
               STOP RUN
           END-IF
           IF WS-BALANCE >= ZERO
               MOVE "IN CREDIT" TO WS-STATUS
               MOVE ZERO TO WS-FEE
           ELSE
               PERFORM 1000-OVERDRAFT-FEE
           END-IF
           MOVE WS-BALANCE TO WS-OUT-AMT
           DISPLAY "BALANCE: " WS-OUT-AMT
           MOVE WS-FEE TO WS-OUT-AMT
           DISPLAY "FEE    : " WS-OUT-AMT
           DISPLAY "STATUS : " WS-STATUS
           STOP RUN.
       1000-OVERDRAFT-FEE.
           COMPUTE WS-OVERDRAWN = 0 - WS-BALANCE
           IF WS-OVERDRAWN > WS-OD-LIMIT
               SUBTRACT WS-OD-LIMIT FROM WS-OVERDRAWN GIVING WS-EXCESS
               COMPUTE WS-FEE ROUNDED = 500 + WS-EXCESS * 0.02
               MOVE "OVER LIMIT" TO WS-STATUS
           ELSE
               COMPUTE WS-FEE ROUNDED = WS-OVERDRAWN * 0.01
               IF WS-FEE < 100
                   MOVE 100 TO WS-FEE
               END-IF
               MOVE "OVERDRAWN" TO WS-STATUS
           END-IF
           EVALUATE TRUE
               WHEN TIER-PLATINUM
                   MOVE ZERO TO WS-FEE
               WHEN TIER-GOLD
                   COMPUTE WS-FEE ROUNDED = WS-FEE * 0.50
               WHEN OTHER
                   CONTINUE
           END-EVALUATE.
