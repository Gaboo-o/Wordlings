# Wordlings

Wordlings is a dictionary for the things families say. In one household, **doorway tax** means ten extra minutes spent saying goodbye. In another, it means the cuddle the dog expects every time someone walks in.

Search by spelling or describe a situation in your own words. Explore the same results in a paper galaxy or a list. Each definition has its own usage count, bookmarks, helpful votes and private stories. Community submissions go through review.

- **Run locally** with Docker, PostgreSQL and a multilingual model on your CPU. No provider account is needed.
- **Deploy a portfolio demo** with the [Phase 6 walkthrough](docs/deployment.md). A single Render service serves the React app and Flask API. A separate Neon project stores the demo data. Cloudflare Workers AI is optional.
- **See the measurements** in the [search evaluation](docs/meaning-search.md). On 30 fixed descriptions of fictional entries, local semantic search placed the expected meaning first 27 times and in the top three all 30 times. The hosted model has its own behavior.

## Run it locally

Install Docker Engine and Compose v2. Run the commands in the repository root, where `compose.yaml` lives. On a Linux system that requires elevated Docker privileges, prefix Docker commands with `sudo`. Use your normal user for Git.

Run these commands from a checkout of the current source. If you already have a local dictionary, back it up and keep the same Compose project name, credentials and volume.

```sh
docker compose up --build -d
docker compose ps -a
docker compose logs --tail=20 indexer
```

The first build downloads around 130 MiB of model files plus dependencies. The image caches those files for subsequent builds. The migration job upgrades PostgreSQL, seeds the fictional dictionary, provisions the service roles and exits with code 0. The web service and indexer run independently. The indexer checks for newly approved meanings once a minute. Word matching stays available as the index warms up.

### Try it in one minute

1. Open [Wordlings](http://127.0.0.1:8080). Choose **Words** and look up **Doorway tax**. Compare the two definitions.
2. Choose **Meaning**, replace the search text with *We say goodbye and nobody leaves*, and press Enter. The goodbye meaning should appear first.
3. Try *Meu cachorro exige um abraço quando volto para casa.* The dog meaning should now be near the top. Choose List to compare matches, or choose a cutout to explore related meanings in the galaxy.
4. Open a definition’s direct link to share it. Meaning searches stay out of the link and disappear after refresh.

See the [search walkthrough](docs/meaning-search.md) for model settings, cost controls, privacy, benchmark results and a guided code tour.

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

Press `/` to focus search and Escape to return home. Run `docker compose down` to remove the containers and keep the data. If 8080 is occupied, copy `.env.example` to `.env`, change `WORDLINGS_PORT` and open that port instead. Use `docker compose ps -a` and `docker compose logs db migrate web indexer` for troubleshooting.

The included credentials are local development defaults. PostgreSQL has no published host port. The app listens on the host loopback address. Use a private local instance for this demo. Changing the owner password in the environment after the first start does not change it inside an existing database.

## Where the database lives

Compose starts PostgreSQL 17 in its own container. Its named volume `dictionary` is normally called `wordlings_dictionary`. It stays on the machine running Docker. A normal stop or rebuild preserves the data. **Removing the volume deletes the local database.** Each separate installation has its own accounts and stories.

The [hosted demo](docs/deployment.md) uses separate accounts, credentials and data. Setting it up seeds invented phrases and leaves the local volume untouched.

## How a lookup works

```mermaid
flowchart TD
    UI["React and TypeScript"] -->|"Same-origin requests"| API["Flask API"]
    API -->|"Approved text and vector ranking"| R["Reader login"]
    API -->|"Session and writer checks"| M["Member login"]
    API -->|"Opt-in description"| AI["Local model or Workers AI"]
    I["Indexer login"] -->|"Published wording"| AI
    R --> D[("PostgreSQL")]
    M --> D
    I -->|"Store current vectors"| D
```

The homepage requests compact labels for the meteors. Search runs on submit. Both views share the same result set and selection. The galaxy displays up to seven meanings at a time, while the list pages through word matches or shows up to twelve meaning matches. Related phrases are separate from the match count.

The fresh demo has **15 public spellings, 16 published meanings and 2 pending meanings**. Each definition has its own examples, contributor, review status and counts. A public term can therefore have a new meaning under review without hiding its approved meanings. An unpublished term has no public page.

| Path | Contents |
| --- | --- |
| `frontend/src` | React components, TypeScript API client, canvas drawing and styles |
| `frontend/public` | Paper cutouts, local fonts and font licenses |
| `backend/wordlings` | Flask factory, route schemas, PostgreSQL queries and demo fixtures |
| `backend/migrations` | Alembic revisions, schema, row policies, triggers and views |
| `docs/openapi.json` | Checked-in API contract used to generate TypeScript types |
| `backend/tests`, `frontend/tests` | PostgreSQL integration checks and browser tests |

See [Development notes](docs/development.md) for endpoints, database design, testing and local development.

## Scope and next steps

- This version uses username and passphrase sign-in. It has no email recovery. Use fictional stories during development. The app restricts access to each writer, but a database administrator or anyone with a database backup can read the stored text.
- The public configuration is for low-volume demonstrations. Review backups, abuse handling, account recovery and privacy obligations before collecting real family histories.
