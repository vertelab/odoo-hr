# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Text extraction from an uploaded CV document.

Two formats are supported — PDF and DOCX — because those are what a
candidate actually sends. Everything else is rejected with a clear
message rather than parsed badly.

THE SCANNED-PDF CASE is the one that matters in practice: a CV printed,
signed and scanned has a page image and no text layer. pdfminer returns
an empty string, and an AI parser given an empty string invents a CV.
We therefore fail loudly with "the document could not be read" instead of
sending nothing to a model.

No OCR here. OCR is a separate capability (tesseract, language packs) and
silently degrading to "empty text" is worse than saying so.
"""

import io
import logging
import re
import zipfile

from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = ('pdf', 'docx')
MIN_TEXT_LENGTH = 40


def extract_text(binary_content, filename):
    """Return the plain text of a PDF or DOCX, or raise UserError.

    `binary_content` is the raw bytes (ir.attachment.raw).
    """
    extension = (filename or '').rsplit('.', 1)[-1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise UserError(_(
            'Filtypen "%(ext)s" stöds inte. Ladda upp PDF eller DOCX.',
            ext=extension or _('okänd')))

    if extension == 'pdf':
        text = _extract_pdf(binary_content)
    else:
        text = _extract_docx(binary_content)

    if len(text.strip()) < MIN_TEXT_LENGTH:
        raise UserError(_(
            'Dokumentet kunde inte läsas — det innehåller ingen text. '
            'En skannad PDF utan textlager kan inte tolkas; ladda upp '
            'originalfilen eller en PDF med text.'))
    return text


def _extract_pdf(binary_content):
    try:
        from pdfminer.high_level import extract_text as pdfminer_extract
    except ImportError:  # pragma: no cover — dependency declared in manifest
        raise UserError(_(
            'PDF-läsaren (pdfminer.six) är inte installerad på servern.'))
    try:
        return pdfminer_extract(io.BytesIO(binary_content)) or ''
    except Exception as error:  # noqa: BLE001 — any parse error is the same
        _logger.warning('CV PDF extraction failed: %s', error)
        return ''


def _extract_docx(binary_content):
    """DOCX is a zip with word/document.xml — stdlib is enough.

    python-docx would also work, but it adds a dependency for a job that
    is "concatenate the text runs". The naive strip of tags loses
    paragraph breaks, so we convert </w:p> to a newline first: a CV
    without line breaks is one long unparseable sentence.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(binary_content)) as archive:
            xml = archive.read('word/document.xml').decode(
                'utf-8', errors='replace')
    except (zipfile.BadZipFile, KeyError) as error:
        _logger.warning('CV DOCX extraction failed: %s', error)
        return ''

    xml = re.sub(r'</w:p>', '\n', xml)
    xml = re.sub(r'<w:tab[^>]*/>', '\t', xml)
    text = re.sub(r'<[^>]+>', '', xml)
    # Unescape the five XML entities the document legitimately contains.
    for entity, char in (('&lt;', '<'), ('&gt;', '>'), ('&quot;', '"'),
                         ('&apos;', "'"), ('&amp;', '&')):
        text = text.replace(entity, char)
    return text
