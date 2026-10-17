r"""Does the Console's promotional credit pay for Agent SDK runs? (2026-10-17)

Run on the laptop, in a PowerShell window where ANTHROPIC_API_KEY is set (never paste the key in
chat):  & "$env:USERPROFILE\agentsdk\Scripts\python.exe" C:\\Users\\NSDAA\\CRYPTO\\.cache\\agent-sdk\\sdk_test.py
Test 1: one plain Messages API call (the credit lists "API").
Test 2: one Agent SDK query (the credit lists "Agent SDK"); no tools, one short answer.
Prints only OK/FAILED lines and the error text, never the key.
"""

import asyncio
import sys


def api_test() -> None:
    import os

    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set in THIS window: set it first (the hidden Read-Host line).")
        sys.exit(2)
    try:
        reply = anthropic.Anthropic().messages.create(
            model="claude-opus-5-5",
            max_tokens=300,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
        )
    except anthropic.APIStatusError as exc:
        print(f"TEST 1 (plain API): FAILED {exc.status_code}: {exc.message}")
        return
    except Exception as exc:  # report one line, not a traceback
        print(f"TEST 1 (plain API): FAILED {type(exc).__name__}: {exc}")
        return
    text = " ".join(block.text for block in reply.content if block.type == "text")
    print(f"TEST 1 (plain API): OK, answer {text!r}")


async def sdk_test() -> None:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, query

    options = ClaudeAgentOptions(
        cwd=r"C:\Users\NSDAA\CRYPTO",
        disallowed_tools=["Bash", "Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch"],
    )
    texts: list[str] = []
    async for message in query(prompt="Reply with the single word OK. Do not use any tool.", options=options):
        if isinstance(message, AssistantMessage):
            texts += [block.text for block in message.content if isinstance(block, TextBlock)]
        elif isinstance(message, ResultMessage):
            state = "FAILED" if message.is_error else "OK"
            print(f"TEST 2 (Agent SDK): {state}, result {message.result!r}, text {' '.join(texts)!r}")


if __name__ == "__main__":
    api_test()
    try:
        asyncio.run(sdk_test())
    except Exception as exc:  # report, never a traceback full of paths
        print(f"TEST 2 (Agent SDK): FAILED {type(exc).__name__}: {exc}")
    sys.stdout.flush()
