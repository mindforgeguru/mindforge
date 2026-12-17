"""A small thread pool for CPU-heavy document work: PDF papers and reports,
the PowerPoint export and parse, and the photo clean-up.

These ran through asyncio.to_thread, on the shared default pool that also
carries every storage call and picture served. Builds take seconds (a
100-question Hindi answer key ~9 s), so a burst of downloads could take every
shared thread and stall pictures and uploads server-wide (2026-12-17). Python
runs this work one piece at a time anyway, so a few threads lose nothing;
a burst now queues here instead.
"""
import asyncio
import functools
from concurrent.futures import ThreadPoolExecutor

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cpu")


async def run_cpu(fn, *args, **kwargs):
    """`await asyncio.to_thread(fn, ...)`, on the document pool."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_POOL, functools.partial(fn, *args, **kwargs))
