r"""Talk to Claude on the laptop through the Agent SDK, billed to the Console's API credit.

For the hours when the subscription and the cloud-session credit are both used up (2026-10-17: the
promotional Console credit pays for "API" and "Agent SDK", not for the Claude Code app). It is the
same engine as Claude Code: it reads CLAUDE.md and AGENTS.md, runs the project's hooks (the sync),
edits files, runs commands and reaches the router from the laptop.

Start, in PowerShell (start.ps1 asks the key hidden; never paste the key in a chat):
    powershell -ExecutionPolicy Bypass -File C:\Users\NSDAA\CRYPTO\.cache\agent-sdk\start.ps1

Options: --resume (continue the last conversation), --mode auto|acceptEdits|default|plan,
         --model NAME, --budget USD (stop one reply when its estimated cost reaches this).
Inside:  type a message and Enter (you can type while Claude works; it is queued); end a line with
         "\" to write more lines; "status" shows whether Claude works and which agents run (free);
         "stop" stops the current work; "new" starts a fresh conversation; "exit" or Ctrl+C ends
         the program, and with it any agent still running ("--resume" brings the talk back).
Everything Claude does is shown live, also the turns it starts by itself when one of its
background agents reports back ("[Claude continues by itself]"); "+ agent started" and
"- agent completed" mark the background agents.
The cost line after each reply is the SDK's own estimate; the Console's billing page is exact.
"""

import argparse
import asyncio
import os
import sys
import threading
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

try:
    from claude_agent_sdk import TaskNotificationMessage, TaskStartedMessage, TaskUpdatedMessage
except ImportError:  # an older SDK: no agent lines, everything else works

    class TaskStartedMessage:  # type: ignore[no-redef]
        """Never matches."""

    class TaskNotificationMessage:  # type: ignore[no-redef]
        """Never matches."""

    class TaskUpdatedMessage:  # type: ignore[no-redef]
        """Never matches."""


DEFAULT_REPO = r"C:\Users\NSDAA\CRYPTO"
SESSION_FILE = Path.home() / ".agent_chat_last_session"
SUMMARY_CHARS = 110
SUMMARY_KEYS = ("command", "file_path", "path", "pattern", "url", "description", "prompt")
FINISHED = frozenset({"completed", "failed", "stopped", "killed"})
PROMPT = "\nYou> "


class State:
    """What the window knows: whether Claude works, which agents run, what it cost."""

    def __init__(self) -> None:
        self.busy = False
        self.cost = 0.0
        self.agents: dict[str, str] = {}

    def line(self) -> str:
        """One status line."""
        work = "Claude is working" if self.busy else "Claude waits for you"
        if not self.agents:
            return f"[{work}; no background agent running]"
        names = "; ".join(self.agents.values())
        return f"[{work}; {len(self.agents)} background agent(s) running: {names}]"


def summary(block: ToolUseBlock) -> str:
    """One short line for a tool call: its name and its most telling argument."""
    for key in SUMMARY_KEYS:
        value = block.input.get(key)
        if isinstance(value, str) and value:
            text = " ".join(value.split())
            return f"{block.name}: {text[:SUMMARY_CHARS]}"
    return block.name


def prompt() -> None:
    """Show that a message can be typed."""
    print(PROMPT, end="", flush=True)


def start_input(loop: asyncio.AbstractEventLoop, lines: "asyncio.Queue[str | None]") -> None:
    """Read the keyboard in one thread for the whole run; each message goes to the queue, None ends."""

    def send(text: str | None) -> bool:
        try:
            loop.call_soon_threadsafe(lines.put_nowait, text)
        except RuntimeError:  # the loop is closed: the program is ending
            return False
        return True

    def run() -> None:
        while True:
            parts: list[str] = []
            try:
                line = input()
                while line.endswith("\\"):
                    parts.append(line[:-1])
                    line = input("...> ")
            except EOFError:
                send(None)
                return
            parts.append(line)
            if not send("\n".join(parts).strip()):
                return

    threading.Thread(target=run, name="keyboard", daemon=True).start()


def show_assistant(message: AssistantMessage, state: State) -> None:
    """Print Claude's text and one line per tool call (its agents' own steps stay quiet)."""
    if getattr(message, "parent_tool_use_id", None):
        return
    if not state.busy:
        state.busy = True
        print("\n[Claude continues by itself]", flush=True)
    for block in message.content:
        if isinstance(block, TextBlock) and block.text.strip():
            print(block.text, flush=True)
        elif isinstance(block, ToolUseBlock):
            print(f"  . {summary(block)}", flush=True)


