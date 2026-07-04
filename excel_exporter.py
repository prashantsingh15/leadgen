#!/usr/bin/env python3
"""
Excel Exporter
==============
Takes a list of lead dictionaries and writes a styled .xlsx file.
"""

import os
import pandas as pd
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter


def export_to_excel(leads, output_path):
    """
    Export leads to a styled Excel file.

    Args:
        leads: list of dicts with lead data.
        output_path: full path to the output .xlsx file.

    Returns:
        Absolute path to the created file.
    """
    if not leads:
        raise ValueError("No leads to export.")

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    df = pd.DataFrame(leads)
    sheet_name = "Leads"

    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)

        workbook = writer.book
        worksheet = writer.sheets[sheet_name]

        # Header styling
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

        for col_idx in range(1, len(df.columns) + 1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align

        # Body styling
        body_font = Font(name="Calibri", size=11)
        left_align = Alignment(horizontal="left", vertical="center")
        center_align = Alignment(horizontal="center", vertical="center")

        center_cols = {"Rating", "Website"}

        for row in range(2, len(df) + 2):
            for col in range(1, len(df.columns) + 1):
                cell = worksheet.cell(row=row, column=col)
                col_name = df.columns[col - 1]
                cell.font = body_font
                cell.alignment = center_align if col_name in center_cols else left_align

        # Auto-adjust column widths
        for col in worksheet.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                if val.startswith("="):
                    val = "Send WhatsApp"
                if len(val) > max_len:
                    max_len = len(val)
            worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)

    return os.path.abspath(output_path)
