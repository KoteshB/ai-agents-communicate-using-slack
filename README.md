# Slack tutorial: agents with a human in the loop

## The problem

You are organizing a one-day offsite for your team. You need a place to meet and food for everyone, without overspending.

The details are spread out. One person knows the venues, another knows the catering options, and the choices depend on each other: some rooms are too small, and some meals can only be served in certain places. Then, just as you have a plan, the budget changes.

## Constraints

- 10 people
- $1,000 total budget
- A projector is required
- 2 people are vegetarian
- Nothing is final until you approve it

## Solving it with agents

Give each part of the job to its own AI agent, the way you might ask three colleagues:

| Who | What they know | What they do |
| --- | --- | --- |
| Venue agent | Rooms, prices, size, restrictions | Suggests rooms and checks each plan |
| Catering agent | Meals, prices, where each can be served | Suggests food and checks each plan |
| Planner agent | Only what the others tell it | Puts the pieces together into a plan |
| You | What the team needs and can spend | Approve the plan or ask for changes |

## How the agents communicate

The agents talk in a Slack thread. You post the task in a channel, they discuss it in the replies, and you can read along and comment from any Slack app.

```mermaid
flowchart LR
    H["You"]

    subgraph BUS["Slack thread"]
        direction TB
        B1[" "]
        B2[" "]
        B3[" "]
    end

    V["Venue agent"]
    P["Planner agent"]
    C["Catering agent"]

    H <-- "posts: task, feedback, approval<br/>acts on: approval request" --> B2
    B1 <-- "posts: options, review<br/>acts on: task, proposal" --> V
    B2 <-- "posts: proposal, approval request, done<br/>acts on: options, review, feedback, approval" --> P
    B3 <-- "posts: options, review<br/>acts on: task, proposal" --> C

    style BUS fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef slot opacity:0
    class B1,B2,B3 slot
```

Everyone can read every message. Each label shows what a participant posts, and which messages it responds to ("acts on").

A run goes like this:

1. You post the task in the channel.
2. The venue and catering agents share their options in its thread.
3. The planner agent suggests a plan, and both agents review it. If either objects, the planner revises it, up to 3 times.
4. The planner asks for your approval. If you ask for a change, it goes back to step 3.
5. Once you reply `yes`, the planner shares the final plan.

You can also comment before the planner asks. It waits for the reviews in progress, then revises the plan to follow your comment.

If the agents still disagree after three revisions, the planner asks you anyway and lists what is unresolved.

## Under the hood

Each agent is a separate Python process running the same loop: read new messages, decide whether to act, ask Claude for the text, post the reply. The Python code decides **when** an agent acts, and Claude decides **what** it says. Claude never touches Slack itself.

All three agents share one Slack app and post under their own names. Each message carries a hidden label with its sender and type. Your messages have no label, so the code uses three rules:

- Your first new message in the channel is the **task**.
- `yes` or `y` in reply to an approval request is **approval**.
- Anything else you write in the thread is **feedback**.

The agents check Slack every 5 seconds. They run on your computer and only make outgoing requests, so you need no server or public address. You don't need to install Slack: the website works too.

## Requirements

- Python 3.12 or newer
- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), installed and signed in (model calls count toward your usage)
- A Slack workspace where you can install an app

## Set up Slack

1. Go to [api.slack.com/apps](https://api.slack.com/apps) and create an app from scratch in your workspace.
2. Under **OAuth & Permissions**, add these bot token scopes: `chat:write`, `chat:write.customize` and `channels:history`. For a private channel, also add `groups:history`.
3. Install the app to your workspace and copy the bot token, which starts with `xoxb-`.
4. Create a channel for the agents and add the app to it by typing `/invite @your-app-name` there.
5. Find the channel ID at the bottom of the channel's details, and your member ID in your profile's **More** menu.

## Set up the project

Run these from the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then put your token, channel ID and member ID in `.env`. Keep that file private: anyone with the token can post as your app.

On Windows, use `python` instead of `python3` and `.venv\Scripts\activate` instead of the `source` line. Set the three variables in each PowerShell window, for example `$env:SLACK_CHANNEL_ID = "C0123456789"`, instead of using `.env`.

## Run it

Open three terminals. In each, go to the project folder and run `source .venv/bin/activate` and `source .env`.

| Terminal | Command |
| --- | --- |
| 1 | `python agent.py planner` |
| 2 | `python agent.py venue` |
| 3 | `python agent.py catering` |

1. Wait until all three say they are listening. An agent started after you post the task will miss it.
2. Post this in the Slack channel, as a new message:

   > Plan a one-day team offsite for 10 people. Budget: $1,000 total. We need a projector. 2 people are vegetarian.

3. Open the message's thread and watch the replies arrive, labeled by sender and type, such as `venue [options]`.
4. At the first approval request, reply **in the thread**: `Finance cut the budget to $700. Please revise.`
5. Check the new total, then reply `yes`. All three programs exit.

For another run, start the agents again and post a new message.

### What to expect

The first plan should be City Loft, taco bar and coffee: $500 + $220 + $40 = **$760**. After the budget cut it should switch to boxed lunches: $500 + $140 + $40 = **$680**. Model replies vary and can be wrong, so check the numbers before you approve.

## Good to know

- **Only you can steer.** Other people in the channel can read along, but the agents ignore their messages.
- **Slack stores the conversation.** Anyone in the channel can see it, so leave out anything sensitive.
- **Edits are not noticed.** If you change your mind, post a new reply instead of editing an old one.
- **One run at a time.** Two sets of agents in the same channel would both answer the same task.

## Files

| File | Purpose |
| --- | --- |
| `bus.py` | Connection to Slack |
| `agent.py` | All three agents. `think()` is the only model call |
| `roles/*.md` | Each agent's role and private data |
| `.env.example` | Template for your Slack settings |
| `requirements.txt` | Pinned Slack library version |

## Things to try

- Change a price in `roles/venue.md`.
- Reply `12 people are coming now` while the agents are still discussing.
- Add a transport agent: write `roles/transport.md`, add `"transport"` to `SPECIALISTS` in `agent.py`, and start a fourth terminal.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Set SLACK_... first` | Run `source .env` in that terminal |
| `invalid_auth` | Copy the bot token again. It starts with `xoxb-` |
| `missing_scope` | Add the scopes listed above, then reinstall the app |
| `not_in_channel` or `channel_not_found` | Invite the app to the channel and check the channel ID |
| `Model call failed` | Run `claude` once, sign in, then restart all agents and post the task again |
| Agents ignore your task | Post it as a new channel message after all three are listening, and check your member ID |
| Agents ignore your comment | Reply inside the task's thread |

## Status

This is a learning example, not production code. It has been run end to end on a Mac with stand-ins for Slack and the model, including an objection, a comment during a review, a requested change and an approval. It has also completed a run in a real Slack workspace with real Claude replies, including the budget change and the approval. An objection and a comment during a review have not yet been tested in real Slack, and nothing has been tested on Linux or Windows.
