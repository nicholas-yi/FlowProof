"""The README's offline quickstart: a scripted run that needs no model, network or credits."""

from __future__ import annotations

from pathlib import Path

from flowproof.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_readme_demo_runs_offline_seals_evidence_and_verifies(tmp_path, capsys) -> None:
    code = main([
        "run", str(ROOT / "examples" / "review_files.fp"),
        "--bind", "scout=mock", "--bind", "reviewer=mock",
        "--mock-script", str(ROOT / "examples" / "review_files.mock.json"),
        "--input", "change_summary=switch invoices to UTC",
        "--source", str(tmp_path), "--evidence", str(tmp_path / "evidence"),
    ])
    out = capsys.readouterr().out
    assert code == 0
    assert "outcome: ok" in out
    assert "result: Risks: rounding in billing totals" in out
    assert "calls: 4 (reviewer 2, scout 2); static bound 2..7; held: True" in out
    (run,) = (tmp_path / "evidence").iterdir()
    assert main(["evidence", "verify", str(run)]) == 0
    assert capsys.readouterr().out.strip().endswith("verified")
