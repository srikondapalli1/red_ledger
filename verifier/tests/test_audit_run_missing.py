"""audit_run must fail clearly, not with a traceback, when a run directory is incomplete."""

from verifier.audit_run import main


def test_missing_world_json_fails_with_message(tmp_path, capsys):
    (tmp_path / "results.json").write_text("[]")
    (tmp_path / "verdicts.json").write_text("[]")
    assert main([str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "world.json" in err and "missing" in err
