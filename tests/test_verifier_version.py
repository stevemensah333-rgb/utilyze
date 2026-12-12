def test_version_changes_with_verifier_or_checker_source(tmp_path):
    from pilot.verify import verifier_version

    (tmp_path / "pilot").mkdir()
    (tmp_path / "tasks/logistic_fit").mkdir(parents=True)
    verifier = tmp_path / "pilot/verify.py"
    checker = tmp_path / "tasks/logistic_fit/check.py"
    verifier.write_text("verifier source A")
    checker.write_text("checker source A")
    first = verifier_version("logistic_fit", root=tmp_path)
    assert first.startswith("0.1.0+")
    verifier.write_text("verifier source B")
    second = verifier_version("logistic_fit", root=tmp_path)
    assert second != first
    checker.write_text("checker source B")
    third = verifier_version("logistic_fit", root=tmp_path)
    assert third != second
    assert verifier_version("logistic_fit", root=tmp_path) == third
