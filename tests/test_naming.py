import pytest

from pilot.naming import attempt_names, private_dirname


def test_attempt_names():
    assert attempt_names("logistic_fit-0001", 1) == ("run/logistic_fit-0001", "logistic_fit-0001")
    assert attempt_names("logistic_fit-0001", 2) == (
        "run/logistic_fit-0001.a2",
        "logistic_fit-0001.a2",
    )
    assert private_dirname("logistic_fit-0001.a2") == "logistic_fit-0001.a2"
    with pytest.raises(ValueError):
        attempt_names("x", 0)


def test_custom_task_id_cannot_alias_retry():
    assert attempt_names("sample", 2) != attempt_names("sample-a2", 1)
    assert attempt_names("sample", 2) == ("run/sample.a2", "sample.a2")
    assert attempt_names("sample-a2", 1) == ("run/sample-a2", "sample-a2")


@pytest.mark.parametrize("task_id", ["sample.a2", "../sample", "sample/name", ""])
def test_task_ids_cannot_use_attempt_separator(task_id):
    with pytest.raises(ValueError, match="task id"):
        attempt_names(task_id, 1)
