"""The family's fee summary says when the year's fee isn't set yet, instead of
a ₹0 total that read as nothing owed."""
import inspect

from app.schemas.fees import StudentFeeSummary


def test_flag_defaults_to_set():
    s = StudentFeeSummary(student_id=1, academic_year="2028-29", grade=8,
                          total_fee=0, total_paid=0, balance_due=0, payments=[])
    assert s.fee_set is True


def test_every_family_fee_summary_sets_it():
    from app.routers import parent, student
    for fn in (student.get_my_fees, student.get_student_dashboard_summary,
               parent.get_child_fees, parent.get_parent_dashboard_summary):
        assert "fee_set=structure is not None" in inspect.getsource(fn), fn.__name__
