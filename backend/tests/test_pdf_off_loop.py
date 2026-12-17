"""PDF builds run on a worker thread (2026-12-17): a 100-question Hindi answer
key took ~9 s and, on the event loop, held every other request meanwhile."""
import asyncio
import time

import fitz

from app.services import pdf_service

HINDI = [dict(type="short_answer", question="घन का आयतन ज्ञात कीजिए। " * 4,
              marks=2, answer="उत्तर " * 20) for _ in range(40)]


def _text(pdf: bytes) -> str:
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        return "".join(p.get_text() for p in doc)


def test_the_loop_keeps_answering_while_a_paper_builds():
    async def main():
        ticks = 0
        build = asyncio.create_task(pdf_service.generate_answer_key_pdf(
            HINDI, "Cubes", grade=8, subject="Mathematics"))
        start = time.monotonic()
        while not build.done():
            await asyncio.sleep(0.01)
            ticks += 1
        return ticks, time.monotonic() - start, build.result()
    ticks, took, pdf = asyncio.run(main())
    assert pdf.startswith(b"%PDF")
    # On the loop the build would finish before a single tick ran.
    assert ticks >= 5, (ticks, took)


def test_builds_at_the_same_time_each_come_out_whole():
    titles = [f"Paper {n}" for n in range(4)]

    async def main():
        return await asyncio.gather(*(
            pdf_service.generate_offline_test_pdf(
                HINDI, t, grade=8, subject="Mathematics") for t in titles))
    pdfs = asyncio.run(main())
    alone = _text(asyncio.run(pdf_service.generate_offline_test_pdf(
        HINDI, titles[0], grade=8, subject="Mathematics")))
    assert _text(pdfs[0]) == alone
    for t, pdf in zip(titles, pdfs):
        text = _text(pdf)
        assert t in text
        assert sum(other in text for other in titles) == 1
