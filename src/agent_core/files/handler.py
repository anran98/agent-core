"""File handling - document parsing and storage."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_core.tools.registry import ToolDefinition, ToolRegistry


@dataclass
class ParsedDocument:
    filename: str
    mime_type: str
    extracted: dict[str, Any]
    raw_text: str = ""


class FileHandler:
    """Parse and manage documents."""

    def __init__(self, storage_dir: str | Path = "/tmp/agent-core-files"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    async def parse(self, file_path: str | Path) -> ParsedDocument:
        """Parse a document and extract structured data."""
        path = Path(file_path).resolve()

        # Path traversal guard: ensure file is under storage_dir
        if not path.is_relative_to(self.storage_dir.resolve()):
            raise ValueError(f"Access denied: {path} is outside storage directory")

        mime = self._detect_mime(path)

        if mime == "text/plain" or mime == "text/markdown":
            text = await asyncio.to_thread(path.read_text, encoding="utf-8")
            return ParsedDocument(filename=path.name, mime_type=mime, extracted={"text": text}, raw_text=text)

        if mime == "text/csv":
            text = await asyncio.to_thread(path.read_text, encoding="utf-8")
            lines = text.strip().split("\n")
            return ParsedDocument(
                filename=path.name,
                mime_type=mime,
                extracted={"row_count": len(lines) - 1, "headers": lines[0] if lines else ""},
                raw_text=text,
            )

        # For other types, return basic info (PDF parsing would need external lib)
        stat = await asyncio.to_thread(path.stat)
        return ParsedDocument(
            filename=path.name,
            mime_type=mime,
            extracted={"size_bytes": stat.st_size},
        )

    def _detect_mime(self, path: Path) -> str:
        suffix_map = {
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".csv": "text/csv",
            ".json": "application/json",
            ".pdf": "application/pdf",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        return suffix_map.get(path.suffix.lower(), "application/octet-stream")


_file_handler: FileHandler | None = None


def set_file_handler(handler: FileHandler):
    global _file_handler
    _file_handler = handler


async def parse_document_handler(file_path: str) -> dict:
    if not _file_handler:
        return {"error": "File handler not initialized", "is_error": True}
    doc = await _file_handler.parse(file_path)
    return {"filename": doc.filename, "mime_type": doc.mime_type, "extracted": doc.extracted}


def register_file_tools(registry: ToolRegistry):
    registry.register(
        ToolDefinition(
            name="parse_document",
            description="Parse a document file and extract structured data.",
            input_schema={
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to the document file"},
                },
                "required": ["file_path"],
            },
        ),
        parse_document_handler,
    )
