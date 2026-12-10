"""A paper's total comes from its questions (found 2026-12-10: an offline
total came from the requested counts, and editing any question re-summed the
'attempt any n-1 of n' choice questions, raising 6 marks to 8)."""
import inspect

from app.core.paper_marks import paper_total

SA = {"type": "short_answer", "marks": 2}
LA = {"type": "long_answer", "marks": 3}
MCQ = {"type": "mcq", "marks": 1}


def test_choice_sections_count_one_fewer_on_paper():
    # 3 MCQs + "attempt any 3 of 4" short + "any 1 of 2" long = 3 + 6 + 3
    assert paper_total([MCQ] * 3 + [SA] * 4 + [LA] * 2, offline=True) == 12


def test_single_choice_question_counts():
    assert paper_total([SA], offline=True) == 2


def test_short_ai_reply_is_not_padded():
    # Asked for 5 MCQs, got 4: the paper is out of 4, not 5.
    assert paper_total([MCQ] * 4, offline=True) == 4


def test_online_counts_everything():
    assert paper_total([MCQ, {"type": "numerical", "marks": 2}], offline=False) == 3


def test_bad_marks_count_as_one():
    assert paper_total([{"type": "vsa", "marks": "x"}], offline=True) == 1


def test_generation_and_editing_use_it():
    from app.routers import teacher
    assert "paper_total(questions" in inspect.getsource(teacher.generate_test)
    edit = [n for n, f in vars(teacher).items()
            if inspect.iscoroutinefunction(f) and "test.total_marks = total_marks" in inspect.getsource(f)]
    assert edit and all("paper_total(questions" in inspect.getsource(getattr(teacher, n)) for n in edit)
