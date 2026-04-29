       IDENTIFICATION DIVISION.
       PROGRAM-ID. INTEREST-CALCULATOR.
       AUTHOR. LEGACY-BANK-SYSTEM.
       
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT ACCOUNT-FILE ASSIGN TO "accounts.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
           SELECT REPORT-FILE ASSIGN TO "interest_report.txt"
               ORGANIZATION IS LINE SEQUENTIAL.
       
       DATA DIVISION.
       FILE SECTION.
       FD  ACCOUNT-FILE.
       01  ACCOUNT-RECORD.
           05  ACCT-NUMBER        PIC X(10).
           05  ACCT-TYPE          PIC X(1).
               88  IS-SAVINGS     VALUE "S".
               88  IS-CHECKING    VALUE "C".
               88  IS-LOAN        VALUE "L".
           05  ACCT-BALANCE       PIC S9(9)V99 SIGN LEADING SEPARATE.
           05  ACCT-RATE          PIC V99.
           05  ACCT-OWNER         PIC X(30).
           05  ACCT-OPEN-DATE     PIC X(10).
       
       FD  REPORT-FILE.
       01  REPORT-LINE            PIC X(120).
       
       WORKING-STORAGE SECTION.
       01  WS-EOF                 PIC X(1) VALUE "N".
       01  WS-INTEREST            PIC S9(9)V99.
       01  WS-NEW-BALANCE         PIC S9(9)V99.
       01  WS-TOTAL-INTEREST      PIC S9(12)V99 VALUE ZERO.
       01  WS-ACCOUNT-COUNT       PIC 9(5) VALUE ZERO.
       01  WS-DATE.
           05  WS-YEAR            PIC 9(4).
           05  WS-MONTH           PIC 9(2).
           05  WS-DAY             PIC 9(2).
       01  WS-HEADING-LINE.
           05  FILLER             PIC X(5) VALUE SPACES.
           05  FILLER             PIC X(15) VALUE "ACCOUNT NUMBER".
           05  FILLER             PIC X(5) VALUE SPACES.
           05  FILLER             PIC X(10) VALUE "TYPE".
           05  FILLER             PIC X(5) VALUE SPACES.
           05  FILLER             PIC X(15) VALUE "OLD BALANCE".
           05  FILLER             PIC X(5) VALUE SPACES.
           05  FILLER             PIC X(15) VALUE "INTEREST".
           05  FILLER             PIC X(5) VALUE SPACES.
           05  FILLER             PIC X(15) VALUE "NEW BALANCE".
       01  WS-DETAIL-LINE.
           05  FILLER             PIC X(5) VALUE SPACES.
           05  DL-ACCT-NUM        PIC X(10).
           05  FILLER             PIC X(10) VALUE SPACES.
           05  DL-ACCT-TYPE       PIC X(1).
           05  FILLER             PIC X(14) VALUE SPACES.
           05  DL-OLD-BAL         PIC $$$,$$$,$$9.99.
           05  FILLER             PIC X(5) VALUE SPACES.
           05  DL-INTEREST        PIC $$$,$$$,$$9.99.
           05  FILLER             PIC X(5) VALUE SPACES.
           05  DL-NEW-BAL         PIC $$$,$$$,$$9.99.
       
       PROCEDURE DIVISION.
       MAIN-PROGRAM.
           PERFORM INITIALIZATION
           PERFORM PROCESS-ACCOUNTS
              UNTIL WS-EOF = "Y"
           PERFORM PRINT-SUMMARY
           PERFORM CLEANUP
           STOP RUN.
       
       INITIALIZATION.
           OPEN INPUT ACCOUNT-FILE
           OPEN OUTPUT REPORT-FILE
           MOVE FUNCTION CURRENT-DATE TO WS-DATE
           STRING "Interest Report - "
                  WS-YEAR "-" WS-MONTH "-" WS-DAY
                  INTO REPORT-LINE
           END-STRING
           WRITE REPORT-LINE
           MOVE WS-HEADING-LINE TO REPORT-LINE
           WRITE REPORT-LINE
           READ ACCOUNT-FILE
               AT END MOVE "Y" TO WS-EOF
           END-READ.
       
       PROCESS-ACCOUNTS.
           MOVE ACCT-NUMBER TO DL-ACCT-NUM
           MOVE ACCT-TYPE TO DL-ACCT-TYPE
           MOVE ACCT-BALANCE TO DL-OLD-BAL
           
           EVALUATE TRUE
               WHEN IS-SAVINGS
                   COMPUTE WS-INTEREST = ACCT-BALANCE * ACCT-RATE
               WHEN IS-CHECKING
                   COMPUTE WS-INTEREST = ACCT-BALANCE * ACCT-RATE * 0.5
               WHEN IS-LOAN
                   COMPUTE WS-INTEREST = ACCT-BALANCE * ACCT-RATE * -1
               WHEN OTHER
                   MOVE ZERO TO WS-INTEREST
           END-EVALUATE
           
           COMPUTE WS-NEW-BALANCE = ACCT-BALANCE + WS-INTEREST
           ADD WS-INTEREST TO WS-TOTAL-INTEREST
           ADD 1 TO WS-ACCOUNT-COUNT
           
           MOVE WS-INTEREST TO DL-INTEREST
           MOVE WS-NEW-BALANCE TO DL-NEW-BAL
           MOVE WS-DETAIL-LINE TO REPORT-LINE
           WRITE REPORT-LINE
           
           READ ACCOUNT-FILE
               AT END MOVE "Y" TO WS-EOF
           END-READ.
       
       PRINT-SUMMARY.
           MOVE SPACES TO REPORT-LINE
           WRITE REPORT-LINE
           STRING "Total accounts processed: "
                  WS-ACCOUNT-COUNT
                  INTO REPORT-LINE
           END-STRING
           WRITE REPORT-LINE
           STRING "Total interest calculated: "
                  WS-TOTAL-INTEREST
                  INTO REPORT-LINE
           END-STRING
           WRITE REPORT-LINE.
       
       CLEANUP.
           CLOSE ACCOUNT-FILE
           CLOSE REPORT-FILE.
