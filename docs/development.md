# Development notes

## API

The built site and API share an origin. See the [live contract](http://127.0.0.1:8080/api/openapi.json) or [its checked-in copy](openapi.json). UUIDs identify terms and definitions independently.

| GET route | Response |
| --- | --- |
| `/api/health` | Checks access to the public view |
| `/api/discover` | Up to 24 random short labels, one per term |
| `/api/terms?q=doorway+tax` | Ranked meanings in `items` and a nullable `next_cursor` |
| `/api/terms/{term_id}` | Approved meanings for one spelling and language |
| `/api/definitions/{definition_id}` | One public meaning and its examples |
| `/api/definitions/{definition_id}/related` | Up to six other terms ranked by stored embedding similarity, or shared vocabulary when the selected entry lacks a vector |

Leave `q` empty to browse. Its maximum length is 200 characters. Set `limit` between 1 and 50 (default 24). Pass the last response's `next_cursor` as `cursor` with the same query until it is null. A missing or unpublished meaning returns 404. Invalid query parameters return 422. Database failures return 503.

The spelling normalizer applies Unicode NFKC, case folding and space or dash normalization. The query ranks exact spellings, prefixes, substrings, definition and example text, then trigram similarity and English full-text matches. Related results use overlapping English word stems. The demo ranks a small dataset on each request. Benchmark with larger data before scaling or choosing additional indexes.

See [Meaning search](meaning-search.md) for `GET /api/search/options`, `POST /api/search/meaning`, background indexing, model configuration and the benchmark.

## Sessions and private data

The React app opens a paper dialog on top of the selected meaning. It retrieves the viewer and CSRF token when the dialog opens. Use the returned cookie and send the token in `X-CSRFToken` for each POST, PUT, PATCH and DELETE. Refresh the token from the response when signing in or out. JSON fields are case-sensitive.

| Method and route | Request and result |
| --- | --- |
| GET `/api/auth/me` | Returns `user` or null and a CSRF token for guests and members |
| POST `/api/auth/signup` | `username` and `password` create a member and start a session |
| POST `/api/auth/login` | Same fields. Starts a fresh session |
| POST `/api/auth/logout` | Revokes this session and returns the guest identity |
| GET `/api/me/words` | My submissions, usage marks and stories, combined by meaning, with status and any rejection feedback. Pages of 25, newest activity first, with `cursor` and `next_cursor` |
| GET `/api/me/stories/{definition_id}` | My story or null for a public meaning or my own proposal |
| PUT `/api/me/stories/{definition_id}` | `story` holds 1 to 1,500 characters. Creates or revises the signed-in writer's story |
| DELETE `/api/me/stories/{definition_id}` | Removes only the current writer's story. Returns 204 |

Registration uses 3–32 ASCII letters, numbers or underscores for a username and 15–128 characters for a passphrase. The unique username index is case insensitive. Werkzeug hashes passwords with scrypt. Seed accounts cannot sign in. The API limits registration and login together to 30 attempts per client address per minute. A reverse proxy needs a trusted client-address configuration before public deployment.

Flask-Login uses a random session token in a signed, HTTP-only, SameSite Lax cookie. PostgreSQL stores the token digest and expiry. A session lasts up to 12 hours. Sign-out deletes its database record. Flask-WTF checks CSRF tokens. Private responses use `Cache-Control: private, no-store`. Closing the notebook removes the story from React state. A session change signals other open tabs on the same origin to close the notebook.

Local Compose runs over HTTP on the loopback interface and sets `COOKIE_SECURE=0`. Native HTTP development uses the same setting. For HTTPS set `COOKIE_SECURE=1`. The local Gunicorn process preloads the app so its workers share a random signing key. Restarting the service signs users out unless you set a persistent `SECRET_KEY`. Generate a unique value with `python3 -c 'import secrets; print(secrets.token_hex(32))'` and store it in an untracked environment file or secret manager. A restart never erases accounts or stories.

## Contributions and review

These routes use the signed-in account. Guests can read aggregate counts. The three actions take an empty request body. PUT sets a mark and DELETE clears it. Repeating either request leaves the same state.

| Method and route | Behavior |
| --- | --- |
| GET `/api/definitions/matches?display_text=Doorway+tax&language_tag=en` | Return up to 25 published meanings for the same normalized spelling and language |
| POST `/api/definitions` | Accept `display_text` (90 characters), `language_tag`, `body` (500), optional `example` (400) and optional private `story` (1,500). Return 201 with the pending definition ID |
| GET `/api/me/definitions/{id}` | Public usage and helpfulness totals plus the current viewer's three flags. All flags are false for guests |
| PUT or DELETE `/api/definitions/{id}/usage` | Count one account toward usage and show the phrase in My words, or undo the mark |
| PUT or DELETE `/api/definitions/{id}/vote` | Mark a meaning helpful or remove the vote |
| PUT or DELETE `/api/definitions/{id}/bookmark` | Privately save a meaning or remove it from Saved |
| GET `/api/me/bookmarks` | My saved public meanings, newest first, in pages of 25 |
| GET `/api/moderation/pending` | Moderators only. Return up to 25 pending submissions from other authors, with spelling, language, meaning and examples |
| PATCH `/api/moderation/definitions/{id}` | Moderators only. Send `{"decision":"approve"}` or `{"decision":"reject","reason":"Please explain when you say this."}`. A rejection requires a reason of up to 400 characters |

The server uses one transaction to find or create the term, insert the pending meaning and example, and write the private story separately. Any failure rolls back the whole transaction. The public preview never includes the story. The server checks for an identical approved meaning or one already pending from the same writer. Other people's drafts remain undisclosed.

PostgreSQL locks the term during review. A conditional update only accepts a pending row and prevents self-review. Two reviewers deciding the same submission get one success and one HTTP 409. An approval appears on the next public lookup. Feedback on a rejection is visible to the author in My words. For local role assignment, follow the [two-account walkthrough](../README.md#publish-a-phrase-with-two-accounts).

## Database

PostgreSQL holds eleven application tables plus Alembic's revision marker. Each normalized spelling can have several definitions. A story is keyed by the pair `(user_id, definition_id)`. Two people can write about the same meaning and one person can write about both meanings independently.

| Tables | Purpose |
| --- | --- |
| `users` | Usernames, password hashes and member or moderator roles |
| `web_sessions`, `auth_limits` | Session digests and expiry, short-lived sign-in counters keyed by a digest of the client address |
| `terms`, `definitions`, `examples` | Spelling per language, independently reviewed meanings and example sentences |
| `private_stories` | The writer's text and last update time |
| `usage_marks`, `votes`, `bookmarks` | One independent row per account and meaning for each action. Only aggregate usage and helpfulness totals are public |
| `definition_embeddings` | A cached vector and input fingerprint per model and public definition |

### What each connection can do

- The migration job uses the owner connection. It installs `pg_trgm` and `vector`, applies Alembic revisions, inserts fictional records with stable IDs and provisions three service roles. Reruns leave existing definitions alone.
- Public Flask handlers use `wordlings_reader` and the `public_dictionary` and `searchable_embeddings` views. This connection has no access to stories, sessions or unpublished text.
- Only `wordlings_indexer` receives access to the public content projection and the guarded `store_embedding` function among the three runtime roles. The indexer has no access to users, sessions or stories.
- Account handlers use `wordlings_member`. It can register users with the default member role, call the single-account login function, manage sessions and read the public view. It cannot grant a role or read the raw definitions table. The views `my_submissions` and `reviewable` restrict unpublished results to the current author or an eligible moderator. The functions `submit_meaning` and `decide_meaning` handle privileged writes and take no private story fields. Row policies limit marks, votes and bookmarks to the acting account.
- For each private transaction Flask resolves a session, sets `app.viewer_id` with a bound parameter and filters on that same user. PostgreSQL's row-level security policy independently filters private stories. The viewer setting expires at the end of the transaction. A moderator has identical story permissions. A withdrawn meaning loses its public label and body in the private notebook, while the writer keeps the editable note.

The backend is trusted to set the viewer correctly. The browser never receives a database password. Stories are plain text inside PostgreSQL. Protect access to database administration, storage and backups. Do not send stories to analytics or AI providers.

### Migrations and local inspection

`0001_dictionary` is the original schema. `0002_accounts` adds session storage, request counters, an indexed notebook and restricted authentication functions. `0003_community` activates the existing community tables with new row policies, views and functions. `0004_meaning` adds per-model vector dimensions, a content freshness check and a guarded indexing function. Downgrading this revision discards derived Phase 5 vectors. Run `grant-reader`, `grant-member` and `grant-indexer` after upgrading. Compose does this automatically. Downgrading the accounts revision drops active sessions. Downgrading to the base revision removes the dictionary tables.

These commands inspect the running local stack without printing story contents.

```sh
docker compose exec db psql -U postgres -d wordlings -c 'SELECT * FROM alembic_version'
docker compose exec db psql -U postgres -d wordlings -c 'SELECT count(*) FROM public_dictionary'
docker compose exec db psql -U postgres -d wordlings -c 'SELECT count(*) FROM private_stories'
```

If moving to hosted PostgreSQL, verify both extensions, review privileges for creating roles and installing functions, then provision the three service roles using the provider's administration tools if needed. Back up the local database separately before moving data. A deployment with a new database starts without your local users or stories.

## Test the running stack

Start the web service from the repository root. Run the remaining commands after [health](http://127.0.0.1:8081/api/health) returns OK. Use a dedicated test stack. Python tests send requests through the reader and member connections. A separate owner connection provisions temporary fixtures, assigns a test moderator, simulates withdrawal and cleans up those fixtures. The web service never receives this owner connection. Browser tests create sample accounts. The example uses a separate volume and port so testing leaves your development notebook alone.

```sh
# Use the default local provider and a new test volume.
WORDLINGS_PORT=8081 docker compose -p wordlings-test up -d --build web
WORDLINGS_PORT=8081 docker compose -p wordlings-test run --rm --no-deps --build indexer flask --app wordlings index-meanings
WORDLINGS_PORT=8081 docker compose -p wordlings-test run --rm --no-deps --build tests
```

For the UI checks, use Node.js 24 with the stack running. The tests target Chromium at 1366, 390 and 320 pixels. Set `BASE_URL` if the app runs on a different port.

```sh
cd frontend
npm ci
npm test
npm run build
npx playwright install chromium
BASE_URL=http://127.0.0.1:8081 npm run test:e2e
cd ..
docker compose -p wordlings-test down
```

The GitHub Actions workflow runs these checks on pushes and pull requests. Pytest compares the live API schema to the snapshot. CI regenerates the TypeScript definitions and checks for drift.

## Edit the app

For quick UI changes, keep the stack running and run `npm run dev` from `frontend`. Vite proxies requests under `/api` to the built service on port 8080. Use `API_ORIGIN` to override it. Rebuild the Compose services for backend changes.

For native development set `INDEXER_URL` and `INDEXER_PASSWORD` for the `wordlings_indexer` role. Use Python 3.12, a dedicated PostgreSQL database with both extensions available, and Node.js 24. Set `OWNER_URL`, `READER_URL` and `MEMBER_DATABASE_URL` using `postgresql+psycopg://` URLs. The reader and member URLs should use `wordlings_reader` and `wordlings_member` with their corresponding `READER_PASSWORD` and `MEMBER_PASSWORD` values. Use URL-safe credentials. From the project root, build the frontend first and then start the API.

```sh
(cd frontend && npm ci && npm run build)
cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
DATABASE_URL="$OWNER_URL" flask --app wordlings db upgrade
DATABASE_URL="$OWNER_URL" flask --app wordlings seed-demo
DATABASE_URL="$OWNER_URL" READER_PASSWORD="$READER_PASSWORD" flask --app wordlings grant-reader
DATABASE_URL="$OWNER_URL" MEMBER_PASSWORD="$MEMBER_PASSWORD" flask --app wordlings grant-member
DATABASE_URL="$OWNER_URL" INDEXER_PASSWORD="$INDEXER_PASSWORD" flask --app wordlings grant-indexer
TEST_INDEXER_URL="$INDEXER_URL" TEST_ADMIN_URL="$OWNER_URL" TEST_DATABASE_URL="$READER_URL" TEST_MEMBER_DATABASE_URL="$MEMBER_DATABASE_URL" python -m pytest -q
COOKIE_SECURE=0 DATABASE_URL="$READER_URL" MEMBER_DATABASE_URL="$MEMBER_DATABASE_URL" flask --app wordlings run --port 8080
```

Native mode defaults to words only. For local inference install `requirements-local.txt`, set `MODEL_DIR` to an absolute directory outside the repository, run `python fetch_model.py "$MODEL_DIR"`, then export `AI_PROVIDER=local` and `MODEL_DIR`. Run `DATABASE_URL="$INDEXER_URL" flask --app wordlings index-meanings --watch` in a second terminal with the same settings and restart Flask.

After changing route schemas, regenerate the contract from the repository root with the backend virtual environment active. Exporting the contract only initializes the application.

```sh
(cd backend && DATABASE_URL=postgresql+psycopg://localhost/wordlings flask --app wordlings export-openapi ../docs/openapi.json)
(cd frontend && npm run generate && npm run check)
```
