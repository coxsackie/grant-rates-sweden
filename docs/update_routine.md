# Update routine

The data and the dashboard are updated **twice a year, in January and July**.

- **January:** the previous year is then complete.
- **July:** this adds the spring decisions, including most large calls.

Both updates fetch everything again from 2016. The funders sometimes change older applications, for example amounts and organisations, and a full fetch catches those changes.

## Steps

1. **Run the update.** It takes about 40 minutes. The computer must stay awake and online.

   ```bash
   ./update.sh
   ```

   The script fetches all data, rebuilds the database and runs all checks and tests. A log with counts only is saved in `../anslag-privat/logs/`. It ends with `RESULT: OK` or `RESULT: FAILED`.

2. **If it failed,** read the log. Common causes:
   - The VR server returned errors. Run `./update.sh` again; completed periods are skipped.
   - A test compares results with expected values that changed with the new data. Look into the change before adjusting the test.

3. **Look at the comparison with the previous version.** It is printed by `src/03b_jamfor_versioner.py`. New decisions should appear mainly in the latest year. If older years change by more than 1 % or 20 applications, a warning is printed. Find the reason before publishing.

4. **Review the dashboard locally.** Open `web/build/test.html` through a local web server:

   ```bash
   cd web/build && python3 -m http.server 8798
   ```

   Then go to <http://127.0.0.1:8798/test.html>. Check the fetch date, the period, the totals and a few tabs. Compare `results/funds_recipients.csv` with the shares quoted in the method text (`docs/method.md` and `web/page/index.html`, "Granted funds") and update the text if they have changed.

5. **Publish:**
   - Upload the files in `results/dashboard/` to the dashboard and update its data sources.
   - Publish the GitHub Pages version with `web/publicera_pages.sh`. It rebuilds the page and replaces the site repository `coxsackie/grant-rates-sweden-site`.
   - Update the version and date under Status in `README.md`, and add an entry to `CHANGELOG.md`.
   - Commit and push to GitHub.

## Reminder

A scheduled task in the Claude desktop app runs on 15 January and 15 July. It starts the update, reports the result and waits for approval before anything is published. Scheduled tasks run only while the app is open and the computer is awake. If the app was closed on the day, the task runs the next time the app is opened.
