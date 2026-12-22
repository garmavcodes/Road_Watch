# RoadWatch — pothole grievance demo

A complete, local demonstration of a public grievance reporting system narrowed to **potholes only**. It covers a citizen reporting flow, optional photo and coordinates, status tracking, officer review, and relational storage.

## Scope taken from the supplied project materials

The presentation describes a community-focused civic issue portal with citizen accounts, an issue description, photo and location, citizen tracking, and an authority dashboard with Pending / In Progress / Resolved states. This demo keeps that workflow and restricts every reporting path and page to potholes, as requested. The reference presentation suggests CSS/JavaScript, a Python or Node backend, and MySQL; this build follows the user's stricter language constraint instead: Python, SQL, Java, and HTML. It uses the Python standard library and SQLite so it runs locally without package installation. HTML pages are rendered on the server, with no JavaScript or separate CSS files.

The attachments are project guidance. The user's pothole-only scope and four-language constraint are the implementation requirements for this demo.

## Features

- Citizen registration and sign-in with salted PBKDF2 password hashes.
- Pothole-only report form with title, details, street/landmark, optional latitude/longitude, and optional JPEG/PNG/WebP photo (5 MB limit).
- Private citizen report list with unique tracking codes and status.
- Officer dashboard with all reports, status filters, and status updates.
- SQLite schema, sample accounts, and three demo reports created on first launch.
- Java command-line officer utility for summary, listing, and status updates.
- HTML only in the user interface; accessible native forms, labels, and semantic page structure.

## Requirements

- Python 3.10 or later
- Java 17 or later (only for the optional Java console)
- `sqlite3` command-line tool (only for the optional Java console; Python's SQLite is built in)

## Run the website

From this directory:

```sh
python3 app.py
```

Open [http://localhost:8000](http://localhost:8000). Change the port with `PORT=8080 python3 app.py`. The app binds to `127.0.0.1` for local demonstration.

### Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Citizen | `citizen@demo.local` | `Citizen123!` |
| Officer | `admin@demo.local` | `Admin123!` |

Register a separate citizen account from the home page to try the new-report flow. Database file: `data/potholes.db`. Uploaded images are stored in `uploads/`.

## Java officer console

In another terminal, from this directory:

```sh
javac java/OfficerConsole.java
java -cp java OfficerConsole summary
java -cp java OfficerConsole list
java -cp java OfficerConsole status PTH-DEMO001 "In Progress"
```

An alternate database path can be supplied before the command. Status options are `Pending`, `In Progress`, and `Resolved`.

## SQL data model

`schema.sql` defines `users`, `reports`, and `sessions`. Reports reference their citizen, carry a unique tracking code, and constrain statuses to the three workflow values. The Python app applies the schema and seeds demo data on first run. It uses parameterized SQLite statements for user-supplied values.

## Demo walkthrough

1. Sign in as the demo citizen and open **Report a pothole**.
2. Submit a street/landmark, description, and optional image/coordinates.
3. Open **My reports** and note the `PTH-` tracking code.
4. Sign out and sign in as the demo officer.
5. Set the report to **In Progress** and then **Resolved** from the officer dashboard.
6. Sign back in as the citizen to see the updated status.

## Demo boundaries

This is intended for a local classroom demonstration. It is not configured for public internet deployment: there is no production HTTPS/reverse proxy, email verification, password reset, CSRF token, multi-officer permission model, image malware scanning, or automated GPS lookup. Coordinates can be entered manually. For a deployed system, add those protections and connect the service to the relevant municipal workflow. Never reuse the demo passwords.
