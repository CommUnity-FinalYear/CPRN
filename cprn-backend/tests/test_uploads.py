"""Upload validation: type is decided from file CONTENT, never from the client's header or file name."""
import io
import zipfile

import pytest

from tests.conftest import PNG_BYTES


def _zip(members: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


DOCX = _zip({"[Content_Types].xml": "<x/>", "word/document.xml": "<w/>"})
PPTX = _zip({"[Content_Types].xml": "<x/>", "ppt/presentation.xml": "<p/>"})
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


async def upload(client, headers, data, name="file.png", ctype="image/png"):
    return await client.post("/api/upload", files={"file": (name, data, ctype)}, headers=headers)


async def test_valid_png_is_stored_and_served_with_nosniff(client, make_user):
    u = await make_user("community")
    r = await upload(client, u["headers"], PNG_BYTES)
    assert r.status_code == 200
    url = r.json()["url"]
    assert url.startswith("/uploads/") and url.endswith(".png")
    got = await client.get(url)
    assert got.status_code == 200 and got.content == PNG_BYTES
    assert got.headers["x-content-type-options"] == "nosniff"


async def test_html_disguised_as_png_is_rejected(client, make_user):
    """The audit's stored-XSS vector: HTML sent with Content-Type image/png and a .png (or .html) name."""
    u = await make_user("community")
    evil = b"<html><script>alert(document.cookie)</script></html>"
    assert (await upload(client, u["headers"], evil, "evil.png", "image/png")).status_code == 400
    assert (await upload(client, u["headers"], evil, "evil.html", "image/png")).status_code == 400
    assert (await upload(client, u["headers"], evil, "evil.html", "text/html")).status_code == 400


async def test_extension_comes_from_content_not_from_filename(client, make_user):
    u = await make_user("community")
    r = await upload(client, u["headers"], PNG_BYTES, "innocent.html", "text/html")   # real PNG, hostile name
    assert r.status_code == 200 and r.json()["url"].endswith(".png")
    r2 = await upload(client, u["headers"], PNG_BYTES, "../../etc/passwd", "image/png")
    assert r2.status_code == 200 and "/../" not in r2.json()["url"] and r2.json()["url"].endswith(".png")


@pytest.mark.parametrize("payload,name,ctype", [
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "x.svg", "image/svg+xml"),
    (b"MZ\x90\x00\x03\x00\x00\x00", "setup.exe", "application/pdf"),
    (b"#!/bin/sh\nrm -rf /\n", "x.sh", "application/pdf"),
    (_zip({"evil.exe": "MZ"}), "x.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    (b"just text", "x.pdf", "application/pdf"),
])
async def test_other_types_rejected(client, make_user, payload, name, ctype):
    u = await make_user("community")
    assert (await upload(client, u["headers"], payload, name, ctype)).status_code == 400


async def test_empty_file_rejected(client, make_user):
    u = await make_user("community")
    assert (await upload(client, u["headers"], b"")).status_code == 400


async def test_documents_accepted_and_office_files_download_as_attachment(client, make_user):
    u = await make_user("community")
    pdf = await upload(client, u["headers"], PDF, "a.pdf", "application/pdf")
    docx = await upload(client, u["headers"], DOCX, "a.docx", "application/octet-stream")
    pptx = await upload(client, u["headers"], PPTX, "a.pptx", "application/octet-stream")
    assert [r.status_code for r in (pdf, docx, pptx)] == [200, 200, 200]
    assert docx.json()["url"].endswith(".docx") and pptx.json()["url"].endswith(".pptx")
    assert (await client.get(docx.json()["url"])).headers["content-disposition"] == "attachment"
    assert "content-disposition" not in (await client.get(pdf.json()["url"])).headers


async def test_size_limit_enforced_while_reading(client, make_user, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "UPLOAD_MAX_BYTES", 1000)
    u = await make_user("community")
    r = await upload(client, u["headers"], PNG_BYTES + b"\x00" * 2000)
    assert r.status_code == 413


async def test_upload_requires_authentication(client):
    r = await client.post("/api/upload", files={"file": ("a.png", PNG_BYTES, "image/png")})
    assert r.status_code in (401, 403)
