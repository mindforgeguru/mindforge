"""Generating a test tells staff only; students hear at publish (QA 2026-12-16).

Generation pushed "New Test Available" to every student and parent in the grade
(optional-subject non-takers included) for an unpublished draft they couldn't
see, then publish announced it again. Read from source so no router is imported
(see test_auto_quiz_approval on why)."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "app" / "routers" / "teacher.py"


def _function_source(name: str) -> str:
    tree = ast.parse(SRC.read_text())
    node = next(n for n in ast.walk(tree)
                if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef)) and n.name == name)
    return ast.get_source_segment(SRC.read_text(), node)


def test_generation_sends_no_student_push_or_grade_broadcast():
    src = _function_source("generate_test")
    assert "send_to_tokens" not in src and "send_to_token(" not in src
    assert "publish_to_grade" not in src
    assert "publish_to_users(staff_ids" in src


def test_publish_still_announces():
    assert "announce_test_to_students" in _function_source("publish_test")
