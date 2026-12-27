"""Create publication certificates from the journal's published article index."""
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import quote

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

JOURNALS = {
    "ABCJAR": ("ABC Journal of Advanced Research", "#29396A"),
    "AJHAL": ("Asian Journal of Humanity, Art and Literature", "#662747"),
    "APJEE": ("Asia Pacific Journal of Energy and Environment", "#145849"),
    "GDEB": ("Global Disclosure of Economics and Business", "#193F5E"),
}
ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
MANIFEST = ROOT / "journals/assets/article-resources.json"


def paragraph(pdf, text, font, size, top, max_height, color):
    markup = re.sub(r"([\u0980-\u09ff]+(?: [\u0980-\u09ff]+)*)",
                    r'<font name="CertificateBengali">\1</font>', escape(text))
    while size >= 10:
        style = ParagraphStyle("certificate", fontName=font, fontSize=size,
                               leading=size * 1.24, textColor=color, alignment=TA_CENTER, shaping=True)
        block = Paragraph(markup, style)
        _, height = block.wrap(660, max_height)
        if height <= max_height:
            block.drawOn(pdf, (landscape(A4)[0] - 660) / 2, top - height)
            return
        size -= 1
    raise ValueError(f"Text exceeds available space: {text}")


def make_certificate(article, destination, doi_icon):
    journal, accent = JOURNALS[article["journal"]]
    accent = HexColor(accent)
    ink = HexColor("#1c2836")
    muted = HexColor("#4c5968")
    gold = HexColor("#a88042")
    width, height = landscape(A4)
    pdf = canvas.Canvas(str(destination), pagesize=(width, height), invariant=True)
    pdf.setTitle("Certificate of Publication | " + article["title"])
    pdf.setAuthor("i-Proclaim Research Academy")
    pdf.setSubject("Certificate of publication. DOI logo: DOI Foundation (CC BY 4.0).")
    pdf.setFillColor(HexColor("#fcfaf5"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)
    pdf.setStrokeColor(accent)
    pdf.setLineWidth(2)
    pdf.rect(25, 25, width - 50, height - 50)
    pdf.setStrokeColor(gold)
    pdf.setLineWidth(.65)
    pdf.rect(33, 33, width - 66, height - 66)

    paragraph(pdf, "i-Proclaim Research Academy", "CertificateSans", 14, 533, 25, accent)
    paragraph(pdf, "Certificate of Publication", "CertificateSerif", 38, 500, 55, accent)
    pdf.line(width / 2 - 74, 438, width / 2 + 74, 438)
    paragraph(pdf, "This certifies that the following article was published in", "CertificateSans", 12, 416, 22, muted)
    paragraph(pdf, journal, "CertificateSans", 16, 392, 40, accent)
    paragraph(pdf, article["title"], "CertificateSerif", 27, 337, 110, ink)
    paragraph(pdf, "Authors", "CertificateSans", 11, 208, 16, muted)
    paragraph(pdf, article["authors"].replace("; ", " · "), "CertificateSans", 15, 185, 52, ink)
    doi = article.get("doi", "").strip()
    publication = f'Publication year {article["year"]}'
    if doi:
        label = publication + "  ·"
        font, size, baseline = "CertificateSans", 12, 101
        label_width = pdfmetrics.stringWidth(label, font, size)
        doi_width = pdfmetrics.stringWidth(doi, font, size)
        icon_size, gap = 17, 6
        left = (width - label_width - doi_width - icon_size - 2 * gap) / 2
        icon_x = left + label_width + gap
        doi_x = icon_x + icon_size + gap
        pdf.setFont(font, size)
        pdf.setFillColor(accent)
        pdf.drawString(left, baseline, label)
        pdf.drawImage(doi_icon, icon_x, baseline - 4, icon_size, icon_size, mask="auto")
        pdf.drawString(doi_x, baseline, doi)
        pdf.linkURL("https://doi.org/" + quote(doi, safe="/"),
                    (icon_x, baseline - 4, doi_x + doi_width, baseline + 13), relative=0)
    else:
        paragraph(pdf, publication, "CertificateSans", 12, 112, 26, accent)
    article_url = "https://i-proclaim.com/" + quote(article["url"], safe="/")
    _, _, year, serial = article["url"].strip("/").split("/")
    certificate_id = f'{article["journal"]}-{year}-{int(serial):03d}'
    pdf.setFont("CertificateSans", 8.5)
    pdf.setFillColor(muted)
    pdf.drawString(55, 72, f"Certificate ID: {certificate_id}")
    pdf.drawString(55, 56, "Generated from the journal archive; no manual signature implied.")
    pdf.drawRightString(width - 130, 72, "Verify publication at")
    pdf.drawRightString(width - 130, 56, article_url)
    pdf.linkURL(article_url, (width - 420, 50, width - 130, 80), relative=0)
    qr = QrCodeWidget(article_url)
    qr.barWidth = qr.barHeight = 64
    drawing = Drawing(64, 64)
    drawing.add(qr)
    renderPDF.draw(drawing, pdf, width - 121, 42)
    pdf.linkURL(article_url, (width - 121, 42, width - 57, 106), relative=0)
    pdf.showPage()
    pdf.save()


def main():
    pdfmetrics.registerFont(TTFont("CertificateSans", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("CertificateSerif", str(FONT_DIR / "DejaVuSerif.ttf")))
    pdfmetrics.registerFont(TTFont("CertificateBengali",
                                  "/usr/share/fonts/truetype/noto/NotoSerifBengali-Regular.ttf"))
    doi_icon = ImageReader(str(ROOT / "journals/assets/doi-icon.webp"))
    records = json.loads(MANIFEST.read_text(encoding="utf-8"))
    articles = json.loads((ROOT / "journal-search-data.json").read_text(encoding="utf-8"))
    count = 0
    for article in articles:
        journal = article["journal"]
        if journal not in JOURNALS or article["type"] != "Research article":
            continue
        path = article["url"]
        parts = path.strip("/").split("/")
        if len(parts) != 4 or parts[:2] != ["journals", journal.lower()] or not all(p.isascii() and p.isdecimal() for p in parts[2:]):
            raise ValueError(f"Unexpected article URL: {path}")
        if not (ROOT / path / "index.html").is_file():
            raise FileNotFoundError(path)
        certificate = f'journals/{journal.lower()}/certificates/{parts[2]}-{parts[3]}.pdf'
        destination = ROOT / certificate
        destination.parent.mkdir(parents=True, exist_ok=True)
        make_certificate(article, destination, doi_icon)
        records.setdefault(path.rstrip("/") + "/", {})["certificate"] = certificate
        count += 1
    MANIFEST.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {count} publication certificates.")


if __name__ == "__main__":
    main()
