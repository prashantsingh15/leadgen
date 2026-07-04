import pandas as pd
import glob
import os

def merge_and_export():
    # Find all Patna coaching CSV files in the current directory
    csv_files = glob.glob("leads_coachings_in_patna_*.csv")
    
    if not csv_files:
        print("❌ No coaching lead CSV files found to merge.")
        return
        
    print(f"📚 Found {len(csv_files)} coaching CSV files to merge:")
    for f in csv_files:
        print(f" - {f}")
        
    # Read and concatenate all CSVs
    dfs = []
    for file in csv_files:
        df = pd.read_csv(file)
        dfs.append(df)
        
    combined_df = pd.concat(dfs, ignore_index=True)
    
    # Store initial row count
    initial_rows = len(combined_df)
    
    # Deduplicate based on Business Name
    # Keep the first occurrence of duplicate names
    combined_df.drop_duplicates(subset=["Business Name"], keep="first", inplace=True)
    
    final_rows = len(combined_df)
    removed_rows = initial_rows - final_rows
    
    # Ensure any empty websites are written as "null" (as requested)
    combined_df["Website"] = combined_df["Website"].fillna("null")
    
    output_xlsx = "leads_coachings_in_patna_merged.xlsx"
    
    # Write to Excel with custom styling using openpyxl engine
    with pd.ExcelWriter(output_xlsx, engine='openpyxl') as writer:
        combined_df.to_excel(writer, index=False, sheet_name="Patna Coaching Leads")
        
        # Access the worksheet to apply styling
        workbook = writer.book
        worksheet = writer.sheets["Patna Coaching Leads"]
        
        # Style the headers
        from openpyxl.styles import Font, Alignment, PatternFill
        from openpyxl.utils import get_column_letter
        
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid") # Dark blue fill
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        
        # Apply header styling
        for col_idx in range(1, len(combined_df.columns) + 1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            
        # Format alignments for body rows
        body_font = Font(name="Calibri", size=11)
        left_align = Alignment(horizontal="left", vertical="center")
        center_align = Alignment(horizontal="center", vertical="center")
        
        for row in range(2, len(combined_df) + 2):
            for col in range(1, len(combined_df.columns) + 1):
                cell = worksheet.cell(row=row, column=col)
                cell.font = body_font
                # Align Ratings in center, other columns left-aligned
                if combined_df.columns[col - 1] in ["Rating"]:
                    cell.alignment = center_align
                else:
                    cell.alignment = left_align
                    
        # Auto-adjust column widths based on content length
        for col in worksheet.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                if len(val) > max_len:
                    max_len = len(val)
            # Give some padding and set width
            worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)
            
    print("\n" + "="*50)
    print("🎉 Merging and Excel formatting complete!")
    print(f"📊 Total raw leads combined: {initial_rows}")
    print(f"🧹 Duplicates removed: {removed_rows}")
    print(f"✅ Final unique leads: {final_rows}")
    print(f"📂 Saved to Excel: {output_xlsx}")
    print("="*50 + "\n")

if __name__ == "__main__":
    merge_and_export()
