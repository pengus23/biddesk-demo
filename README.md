# BidDesk

**[Try all four demos in your browser](https://pengus23.github.io/biddesk-demo/).** No sign-in, Python or download needed for the live gallery. BidDesk and Reference Checker are browser-only previews there; their full Python and SQLite versions are in this repository.

A small full-stack portfolio demo: form an illustrative bid recommendation, explain the score, and save an assessment for review later. The browser UI sends JSON to a Python HTTP API, which validates the ratings, computes the outcome, and stores the record in SQLite. It needs no dependencies, accounts or network services.

## Start here

To run the full versions on your computer, choose **Code → Download ZIP** on GitHub and extract the whole folder first.

- **No Python needed:** Double-click `photo-storage-demo.html` or `configuration-simulator-demo.html` in the extracted folder. GitHub's file viewer shows the HTML source, not the running demo.
- **Python needed:** For BidDesk and Reference Checker, open a terminal in the extracted folder and run the command below first. Keep that terminal open. A `127.0.0.1` address only works on the computer running that server.

## More demos in this repo

| Demo | What to try | Run it |
| --- | --- | --- |
| **Reference Checker** | Scan a fictional draft for missing, ambiguous and retired references, then revisit its saved results. | Run `python reference_checker.py --port 8001`, then paste `http://127.0.0.1:8001` into your browser. [Guide and API](REFERENCE-CHECKER.md) |
| **Photo Storage Optimizer** | Compare image dimensions and file sizes without sending files anywhere. | Download [photo-storage-demo.html](photo-storage-demo.html) using GitHub’s **Download raw file** button, then open it in your browser. |
| **Routing Reliability Lab** | Compare fictional single-route and backup-route configurations with repeatable simulation and an exact benchmark. | Download [configuration-simulator-demo.html](configuration-simulator-demo.html) using GitHub’s **Download raw file** button, then open it in your browser. |

These are standalone demos using fictional examples. They are separate from the original workplace applications and contain no workplace source code, data, or links.

## Run BidDesk

1. From this directory, run `python app.py` with Python 3.10 or later. Use `python3` if that is the name installed on your machine.
2. With the server still running, paste `http://127.0.0.1:8000` into your browser. Select **Try a fictional example**, then **Assess and save**. The example gives **68/100, Review**.
3. Reload the page and check that the assessment is still in the log. You can select an older entry to view its explanation.
4. Press Ctrl+C in the terminal to stop. Repeat step 1 to open the same database. The optional flags `--port 8001` and `--db sample.db` choose another port or database file.

## How a decision is made

Rate project fit, team availability, and scope clarity from 0 to 4. The API applies fictional weights of 40%, 35%, and 25%, then rounds the weighted score to a whole number out of 100. A score of 70 or above is a Bid, 50–69 is Review, and below 50 is No bid. Zero availability always returns No bid. The browser displays the criteria from the API rather than maintaining a separate copy of the policy.

## API

| Method and path | Purpose |
|---|---|
| `GET /api/policy` | Get the rating criteria, weights, thresholds and availability rule. |
| `GET /api/assessments` | Get up to 50 saved records, newest first. |
| `GET /api/assessments/{id}` | Get a saved record or a JSON 404. |
| `POST /api/assessments` | Validate ratings, save the scored result, and return it with HTTP 201 and a Location header. |

Example JSON body for the POST:

```json
{
  "opportunity": "Riverside community hub",
  "ratings": { "fit": 4, "capacity": 1, "clarity": 3 },
  "notes": "Confirm staffing before committing."
}
```

The API, not the browser, is responsible for input validation and scoring. Malformed JSON returns 400; a well-formed payload with invalid fields returns 422. Each record stores the original ratings, optional notes, score, recommendation and creation time. Queries use SQLite parameters.

## Tests

```sh
python -B -m unittest -v
```

Tests cover thresholds and availability, invalid inputs, frontend asset delivery, creating and finding records over HTTP, and persistence when a second server instance opens the same temporary database. The tests do not touch a demo user's saved database. Running from the repo root also runs the Reference Checker tests.

## Scope

Local demo only. It binds to the loopback address and has no login, permissions system, migrations, or public hosting configuration. Keep all entries fictional. Before a real deployment, use a production server and add authentication, authorisation, deployment logging and a database migration plan.
