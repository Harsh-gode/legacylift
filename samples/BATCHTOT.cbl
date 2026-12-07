      *****************************************************************
      * BATCHTOT - END-OF-DAY TRANSACTION BATCH CONTROL TOTALS         *
      * INPUT : RECORD COUNT, THEN FOR EACH RECORD: TYPE (D/C), AMOUNT *
      *****************************************************************
       IDENTIFICATION DIVISION.
       PROGRAM-ID. BATCHTOT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-IN-TEXT              PIC X(20).
       01  WS-TYPE                 PIC X(1).
           88  IS-DEBIT            VALUE "D".
           88  IS-CREDIT           VALUE "C".
       01  WS-COUNT                PIC 9(3)      VALUE ZERO.
       01  WS-READ                 PIC 9(3)      VALUE ZERO.
       01  WS-AMOUNT               PIC 9(9)V99   VALUE ZERO.
       01  WS-TOT-DEBIT            PIC 9(11)V99  VALUE ZERO.
       01  WS-TOT-CREDIT           PIC 9(11)V99  VALUE ZERO.
       01  WS-NET                  PIC S9(11)V99 VALUE ZERO.
       01  WS-MAX-DEBIT            PIC 9(9)V99   VALUE ZERO.
       01  WS-HIGH-VALUE           PIC 9(3)      VALUE ZERO.
       01  WS-REJECTED             PIC 9(3)      VALUE ZERO.
       01  WS-OUT-AMT              PIC ---,---,---,--9.99.
       01  WS-OUT-CNT              PIC ZZ9.
       PROCEDURE DIVISION.
       0000-MAIN.
           ACCEPT WS-IN-TEXT
           COMPUTE WS-COUNT = FUNCTION NUMVAL(WS-IN-TEXT)
           PERFORM 1000-PROCESS-RECORD UNTIL WS-READ >= WS-COUNT
           COMPUTE WS-NET = WS-TOT-CREDIT - WS-TOT-DEBIT
           PERFORM 2000-PRINT-TOTALS
           STOP RUN.
       1000-PROCESS-RECORD.
           ADD 1 TO WS-READ
           ACCEPT WS-TYPE
           ACCEPT WS-IN-TEXT
           COMPUTE WS-AMOUNT = FUNCTION NUMVAL(WS-IN-TEXT)
           IF IS-DEBIT
               ADD WS-AMOUNT TO WS-TOT-DEBIT
               IF WS-AMOUNT > WS-MAX-DEBIT
                   MOVE WS-AMOUNT TO WS-MAX-DEBIT
               END-IF
           ELSE
               IF IS-CREDIT
                   ADD WS-AMOUNT TO WS-TOT-CREDIT
               ELSE
                   ADD 1 TO WS-REJECTED
               END-IF
           END-IF
           IF WS-AMOUNT > 200000 AND NOT WS-TYPE = "X"
               ADD 1 TO WS-HIGH-VALUE
           END-IF.
       2000-PRINT-TOTALS.
           MOVE WS-COUNT TO WS-OUT-CNT
           DISPLAY "RECORDS      : " WS-OUT-CNT
           MOVE WS-TOT-DEBIT TO WS-OUT-AMT
           DISPLAY "TOTAL DEBIT  : " WS-OUT-AMT
           MOVE WS-TOT-CREDIT TO WS-OUT-AMT
           DISPLAY "TOTAL CREDIT : " WS-OUT-AMT
           MOVE WS-NET TO WS-OUT-AMT
           DISPLAY "NET MOVEMENT : " WS-OUT-AMT
           MOVE WS-MAX-DEBIT TO WS-OUT-AMT
           DISPLAY "LARGEST DEBIT: " WS-OUT-AMT
           MOVE WS-HIGH-VALUE TO WS-OUT-CNT
           DISPLAY "HIGH VALUE   : " WS-OUT-CNT
           MOVE WS-REJECTED TO WS-OUT-CNT
           DISPLAY "REJECTED     : " WS-OUT-CNT.
