# DA.HEMA Intelligence - user guide

Written for you as the owner, step by step, using the exact names you see on screen.

# 1. First run

1. Unzip the project into a folder, for example D:\DA.HEMA.
2. Double-click start.bat.
3. The first run takes a minute or two: it installs what it needs and prepares the database. Leave the black window open.
4. The last line shows an address like http://127.0.0.1:8000. Open it in your browser.

If the black window closes by itself, open it again. If it prints a red message, read it: it names the thing that is missing.

# 2. Create your account

1. In the project folder, double-click create-owner.bat.
2. It asks for your email, your name, your organisation name, and your password twice.
3. The password must be at least 10 characters. Do not write it anywhere; keep it in your head.
4. The last lines show your organisation name and its code (for example clean-install-co) and your email. The code is not asked for anywhere on screen; you can ignore it.

Forgotten password: double-click reset-password.bat, enter the email and a new password.

# 3. Sign in

1. Open http://127.0.0.1:8000/login - the page is called Sign in.
2. Enter the email and password you created and press Sign in.
3. You land on Overview.

In the top bar there is an العربية button: it switches the whole site to Arabic, right to left.

# 4. The pages you have

- Overview - import files, clean data, analytics, audit trail.
- Executive dashboard - the management view and the forecast.
- Reports - build a report, download it, send it.
- Decisions - the purchase plan and approvals.
- Documentation - the technical documents page.

# 5. Import a file

1. On Overview, the Import data section is at the top.
2. Drag a CSV or Excel file into the box, or press choose a file.
3. If the file is Excel with more than one sheet, you are asked to pick one sheet or import every sheet at once.
4. Press Import. The file appears in the table below: name, rows, columns, quality, imported time, and an Open button.

Accepted formats: CSV and XLSX. The old xls format is not supported.

# 6. Read the quality report

Press Open on a file. You will see:

- Rows, columns, and a quality score.
- Missing cells and duplicate rows.
- Problems found - a plain-language list of what is wrong.
- A column table: column name, detected type, missing count, distinct count, and sample values.

# 7. Clean the data

On the same page:

1. Fill missing values - pick the column, then choose a constant, the column mean, or the most common value. Type the value if you chose a constant, then press Fill.
2. Every column has buttons: rename, drop, and a type menu if the type was detected wrongly.
3. Duplicate and incomplete rows: in the cleaning section, remove duplicates or remove incomplete rows.
4. Every action is recorded in Import history: time, rows kept, and the quality after cleaning.

# 8. Map the columns

In Column mapping you tell the app what each column means: Date, Revenue, Units, Stock on hand, Reorder level, Cost, Item, Region. Then press Save mapping.

This is what makes analytics, forecasts and the purchase plan work. If Cost is not mapped, margins show Not available instead of zero.

# 9. Analytics

Still on Overview, the Analytics section:

1. Set From and To, tick Compare with the previous period, press Apply.
2. Each card shows the number, what it means, the formula, and the columns it was computed from.
3. Below them is the Monthly trend chart.
4. If a figure cannot be computed it says Not available - never zero.

Press any figure to see the rows behind it.

# 10. Executive dashboard

1. Open Executive dashboard.
2. Choose the file and the period, press Apply.
3. You get the figure cards, the monthly trend, the top items, and a line at the bottom naming the source file.
4. To keep this state: type a name and press Save this view. It appears as a chip you can reopen with one click, with a delete button on it.

# 11. Forecasts

At the bottom of the same page, the Forecast section:

- Three methods are tried, and each one is scored on months it never saw while it was being calculated.
- The one with the lowest error is used, and its error is printed beside it.
- The forecast comes with a low and a high value: a range.
- One line says it plainly: a forecast is a projection with an error, not a fact.
- With less than six months of data there is no forecast, and the page says the history is not enough.

# 12. Make a report

1. Open Reports.
2. Choose the file, type a report name, set From and To if you want a period, press Generate.
3. The report appears in Saved reports: name, file, period, when it was made, how many figures, and its buttons.

A report keeps the figures from the moment it was made. If the data changes later, the report still shows its own numbers.

# 13. Download a report

Beside each report, three buttons:

- CSV - a simple table that opens in Excel.
- XLSX - an Excel file with three sheets: Summary, KPIs, Forecast.
- PDF - a full PDF with the figures, their definitions, the formulas, and the forecast.

# 14. Send a report by email

1. Type the address in the Send to field above the table.
2. Press Email beside the report.

Sending needs mail settings in the .env file. If they are not set, the page says sending is not configured and downloads a ready email file (eml) that you open in your mail program and press Send.

To set sending up once:

1. Open .env in the project folder with Notepad.
2. Add these lines at the end. In DAHEMA_SMTP_USER and DAHEMA_SMTP_FROM put your email, and in DAHEMA_SMTP_PASSWORD paste the Google app password (16 characters from your Google account settings, not your normal password).

DAHEMA_SMTP_HOST=smtp.gmail.com
DAHEMA_SMTP_PORT=587
DAHEMA_SMTP_USER=
DAHEMA_SMTP_PASSWORD=
DAHEMA_SMTP_FROM=
DAHEMA_SMTP_STARTTLS=true

3. Save, close the black window and start start.bat again.

# 15. Decisions and approvals

1. Open Decisions.
2. Choose the file, type the budget and the storage limit, press Run.
3. You see: the solver status, the objective value, the planned margin, the planned spend, which constraint stopped the plan (budget or storage), and a table of quantities per item.
4. Under the table, a line tells you what 10% more budget or 10% more storage would add.
5. Press Propose as a decision. It moves to Decision records as proposed.
6. Someone with approval rights presses Approve or Reject. Once decided it cannot be changed.

Who can approve: owner, administrator and executive. An analyst can propose but not approve.

# 16. Invite someone

1. There is no invitations page yet. Use the /docs page: open it, choose POST /api/v1/invitations, fill in the email and the role, press Try it out.
2. It returns a link like /invite/xxxx - send that link to the person.
3. They open it, type their name and a password of at least 10 characters, and they are in.
4. Roles: owner everything, administrator management, executive reads and approves, manager data and operations, analyst data, forecasts and optimisation, viewer read only.

# 17. If something goes wrong

- A red message in the black window: read the last two lines, they name what is missing. Run start.bat again and it installs it.
- Forgotten password: reset-password.bat.
- The site will not open: check the black window is still running, and open the address printed in it exactly.
- A figure says Not available: the column it needs is missing or not mapped. Map it in Column mapping.
