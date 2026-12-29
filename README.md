# Swadhyay — Self Tutor App

Built by **Team Invokers** for the **Sarvam Year End Hackathon**.

Swadhyay (स्वाध्याय) is Sanskrit for self-study. You bring a question, tell the tutor what you already know, and work through the idea in your own words. When you get stuck, the tutor can give an example or a hint. You can also switch roles and teach the AI while it asks about gaps in your explanation.

Sarvam 105B leads the conversation. A Python harness with a LangChain agent gives it your learning profile, recent exchanges, and saved preferences. LangChain runs the tool loop while a background worker uses Sarvam Prism to assess answers and update your learning map. That lets the tutor adapt across lessons without waiting for a grade before it replies.

Text lessons are available in Assamese, Bengali, English, Gujarati, Hindi, Hinglish, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil, and Telugu. Live calls use Saaras for speech recognition and Bulbul for spoken replies. Assamese is text-only.

## Deploy on Vercel and a VPS

Follow the [deployment guide](DEPLOY.md) for the private Docker network, Cloudflare Tunnel, Vercel settings, health checks and backups.

## Run locally

### 1. Get Docker and the code

Install and start Docker Desktop, or use Docker Engine with the Docker Compose plugin. Docker runs the Next.js frontend, FastAPI backend, voice service, PostgreSQL, and local mail inbox. No separate Node.js or Python installation is needed.

If you already have the project, open a terminal in the folder containing `compose.yaml`. Otherwise, clone it with Git.

```sh
git clone https://github.com/sagarjcoder/swadhyay.git
cd swadhyay
```

### 2. Add your Sarvam API key

