"""Creates the synthetic sample files that ship with the app: uv run python -m evals.make_samples"""

import io
from dataclasses import replace
from pathlib import Path

from openpyxl import load_workbook

from .generate import generate
from .specs import DEVELOPMENT

TARGET = Path(__file__).resolve().parent.parent / "src/ai_data_doctor/samples"


def main() -> None:
    orders, tickets, products, _ = DEVELOPMENT
    (TARGET / "Siparişler.csv").write_bytes(generate(replace(orders, seed=501, rows=140)).data)
    (TARGET / "Support_tickets.csv").write_bytes(generate(replace(tickets, seed=502, rows=140)).data)
    book = load_workbook(io.BytesIO(generate(replace(products, seed=503, rows=120)).data))
    sheet = book.create_sheet("Totals")
    sheet.append(["Measure", "Value"])
    sheet.append(["Total stock", "=SUM(Data!E2:E124)"])
    book.save(TARGET / "Product_workbook.xlsx")


if __name__ == "__main__":
    main()
