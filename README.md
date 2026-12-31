# Wordlings

Wordlings is a dictionary for the things families say. In one household, **doorway tax** means ten extra minutes spent saying goodbye. In another, it means the cuddle the dog expects every time someone walks in.

**Phase 4** includes the sketchboard dictionary, sign-in, private stories, public submissions, moderator review, usage marks, helpful votes and private bookmarks. The starter phrases, contributors and counts are fictional. New entries and activity persist in local PostgreSQL. No hosted database or API key is required.

## Run it locally

Both downloads contain the entire project, including earlier phases. In a fresh folder containing your download, choose **one** command.

```sh
git apply Wordlings-Phase-4.txt
# Or, if you downloaded the compressed archive instead
tar -xzf Wordlings-Phase-4.tar.gz
```

Enter the resulting `Wordlings` folder. You can test it there before merging into your repository. Upgrading from Phase 2 or 3? Back up important data and reuse the same Compose project name and volume. The migration runs automatically.

Install Docker with Compose v2. From the folder containing `compose.yaml`, run

```sh
docker compose up --build
```

Open [Wordlings](http://127.0.0.1:8080) once the web service starts. Compose creates a PostgreSQL volume, runs the migration, inserts the examples and starts Gunicorn. The migration container should exit with code 0. Future starts reuse the volume and skip existing entries.

### Publish a phrase with two accounts

1. Open **Menu → Create account**. Choose a public username and a unique passphrase of 15 or more characters. Under **Add a phrase**, try *Kitchen intermission* with the meaning “A pause in the movie while everyone goes for snacks.” Add a fictional private story.
2. Check the public preview. Only the phrase, language, meaning, optional example and username will be public. If the spelling already exists, compare its meanings first. Submit yours and check **My words** for its status. Guests cannot find it yet.
3. In a private browser window register a second account called `ReviewerName`. From another terminal in the project folder, give that account review access.

```sh
docker compose run --rm --no-deps migrate flask --app wordlings set-moderator ReviewerName
```

4. Reopen **Menu → Review phrases** with the second account. Approve *Kitchen intermission*, then search for it as a guest. Alternatively, reject a new submission with a reason and check the feedback in the author's **My words**. A reviewer cannot decide their own submission or see anyone else's story.
5. On a published meaning, try **We say this too**, **Helpful** and **Save**. Toggle any one again to undo it. Usage adds the meaning to **My words**. Helpful counts votes. Saving puts the meaning in **Saved** privately. The totals count accounts, so two family members can each add one mark.

To remove review access, use `set-moderator --remove ReviewerName` in the same command. Seed users cannot sign in. The review queue starts with two fictional pending entries.

### Test private stories

1. Search for **Doorway tax**, choose the meaning about saying goodbye and click **My private story**.
2. Choose **Create account**. Pick a username and a unique passphrase of at least 15 characters. The story opens on the same meaning. Save a fictional memory.
3. Click **My words** to see the saved entry. You can reopen it, revise it, delete it, or return to the public meaning. Switching to the dog meaning opens a separate story.
4. Sign out. Create a different account and open the first meaning. The new account starts with a blank story. Signing back in with the first username restores the original note.

### Explore as a guest

- **Search** for [Doorway tax](http://127.0.0.1:8080/search?q=Doorway+tax). Compare the meanings in List, then switch to Galaxy. Choose **Another meaning** or select a cutout.
- **Try a description.** Search for “stuck saying goodbye” to match a public example. Try “dorway tax” for spelling tolerance.
- **Explore.** Catch a meteor, choose **Surprise me**, or open **Menu → All phrases**. Hover or focus to hold the meteors still. The pause button and the system reduced-motion preference control movement.
- **Share.** Open the [dog meaning](http://127.0.0.1:8080/meaning/add5c57e-6041-5020-9989-d797abbb8ff2) directly or copy its link from the definition card. Links refer to the local host while running locally.
- **Check visibility.** Before approving any demo entries, search for “Pancake moon” or “doorstep broom”. Both belong to pending entries and should return no matches. The [pending third meaning](http://127.0.0.1:8080/meaning/1fa4772c-a470-553e-b32d-3a41e649cb94) should return HTTP 404.

Press `/` to focus search and Escape to return home. Use Ctrl+C to stop the foreground services. Run `docker compose down` to remove the containers and keep the data. If 8080 is occupied, copy `.env.example` to `.env`, change `WORDLINGS_PORT` and open that port instead. Use `docker compose ps -a` and `docker compose logs db migrate web` for troubleshooting.

The included credentials are local development defaults. PostgreSQL has no published host port. The app listens on the host loopback address. Use a private local instance for this demo. Changing the owner password in the environment after the first start does not change it inside an existing database.

## Where the database lives

Compose starts PostgreSQL 17 in its own container. Its named volume `dictionary` is normally called `wordlings_dictionary`. It stays on the machine running Docker. A normal stop or rebuild preserves the data. **Removing the volume deletes the local database.** Each separate installation has its own accounts and stories.

If you host Wordlings later, deploy Flask and the built frontend together and connect Flask to a shared PostgreSQL database. The host needs the extensions and database grants in the [development notes](docs/development.md). A managed database is optional. Hosted deployments need HTTPS, persistent secrets, backups and a reviewed role setup.

## How a lookup works

```mermaid
flowchart LR
    UI[React + TypeScript] -->|GET /api/terms| API[Flask]
    API -->|Public reader| V[Approved meanings]
    API -->|Member login| S[Session and writer checks]
    V --> D[(PostgreSQL)]
    S --> D
```

The homepage requests compact labels for the meteors. Search runs on submit. Both views share the same result set and selection. The galaxy displays up to seven meanings at a time, while the list can page through all matches. Related phrases are separate from the match count.

The demo has **15 public spellings, 16 published meanings and 2 pending meanings**. Each definition has its own examples, contributor, review status and counts. A public term can therefore have a new meaning under review without hiding its approved meanings. An unpublished term has no public page.

| Path | Contents |
| --- | --- |
| `frontend/src` | React components, TypeScript API client, canvas drawing and styles |
| `frontend/public` | Paper cutouts, local fonts and font licenses |
| `backend/wordlings` | Flask factory, route schemas, PostgreSQL queries and demo fixtures |
| `backend/migrations` | Alembic revisions, schema, row policies, triggers and views |
| `docs/openapi.json` | Checked-in API contract used to generate TypeScript types |
| `backend/tests`, `frontend/tests` | PostgreSQL integration checks and browser tests |

See [Development notes](docs/development.md) for endpoints, database design, testing and local development.

## Bring the project into an existing repository

Work on a branch with a clean working tree. Review the extracted source alongside your existing project. Copy the contents of `Wordlings/` into the intended app root, including the dotfiles and `.github/workflows`. Keep your repository's `.git` directory and any local `.env` file. Compare any existing configuration before merging. The archives contain source and migrations only. They do not include live accounts, database files or dependencies.

## Scope and next steps

- This version uses username and passphrase sign-in. It has no email recovery. Use fictional stories during development. The app restricts access to each writer, but a database administrator or anyone with a database backup can read the stored text.
- Phase 5 adds opt-in meaning search through an embeddings API. Current results use PostgreSQL keyword and spelling matches. No story or search is sent to an AI service.
