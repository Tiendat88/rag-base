"""Writes the sample files that are not plain text. Lotus Bikes and everything about it is invented."""

import random
from datetime import date, timedelta
from pathlib import Path

import docx
import openpyxl
from pptx import Presentation

ROOT = Path(__file__).parent.parent / "samples" / "docs"
random.seed(7)


def workshop_manual() -> None:
    d = docx.Document()
    d.add_heading("Workshop manual", 0)
    d.add_heading("Tightening torque", 1)
    d.add_paragraph("Use the torque wrench for every bolt in this list. Carbon parts always get assembly paste.")
    t = d.add_table(rows=1, cols=3)
    for c, x in zip(t.rows[0].cells, ("Part", "Aluminium", "Carbon"), strict=True):
        c.text = x
    for row in (("Stem bolts", "6 Nm", "5 Nm"), ("Seat post clamp", "7 Nm", "5 Nm"), ("Crank arm", "40 Nm", "40 Nm"),
                ("Brake disc bolts", "6 Nm", "6 Nm")):  # fmt: skip
        for c, x in zip(t.add_row().cells, row, strict=True):
            c.text = x
    d.add_heading("E-bike batteries", 1)
    d.add_paragraph(
        "Store batteries at 40 to 60 percent charge, between 10 and 20 degrees, and check them every two weeks."
    )
    d.add_paragraph(
        "A battery that is swollen, hot or smells must not be charged. Put it into the metal box in the yard and call the shop manager."
    )
    d.add_heading("Test ride", 1)
    for x in (
        "Brakes hold on the ramp",
        "All gears shift without noise",
        "Lights work",
        "Motor stops when braking (e-bikes)",
    ):
        d.add_paragraph(x, style="List Bullet")
    d.save(str(ROOT / "Workshop" / "Workshop manual.docx"))


def price_list() -> None:
    wb = openpyxl.Workbook()
    rent = wb.active
    rent.title = "Rental"
    for r in (("Rental prices 2026, in USD",), (), ("Bike", "Half day", "Full day", "Week", "Deposit"),
              ("City bike", 9, 14, 65, 50), ("Mountain bike", 16, 25, 120, 150), ("E-bike", 24, 38, 190, 300),
              ("Children's bike", 6, 9, 40, 30), ("Cargo bike", 22, 35, 170, 250)):  # fmt: skip
        rent.append(r)
    service = wb.create_sheet("Service")
    for r in (("Job", "Price", "Time"), ("Basic check", 25, "1 day"), ("Full service", 80, "3 days"),
              ("Tyre change", 12, "while you wait"), ("Brake bleeding", 35, "1 day"), ("Battery test", 20, "1 day")):  # fmt: skip
        service.append(r)
    wb.save(ROOT / "Sales" / "Price list 2026.xlsx")


def repair_orders() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Orders"
    ws.append(("Order", "Received", "Shop", "Bike", "Job", "Status", "Price"))
    jobs = {"Basic check": 25, "Full service": 80, "Tyre change": 12, "Brake bleeding": 35, "Battery test": 20}
    day = date(2026, 1, 5)
    for n in range(1, 241):
        day += timedelta(days=random.choice((0, 0, 1)))
        job = random.choice(list(jobs))
        status = random.choices(("Done", "In progress", "Waiting for parts", "Cancelled"), (80, 8, 7, 5))[0]
        shop = random.choices(("Riverside", "Old Town", "Station"), (5, 3, 2))[0]
        ws.append(
            (f"R-{n:04}", day, shop, random.choice(("City bike", "Mountain bike", "E-bike")), job, status, jobs[job])
        )
    wb.save(ROOT / "Workshop" / "Repair orders 2026.xlsx")


def onboarding() -> None:
    p = Presentation()
    for title, body in (
        (
            "Your first week",
            "Day 1: account, keys, safety tour\nDays 2 to 3: at the counter with a colleague\nDays 4 to 5: in the workshop",
        ),
        (
            "Staff discount",
            "30 percent on bikes, once a year\n50 percent on service\nNot valid together with other offers",
        ),
        (
            "Who to ask",
            "Leave and pay: Human Resources, extension 101\nAccounts: IT desk, extension 104\nEverything else: your team lead",
        ),
    ):
        s = p.slides.add_slide(p.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
    p.save(str(ROOT / "Handbook" / "Welcome to Lotus Bikes.pptx"))


def pdf(path: Path, pages: list[list[str]]) -> None:
    """A small PDF by hand, so that the samples need no extra library."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        text = "BT /F1 12 Tf 60 780 Td 18 TL " + " ".join(f"({x}) Tj T*" for x in lines) + " ET"
        n = len(objects) + 1
        kids.append(f"{n} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {n + 1} 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
        )
        objects.append(f"<< /Length {len(text)} >>\nstream\n{text}\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, at = "%PDF-1.4\n", []
    for n, o in enumerate(objects, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{o}\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{a:010} 00000 n \n" for a in at)
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


def rental_terms() -> None:
    pdf(
        ROOT / "Sales" / "Rental terms.pdf",
        [
            ["Rental terms of Lotus Bikes, 2026", "", "1. The renter shows an identity document and pays the deposit.",
             "2. Bikes come back by closing time. A late return costs 5 USD per hour,", "   at most one day price per day.",
             "3. Free cancellation up to 24 hours before the start. After that, half", "   of the first day is charged."],
            ["4. Damage: the renter pays the repair, at most 300 USD for bikes and", "   600 USD for e-bikes.",
             "5. Theft: report it to the police and to the shop within 12 hours.", "   With a police report the renter pays 20 percent of the value.",
             "6. Children under 12 ride only with an adult and a helmet."],
        ],
    )  # fmt: skip


if __name__ == "__main__":
    workshop_manual()
    price_list()
    repair_orders()
    onboarding()
    rental_terms()
