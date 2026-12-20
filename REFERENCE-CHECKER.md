# Reference Checker

A local full-stack demo for checking document references before a draft is published. Paste fictional text, scan markers like **[[OPS-101]]**, and review which references resolve, point to a retired document, have multiple matches, or are missing. The API can suggest a replacement, but it never edits the draft or a document.

## Try it in one minute

1. Download the repo with **Code → Download ZIP**, extract it, and open a terminal in the extracted folder. Run `python reference_checker.py --port 8001` (Python 3.10+; use **python3** if needed). No packages to install.
2. Keep the terminal running, then paste `http://127.0.0.1:8001` into your browser. This address is local to your computer. A fictional workshop draft is already loaded.
3. Click **Check references**. The sample contains one unique reference in each of the four states. Note that OPS-101 appears twice but is counted once.
4. Replace **[[SAF-100]]** with its suggested current ID, **[[SAF-210]]**, then scan again. Open the first scan from **Recent scans** to compare the two results.
5. The history survives a server restart. Stop the server with Ctrl+C. Use `python reference_checker.py --db demo.sqlite3 --port 8002` to select a different database and port.

## How the pieces fit

- **Browser:** HTML/CSS and vanilla JavaScript. Renders the catalog, findings and history; the server owns matching and validation.
- **API:** Python standard library. The resolver tries canonical IDs, then aliases; a retired ID returns the listed replacement. An alias with two targets stays ambiguous. Similar IDs are suggestions, never automatic matches.
- **Database:** SQLite stores the scan name, time, reference tokens, counts and findings. It does **not** store the full draft. SQL statements use parameters. Treat even the label and reference tokens as fictional.

| Endpoint | Purpose |
|---|---|
| GET /api/catalog | Return the fictional reference catalog and sample draft |
| POST /api/scans | Accept JSON with **label** and **text**, resolve references, save results |
| GET /api/scans | List the 20 most recent scans |
| GET /api/scans/{id} | Reload a saved scan |

Run **python -B -m unittest -v** to check matching, handling of bad requests, file-serving boundaries and persistence across a server restart.

## Scope

Standalone portfolio demo using a fictional catalog and original demo code. It does not import workplace files, connect to SharePoint, check live URLs, or use a company index. The server listens only on localhost. There is no login or multi-user security; do not expose it as a production service.
