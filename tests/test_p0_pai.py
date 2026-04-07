"""Tests for P0 PAI integration changes — TDD: written before code."""

import os
import tempfile
from pathlib import Path


# ── Test 1: Read-only MCP mode strips write tools ─────────────────────────

def test_readonly_mode_strips_write_tools():
    """MEMPALACE_READONLY=1 should remove write tools from TOOLS dict."""
    os.environ["MEMPALACE_READONLY"] = "1"
    try:
        # Force reimport to pick up env var
        import importlib
        import mempalace.mcp_server as mcp
        importlib.reload(mcp)

        write_tools = [
            "mempalace_add_drawer",
            "mempalace_delete_drawer",
            "mempalace_diary_write",
            "mempalace_kg_add",
            "mempalace_kg_invalidate",
        ]
        for tool in write_tools:
            assert tool not in mcp.TOOLS, f"{tool} should be removed in readonly mode"
    finally:
        del os.environ["MEMPALACE_READONLY"]
        importlib.reload(mcp)  # restore


def test_normal_mode_has_write_tools():
    """Without MEMPALACE_READONLY, write tools should be present."""
    os.environ.pop("MEMPALACE_READONLY", None)
    import importlib
    import mempalace.mcp_server as mcp
    importlib.reload(mcp)

    assert "mempalace_add_drawer" in mcp.TOOLS
    assert "mempalace_delete_drawer" in mcp.TOOLS
    assert "mempalace_diary_write" in mcp.TOOLS


# ── Test 2: Frontmatter stripping ────────────────────────────────────────

def test_strip_frontmatter_removes_yaml():
    """strip_frontmatter should remove YAML --- blocks from content."""
    from mempalace.miner import strip_frontmatter

    content = """---
name: Test Memory
description: A test memory file
type: feedback
---

Always write tests before code changes.

**Why:** Formation rule."""

    result = strip_frontmatter(content)
    assert "name: Test Memory" not in result
    assert "type: feedback" not in result
    assert "Always write tests before code changes." in result
    assert "**Why:** Formation rule." in result


def test_strip_frontmatter_no_frontmatter():
    """Content without frontmatter should pass through unchanged."""
    from mempalace.miner import strip_frontmatter

    content = "Just plain content with no YAML."
    result = strip_frontmatter(content)
    assert result == content


def test_strip_frontmatter_empty():
    """Empty content should return empty."""
    from mempalace.miner import strip_frontmatter
    assert strip_frontmatter("") == ""
    assert strip_frontmatter("---\nname: x\n---") == ""


# ── Test 3: Mining scope control ─────────────────────────────────────────

def test_mine_no_recurse(tmp_path):
    """no_recurse=True should only process files in top-level directory."""
    import yaml
    import chromadb
    from mempalace.miner import mine

    # Create directory structure
    (tmp_path / "top_level.md").write_text("# Top level content about testing\n" * 20)
    sub = tmp_path / "subdir"
    sub.mkdir()
    (sub / "nested.md").write_text("# Nested content that should be skipped\n" * 20)

    # Create mempalace.yaml
    (tmp_path / "mempalace.yaml").write_text(yaml.dump({
        "wing": "test",
        "rooms": [{"name": "general", "description": "General"}],
    }))

    palace_path = str(tmp_path / "palace")
    mine(str(tmp_path), palace_path, no_recurse=True)

    client = chromadb.PersistentClient(path=palace_path)
    col = client.get_collection("mempalace_drawers")

    # Get all source files
    results = col.get(include=["metadatas"])
    source_files = {m.get("source_file", "") for m in results["metadatas"]}

    # Should have top_level.md but NOT nested.md
    has_top = any("top_level.md" in f for f in source_files)
    has_nested = any("nested.md" in f for f in source_files)

    assert has_top, "Top-level file should be mined"
    assert not has_nested, "Nested file should be skipped with no_recurse=True"
