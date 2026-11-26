"""Exportação: DOCX, PDF, EPUB, TXT e Markdown."""
from .model import Block, Document, ExportOptions, Run  # noqa: F401

FORMATS = {
    "docx": ("Word (DOCX)", ".docx"),
    "pdf": ("PDF", ".pdf"),
    "epub": ("EPUB (livro digital)", ".epub"),
    "txt": ("Texto simples (TXT)", ".txt"),
    "md": ("Markdown", ".md"),
}


def write(doc, path, opts) -> None:
    fmt = opts.fmt
    if fmt == "docx":
        from .docx_writer import write_docx
        write_docx(doc, path, opts)
    elif fmt == "pdf":
        from .pdf_writer import write_pdf
        write_pdf(doc, path, opts)
    elif fmt == "epub":
        from .epub_writer import write_epub
        write_epub(doc, path, opts)
    elif fmt == "txt":
        from .text_writers import write_txt
        write_txt(doc, path, opts)
    elif fmt == "md":
        from .text_writers import write_md
        write_md(doc, path, opts)
    else:
        raise ValueError(f"formato desconhecido: {fmt}")
