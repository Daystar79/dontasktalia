# Don't Ask Talia

Talia's static multipage website, with **Bad Advice with Talia** and a **public journal**. It keeps the porch-light, film-camera design and identifies Talia as a fictional, synthetic character.

## Preview and edit

The finished site is committed in `public/`. Serve it directly with any static file server. For example:

```sh
python3 -m http.server 8000 --directory public
```

Visit `http://localhost:8000`. The journal and complete advice archive are readable without JavaScript. The topic picker, lantern, and mobile menu use JavaScript.

After editing templates, content, or assets, run `python3 build.py` locally with Python 3.10+ and commit the refreshed `public/` files with the source changes.

## Page structure

- `/` — a shorter welcome page with links to the main rooms.
- `/bad-advice/` — topic picker, complete advice archive, and comedy notebook.
- `/journal/` — public journal.
- `/ask/` — Ask Talia, with a private submission queue and approved public answers.
- `/about/` — introduction, synthetic disclosure, body-model snapshot, and how it works.
- `/contact-sheet/` — the 36-frame contact sheet.
- `/taste/` — music and movies.
- `/letters/` — the public letter.
- `/book/` — the book and prequel information.

Edit page content in `templates/<page>.html`. The shared head, header, navigation slot, and footer live in `templates/layout.html`; navigation labels and page metadata live in `build.py`. CSS and JavaScript are shared, with page-specific features initialized only where present. The light setting carries between pages. Old homepage section bookmarks redirect to the matching page when JavaScript is available.

## Publish a journal entry

Edit `content/journal.json`. It starts empty; no journal entries have been invented for Talia. Add entries using this shape, replacing the example with approved writing:

```json
[
  {
    "slug": "a-title-for-the-entry",
    "date": "2026-11-26",
    "title": "An entry title",
    "paragraphs": ["First paragraph.", "Second paragraph."],
    "published": true
  }
]
```

Only entries with `published: true` appear. Dates use `YYYY-MM-DD`; slugs must be unique, lowercase, and hyphenated. Entries appear newest first and have permanent links such as `/journal/#journal-a-title-for-the-entry`. Titles and paragraphs are plain text, not HTML or Markdown. A human author should review Talia's writing before setting `published` to `true`.

After editing content, run `python3 build.py` and commit the updated `public/` files. There is no online editor or automatic connection to Talia's runtime.

## Update Bad Advice

Edit `content/advice.json`, an array of objects with `topic` and `text` fields, then rebuild. Topics populate the picker automatically. The eight initial bits come from the existing page; they are prewritten comedy, not generated replies. The existing skit notebook stays in `templates/bad-advice.html`.

## Cloudflare Pages

`wrangler.toml` pins the Pages project name and build output directory. Git-connected deploys should use:

- Production branch: `main`
- Root directory: repository root
- Framework preset: None
- Build command: leave blank
- Build output directory: `public` (set in `wrangler.toml` as `pages_build_output_dir`)

For direct upload, upload the contents of `public/`. This directory contains only the served files. Templates, source content, and unpublished journal entries stay outside the deployment.

## Ask Talia

The archive is static. The question form appears only after adding its public Turnstile site key. The Git-connected Pages deployment also includes the single Function at `/api/ask`.

### One-time Cloudflare setup

1. The production D1 database `dontasktalia-ask` is bound as `ASK_DB` in `wrangler.toml`. From an authenticated Cloudflare session, apply its migration using `npx wrangler@4 d1 migrations apply dontasktalia-ask --remote`.
2. Create a Turnstile widget for the production hostname and any preview hostname you intend to test. Set its secret as `TURNSTILE_SECRET_KEY` in the Pages project's encrypted secrets. Set a separate random secret of at least 32 characters as `ASK_IP_HASH_KEY`, for example using `openssl rand -hex 32`. Preview and production settings should use separate databases and secrets if both accept submissions.
3. Set only the public widget site key in `content/ask-settings.json`. Run `python3 build.py`, commit the updated source and `public/`, and deploy through the existing Git-connected Pages project. Keep the Cloudflare build command blank. Test a submission on the configured hostname and confirm it is pending in D1.

### Review, publish, and tidy

- Work the private queue in D1 Studio. Share only the pending question, topic, and optional name with Talia for review. Record the answer and its timestamp by setting `status` to `answered`, without filling the approval fields. Use `skit_flag` to track candidates independently. Obtain separate permission before quoting or crediting a visitor in a skit.
- After Rob approves an explicit set of answered IDs, set `approved_at` (an ISO UTC timestamp) and `approved_by` for those IDs only. To revise an approved answer, clear both approval fields and get the revised pair approved before exporting it again.
- Run `python3 scripts/export_ask.py` using authenticated Wrangler access. It selects only approved, answered pairs and writes only the public question, answer, name, and approval date. Review the diff in `content/ask-pairs.json`, then run `python3 build.py` and commit the JSON and refreshed `public/`. Pending and declined questions, private IDs, and IP hashes stay in D1.
- During periodic queue review, remove pending questions after 90 days and declined questions after their UTC submission day. Clear IP hashes on older rows. Keep today's rows and hashes until the UTC day ends so deleting a question cannot reset its submission limit.

Example tidy for D1 Studio:

```sql
DELETE FROM questions
WHERE (status = 'pending' AND created_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-90 days'))
   OR (status = 'declined' AND substr(created_at, 1, 10) < date('now'));

UPDATE questions SET ip_hash = NULL
WHERE ip_hash IS NOT NULL AND substr(created_at, 1, 10) < date('now');
```

## Checks

```sh
python3 -m unittest -v
node --check script.js
node test_script.js
```
