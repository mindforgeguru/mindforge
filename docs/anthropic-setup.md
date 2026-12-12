# Setting up Claude (Anthropic) for MindForge

MindForge uses **one AI company: Anthropic**, whose AI is called **Claude**.
Google Gemini and Groq have been removed (on the `create_school` branch).

To use Claude, the app needs an **API key**. An API key is like a long password
that lets the MindForge server use Claude and charges the cost to your
Anthropic account. This guide shows you how to get one and where to put it.

> **Keep the key secret.** Anyone who has it can spend your money. Never put it
> in a chat, an email, a screenshot, or a file that goes to GitHub. If it ever
> leaks, delete it in the Anthropic Console (step 1.5) and make a new one.

---

## What uses AI in MindForge

| Feature | Who uses it | What Claude does |
|---|---|---|
| **Generate a test** | Teacher | Reads the uploaded chapter and old papers, writes the questions |
| **Auto-quiz** | Teacher logs taught slides | Writes 10 multiple-choice questions from those slides |
| **Slide decks** | Teacher uploads a chapter PDF | Plans the lessons and writes the slides |
| **Document scan** | Database upload | Guesses grade, subject and chapter for the file |
| **Syllabus scan** | Syllabus upload | Reads the chapter list out of the syllabus |

**Without a key:** test generation, auto-quizzes and slide decks show an
"AI unavailable" message. The two scans leave their fields empty so the
teacher can fill them in by hand. The rest of the app works normally.

**Not AI, and not changed:** Firebase (push notifications, crash reports,
analytics) is a Google service, but it has nothing to do with AI. It stays.

---

## Step 1: Get an API key

1. Open **https://console.anthropic.com** in your browser.
   (This is the Anthropic **Console**. It's a different account from the
   claude.ai chat website, even though both are made by Anthropic.)
2. **Sign up** or **log in**. Use an email the school controls, not a personal
   one, so the account doesn't depend on one person.
3. **Add credit.** Click **Settings → Billing** and buy credit (start small,
   for example $10–$20). Without credit every AI call fails, and the server
   logs will say *"the Anthropic account is out of credit"*.
   - Tip: on the **Limits** page you can set a **monthly spend limit**, so a
     bug or a busy week can never cost more than you chose.
4. **Create the key.** Click **API keys** in the menu, then **Create key**.
   Give it a name you'll recognise, like `mindforge-local` (for your Mac) or
   `mindforge-railway` (for the live server). Make **one key per place**: if
   one leaks, you delete only that one.
5. **Copy the key right away.** It starts with `sk-ant-` and is shown **only
   once**. If you close the window before copying it, delete that key and
   make a new one. (Deleting a key is also how you "turn it off" if it leaks.)

---

## Step 2: Put the key on your Mac (local testing)

The local backend reads its secrets from a file called **`.env.local`** in the
main `mindforge` folder. This file never goes to GitHub.

1. Open the `mindforge` folder in your code editor (for example VS Code) and
   open the file **`.env.local`**.
   It starts with a dot, so Finder hides it. In Finder press
   **Cmd + Shift + .** to show hidden files.
2. Add this line (paste your real key after the `=`, with no spaces and no
   quotes):

   ```
   ANTHROPIC_API_KEY=sk-ant-paste-your-key-here
   ```

3. **Optional clean-up:** if the file has lines starting with `GEMINI_` or
   `GROQ_`, you can delete them. The app ignores them now, so leaving them
   does no harm.
4. Save the file.
5. Restart the backend so it reads the new key. Docker only reads `.env.local`
   when the container is created, so a plain restart is not enough. In
   Terminal, from the `mindforge` folder:

   ```bash
   docker compose --env-file .env.local -f docker-compose.yml -f docker-compose.local.yml up -d --force-recreate backend
   ```

   (If you normally start the stack with a different command, use that one
   and add `--force-recreate backend`.)

### Check that it worked (free)

This only checks that the key reached the server. It doesn't call Claude, so
it costs nothing:

```bash
docker exec mindforge_backend python -c "from app.core.config import settings; print('Key loaded:', settings.ANTHROPIC_API_KEY.startswith('sk-ant-'), '| Model:', settings.ANTHROPIC_MODEL)"
```

You should see `Key loaded: True | Model: claude-opus-5-5`. It never prints
the key itself.

The real test is to generate a small test in the app (for example 3 MCQs).
**That costs a little money** (usually a few cents).

---

## Step 3: Put the key on Railway (the live server)

> **Important:** the live server still runs the old `main` branch, which
> still uses Gemini and Groq. Removing them only takes effect on the live
> server when `create_school` is deployed. Add the Anthropic key **before**
> you deploy, and keep the old Gemini/Groq keys on Railway until the new
> version is live and working. Then you can delete them.

1. Go to **https://railway.app** and log in.
2. Open the **MindForge** project, then click the **backend** service (the
   FastAPI one, not Postgres or Redis).
3. Click the **Variables** tab.
4. Click **New Variable**.
   - **Name:** `ANTHROPIC_API_KEY`
   - **Value:** your `mindforge-railway` key (`sk-ant-…`)
5. Click **Add**. Railway then offers to **deploy** the change. Do that,
   because the server only reads variables when it starts.
6. Don't add `ANTHROPIC_MODEL` unless you want a different model. Without it,
   the app uses `claude-opus-5-5`.

After the `create_school` deploy is live and AI generation works, you can
delete `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY` and `GROQ_MODEL` from
the same Variables tab. You can also delete those keys in Google AI Studio
and the Groq console so they can't be used.

---

## When something goes wrong

When a Claude call fails, the server log says why in plain words. On Railway,
open the backend service and click **Logs**. Locally, run
`docker logs mindforge_backend --tail 50`.

| The log says | What it means | What to do |
|---|---|---|
| `ANTHROPIC_API_KEY is not set` | The server has no key | Do step 2 (local) or step 3 (Railway), then restart |
| `the Anthropic API key was rejected` | The key is wrong, was deleted, or was pasted with a space | Copy it again carefully, or make a new key |
| `the Anthropic account is out of credit` | No money left on the account | Console → Settings → Billing → add credit |
| `too many AI requests at once (Anthropic rate limit)` | Lots of AI work at the same moment | Wait a minute and try again. Higher limits come with more spending over time |
| `Anthropic's servers are overloaded or down` | A problem on Anthropic's side | Wait a few minutes, check https://status.anthropic.com |
| `couldn't reach Anthropic over the network` | The server has no internet, or DNS is failing | Check the server's connection |
| `Anthropic doesn't know the model …` | `ANTHROPIC_MODEL` has a typo | Delete the `ANTHROPIC_MODEL` variable to use the default |
| `Claude declined this request` | Claude's safety filter stopped it (rare for school material) | Try a different file. MindForge already retries on another Claude model first |
| `Claude timed out after …s` | The answer took too long | Try again, or ask for fewer questions |

Teachers see a short, friendly message ("AI is unavailable right now" or
"please let your school admin know"), never the technical details.

---

## Cost, roughly

Claude Opus 5.5 costs **$4 per million tokens read** and **$20 per million
tokens written** (a token is about ¾ of a word). A typical test generation
with a chapter PDF costs a few cents, and a full slide deck costs more
(roughly 10–50 cents, depending on the chapter's length). You can see exact
spending at any time in the Console under **Usage**. Set a monthly limit
under **Limits** if you want a hard cap.

If you want to spend less, you can set `ANTHROPIC_MODEL=claude-sonnet-5-5`
(about half the price) in `.env.local` or on Railway. The default stays
Opus because it writes the best questions.
