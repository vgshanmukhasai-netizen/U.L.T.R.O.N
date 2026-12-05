"""Document & presentation utilities for ULTRON: PDF/DOCX/PPTX reading and native .pptx generation."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile


def read_pdf_text(path: Path, max_pages: int = 30) -> str:
    """Extract text from a PDF file using PySide6.QtPdf.QPdfDocument."""
    from PySide6.QtPdf import QPdfDocument

    doc = QPdfDocument()
    err = doc.load(str(path))
    if err != QPdfDocument.Error.None_:
        raise RuntimeError(f"Could not open PDF '{path.name}' ({err})")

    pages: list[str] = []
    count = min(doc.pageCount(), max_pages)
    for idx in range(count):
        selection = doc.getAllText(idx)
        page_text = selection.text().strip()
        if page_text:
            pages.append(f"--- Page {idx + 1} ---\n{page_text}")
    return "\n\n".join(pages) or "(PDF contained no extractable text)"


def read_docx_text(path: Path) -> str:
    """Extract paragraph text from a .docx Word archive using stdlib zipfile + XML."""
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            raise RuntimeError("Invalid .docx archive: missing word/document.xml")
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for para in root.iter():
        if para.tag.endswith("}p"):
            runs = [node.text for node in para.iter() if node.tag.endswith("}t") and node.text]
            if runs:
                paragraphs.append("".join(runs))
    return "\n".join(paragraphs) or "(DOCX contained no text)"


def read_pptx_text(path: Path) -> str:
    """Extract slide text from a .pptx PowerPoint archive."""
    with zipfile.ZipFile(path, "r") as zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
            key=lambda n: int(re.findall(r"\d+", n)[-1]),
        )
        slides_out: list[str] = []
        for idx, sname in enumerate(slide_names, start=1):
            root = ET.fromstring(zf.read(sname))
            texts = [node.text.strip() for node in root.iter() if node.tag.endswith("}t") and node.text and node.text.strip()]
            slides_out.append(f"--- Slide {idx} ---\n" + "\n".join(texts))
    return "\n\n".join(slides_out) or "(PPTX contained no text)"


def read_document_text(path: Path, max_chars: int = 8000) -> str:
    """Read text from PDF, DOCX, PPTX, or plain-text/code/CSV/JSON documents."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = read_pdf_text(path)
    elif suffix == ".docx":
        text = read_docx_text(path)
    elif suffix == ".pptx":
        text = read_pptx_text(path)
    else:
        text = path.read_text(encoding="utf-8", errors="replace")

    if len(text) > max_chars:
        return text[:max_chars] + "\n...[truncated]"
    return text


_CONTENT_TYPES_HEAD = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
  <Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>"""

_SLIDE_MASTER_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="0B0C10"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
  <p:clrMap bg1="dk1" tx1="lt1" bg2="dk2" tx2="lt2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>"""

_SLIDE_MASTER_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>"""

_SLIDE_LAYOUT_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">
  <p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""

_SLIDE_LAYOUT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
</Relationships>"""

_THEME_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="UltronTheme">
  <a:themeElements>
    <a:clrScheme name="Ultron"><a:dk1><a:srgbClr val="0B0C10"/></a:dk1><a:lt1><a:srgbClr val="F2ECE1"/></a:lt1><a:dk2><a:srgbClr val="15171F"/></a:dk2><a:lt2><a:srgbClr val="FFCA64"/></a:lt2><a:accent1><a:srgbClr val="FFB830"/></a:accent1><a:accent2><a:srgbClr val="E82A38"/></a:accent2><a:accent3><a:srgbClr val="D97E18"/></a:accent3><a:accent4><a:srgbClr val="988F82"/></a:accent4><a:accent5><a:srgbClr val="FFB830"/></a:accent5><a:accent6><a:srgbClr val="FFCA64"/></a:accent6><a:hlink><a:srgbClr val="FFB830"/></a:hlink><a:folHlink><a:srgbClr val="D97E18"/></a:folHlink></a:clrScheme>
    <a:fontScheme name="Ultron"><a:majorFont><a:latin typeface="Segoe UI"/></a:majorFont><a:minorFont><a:latin typeface="Segoe UI"/></a:minorFont></a:fontScheme>
    <a:fmtScheme name="Ultron"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
  </a:themeElements>
