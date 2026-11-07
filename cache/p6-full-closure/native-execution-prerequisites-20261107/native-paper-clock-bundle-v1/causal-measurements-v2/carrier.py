import asyncio, sys
from dataclasses import dataclass
original = SystemExit(23) if sys.argv[1] == "SystemExit" else KeyboardInterrupt("declared")
async def operation():
    try:
        raise original
    finally:
        await asyncio.sleep(0.001)
        print("ORIGINAL_FINALLY_DONE", flush=True)
@dataclass
class Outcome:
    value: object = None
    error: BaseException | None = None
async def carrier():
    try:
        return Outcome(value=await operation())
    except BaseException as error:
        return Outcome(error=error)
async def main():
    task = asyncio.create_task(carrier())
    try:
        result = await asyncio.shield(task)
        if result.error is not None:
            raise result.error
    except BaseException as error:
        print("OBSERVER_SAME_ORIGINAL", error is original, flush=True)
    print("SCENARIO_DONE", flush=True)
try:
    asyncio.run(main())
except BaseException as error:
    print("RUNNER_PROCESS_INTERRUPT", type(error).__name__, flush=True)
    raise SystemExit(23 if isinstance(error, SystemExit) else 24)
