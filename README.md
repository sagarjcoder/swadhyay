# Swadhyay — Self Tutor App

Built by **Team Invokers** for the **Sarvam Year End Hackathon**.

Swadhyay (स्वाध्याय) is Sanskrit for self-study. You bring a question, tell the tutor what you already know, and work through the idea in your own words. When you get stuck, the tutor can give an example or a hint. You can also switch roles and teach the AI while it asks about gaps in your explanation.

Sarvam 105B leads the conversation. A Python agent harness gives it your learning profile, recent exchanges, and saved preferences. It manages tools and memory while a background worker uses Sarvam Prism to assess answers and update your learning map. That lets the tutor adapt across lessons without waiting for a grade before it replies.

Text lessons are available in Assamese, Bengali, English, Gujarati, Hindi, Hinglish, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil, and Telugu. Live calls use Saaras for speech recognition and Bulbul for spoken replies. Assamese is text-only.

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
