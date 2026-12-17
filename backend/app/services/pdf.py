"""Extração de texto e renderização de páginas de PDF (pypdfium2, sem dependências de sistema)."""

import io
import zipfile

import pypdfium2 as pdfium

MIN_CHARS_PAGINA_COM_TEXTO = 80


def eh_pdf(dados: bytes) -> bool:
    return dados[:5] == b"%PDF-" or b"%PDF-" in dados[:1024]


def eh_zip(dados: bytes) -> bool:
    return dados[:4] == b"PK\x03\x04"


def extrair_paginas(dados: bytes, max_paginas: int = 300) -> list[str]:
    """Texto de cada página (string vazia para páginas escaneadas)."""
    pdf = pdfium.PdfDocument(dados)
    try:
        textos: list[str] = []
        for i in range(min(len(pdf), max_paginas)):
            page = pdf[i]
            try:
                tp = page.get_textpage()
                try:
                    textos.append(tp.get_text_bounded() or "")
                finally:
                    tp.close()
            finally:
                page.close()
        return textos
    finally:
        pdf.close()


def total_paginas(dados: bytes) -> int:
    pdf = pdfium.PdfDocument(dados)
    try:
        return len(pdf)
    finally:
        pdf.close()


def renderizar_paginas_jpeg(dados: bytes, indices: list[int], dpi: int = 150) -> list[bytes]:
    """Renderiza páginas como JPEG em tons de cinza (bom para leitura por visão)."""
    pdf = pdfium.PdfDocument(dados)
    try:
        saida: list[bytes] = []
        for i in indices:
            page = pdf[i]
            try:
                img = page.render(scale=dpi / 72).to_pil().convert("L")
                # limita o maior lado para não estourar limites da API
                img.thumbnail((2000, 2000))
                buf = io.BytesIO()
                img.save(buf, "JPEG", quality=72, optimize=True)
                saida.append(buf.getvalue())
                img.close()
            finally:
                page.close()
        return saida
    finally:
        pdf.close()


def paginas_sem_texto(textos: list[str]) -> list[int]:
    return [i for i, t in enumerate(textos) if len(t.strip()) < MIN_CHARS_PAGINA_COM_TEXTO]


def pdfs_de_zip(dados: bytes, max_arquivos: int = 6) -> list[tuple[str, bytes]]:
    """Extrai PDFs de um ZIP, priorizando nomes com 'edital' e 'termo de referência'."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile:
        return []
    candidatos = [n for n in zf.namelist() if n.lower().endswith(".pdf") and zf.getinfo(n).file_size > 0]

    def prioridade(nome: str) -> tuple[int, int]:
        n = nome.lower()
        if "edital" in n:
            p = 0
        elif "termo" in n or "_tr" in n or "referencia" in n or "referência" in n:
            p = 1
        else:
            p = 2
        return (p, -zf.getinfo(nome).file_size)

    candidatos.sort(key=prioridade)
    saida = []
    for nome in candidatos[:max_arquivos]:
        if zf.getinfo(nome).file_size > 40 * 1024 * 1024:
            continue
        saida.append((nome, zf.read(nome)))
    return saida
