#!/usr/bin/env python3
"""Generate GDEB certificates from the 2026-1 master template.

The generator preserves the master PDF's page geometry and all fixed artwork.
It only replaces article title, authors, DOI, certificate ID, verification URL,
and QR code. It aborts if the resulting certificate fails structural checks.
"""
from pathlib import Path
import re, io, hashlib, sys
import fitz
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import Color
import qrcode

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "journals/gdeb/certificates/2026-1.pdf"
OUT_DIR = ROOT / "journals/gdeb/certificates"
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def meta(page_html):
    def one(name):
        m = re.search(rf'<meta\s+name="{name}"\s+content="([^"]+)"', page_html)
        return m.group(1) if m else ""
    title, authors, doi = one("citation_title"), re.findall(r'<meta\s+name="citation_author"\s+content="([^"]+)"', page_html), one("citation_doi")
    url = "https://i-proclaim.com/journals/gdeb/" + re.search(r'journals/gdeb/(\d+/\d+)/', page_html).group(1) + "/"
    return title, " · ".join(authors), doi, url

def make_certificate(title, authors, doi, verify_url, output):
    master = fitz.open(TEMPLATE)
    page = master[0]
    # Remove only variable areas while retaining all master artwork and labels.
    for rect in [fitz.Rect(115,250,725,370), fitz.Rect(210,405,630,435),
                 fitz.Rect(425,478,610,505), fitz.Rect(45,510,230,530),
                 fitz.Rect(500,528,725,548), fitz.Rect(720,490,790,560)]:
        page.add_redact_annot(rect, fill=(251/255,249/255,244/255), cross_out=False)
    page.apply_redactions(images=0, graphics=0, text=0)
    # Use the master font family and fixed baselines.
    page.insert_font(fontname="DVS", fontfile=SERIF)
    page.insert_font(fontname="DSS", fontfile=SANS)
    lines = [title[:42], title[42:84], title[84:]]
    serif = fitz.Font(fontfile=SERIF)
    for text, baseline in zip([x for x in lines if x], [285.2756,318.7556,352.2356]):
        width = serif.text_length(text, fontsize=27)
        page.insert_text((421-width/2, baseline), text, fontname="DVS", fontsize=27, color=(28/255,40/255,54/255))
    sans = fitz.Font(fontfile=SANS)
    width = sans.text_length(authors, fontsize=15)
    page.insert_text((421-width/2,425.2756), authors, fontname="DSS", fontsize=15, color=(28/255,40/255,54/255))
    page.insert_text((428.9644,494.2756), doi, fontname="DSS", fontsize=12, color=(28/255,40/255,54/255))
    cert_id = "Certificate ID: GDEB-" + re.search(r'/2026/(\d+)/', verify_url).group(1).zfill(3)
    page.insert_text((55,523.2756), cert_id, fontname="DSS", fontsize=8.5, color=(76/255,90/255,104/255))
    page.insert_text((521.557,541.2756), verify_url, fontname="DSS", fontsize=8.5, color=(76/255,90/255,104/255))
    qr = qrcode.make(verify_url)
    qr_path = output.with_suffix(".png"); qr.save(qr_path)
    page.insert_image(fitz.Rect(730,500,778,548), filename=str(qr_path))
    master.set_metadata({"title": f"Certificate of Publication | {title}", "author": "i-Proclaim Research Academy", "subject": f"Certificate of publication. DOI {doi}"})
    master.save(output, garbage=4, deflate=True)
    qr_path.unlink()
    # Structural validation
    check = fitz.open(output)
    assert check.page_count == 1 and round(check[0].rect.width, 2) == 841.89 and round(check[0].rect.height, 2) == 595.28
    text = check[0].get_text()
    for expected in (title.split()[0], authors.split(" · ")[0], doi, cert_id, verify_url, "Verify publication at"):
        assert expected in text, expected

def main():
    pages = ROOT.glob("journals/gdeb/2026/*/index.html")
    for page in pages:
        html = page.read_text(encoding="utf-8")
        title, authors, doi, url = meta(html)
        if not title or not doi: continue
        serial = page.parent.name
        target = OUT_DIR / f"2026-{serial}.pdf"
        make_certificate(title, authors, doi, url, target)
        print(target, hashlib.sha256(target.read_bytes()).hexdigest())
if __name__ == "__main__":
    main()
