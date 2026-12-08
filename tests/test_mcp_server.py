import pytest

import mcp_server


@pytest.fixture
def temp_docs_dir(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "sample.md").write_text("# Title\nHello world.", encoding="utf-8")
    monkeypatch.setattr(mcp_server, "DOCS_DIR", docs_dir)
    return docs_dir


def test_list_and_read_docs(temp_docs_dir):
    assert mcp_server.list_docs() == ["sample.md"]
    assert mcp_server.read_document("sample.md") == "# Title\nHello world."
    assert mcp_server.fetch_doc("sample.md") == "# Title\nHello world."


def test_create_and_edit_document(temp_docs_dir):
    msg = mcp_server.create_document("new.txt", "Line one")
    assert "new.txt" in msg
    assert (temp_docs_dir / "new.txt").read_text(encoding="utf-8") == "Line one"

    edit_msg = mcp_server.edit_document("new.txt", "one", "two")
    assert "updated" in edit_msg.lower()
    assert (temp_docs_dir / "new.txt").read_text(encoding="utf-8") == "Line two"


def test_edit_missing_text_raises(temp_docs_dir):
    with pytest.raises(ValueError, match="not found"):
        mcp_server.edit_document("sample.md", "NON_EXISTENT", "x")


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "../.env",
        "../../etc/passwd",
        "subdir/file.md",
        "script.py",
        "config.json",
    ],
)
def test_path_traversal_and_extensions_blocked(temp_docs_dir, bad_id):
    with pytest.raises(ValueError):
        mcp_server.read_document(bad_id)


def test_prompts_interpolate_doc_id():
    fmt = mcp_server.format_document("sample.md")
    assert "sample.md" in fmt[0].content.text

    summary = mcp_server.summarize_document("sample.md")
    assert "sample.md" in summary[0].content.text
