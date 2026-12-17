"""Document builds use their own small pool (2026-12-17): a burst of slow
PDF downloads on the shared pool would stall every picture and upload."""
import asyncio
import os
import time

from app.core.cpu_pool import run_cpu

BURST = min(32, (os.cpu_count() or 1) + 4) + 4  # more than the shared pool


def test_a_burst_of_builds_leaves_storage_calls_free():
    def slow_build(n):
        time.sleep(0.5)
        return n

    async def main():
        builds = [asyncio.create_task(run_cpu(slow_build, i)) for i in range(BURST)]
        await asyncio.sleep(0.05)
        t = time.monotonic()
        await asyncio.wait_for(asyncio.to_thread(lambda: None), 1)
        side = time.monotonic() - t
        return side, await asyncio.gather(*builds)

    side, results = asyncio.run(main())
    assert side < 0.2
    assert results == list(range(BURST))
