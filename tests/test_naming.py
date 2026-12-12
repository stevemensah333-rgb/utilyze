import pytest

from pilot.naming import attempt_names, private_dirname


def test_attempt_names():
    assert attempt_names("logistic_fit-0001", 1) == ("run/logistic_fit-0001", "logistic_fit-0001")
    assert attempt_names("logistic_fit-0001", 2) == (
        "run/logistic_fit-0001-a2",
        "logistic_fit-0001-a2",
    )
    assert private_dirname("logistic_fit-0001-a2") == "logistic_fit-0001-a2"
    with pytest.raises(ValueError):
        attempt_names("x", 0)
