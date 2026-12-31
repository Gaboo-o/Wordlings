# How Wordlings finds a phrase from a description

Someone types “We say goodbye and nobody leaves.” The family dictionary calls that **Doorway tax**. The reader knows the situation and needs a name for it. The **Meaning** tab looks for published definitions describing that situation. A second definition for *Doorway tax*, about a dog demanding a hug, has its own embedding.

**Words** is the default. It handles known phrases, misspellings, prefixes, examples and browsing through PostgreSQL. Use **Meaning** for a description, including one in another language. It ranks entries that people wrote. It never invents a new definition.

## One-time setup

The default Compose deployment runs the model on the machine hosting Wordlings. On your laptop that means local CPU inference. It requires no key, subscription, paid API or GPU. Internet access is needed for the first build. After the build, local inference reads files in the image. If the model host is unreachable during the build, choose the words-only configuration below.

| Deployment | `AI_PROVIDER` | `WORDLINGS_IMAGE` | Behavior |
| --- | --- | --- | --- |
| Local Docker default | `local` | `local` | Multilingual MiniLM runs on the server with ONNX Runtime. No external inference calls |
| Optional external API | `cloudflare` | `runtime` | The server calls Cloudflare Workers AI with the configured account |
| Words only | `off` | `runtime` | No model download. The search tabs are hidden and the indexer exits normally |

Edit the untracked `.env` beside `compose.yaml`, preserving existing passwords. No edits are required for local mode. After changing providers, run `docker compose up --build -d` and refresh open tabs. The database keeps each model's vectors separate. Native Flask outside Compose defaults to off.

### Optional Cloudflare setup

