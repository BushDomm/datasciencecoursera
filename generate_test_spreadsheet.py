#!/usr/bin/env python3
"""
Generate a complex test Excel spreadsheet with multiple sheets.
"""

from datetime import datetime, timedelta
import random
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def generate_test_spreadsheet(output_file='test_data.xlsx'):
    """Generate a complex test spreadsheet."""
    wb = Workbook()

    # Remove default sheet
    wb.remove(wb.active)

    # Sheet 1: Monthly Report Summary
    create_monthly_report_sheet(wb)

    # Sheet 2: Transactions
    create_transactions_sheet(wb)

    # Sheet 3: Customer Data
    create_customer_data_sheet(wb)

    # Save workbook
    wb.save(output_file)
    print(f"Test spreadsheet created: {output_file}")


def create_monthly_report_sheet(wb):
    """Create Monthly Report sheet with individual cells and summary data."""
    ws = wb.create_sheet("Monthly_Report")

    # Header styling
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=14)

    # Title
    ws['A1'] = 'MONTHLY SALES REPORT'
    ws['A1'].font = Font(bold=True, size=16)
    ws.merge_cells('A1:E1')

    # Report metadata (individual cells to extract)
    ws['A3'] = 'Report Date:'
    ws['B3'] = datetime(2024, 11, 1)
    ws['B3'].number_format = 'YYYY-MM-DD'

    ws['A4'] = 'Report Period:'
    ws['B4'] = 'November 2024'

    ws['A5'] = 'Department:'
    ws['B5'] = 'Sales & Marketing'

    ws['A6'] = 'Prepared By:'
    ws['B6'] = 'John Doe'

    ws['D3'] = 'Total Revenue:'
    ws['E3'] = 1245678.50
    ws['E3'].number_format = '$#,##0.00'

    ws['D4'] = 'Total Orders:'
    ws['E4'] = 3421

    ws['D5'] = 'Average Order Value:'
    ws['E5'] = 364.15
    ws['E5'].number_format = '$#,##0.00'

    ws['D6'] = 'Customer Satisfaction:'
    ws['E6'] = '95.5%'

    # Summary table
    ws['A9'] = 'Region'
    ws['B9'] = 'Sales'
    ws['C9'] = 'Orders'
    ws['D9'] = 'Growth %'
    ws['E9'] = 'Status'

    for cell in ['A9', 'B9', 'C9', 'D9', 'E9']:
        ws[cell].font = header_font
        ws[cell].fill = header_fill

    summary_data = [
        ['North', 345678.90, 987, 12.5, 'Good'],
        ['South', 289456.30, 756, 8.3, 'Fair'],
        ['East', 412345.20, 1134, 15.7, 'Excellent'],
        ['West', 198198.10, 544, -2.1, 'Poor'],
    ]

    for idx, row in enumerate(summary_data, start=10):
        ws[f'A{idx}'] = row[0]
        ws[f'B{idx}'] = row[1]
        ws[f'B{idx}'].number_format = '$#,##0.00'
        ws[f'C{idx}'] = row[2]
        ws[f'D{idx}'] = row[3]
        ws[f'D{idx}'].number_format = '0.0'
        ws[f'E{idx}'] = row[4]

    # Adjust column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 15
    ws.column_dimensions['E'].width = 15


def create_transactions_sheet(wb):
    """Create Transactions sheet with table data."""
    ws = wb.create_sheet("Transactions")

    # Headers
    headers = ['Transaction ID', 'Date', 'Customer ID', 'Product', 'Quantity', 'Unit Price', 'Total', 'Payment Method']
    for idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=idx, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="70AD47", end_color="70AD47", fill_type="solid")
        cell.font = Font(bold=True, color="FFFFFF")

    # Sample data
    products = ['Laptop', 'Desktop', 'Monitor', 'Keyboard', 'Mouse', 'Headset', 'Webcam', 'Tablet']
    payment_methods = ['Credit Card', 'Debit Card', 'PayPal', 'Bank Transfer']

    start_date = datetime(2024, 11, 1)

    for i in range(2, 52):  # 50 transactions
        transaction_date = start_date + timedelta(days=random.randint(0, 30))
        quantity = random.randint(1, 10)
        unit_price = round(random.uniform(50, 2000), 2)
        total = round(quantity * unit_price, 2)

        ws.cell(row=i, column=1, value=f'TXN{1000 + i}')
        ws.cell(row=i, column=2, value=transaction_date)
        ws.cell(row=i, column=2).number_format = 'YYYY-MM-DD'
        ws.cell(row=i, column=3, value=f'CUST{random.randint(1000, 9999)}')
        ws.cell(row=i, column=4, value=random.choice(products))
        ws.cell(row=i, column=5, value=quantity)
        ws.cell(row=i, column=6, value=unit_price)
        ws.cell(row=i, column=6).number_format = '$#,##0.00'
        ws.cell(row=i, column=7, value=total)
        ws.cell(row=i, column=7).number_format = '$#,##0.00'
        ws.cell(row=i, column=8, value=random.choice(payment_methods))

    # Adjust column widths
    for col in ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']:
        ws.column_dimensions[col].width = 15


def create_customer_data_sheet(wb):
    """Create Customer Data sheet."""
    ws = wb.create_sheet("Customer_Data")

    # Metadata cells
    ws['A1'] = 'Customer Database Extract'
    ws['A1'].font = Font(bold=True, size=14)

    ws['A2'] = 'Extract Date:'
    ws['B2'] = datetime.now()
    ws['B2'].number_format = 'YYYY-MM-DD HH:MM:SS'

    ws['A3'] = 'Total Customers:'
    ws['B3'] = 30

    # Table headers (starting from row 5)
    headers = ['Customer ID', 'Name', 'Email', 'Join Date', 'Total Purchases', 'Total Spent', 'Status', 'VIP']
    for idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=5, column=idx, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="FFC000", end_color="FFC000", fill_type="solid")

    # Sample customer data
    first_names = ['John', 'Jane', 'Michael', 'Sarah', 'David', 'Emily', 'Robert', 'Lisa', 'William', 'Mary']
    last_names = ['Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller', 'Davis', 'Rodriguez', 'Martinez']
    statuses = ['Active', 'Active', 'Active', 'Inactive', 'Active']

    for i in range(6, 36):  # 30 customers
        customer_id = f'CUST{1000 + i}'
        first_name = random.choice(first_names)
        last_name = random.choice(last_names)
        name = f'{first_name} {last_name}'
        email = f'{first_name.lower()}.{last_name.lower()}@email.com'
        join_date = datetime(2023, 1, 1) + timedelta(days=random.randint(0, 700))
        total_purchases = random.randint(1, 50)
        total_spent = round(random.uniform(100, 10000), 2)
        status = random.choice(statuses)
        vip = 'Yes' if total_spent > 5000 else 'No'

        ws.cell(row=i, column=1, value=customer_id)
        ws.cell(row=i, column=2, value=name)
        ws.cell(row=i, column=3, value=email)
        ws.cell(row=i, column=4, value=join_date)
        ws.cell(row=i, column=4).number_format = 'YYYY-MM-DD'
        ws.cell(row=i, column=5, value=total_purchases)
        ws.cell(row=i, column=6, value=total_spent)
        ws.cell(row=i, column=6).number_format = '$#,##0.00'
        ws.cell(row=i, column=7, value=status)
        ws.cell(row=i, column=8, value=vip)

    # Adjust column widths
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 30
    ws.column_dimensions['D'].width = 15
    ws.column_dimensions['E'].width = 15
    ws.column_dimensions['F'].width = 15
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 10


if __name__ == '__main__':
    generate_test_spreadsheet()
