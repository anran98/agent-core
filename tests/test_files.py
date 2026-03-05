"""Tests for file handler."""

import pytest

from agent_core.files.handler import FileHandler, register_file_tools, parse_document_handler, set_file_handler
from agent_core.tools.registry import ToolRegistry


class TestFileHandler:
    @pytest.mark.asyncio
    async def test_parse_text_file(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("Hello world")
        handler = FileHandler(storage_dir=tmp_path)
        doc = await handler.parse(f)
        assert doc.filename == "test.txt"
        assert doc.mime_type == "text/plain"
        assert doc.extracted["text"] == "Hello world"
        assert doc.raw_text == "Hello world"

    @pytest.mark.asyncio
    async def test_parse_csv_file(self, tmp_path):
        f = tmp_path / "data.csv"
        f.write_text("name,amount\nAlice,100\nBob,200")
        handler = FileHandler(storage_dir=tmp_path)
        doc = await handler.parse(f)
        assert doc.mime_type == "text/csv"
        assert doc.extracted["row_count"] == 2
        assert "name" in doc.extracted["headers"]

    @pytest.mark.asyncio
    async def test_parse_unknown_type(self, tmp_path):
        f = tmp_path / "data.xyz"
        f.write_bytes(b"\x00\x01\x02")
        handler = FileHandler(storage_dir=tmp_path)
        doc = await handler.parse(f)
        assert doc.mime_type == "application/octet-stream"
        assert "size_bytes" in doc.extracted

    @pytest.mark.asyncio
    async def test_parse_markdown(self, tmp_path):
        f = tmp_path / "readme.md"
        f.write_text("# Title\nContent here")
        handler = FileHandler(storage_dir=tmp_path)
        doc = await handler.parse(f)
        assert doc.mime_type == "text/markdown"
        assert doc.extracted["text"] == "# Title\nContent here"


class TestParseDocumentHandler:
    @pytest.mark.asyncio
    async def test_handler(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("parsed content")
        set_file_handler(FileHandler(storage_dir=tmp_path))
        result = await parse_document_handler(str(f))
        assert result["filename"] == "test.txt"
        assert result["extracted"]["text"] == "parsed content"

    @pytest.mark.asyncio
    async def test_handler_no_file_handler(self):
        set_file_handler(None)
        result = await parse_document_handler("/any/path")
        assert result["is_error"] is True


class TestFileToolRegistration:
    def test_registers_parse_document(self):
        registry = ToolRegistry()
        register_file_tools(registry)
        assert "parse_document" in registry.tool_names
