"""`python -m app.cli --help` không được lỗi (ký tự % trong help phải viết %%)."""
import pytest

from app import cli


def test_main_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as e:
        cli.build_parser().parse_args(["--help"])
    assert e.value.code == 0
    assert "risk" in capsys.readouterr().out
