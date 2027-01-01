# KapSync

KapSync is a local daily planner for a fictional senior-house pool. It tracks prep, training, kit returns, roll call and evening duties for one school date at a time. The default store is SQLite. The same schema can run on MySQL for the Class XII practical.

The sample day is 15 July 2026. Kabir has a physics revision due, an overdue hockey-stick return, and a mess duty while he is marked Event. That clash stays on the board until someone covers it.

This is an independent classroom demo inspired by residential life at Sainik School Kapurthala. Cadet names, attendance, duties and planner rows are fictional. Published house results are a partial archive from the sources listed below.

## Run

Python 3.9 or newer is required. From the project directory:

```bash
python3 app.py
```

On Windows use `py app.py`. You can also start **Start KapSync.command** on macOS or **Start KapSync.bat** on Windows. The app binds to `127.0.0.1` on a free port, prints the URL, and opens a browser unless you pass `--no-browser`. Keep the terminal open. Stop with Ctrl+C.

Opening `index.html` as a file does not start the API. Use the printed local address. Both `127.0.0.1` and `localhost` are accepted.

SQLite data is stored in `demo.sqlite`. To restore the sample, stop the app and rename that file.

## Use a school day

Pick a date in **School day**, or use the arrows. **Today** uses the computer calendar. A date with no roll-call rows starts unmarked. Opening a date does not insert attendance.

1. In **Roll call**, mark each cadet Present, Away or Event. Unmarked clears a mistake after any duty is released.
2. In **Duty board**, add a task and assign a present cadet who has no duty that day. Each cadet and each task can appear once per date.
3. **Change** transfers a job. **Release** removes it. If attendance changes after assignment, **Resolve** lists cover in rotation order: fewest earlier duties, then cadet number.
4. Each date keeps its own roll and assignments. **My day** shows the selected cadet’s duty for that date. The selected cadet is remembered in the browser.

## Sample day

**Sample day** opens 15 July 2026. It does not reset saved changes. The sample also includes 13 and 14 July so rotation counts are not empty.

1. On **My day**, mark the hockey stick returned. Kit on loan drops to zero.
2. Add a 30-minute prep session for 15 July 2026 and mark it done. Completed prep for that date goes from 20 to 50 minutes. Refresh to confirm the write.
3. Switch cadets to see a separate planner. Minutes count completed Prep and Training on the selected date. Open kit loans carry across dates.
4. On **Duty board**, choose **Resolve**. Dev has no earlier duties. Assign him, then open his planner.
5. **Honours** lists ten published results by house.

## MySQL practical

1. On MySQL 8.0.16 or newer, run [setup.sql](setup.sql) once. The database name remains `cadetday_xii`. If the six tables already exist, skip setup.
2. Run [reports.sql](reports.sql) before editing rows. Compare the 15 queries with [results.txt](results.txt). Use a fresh session for the transaction exercise.
3. Install the connector with `python3 -m pip install mysql-connector-python`. Start with `python3 app.py --mysql` and enter a local MySQL username and password. The account needs SELECT on the six tables, plus INSERT, UPDATE and DELETE on `muster`, `duty` and `planner`. The header should read MySQL.
4. Resolve the sample clash in the browser, then rerun query 5. An empty result means no assigned cadet is unavailable.

SQLite loads the statements in `setup.sql` after `USE cadetday_xii;`. MySQL keeps a separate data store from `demo.sqlite`.

## Schema

```mermaid
erDiagram
    CADET ||--o{ PLANNER : plans
    HOUSE ||--o{ CADET : includes
    HOUSE ||--o{ HONOUR : receives
    CADET ||--o{ MUSTER : attends
    MUSTER ||--o| DUTY : covers
```

| Table | Initial rows | What a row means |
|---|---:|---|
| planner | 7 | A prep session, training session or kit return |
| house | 7 | A house mentioned in the reports |
| cadet | 12 | A fictional member of the senior pool |
| muster | 36 | One cadet's status on one date |
| duty | 12 | One assignment on one date |
| honour | 10 | A reported award in one division |

Duty uses `(duty_day, task)` as the primary key and `UNIQUE (duty_day, cid)` so one cadet cannot hold two jobs on the same date. The foreign key requires a matching muster row, so a cadet must be marked before assignment. Python sends values as query parameters: `?` for SQLite and `%s` for MySQL Connector.

## Design notes

- Completed planner minutes are summed by category. Query 14 does this for Kabir across all dates. The dashboard filters the same totals to the selected school day. Kit rows always store zero minutes.
- A clash is stored on purpose. Availability can change after the duty list is made, so the old assignment stays visible until it is covered or released.
- Query 8 uses `LEFT JOIN` so cadets with no earlier duties sort first. `COUNT(d.task)` ignores the null from an unmatched join. `COUNT(*)` would count that placeholder row.
- Query 12 updates a duty inside a transaction and rolls it back. The app commits only after a successful write.
- Rotation counts every assignment before the selected date equally. It does not weight duty length.

## Tests

```bash
python3 test_http.py
python3 check_html.py
```

`test_http.py` starts a temporary local server and checks the request contract, localhost access, JSON errors, duty reassignment and planner writes. `check_html.py` checks that the page still contains the required controls.

## Limits

The server accepts only local Host and Origin values, JSON POST bodies up to 2048 bytes, and ISO dates. There is no login, multi-user lock, or audit log. Do not store real student records here.

House results are incomplete. They come from:

1. [The Tribune, annual function](https://www.tribuneindia.com/news/jalandhar/kapurthala-sainik-school-annual-function-azad-motilal-house-overall-champs-561541/amp) — three Best House awards and the NDA award.
2. [The Tribune, inter-house race](https://www.tribuneindia.com/news/jalandhar/nalwa-tagore-patel-houses-emerge-winners-in-kapurthala-sainik-school-cross-country-race-568906) — three cross-country and three kit layout results.
3. [School facilities](https://www.sskapurthala.com/facilities.php) — the residential house system.

## Community

[Join the Discord](https://discord.gg/yzRuSd8bgT) for setup help. Mention **KapSync** in **#app-support**. Use GitHub Issues for reproducible bugs and report security concerns privately.