def agent_done(state: State, task_id: str, status: str) -> None:
    """Mark one background agent as finished."""
    name = state.agents.pop(task_id, None)
    if name is not None:
        print(f"  - agent {status}: {name}", flush=True)


def show_result(message: ResultMessage, state: State) -> None:
    """Print the end of one reply, its cost and what still runs."""
    state.busy = False
    cost = message.total_cost_usd or 0.0
    state.cost += cost
    SESSION_FILE.write_text(message.session_id, encoding="utf-8")
    if message.is_error:
        print(f"[error] {message.result or message.errors or message.terminal_reason}")
    state_word = "error" if message.is_error else "done"
    print(f"[{state_word}] about ${cost:.3f} this reply, ${state.cost:.2f} this run")
    print(state.line())
    if state.agents:
        print("Claude continues by itself when they report back; you may type meanwhile.")
    prompt()


def show(message: object, state: State) -> None:
    """Print one message from Claude, whatever started it."""
    if isinstance(message, AssistantMessage):
        show_assistant(message, state)
    elif isinstance(message, TaskStartedMessage):
        state.agents[message.task_id] = message.description
        print(f"  + agent started: {message.description}", flush=True)
    elif isinstance(message, TaskNotificationMessage):
        agent_done(state, message.task_id, message.status)
    elif isinstance(message, TaskUpdatedMessage):
        if message.status in FINISHED:
            agent_done(state, message.task_id, message.status)
    elif isinstance(message, ResultMessage):
        show_result(message, state)


async def printer(client: ClaudeSDKClient, state: State) -> None:
    """Print everything Claude sends, for as long as the connection lives."""
    try:
        async for message in client.receive_messages():
            show(message, state)
    except asyncio.CancelledError:
        raise
    except Exception as error:  # noqa: BLE001 - the window must say it, not die
        print(f"\n[connection lost: {error}; type exit, then start again with --resume]", flush=True)
        return
    print("\n[Claude's process ended; type exit, then start again with --resume]", flush=True)


async def open_client(options: ClaudeAgentOptions, state: State) -> tuple[ClaudeSDKClient, asyncio.Task[None]]:
    """Connect and start printing."""
    client = ClaudeSDKClient(options)
    await client.connect()
    return client, asyncio.create_task(printer(client, state))


async def close_client(client: ClaudeSDKClient, reader: asyncio.Task[None]) -> None:
    """Stop printing and disconnect."""
    reader.cancel()
    try:
        await reader
    except asyncio.CancelledError:
        pass
    await client.disconnect()


async def chat(options: ClaudeAgentOptions) -> None:
    """The conversation loop: the keyboard sends, the printer shows."""
    state = State()
    lines: asyncio.Queue[str | None] = asyncio.Queue()
    client, reader = await open_client(options, state)
    print("Connected. Type your message ('status', 'stop', 'new', 'exit').")
    start_input(asyncio.get_running_loop(), lines)
    prompt()
    try:
        while True:
            text = await lines.get()
            command = (text or "").lower()
            if text is None or command == "exit":
                break
            if command == "status":
                print(state.line())
            elif command == "stop":
                print("[stopping the current work...]", flush=True)
                await client.interrupt()
            elif command == "new":
                await close_client(client, reader)
                options.resume = None
                state.busy = False
                state.agents.clear()
                client, reader = await open_client(options, state)
                print("[new conversation]")
            elif text:
                state.busy = True
                await client.query(text)
                continue
            prompt()
    finally:
        await close_client(client, reader)
        print(f"Ended. About ${state.cost:.2f} spent in this run.")


def main() -> int:
    """Parse the options, check the key, and talk."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--resume", action="store_true", help="continue the last conversation")
    parser.add_argument("--mode", default="auto", choices=["auto", "acceptEdits", "default", "plan"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--budget", type=float, default=None, help="USD ceiling for ONE reply")
    args = parser.parse_args()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set in THIS window: set it first (the hidden Read-Host line).")
        return 2
    resume = None
    if args.resume and SESSION_FILE.is_file():
        resume = SESSION_FILE.read_text(encoding="utf-8").strip() or None
    options = ClaudeAgentOptions(
        cwd=args.repo,
        permission_mode=args.mode,
        model=args.model,
        resume=resume,
        max_budget_usd=args.budget,
        env={"CLAUDE_AGENT_SDK_CLIENT_APP": "crypto-agent-chat"},
    )
    try:
        asyncio.run(chat(options))
    except KeyboardInterrupt:
        print("\nEnded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
