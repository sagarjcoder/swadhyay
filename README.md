# Swadhyay

Swadhyay (स्वाध्याय) means *self-study*. It’s an AI tutor that teaches mainly by asking questions. Each question invites you to reason through a problem, predict what will happen next, or explain why in your own words.

Built by **Team Invokers** for the **Sarvam Year End Hackathon**.

## Why teach the tutor?

An explanation can make perfect sense while you’re reading it. Close the book and try explaining it to a friend. Where do you pause? That’s often the part worth practising.

We built Swadhyay to give you someone to practise with. When you teach the tutor, you have to recall the idea and put the steps together in your own words. The tutor can then pick out a step you took for granted and ask a question that tests it.

## Demo account

| Email | Password |
| --- | --- |
| `test@test.com` | `1234123412` |

This account is shared. Please use sample questions and keep personal information and private documents out of it.

![Swadhyay on mobile. In a Hindi lesson, a learner explains why a paper boat floats and the tutor asks what changes when someone adds a coin.](assets/swadhyay.png)

## What a lesson looks like

Say you tell Swadhyay that a wider boat gets a bigger push from the water. It asks you to try a small experiment.

> Put a coin in the boat. It sits a little lower, but its width stays the same. Where does the extra upward push come from?

The coin shows why width alone can’t explain what keeps the boat afloat. As the boat sits lower, it pushes more water aside. The extra water it displaces weighs as much as the coin.

You can ask for a hint or see the full explanation. The **learning map** shows which steps you worked out on your own and where you needed help.

Later, Swadhyay might ask why a cargo ship sits higher in the water after unloading. That’s a chance to see whether you can recall the idea and apply it to a new problem.

![Desktop lesson with a sample conversation about buoyancy. The learning map shows progress on weight, water displacement, buoyant force and average density.](assets/learning-map.png)

### Three ways to start

- **Guide me** starts with what you already know and walks you through one question at a time.
- **I’ll teach you** puts the tutor in the student’s seat. It asks follow-up questions about your reasoning.
- **Quick answer** gives you a direct explanation first. You can keep going if you want to practise.

You can also upload a PDF, PNG or JPEG, choose the pages you’re studying and ask for a quiz. Open a citation to check the passage the tutor used.

Type or talk in Bengali, English, Gujarati, Hindi, Hinglish, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu. Assamese is available in text. You can switch languages mid-lesson without losing your place.

## How the agent harness works

When you explain why a boat floats, what makes the tutor ask about a coin? The agent harness is the Python code that connects your conversation to what you’ve already practised.

![Swadhyay agent harness showing how a lesson moves from a spoken or typed answer through tutoring, assessment, delayed review and testing new teaching strategies.](assets/agent-harness.png)

[Open the full-size PNG](assets/agent-harness.png?raw=true) · [Download the editable Excalidraw file](assets/agent-harness.excalidraw?raw=true)

1. **Choose a follow-up.** Sarvam 105B uses the conversation and your course history. When you teach a concept back, two specialist agents can help. One looks for a gap in your explanation and the other suggests a counterexample.
2. **Check the reasoning.** Sarvam Prism assesses your answer in the background. Swadhyay records which ideas you explained independently, where you used a hint and what to revisit.
3. **Test what helped.** If you solve new problems without hints on later visits, Swadhyay can use that evidence to propose a new way to ask follow-up questions. It tests the proposal against the current approach on the same examples. A change must pass quality and safety checks, and Swadhyay can roll it back if results get worse.

These changes apply to a skill in your course. The underlying Sarvam models stay the same.

## Run locally

You’ll need Docker with Compose and a [Sarvam API key](https://docs.sarvam.ai/api/getting-started/quickstart). Model and voice calls can incur charges.

```sh
git clone https://github.com/sagarjcoder/swadhyay.git
cd swadhyay
cp .env.example .env
```

Set `SARVAM_API_KEY` in `.env`, then start the four services.

```sh
docker compose up --build
```

Open [localhost:3000](http://localhost:3000), create an account and choose a language. Use a demo email and a unique password of at least 10 characters. The app doesn’t send email or support password resets.

Press Ctrl+C to stop. Run `docker compose up` to return to your saved lessons. PostgreSQL keeps them in a Docker volume.

## Where the code lives

| Component | What it does |
| --- | --- |
| [Next.js app](apps/web/app/) | Renders the classroom, study materials, live calls and learning map. |
| [FastAPI routes](backend/app/routes.py) and [lesson logic](backend/app/harness.py) | Manage accounts, lesson state, skill progress and review dates. |
| [Tutor](backend/app/agents.py) and [model calls](backend/app/providers.py) | Use LangChain and Sarvam 105B to guide the conversation. |
| [Assessment worker](backend/app/assessment.py) | Uses Sarvam Prism to evaluate reasoning in the background while the conversation continues. |
| [Voice service](backend/app/voice.py) | Transcribes speech with Saaras and speaks replies with Bulbul. |

The [developer notes](DEVELOPMENT.md) cover teaching experiments, worker recovery and how to run the tests.
