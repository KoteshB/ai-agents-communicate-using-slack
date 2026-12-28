"""Run one agent:  python agent.py planner|venue|catering"""
import asyncio, shutil, subprocess, sys
from pathlib import Path
from bus import connect

HERE = Path(__file__).resolve().parent
SPECIALISTS = {"venue", "catering"}

def think(role, history, instruction):
    """The only place an AI model is called. Swap this to use a different model."""
    prompt = "Messages in the thread so far:\n" + "\n".join(history) + "\n\nYour job now:\n" + instruction
    result = subprocess.run(
        [shutil.which("claude"), "-p", "--tools", "", "--strict-mcp-config",
         "--system-prompt", role],
        input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if result.returncode != 0:
        raise RuntimeError("Model call failed: " + (result.stderr or result.stdout).strip())
    return result.stdout.strip()

class Planner:
    """Waits for both specialists, proposes, collects reviews, then asks the human."""
    def __init__(self):
        self.options, self.reviews, self.rounds = set(), {}, 0
        self.waiting = False  # an approval request is open
        self.changed = False  # the human commented while a plan was under review

    def react(self, sender, kind, text):
        if kind == "options":
            self.options.add(sender)
            if self.options == SPECIALISTS:
                self.changed = False
                return "proposal", "Propose ONE plan: venue, food, itemized cost, total."
        if kind == "review":
            self.reviews[sender] = text
            if set(self.reviews) == SPECIALISTS:
                objected = any(r.lstrip("*# ").upper().startswith("OBJECT") for r in self.reviews.values())
                self.reviews = {}
                if self.changed:
                    self.changed, self.rounds = False, 0
                    return "proposal", ("Propose a revised plan that follows the human's latest "
                                        "comments and fixes any objections.")
                if objected and self.rounds < 3:
                    self.rounds += 1
                    return "proposal", "Fix the objections and propose a revised plan."
                self.waiting = True
                return "approval_request", ("Summarize the latest plan for the human to approve. "
                                            "Mention any objection that is still open.")
        if kind == "feedback":
            if not self.waiting:  # let the current reviews finish, then revise
                self.changed = True
                return None
            self.waiting, self.rounds = False, 0
            return "proposal", "The human asked for a change. Propose a revised plan that follows it."
        if kind == "approval":
            return "done", "The human approved. State the final plan in three lines."

class Specialist:
    """Shares its options once, then reviews every proposal."""
    def react(self, sender, kind, text):
        if kind == "task":
            return "options", "List your options that could fit, with prices and restrictions."
        if kind == "proposal":
            return "review", ("Check this proposal against your data only. Start with OK or OBJECT, "
                              "then one short reason.")

async def main(name):
    role = (HERE / "roles" / f"{name}.md").read_text(encoding="utf-8")
    logic = Planner() if name == "planner" else Specialist()
    history = []
    async with connect(name) as bus:
        print(f"{name} is listening on Slack")
        while True:
            for m in await bus.sync(wait=30):
                sender, kind, text = m["sender"], m["message_type"], m["content_markdown"]
                history.append(f"{sender} ({kind}): {text}")
                action = logic.react(sender, kind, text)
                if action:
                    reply_kind, instruction = action
                    print(f"{name}: writing {reply_kind}...")
                    try:
                        reply = think(role, history, instruction)
                    except RuntimeError as error:
                        print(error)
                        return
                    await bus.sync(send=reply, kind=reply_kind)
                    history.append(f"{name} ({reply_kind}): {reply}")
                    if reply_kind == "done":
                        return
                if kind == "done":
                    return

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in SPECIALISTS | {"planner"}:
        sys.exit(__doc__)
    if not shutil.which("claude"):
        sys.exit("The 'claude' command was not found. Install Claude Code and sign in first.")
    asyncio.run(main(sys.argv[1]))
