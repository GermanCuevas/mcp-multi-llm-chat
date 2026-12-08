from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
ALLOWED_EXTENSIONS = {".md", ".txt"}

mcp = FastMCP("LocalDocsMCP", log_level="ERROR")


def _resolve_doc_path(doc_id: str) -> Path:
    """Resolve a document ID inside DOCS_DIR, blocking path traversal."""
    if not doc_id or Path(doc_id).name != doc_id:
        raise ValueError(f"Invalid document id: '{doc_id}'")

    candidate = (DOCS_DIR / doc_id).resolve()
    docs_root = DOCS_DIR.resolve()
    if candidate.parent != docs_root:
        raise ValueError(f"Access denied for document id: '{doc_id}'")

    if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension for '{doc_id}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}"
        )

    return candidate


@mcp.tool(
    name="read_doc_contents",
    description="Read the contents of a local document and return it as a string.",
)
def read_document(
    doc_id: str = Field(description="Filename of the document to read (e.g. 'plan.md')"),
) -> str:
    path = _resolve_doc_path(doc_id)
    if not path.is_file():
        raise ValueError(f"Document '{doc_id}' not found")
    return path.read_text(encoding="utf-8")


@mcp.tool(
    name="edit_document",
    description="Edit a local document by replacing an exact text match with new text.",
)
def edit_document(
    doc_id: str = Field(description="Filename of the document to edit"),
    old_str: str = Field(
        description="Exact text to replace (must match including whitespace)"
    ),
    new_str: str = Field(description="New text to insert in place of old_str"),
) -> str:
    path = _resolve_doc_path(doc_id)
    if not path.is_file():
        raise ValueError(f"Document '{doc_id}' not found")

    content = path.read_text(encoding="utf-8")
    if old_str not in content:
        raise ValueError(f"Text to replace was not found in '{doc_id}'")

    updated = content.replace(old_str, new_str, 1)
    path.write_text(updated, encoding="utf-8")
    return f"Successfully updated '{doc_id}'."


@mcp.tool(
    name="create_document",
    description="Create a new .md or .txt document in the docs folder.",
)
def create_document(
    doc_id: str = Field(description="Filename for the new document (must end in .md or .txt)"),
    content: str = Field(description="Initial text content of the document"),
) -> str:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    path = _resolve_doc_path(doc_id)
    if path.exists():
        raise ValueError(f"Document '{doc_id}' already exists")

    path.write_text(content, encoding="utf-8")
    return f"Successfully created '{doc_id}'."


@mcp.resource("docs://documents", mime_type="application/json")
def list_docs() -> list[str]:
    if not DOCS_DIR.is_dir():
        return []
    return sorted(
        p.name
        for p in DOCS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS
    )


@mcp.resource("docs://documents/{doc_id}", mime_type="text/plain")
def fetch_doc(doc_id: str) -> str:
    path = _resolve_doc_path(doc_id)
    if not path.is_file():
        raise ValueError(f"Document '{doc_id}' not found")
    return path.read_text(encoding="utf-8")


@mcp.prompt(
    name="format",
    description="Rewrites the contents of a document in clean Markdown format.",
)
def format_document(
    doc_id: str = Field(description="Filename of the document to format"),
) -> list[base.Message]:
    prompt = f"""Your goal is to reformat a document to be written with clean Markdown syntax.

The id of the document you need to reformat is:
<document_id>
{doc_id}
</document_id>

First read the document with 'read_doc_contents'. Add headers, bullet points, or tables as appropriate without changing the original meaning.
Then use 'edit_document' to save the changes, and respond with the final version of the document without explaining your changes."""
    return [base.UserMessage(prompt)]


@mcp.prompt(
    name="summarize",
    description="Summarizes a document into concise bullet points.",
)
def summarize_document(
    doc_id: str = Field(description="Filename of the document to summarize"),
) -> list[base.Message]:
    prompt = f"""Read the document '{doc_id}' using 'read_doc_contents' and provide a concise summary in bullet points highlighting the key takeaways."""
    return [base.UserMessage(prompt)]


if __name__ == "__main__":
    mcp.run(transport="stdio")
