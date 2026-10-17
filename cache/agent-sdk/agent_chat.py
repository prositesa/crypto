r"""Talk to Claude on the laptop through the Agent SDK, billed to the Console's API credit.

For the hours when the subscription and the cloud-session credit are both used up (2026-10-17: the
promotional Console credit pays for "API" and "Agent SDK", not for the Claude Code app). It is the
same engine as Claude Code: it reads CLAUDE.md and AGENTS.md, runs the project's hooks (the sync),
edits files, runs commands and reaches the router from the laptop.

Start, in PowerShell, after setting the key in THAT window with the hidden Read-Host line (never
paste the key in a chat):
    & "$env:USERPROFILE\agentsdk\Scripts\python.exe" C:\Users\NSDAA\CRYPTO\.cache\agent-sdk\agent_chat.py

Options: --resume (continue the last conversation), --mode auto|acceptEdits|default|plan,
         --model NAME, --budget USD (stop one reply when its estimated cost reaches this).
Inside:  type a message and Enter; end a line with "\" to write more lines; "exit" ends;
         "new" starts a fresh conversation; Ctrl+C while Claude works stops that reply.
The cost line after each reply is the SDK's own estimate; the Console's billing page is exact.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

DEFAULT_REPO = r"C:\Users\NSDAA\CRYPTO"
SESSION_FILE = Path.home() / ".agent_chat_last_session"
SUMMARY_CHARS = 110
SUMMARY_KEYS = ("command", "file_path", "path", "pattern", "url", "description", "prompt")


def summary(block: ToolUseBlock) -> str:
    """One short line for a tool call: its name and its most telling argument."""
    for key in SUMMARY_KEYS:
        value = block.input.get(key)
        if isinstance(value, str) and value:
            text = " ".join(value.split())
            return f"{block.name}: {text[:SUMMARY_CHARS]}"
    return block.name


def read_message() -> str | None:
    """The user's next message (lines ending in a backslash continue); None to exit."""
    lines: list[str] = []
    prompt = "\nYou> "
    while True:
        try:
            line = input(prompt)
        except EOFError:
            return None
        if line.endswith("\\"):
            lines.append(line[:-1])
            prompt = "...> "
            continue
        lines.append(line)
        return "\n".join(lines).strip()


async def show_reply(client: ClaudeSDKClient, totals: dict[str, float]) -> None:
    """Print one reply as it arrives; Ctrl+C interrupts it and waits for the end."""
    try:
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text.strip():
                        print(block.text, flush=True)
                    elif isinstance(block, ToolUseBlock):
                        print(f"  . {summary(block)}", flush=True)
            elif isinstance(message, ResultMessage):
                cost = message.total_cost_usd or 0.0
                totals["cost"] += cost
                SESSION_FILE.write_text(message.session_id, encoding="utf-8")
                state = "error" if message.is_error else "done"
                if message.is_error:
                    print(f"[error] {message.result or message.errors or message.terminal_reason}")
                print(f"[{state}] about ${cost:.3f} this reply, ${totals['cost']:.2f} this run")
    except (KeyboardInterrupt, asyncio.CancelledError):
        task = asyncio.current_task()
        if task is not None:
            task.uncancel()
        print("\n[stopping this reply...]", flush=True)
        await client.interrupt()
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                print("[stopped]")


async def chat(options: ClaudeAgentOptions) -> None:
    """The conversation loop."""
    totals = {"cost": 0.0}
    client = ClaudeSDKClient(options)
    await client.connect()
    print("Connected. Type your message ('exit' ends, 'new' starts fresh).")
    try:
        while True:
            text = await asyncio.to_thread(read_message)
            if text is None or text.lower() == "exit":
                break
            if not text:
                continue
            if text.lower() == "new":
                await client.disconnect()
                options.resume = None
                client = ClaudeSDKClient(options)
                await client.connect()
                print("[new conversation]")
                continue
            await client.query(text)
            await show_reply(client, totals)
    finally:
        await client.disconnect()
        print(f"Ended. About ${totals['cost']:.2f} spent in this run.")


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