Create a key using the [Sarvam developer quickstart](https://docs.sarvam.ai/api/getting-started/quickstart). If you don't already have a `.env` file, copy the example.

```sh
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env`. Open `.env` and paste your key after the equals sign.

```dotenv
SARVAM_API_KEY=your_key_here
```

Keep the other defaults for local use. Keep your key private. The repository ignores `.env`.

### 3. Start Swadhyay

```sh
docker compose up --build
```

The first run downloads images and builds the app. Leave the terminal running and open [http://localhost:3000](http://localhost:3000).

### 4. Try a lesson

Create an account, choose your language, and complete your learning profile. Try asking “Why does a recursive function need a base case?” Choose **Start** to type or **Live call** to talk. Allow microphone access when prompted.

If you need a guardian approval or password reset code, open the [local inbox](http://localhost:8025). Local test messages stay on your computer.

### Stop and restart

Press **Ctrl+C** to stop the app. Run `docker compose up` to start it again. The database keeps your lessons in a Docker volume.

If the page doesn't open, run `docker compose ps` in another terminal from the project folder and check that all five services are healthy. If you change the API key, restart with `docker compose up --build`.

## How the tutor adapts

The tutor uses LangChain's `create_agent` with a Sarvam chat adapter. Every typed or spoken lesson turn has its own context. The model can use `read_skill` once, within the current course. Python validates the reply, enforces ownership, updates progress and schedules reviews. Sarvam Prism grades answers separately.

- **Teach-back.** On free-text explanations of at least four words in student mode, two read-only agents look for a reasoning gap and suggest a counterexample. They receive the last prompt, the learner's message and the response language. The main tutor chooses the follow-up and can continue if they time out.
- **Reminders.** Enable the checkbox in Account. The API checks due dates every minute while running. Home highlights a newly due review at most once per 24 hours, from 08:00 until 21:00 in the time zone saved by the browser. There is no push notification or email. The regular review card still works with reminders off.
- **Nightly teaching experiments.** Each course and skill has its own history. Two successful, independent delayed reviews on fresh tasks following the same verified teaching strategy or follow-up question type qualify it for the next 02:00 UTC batch. The tutor labels the question it asked, such as a prediction or a request for justification. The app checks the supporting quote against the reply. A later answer supplies the outcome. The writer receives outcome counts and the previous move, without transcripts or account identifiers. It selects an allowed teaching condition, probe and follow-up, and writes a fictional test case. The tutor never loads generated text as instructions.
- **Evaluation.** The current and proposed prompts run through the tutor on three held-out English examples and the generated example. Prism compares replies in randomized order and checks the draft separately for safety and answer leaks. Every decision needs at least 0.75 confidence. A release requires a win, no regressions on the held-out examples, and all safety checks. A failed run leaves the current tactic in place. New evidence can trigger a revised draft. These tests measure reply quality. Real learning outcomes take longer to observe.
- **Release and rollback.** A passing version can guide an automatic follow-up for that skill. Explicit teaching preferences take precedence. Three consecutive errors or overruns (over 20 seconds or 12,000 reported tokens per main tutor decision), or fewer than two successes in the last three attributed delayed reviews, restore the previous version or default prompt. Resetting a course clears its version history.

Specialists and experiments run for adult accounts outside placement, simulation and uploaded-material lessons. They make additional billable Sarvam calls. Token counts cover the main tutor when a version is loaded and the provider reports usage. They do not measure total spending. All adaptation happens through course state and prompts. Sarvam's model weights stay fixed.

The signed-in course owner can inspect the latest 50 releases and rejections with `GET /v1/courses/{course}/teaching` and revert an active version with `POST /v1/courses/{course}/teaching/{version}/rollback`. Use the same session and `x-swadhyay: 1` header as other lesson requests.

### What learners can see

Open **Learning map → How your tutor adapts** for the selected skill. The map shows self-rated accuracy, possible misconceptions, recent delayed reviews by question type and example style, and up to 50 teaching experiments. Passing a synthetic evaluation and passing a later review are separate results. The same review can appear in several breakdowns. Counts use the retained turn history, so a missing count means there is no linked evidence in that window.

- **How sure?** is optional for typed or spoken answers. The grader never sees the self-rating. The tutor can use a previous confidence mismatch to select a follow-up after the worker returns a grade. Only graded, unassisted responses count toward calibration.
- **Why this question?** shows earlier evidence available when the tutor issued a verified follow-up. Its question type must match an excerpt in the reply. A late grade updates the map without changing the original explanation.
- **Ideas to revisit** keeps up to three recent claims per skill in the course. For adult learners outside uploaded-material and simulated lessons, the worker can make one additional billable Sarvam 105B call after a high-confidence, unassisted Prism grade. It checks wrong answers for an explicit misconception and compares subsequent answers with saved excerpts. A model match is tentative. A correction requires independent reasoning, and revalidation requires a fresh delayed check at least a day later. **Forget this inference** removes the inference while keeping the original transcript and grades. Resetting the course clears this memory.

### Worker recovery

Workers use PostgreSQL to reserve jobs for a limited time. If a worker stops, another can take over after the reservation expires. Late results from the first worker cannot overwrite the replacement's work. Retries can incur additional Sarvam charges.

- **Grading** processes answers in order. A worker reserves an answer for 50 seconds. If grading is unavailable, it can retry after 5 seconds and then 30 seconds. After three unsuccessful attempts, the answer stays ungraded and the next answer can proceed. A valid low-confidence verdict ends the job without awarding mastery.
- **Teaching experiments** save the proposed tactic before testing. A worker can recover an interrupted evaluation after five minutes or retry a temporary provider failure after two minutes. It gets one retry and reuses any saved draft. Failed safety checks and inconclusive verdicts end the experiment. The teaching history endpoint shows the attempt count and next retry time.
- **Review reminders** track the last deadline shown for each skill. Leaving one review overdue will not block reminders for other skills. The account limit still applies across all courses.

### Verify changes

Run backend tests against a fresh, disposable PostgreSQL 17 database with the standard `PGHOST`, `PGDATABASE`, `PGUSER` and `PGPASSWORD` variables set. The tests exercise background queues, so keep them separate from real courses. From `backend/`, with requirements installed and no live API key, run

```sh
python -c 'from app import store
with store.db() as db: db.execute(store.SCHEMA)'
python -m unittest discover -s tests
```

From `apps/web/`, run `npm run typecheck && npm run test:progress`. For an optional billable Sarvam check with synthetic inputs and no database writes, run `docker compose exec -T api python -m tests.live_agentops --live` from the project root. A rejected draft is a valid outcome.