</a:theme>"""


def _build_slide_xml(slide_title: str, bullets: list[str]) -> str:
    bullet_paras = []
    for item in bullets[:10]:
        safe_line = escape(str(item).strip())
        if not safe_line:
            continue
        bullet_paras.append(
            f'<a:p><a:pPr marL="285750" indent="-285750"><a:buChar char="•"/></a:pPr>'
            f'<a:r><a:rPr lang="en-US" sz="2000"><a:solidFill><a:srgbClr val="F2ECE1"/></a:solidFill></a:rPr>'
            f'<a:t>{safe_line}</a:t></a:r></a:p>'
        )
    if not bullet_paras:
        bullet_paras.append(
            '<a:p><a:r><a:rPr lang="en-US" sz="2000"><a:solidFill><a:srgbClr val="F2ECE1"/></a:solidFill></a:rPr>'
            '<a:t> </a:t></a:r></a:p>'
        )

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:bg><p:bgPr><a:solidFill><a:srgbClr val="0B0C10"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
        <p:spPr><a:xfrm><a:off x="685800" y="457200"/><a:ext cx="7772400" cy="914400"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
        <p:txBody><a:bodyPr/><a:lstStyle/>
          <a:p><a:r><a:rPr lang="en-US" sz="3200" b="1"><a:solidFill><a:srgbClr val="FFCA64"/></a:solidFill></a:rPr><a:t>{escape(slide_title)}</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="3" name="Body"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
        <p:spPr><a:xfrm><a:off x="685800" y="1554480"/><a:ext cx="7772400" cy="4572000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
        <p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{''.join(bullet_paras)}</p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""


def create_presentation_pptx(out_path: Path, title: str, slides: list[dict[str, Any]] | str) -> Path:
    """Create an obsidian-and-gold .pptx presentation readable by PowerPoint / WPS / Impress."""
    if isinstance(slides, str):
        try:
            parsed = json.loads(slides)
            slide_specs = parsed if isinstance(parsed, list) else [{"title": title, "bullets": [slides]}]
        except json.JSONDecodeError:
            slide_specs = [{"title": title, "bullets": [line for line in slides.splitlines() if line.strip()]}]
    else:
        slide_specs = list(slides)

    if not slide_specs:
        slide_specs = [{"title": title, "bullets": ["Prepared by ULTRON OS for Shannu."]}]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ct_entries: list[str] = [_CONTENT_TYPES_HEAD]
    pres_rels: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        '  <Relationship Id="rIdMaster" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
    ]
    sld_id_list: list[str] = []

    slide_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>\n'
        '</Relationships>'
    )

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("ppt/slideMasters/slideMaster1.xml", _SLIDE_MASTER_XML)
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", _SLIDE_MASTER_RELS)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", _SLIDE_LAYOUT_XML)
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _SLIDE_LAYOUT_RELS)
        zf.writestr("ppt/theme/theme1.xml", _THEME_XML)

        for idx, spec in enumerate(slide_specs, start=1):
            stitle = str(spec.get("title") or title or f"Slide {idx}")
            raw_bullets = spec.get("bullets") or spec.get("points") or spec.get("content") or []
            if isinstance(raw_bullets, str):
                bullets = [raw_bullets]
            else:
                bullets = [str(b) for b in raw_bullets]
            zf.writestr(f"ppt/slides/slide{idx}.xml", _build_slide_xml(stitle, bullets))
            zf.writestr(f"ppt/slides/_rels/slide{idx}.xml.rels", slide_rels_xml)
            ct_entries.append(
                f'  <Override PartName="/ppt/slides/slide{idx}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>\n'
            )
            pres_rels.append(
                f'  <Relationship Id="rIdSlide{idx}" '
                f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{idx}.xml"/>'
            )
            sld_id_list.append(f'<p:sldId id="{255 + idx}" r:id="rIdSlide{idx}"/>')

        ct_entries.append("</Types>")
        pres_rels.append("</Relationships>")
        presentation_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">\n'
            '  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdMaster"/></p:sldMasterIdLst>\n'
            f'  <p:sldIdLst>{"".join(sld_id_list)}</p:sldIdLst>\n'
            '  <p:sldSz cx="9144000" cy="6858000" type="screen4x3"/>\n'
            '  <p:notesSz cx="6858000" cy="9144000"/>\n'
            '</p:presentation>'
        )

        zf.writestr("[Content_Types].xml", "".join(ct_entries))
        zf.writestr("ppt/_rels/presentation.xml.rels", "\n".join(pres_rels))
        zf.writestr("ppt/presentation.xml", presentation_xml)

    return out_path
