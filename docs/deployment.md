# Wordlings · Phase 6 deployment

The goal is a public demo at **https://wordlings.example.com** that works while your laptop is off. Visitors can search immediately. They can create an account to submit a phrase or try a private notebook. Use invented stories for this demo.

## What runs where

| Place | Responsibility |
| --- | --- |
| Your Linux machine | Edit and test the code. Run the one-time database setup with Docker. Your local PostgreSQL volume stays here. |
| GitHub | Store the source and run the test workflow on pushes and pull requests. |
| Render | Build the Dockerfile, serve React and the Flask API from one HTTPS origin and run Gunicorn. |
| Neon | Keep accounts, definitions, stories and search vectors when the web service sleeps or redeploys. |
| Cloudflare Workers AI, optional | Convert published wording and explicitly submitted Meaning searches into vectors. |
| Squarespace DNS | Point the `wordlings` hostname to Render. Existing portfolio and email records stay in place. |

### Keep additional charges at $0

Use [Render Hobby with a Free web service](https://render.com/docs/free), [Neon Free](https://neon.com/pricing) and optionally [Workers Free](https://developers.cloudflare.com/workers-ai/platform/pricing/). Check these plans before accepting anything. Keep billing details off the hosting accounts for this demo. Stop if prompted for a card or a paid plan. This assumes you already pay for the domain. No new domain, paid worker, managed Render database or paid AI subscription is needed.

Render's free service sleeps after 15 idle minutes. The next request may take about a minute. Open the site shortly before an interview. Avoid scheduled pings. Free usage is limited, and exceeding a quota can pause builds, availability or AI requests. Hobby includes two custom domains per workspace. Check how many are already in use.

Start from the repository root on Linux with Docker installed and a GitHub repository containing this release on `main`. Substitute your actual domain for `example.com` throughout.

## 1. Prepare the database

1. In the [Neon console](https://console.neon.tech/), create a **new, empty** Free project called `wordlings-demo`. Choose PostgreSQL 17 and AWS US West (Oregon) to match Render. Leave the generated database name and owner in place. Skip sample tables and extra authentication products.
2. From that project's dashboard, select **Connect**. Select the primary branch, database and owner. Turn **Connection pooling** off. Choose the plain PostgreSQL connection string. It begins with `postgresql://`, its hostname starts with `ep-` and it does not contain `-pooler.`. Copy the full value, including its password and query string. Omit any surrounding quotes or `psql` command.
3. From the repository root, run the command below as your normal Linux user. The helper will ask for sudo for Docker if needed. Give sudo your Linux password. Wait for the separate hidden Neon prompt before pasting the connection string with Ctrl+Shift+V.

```bash
bash deploy/neon.sh
```

4. Press Enter, check the displayed database name and hostname, then type `yes`. The helper runs the four migrations, including `pg_trgm` and `vector`. It inserts the fictional entries, creates three restricted logins and tests them. Expect **Public meanings: 16** and **Verified all three logins** on the first run.
5. Open the resulting private file locally. On Linux Mint, run `xed ~/.config/wordlings/render.env` or use your preferred text editor. Keep a protected backup in a password manager. The command saves the three service URLs outside the repository with owner-only permissions. It does not save the owner URL.

Keep both the owner URL and service credentials out of chat, Git, frontend code, screenshots and public logs. The app runs with the service credentials only. Your local accounts, private stories and Docker volumes are never copied to Neon.

## 2. Launch the app on Render

1. Sign in to the [Render dashboard](https://dashboard.render.com/) with GitHub. Grant access to just the Wordlings repository when possible.
2. Choose **New → Blueprint**. Connect the repository, choose `main` and the root `render.yaml`. Name the Blueprint `wordlings-demo`. A Blueprint is Render's description of the service to create.
3. Check the preview for **one Docker web service in Oregon on the Free plan**. The Blueprint already selects port 8080, the lightweight runtime, secure cookies, a generated session secret and the `/livez` health check. Leave optional AI credentials out for the first launch.
4. Copy the three values from your private settings file. For each line, copy everything **after the first equals sign**, including the later equals signs and ampersands. Paste into the matching field. Close the editor afterward.

| Render variable | Expected login | Use |
| --- | --- | --- |
| `DATABASE_URL` | `wordlings_reader` | Public dictionary and search |
| `MEMBER_DATABASE_URL` | `wordlings_member` | Login, member actions, private stories and reviews |
| `INDEXER_DATABASE_URL` | `wordlings_indexer` | Read approved wording and store vectors |

5. Choose **Deploy Blueprint**. Follow Events and Logs until the service is **Live**. Copy the exact `https://…onrender.com` URL shown on the service. Render assigns the hostname. It may have extra letters.
6. Open these paths on that address before touching DNS. A sleeping service may need a minute, then a refresh.

| Visit | Expected result |
| --- | --- |
| `/livez` | JSON with `status` equal to `ok`. Flask is up. This check does not query Neon. |
| `/api/health` | The same status after a real database query. This verifies the public reader. |
| `/search?q=Doorway+tax` | Two distinct meanings. Switch between Galaxy and List, then refresh a detail link. |
| `/api/search/options` | `provider` is `off` until both AI settings are added. Words search works now. |

## 3. Test accounts and optional AI

Register a unique account on the deployed site. Try saving a fictional story, then sign out. Confirm in a private browser window that a different account cannot see it. To review submissions, replace `YourUsername` with the username of the account you control and run this on your own machine.

```bash
bash deploy/neon.sh moderator YourUsername
```

Use the same Neon owner prompt. Sign in again and review one of the two pending examples. A moderator cannot approve their own proposal. There is no email recovery. Use an alias and a unique passphrase.

**To demonstrate real AI API calls**, go to the [Cloudflare dashboard](https://dash.cloudflare.com/) on Workers Free. Open **Workers AI → Use REST API → Create a Workers AI API Token**. Scope the token to the intended account and Workers AI. Copy the account ID and token. Your domain can stay at Squarespace.

In the Render **web service → Environment**, add `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` as private environment variables. Save and redeploy. The Blueprint already sets `AI_PROVIDER=cloudflare`. Verify that `/api/search/options` says `cloudflare`, then try **Meaning** with “We say goodbye and nobody leaves.” Check the results and ensure there is no fallback notice. The provider label alone cannot confirm a successful model call.

The hosted version indexes up to 16 missing public meanings per startup and tries one newly approved entry after each review. A later restart can catch up after an outage. It uses no separate paid worker. Only published text and the descriptions that visitors explicitly submit in Meaning mode go to the model. Private notebook fields stay out of model requests. Visitors should keep personal details out of public definitions and search descriptions. If the free daily quota is exhausted, Words still works. Remove the two optional settings and redeploy to disable hosted AI.

## 4. Connect the subdomain

1. In Render, open the web service → **Settings → Custom Domains → Add Custom Domain**. Enter `wordlings.example.com` and save. Keep the assigned Render address working while you set this up.
2. In [Squarespace Domains](https://account.squarespace.com/domains), open **example.com → DNS → DNS Settings → Custom Records → Add Record**. Add only this one record. If an existing record already uses `wordlings`, inspect it before changing anything.

| Field | Value |
| --- | --- |
| Type | `CNAME` |
| Host | `wordlings` |
| Data or target | The actual hostname from Render, such as `wordlings-ab12.onrender.com`. Exclude `https://`, slashes and paths. |
| TTL | Leave the default |

3. Save the record. Keep `@`, `www`, nameservers, MX and TXT records unchanged, including Zoho's SPF, DKIM and DMARC records. Do not add a wildcard or transfer the domain.
4. Return to Render and click **Verify**. Wait for DNS propagation and Render's automatic TLS certificate. Check the exact target and HTTPS status from a terminal if needed.

```bash
dig +short CNAME wordlings.example.com
curl -fsS https://wordlings.example.com/api/health
```

The first command should return your assigned Render hostname, often ending in a dot. If `dig` is unavailable, use the [public DNS lookup](https://dns.google/resolve?name=wordlings.example.com&type=CNAME). The second should return the health JSON. Wait and recheck if the record is new. Sign in again on the custom domain because browser cookies belong to the hostname. Your account and data remain in the same Neon database.

### What about example.com/wordlings?

DNS routes hostnames. A path under the portfolio is handled by the portfolio's web server. Wordlings already uses `/api`, `/assets`, `/search` and `/meaning` from the root. Use the subdomain for the actual application. Link to it from the portfolio. For a short alias, you can also put the following in `wordlings/index.html` in the **published portfolio directory** if that path is free. The browser will switch to the subdomain.

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Wordlings</title>
    <link rel="canonical" href="https://wordlings.example.com/">
    <meta http-equiv="refresh" content="0;url=https://wordlings.example.com/">
  </head>
  <body><a href="https://wordlings.example.com/">Open Wordlings</a></body>
</html>
```

## 5. Maintain the demo

- **Showcase** — Test the custom URL as a guest on a phone. Link to `https://wordlings.example.com/search?q=Doorway+tax` for an instant example. Keep the homepage link for visitors who want to explore.
- **Updates** — Make a branch, push a pull request and merge after tests pass. The Blueprint waits for GitHub checks on `main` before automatic code deploys. Check Render Events if a deployment stalls. For future database changes, take a backup and run the new backward-compatible migrations with the local setup helper before releasing code that needs them. The web service cannot migrate the database.
- **Revert** — Redeploy the previous known-good commit or revert the merge through GitHub. This changes app code only. Back up Neon before schema changes. Remove the subdomain CNAME before deleting its Render service if you retire the project.
- **Limits** — This is a low-traffic demonstration. Review backup, recovery, moderation and abuse controls before inviting people to share genuine family histories.

| Symptom | Check first |
| --- | --- |
| The setup helper rejects the URL | Use Neon's direct owner URI from a fresh project. Keep pooling off. Keep the existing private settings file for a retry with the same endpoint. |
| Render is Live but the dictionary fails | Compare `/livez` with `/api/health`. Verify the three complete service values, the Neon project status and the final setup message. Never paste the owner's URL into Render. |
| Login fails after launch | Use HTTPS and one hostname. Reload the page to refresh the session. Check the member URL and keep Render's generated secret stable. |
| Meaning search falls back | Check the Workers Free allowance and token scope. Check Render logs for a deferred index update. Redeploy after correcting the cause. |
| Render works but the subdomain fails | Verify the CNAME target, wait for DNS and certificate issuance, then retry **Verify**. Leave the portfolio records alone. |

### Provider instructions

[Render Blueprints](https://render.com/docs/infrastructure-as-code) · [Custom domains and HTTPS](https://render.com/docs/custom-domains) · [Squarespace records](https://support.squarespace.com/hc/en-us/articles/215744668-Point-a-Squarespace-domain-to-another-site) · [Neon connections](https://neon.com/docs/connect/connect-from-any-app) · [Workers AI REST setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)
