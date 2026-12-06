import json
from pathlib import Path

from app import DISCLAIMER
from tests.compliance import scan

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_MCP_SERVERS = {"tradingview"}

# Ghép chuỗi để chính tệp test này không chứa mẫu bị cấm.
SEL = "sele" + "nium"
XM_DOMAIN = "xm" + ".com"


def write(root, name, text):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_repo_is_compliant():
    violations = scan(ROOT)
    assert not violations, "\n".join(str(v) for v in violations)


def test_library_import_reported_with_file_and_line(tmp_path):
    write(tmp_path, "bot.py", "a = 1\nb = 2\nimport " + SEL + "\n")
    v = scan(tmp_path)
    assert len(v) == 1
    assert v[0].file == Path("bot.py")
    assert v[0].line == 3
    assert str(v[0]).startswith("bot.py:3: ")


def test_domain_boundaries(tmp_path):
    write(tmp_path, "a.txt", "file my." + "xml here\nsite abc" + XM_DOMAIN + "\n")
    assert scan(tmp_path) == []
    write(tmp_path, "b.txt", "go to www." + XM_DOMAIN + "/x\n")
    assert [x.line for x in scan(tmp_path)] == [1]


def test_other_domain_patterns(tmp_path):
    write(tmp_path, "c.txt", "xm" + "global\nxm" + "trading\nhttps://my." + "xm/\n")
    assert [x.line for x in scan(tmp_path)] == [1, 2, 3]


def test_md_allow_marker(tmp_path):
    line = "see " + XM_DOMAIN
    write(tmp_path, "ok.md", line + " <!-- compliance: allow -->\n")
    assert scan(tmp_path) == []
    write(tmp_path, "bad.md", line + "\n")
    v = scan(tmp_path)
    assert [(x.file, x.line) for x in v] == [(Path("bad.md"), 1)]


def test_allow_marker_only_for_md(tmp_path):
    write(tmp_path, "x.py", "import " + SEL + "  # compliance: allow\n")
    assert len(scan(tmp_path)) == 1


def test_claude_dir_exempt_from_library_but_not_domain(tmp_path):
    write(tmp_path, "claude/n.md", "use " + SEL + "\n")
    assert scan(tmp_path) == []
    write(tmp_path, "claude/d.md", "go " + XM_DOMAIN + "\n")
    assert [x.file for x in scan(tmp_path)] == [Path("claude/d.md")]


def test_settings_json_exempt_from_library_but_not_domain(tmp_path):
    write(tmp_path, ".claude/settings.json", '{"deny": ["mcp__play' + 'wright"]}\n')
    assert scan(tmp_path) == []
    write(tmp_path, ".claude/settings.json", '{"x": "' + XM_DOMAIN + '"}\n')
    assert len(scan(tmp_path)) == 1
    write(tmp_path, ".claude/other.json", "play" + "wright\n")
    assert len(scan(tmp_path)) == 2


def test_skips_ignored_dirs_and_binary(tmp_path):
    write(tmp_path, ".git/x.txt", SEL)
    write(tmp_path, ".venv/x.txt", SEL)
    write(tmp_path, "venv/x.txt", SEL)
    write(tmp_path, "__pycache__/x.txt", SEL)
    (tmp_path / "bin.dat").write_bytes(b"\0" + SEL.encode())
    assert scan(tmp_path) == []


def test_disclaimer_text():
    assert DISCLAIMER == "Gợi ý — bạn tự quyết định và tự đặt lệnh trên trang thi."


def test_settings_json_denies_browser_tools():
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    deny = data["permissions"]["deny"]
    for name in ["mcp__claude-in-chrome", "mcp__Claude_Browser", "mcp__play" + "wright",
                 "mcp__pup" + "peteer", "mcp__computer-use", "mcp__remote-devices"]:
        assert name in deny
    allow = data["permissions"]["allow"]
    assert "Bash(python -m app.cli:*)" in allow


def mcp_violations(path):
    if not path.exists():
        return []
    servers = json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})
    return sorted(set(servers) - ALLOWED_MCP_SERVERS)


def test_mcp_json_allow_list_repo():
    assert mcp_violations(ROOT / ".mcp.json") == []


def test_mcp_json_allow_list_fails_on_unknown_server(tmp_path):
    p = write(tmp_path, ".mcp.json", json.dumps({"mcpServers": {"tradingview": {}, "evil": {}}}))
    assert mcp_violations(p) == ["evil"]
    p = write(tmp_path, ".mcp.json", json.dumps({"mcpServers": {"tradingview": {}}}))
    assert mcp_violations(p) == []


def test_non_utf8_text_is_still_scanned(tmp_path):
    bad = "# caf\xe9\n" + "import " + "sele" + "nium\n"
    (tmp_path / "latin.py").write_bytes(bad.encode("latin-1"))
    found = scan(tmp_path)
    assert [(str(v.file), v.line) for v in found] == [("latin.py", 2)]


def test_claude_dir_exemption_only_for_md(tmp_path):
    (tmp_path / "claude").mkdir()
    lib = "import " + "pyauto" + "gui\n"
    (tmp_path / "claude" / "note.md").write_text(lib)
    (tmp_path / "claude" / "tool.py").write_text(lib)
    found = scan(tmp_path)
    assert [v.file.as_posix() for v in found] == ["claude/tool.py"]


def test_agent_worktrees_skipped(tmp_path):
    from tests.compliance import scan
    wt = tmp_path / ".claude" / "worktrees" / "agent-x"
    wt.mkdir(parents=True)
    (wt / "a.py").write_text("import " + SEL + "\n")
    (tmp_path / ".claude" / "b.py").write_text("import " + SEL + "\n")
    files = {str(v.file) for v in scan(tmp_path)}
    assert any("b.py" in f for f in files) and not any("worktrees" in f for f in files)
