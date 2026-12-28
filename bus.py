"""One connection to a Slack thread, used by every agent."""
import asyncio, html, os, sys
from contextlib import asynccontextmanager
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler

POLL_SECONDS = 5

class Bus:
    def __init__(self, client, name, channel, human, bot_id, start):
        self.client, self.name, self.channel = client, name, channel
        self.human, self.bot_id, self.start = human, bot_id, start
        self.thread, self.cursor, self.awaiting = None, "0", False

    async def sync(self, send=None, kind="message", wait=0):
        """Post one message, or (with no message) fetch what others posted."""
        if send:
            self.client.chat_postMessage(
                channel=self.channel, thread_ts=self.thread,
                text=send.replace("**", "*"),  # Slack writes bold as *bold*
                username=f"{self.name} [{kind}]",
                # Hidden labels, so the agents know who sent what.
                metadata={"event_type": "agent_message",
                          "event_payload": {"sender": self.name, "kind": kind}})
            return []
        for _ in range(max(1, wait // POLL_SECONDS)):
            if not self.thread:
                self.find_task()
            if self.thread and (found := self.read_thread()):
                return found
            await asyncio.sleep(POLL_SECONDS)
        return []

    def find_task(self):
        """The human's first new channel message is the task. Its thread is the bus."""
        page = self.client.conversations_history(channel=self.channel, oldest=self.start)
        for m in reversed(page["messages"]):  # Slack lists the newest first
            if m.get("user") == self.human and not m.get("bot_id") and not m.get("subtype"):
                self.thread = m["ts"]
                return

    def read_thread(self):
        page = self.client.conversations_replies(
            channel=self.channel, ts=self.thread, oldest=self.cursor,
            include_all_metadata=True, limit=200)
        found = []
        for m in page["messages"]:
            if m["ts"] <= self.cursor:  # Slack always repeats the thread's first message
                continue
            self.cursor = m["ts"]
            sender, kind = self.identify(m)
            if kind and sender != self.name:
                found.append({"sender": sender, "message_type": kind,
                              "content_markdown": html.unescape(m["text"])})
        return found

    def identify(self, m):
        """Work out who sent a message and what type it is."""
        if m.get("bot_id") == self.bot_id:
            label = (m.get("metadata") or {}).get("event_payload", {})
            if label.get("kind") == "approval_request":
                self.awaiting = True
            return label.get("sender"), label.get("kind")
        if m.get("user") != self.human or m.get("bot_id"):
            return None, None  # only the chosen human can steer the agents
        if m["ts"] == self.thread:
            return "human", "task"
        approved = self.awaiting and m["text"].strip().lower() in ("yes", "y")
        self.awaiting = False
        return "human", "approval" if approved else "feedback"

@asynccontextmanager
async def connect(name):
    try:
        token, channel, human = (os.environ[key] for key in
                                 ("SLACK_BOT_TOKEN", "SLACK_CHANNEL_ID", "SLACK_USER_ID"))
    except KeyError as missing:
        sys.exit(f"Set {missing.args[0]} first. See 'Set up Slack' in README.md.")
    client = WebClient(token=token)
    client.retry_handlers.append(RateLimitErrorRetryHandler(max_retry_count=3))
    try:
        bot_id = client.auth_test()["bot_id"]
        # Remember where the channel ends now, so only a new message starts a run.
        latest = client.conversations_history(channel=channel, limit=1)["messages"]
        yield Bus(client, name, channel, human, bot_id, latest[0]["ts"] if latest else "0")
    except SlackApiError as error:
        sys.exit(f"Slack error: {error.response['error']}. See 'Troubleshooting' in README.md.")