For a public demo where memory is limited, the slim image can make server-side [Workers AI REST calls](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) to [BGE-M3](https://developers.cloudflare.com/workers-ai/models/bge-m3/). Sign in to Cloudflare, open Workers AI, select **Use REST API** and create a scoped Workers AI token using the template. Obtain the account ID. Set the following in your local `.env` or your deployment's secret settings. Replace the two placeholders privately.

```dotenv
AI_PROVIDER=cloudflare
WORDLINGS_IMAGE=runtime
CLOUDFLARE_ACCOUNT_ID=your_account_id
CLOUDFLARE_API_TOKEN=your_scoped_token
```

Stay on **Workers Free** for the daily cutoff. Verify the [current allowance](https://developers.cloudflare.com/workers-ai/platform/pricing/) before enabling it. A paid Cloudflare account can incur charges. The application cannot inspect your billing plan. Use local mode if you want to eliminate that dependency. Never use a Vite environment variable for the token, commit `.env`, or share resolved Compose output.

Switching to Cloudflare authorizes the indexer to send published wording in batches. It also enables submitted Meaning queries to go to Cloudflare after the reader selects the tab and sees the disclosure. The field is free text, so avoid including names or sensitive details. Private notebook fields, unpublished entries and contributor metadata are excluded from the indexer's input. An author can still put identifying details in a public definition. Review the public preview before submitting.

Missing Cloudflare settings disable meaning search. A bad token, provider error or quota exhaustion can prevent indexing. Check the indexer logs. There is no automatic switch from local to a remote service.

## Trace one request through the code

1. **Approve.** A second account approves a definition. PostgreSQL includes it in `approved_text`. The `embedding_inputs` view assembles the meaning, spelling, language and examples, then fingerprints that exact content. See [migration 0004](../backend/migrations/sql/0004_meaning.sql).
2. **Index.** The [indexer](../backend/wordlings/indexing.py) checks every 60 seconds. It reads up to eight missing or changed entries per batch, up to ten batches per pass. A current row costs zero model calls. The indexer has its own database login with no access to private stories. It releases the read connection during inference. The database checks approval and the fingerprint again before saving each vector.
3. **Encode.** The [encoder](../backend/wordlings/embeddings.py) maps a piece of text to a list of numbers. Local mode averages the token representations for up to 128 tokens. Very long definitions or later examples may be truncated. The [original model](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) is Apache-2.0 licensed. The [build script](../backend/fetch_model.py) checks the pinned [ONNX conversion](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/tree/2c4055b12046f11709e9df2c122e59ffbdc2f900) and tokenizer against their SHA-256 digests.
4. **Submit.** The [React hook](../frontend/src/useDescription.ts) checks `GET /api/search/options`. On explicit submit only, it gets the CSRF token from `GET /api/auth/me` and sends `POST /api/search/meaning` with `{"provider":"local","q":"We say goodbye and nobody leaves"}`. The cookie and `X-CSRFToken` stay on the Wordlings origin. The server verifies the selected provider before inference. The description stays in memory, outside the page URL and database. Sharing or reloading the page never resubmits it.
5. **Rank.** [Flask](../backend/wordlings/semantic.py) encodes the description once. pgvector compares its direction with approved vectors from the same model using cosine similarity, `1 - cosine_distance`. The API returns up to 12 matches above a minimum score. This score measures closeness in a model's vector space. It is not a confidence percentage.
6. **Explore.** [Results](../frontend/src/components/Results.tsx) presents the ranked list and the paper galaxy. The selected definition goes in the center. Up to six neighboring cutouts are ordered and positioned using stored similarities. Size reflects usage. A neighbor query excludes the current term and selects at most one meaning per other term. Matches with the same spelling remain distinct. Changing views or selecting a neighbor makes no inference calls.

A withdrawn definition loses its embeddings. A changed sentence immediately invalidates the old embedding in the search view. Older 1,536-dimensional rows remain separate from local 384-dimensional and Cloudflare 1,024-dimensional vectors. A full cosine scan is intentional for a small dictionary. Profile it with more data before choosing approximate indexes.

## Failure behavior

- The server limits descriptions to 200 characters and 12 requests per client address per minute across workers. If deployed behind a proxy, configure trusted client addresses first.
- A timeout, unavailable encoder, exhausted limit, changed provider or empty index returns word matches with `mode="words"` and a reason. The interface announces the fallback. An unrelated description with no qualifying vectors returns an empty set in meaning mode.
- The indexer backs off on failures. A pending or unindexed meaning never blocks ordinary lookups. An approved but unindexed meaning still has word-based neighbors.
- A database outage or network error can prevent either search. The user can edit their input and retry.

## Reproduce the measurement

Use the freshly seeded local demo for a comparable result. If working on Linux with Docker permissions restricted, prefix Docker commands with `sudo`.

```sh
docker compose logs --tail=20 indexer
docker compose exec web flask --app wordlings benchmark-search
```

The benchmark checks all 16 demo definitions are indexed first. A manual recheck is available with `docker compose exec indexer flask --app wordlings index-meanings`. Avoid duplicate workers for external APIs. The benchmark refuses to send test prompts to Cloudflare unless you supply `--allow-cloudflare`.

One CPU run on PostgreSQL 16.2 with pgvector 0.6.2, Python 3.12 and the real local model produced the following results. Compose targets PostgreSQL 17.

| Search | Correct first | Correct in top three | Median search time | External calls |
| --- | ---: | ---: | ---: | ---: |
| Words | 0/30 | 0/30 | 2.6 ms | 0 |
| Meaning | 27/30 | 30/30 | 10.2 ms | 0 |

The [30 fixed prompts](../backend/wordlings/descriptions.json) include 24 English, three Portuguese and three Spanish descriptions. Each has one expected definition. None were used to train the model. The timer includes model inference and the ranking query and excludes indexing, HTTP and rendering. The first query includes loading the model. No live Cloudflare performance was measured.

This exercise uses long paraphrases against a small, invented dictionary. The word search expects a phrase or a much closer match to all the input words, so it struggles on these descriptions. Its exact spelling and typo behavior is tested separately. Do not generalize these scores to arbitrary searches. For a stronger evaluation, collect independent descriptions, ambiguous cases and queries with no valid answer before changing the score thresholds.
