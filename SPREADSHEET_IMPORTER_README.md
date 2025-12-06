# Spreadsheet Database Importer

A flexible Python tool for extracting data from Excel spreadsheets (.xlsx) and converting it to CSV files for database import. The tool uses JSON configuration files to define what data to extract, where to find it, and how to transform it.

## Features

- **Flexible Data Extraction**: Extract individual cells, cell ranges, or entire tables
- **Multiple Sheets Support**: Process multiple sheets from a single workbook
- **Data Transformations**: Built-in transformations for dates, numbers, strings, and booleans
- **JSON Configuration**: Easy-to-modify configuration files for different spreadsheet structures
- **Consistent Cell Locations**: Designed for monthly reports where structure stays the same but data changes
- **CSV Output**: Generate clean CSV files ready for database import
- **Logging**: Detailed logging for debugging and monitoring

## Installation

### Prerequisites

- Python 3.7 or higher
- pip package manager

### Install Dependencies

```bash
pip install -r requirements.txt
```

This will install:
- `openpyxl` - For reading Excel files

## Quick Start

1. **Create a configuration file** (JSON format) that describes your spreadsheet structure
2. **Run the importer** with your Excel file and configuration

```bash
python3 spreadsheet_importer.py test_data.xlsx config_example.json
```

This will create CSV files in the `output/` directory by default.

## Configuration File Format

The configuration file is a JSON file that describes:
- Which sheets to process
- What data to extract (cells, ranges, tables)
- How to transform the data
- Where to save the output

### Basic Structure

```json
{
  "description": "Description of this configuration",
  "output_dir": "output",
  "sheets": [
    {
      "sheet_name": "Sheet1",
      "output_file": "output.csv",
      "cells": { /* individual cell mappings */ },
      "ranges": [ /* table/range configurations */ ]
    }
  ]
}
```

### Extracting Individual Cells

Individual cells can be extracted and given field names:

```json
"cells": {
  "B3": "report_date",
  "B4": "report_period",
  "E3": {
    "field_name": "total_revenue",
    "transformation": {
      "type": "number",
      "decimal_places": 2
    }
  }
}
```

- **Simple mapping**: `"B3": "report_date"` - Extract cell B3 and name it "report_date"
- **With transformation**: Include `field_name` and `transformation` for data type conversion

### Extracting Ranges/Tables

Ranges can be extracted as tables with column headers:

```json
"ranges": [
  {
    "range": "A9:E13",
    "has_header": true,
    "column_config": {
      "Sales": {
        "field_name": "sales_amount",
        "transformation": {
          "type": "number",
          "decimal_places": 2
        }
      }
    }
  }
]
```

- `range`: Cell range in Excel notation (e.g., "A1:D10")
- `has_header`: Whether the first row contains column headers (default: true)
- `skip_rows`: Number of rows to skip before reading data (optional)
- `column_config`: Transformations for specific columns

### Data Transformations

#### Date Transformation

```json
"transformation": {
  "type": "date",
  "format": "%Y-%m-%d"
}
```

Output formats:
- `%Y-%m-%d` → 2024-11-01
- `%Y-%m-%d %H:%M:%S` → 2024-11-01 14:30:00
- `%m/%d/%Y` → 11/01/2024

#### Number Transformation

```json
"transformation": {
  "type": "number",
  "decimal_places": 2
}
```

Or for integers:

```json
"transformation": {
  "type": "number",
  "as_integer": true
}
```

#### String Transformation

```json
"transformation": {
  "type": "string",
  "uppercase": true,
  "strip": true,
  "replace": {
    "old_text": "new_text"
  }
}
```

Options:
- `uppercase`: Convert to uppercase
- `lowercase`: Convert to lowercase
- `strip`: Remove leading/trailing whitespace
- `replace`: Dictionary of find/replace pairs

#### Boolean Transformation

```json
"transformation": {
  "type": "boolean",
  "true_values": ["yes", "y", "true", "1"],
  "false_values": ["no", "n", "false", "0"]
}
```

### Combining Cells and Ranges

When both `cells` and `ranges` are specified for a sheet, the individual cell values are added to each row from the ranges. This is useful for adding metadata (like report date) to every transaction row.

## Usage Examples

### Basic Command

```bash
python3 spreadsheet_importer.py input.xlsx config.json
```

### Specify Output Directory

```bash
python3 spreadsheet_importer.py input.xlsx config.json -o /path/to/output
```

### Enable Debug Logging

```bash
python3 spreadsheet_importer.py input.xlsx config.json -l DEBUG
```

### Command Line Options

```
positional arguments:
  excel_file            Path to the Excel file
  config_file           Path to the JSON configuration file

optional arguments:
  -o, --output-dir      Output directory for CSV files (default: output)
  -l, --log-level       Logging level: DEBUG, INFO, WARNING, ERROR (default: INFO)
```

## Example Workflow

### 1. Generate Test Data

```bash
python3 generate_test_spreadsheet.py
```

This creates `test_data.xlsx` with sample data.

### 2. Run with Simple Configuration

```bash
python3 spreadsheet_importer.py test_data.xlsx config_simple.json
```

### 3. Run with Complex Configuration

```bash
python3 spreadsheet_importer.py test_data.xlsx config_example.json
```

### 4. Check Output

```bash
ls -lh output_test/
head output_test/transactions.csv
```

## Configuration Examples

### Example 1: Simple Transaction Export

Extract just the transaction table without any transformations:

```json
{
  "output_dir": "output",
  "sheets": [
    {
      "sheet_name": "Transactions",
      "output_file": "transactions.csv",
      "ranges": [
        {
          "range": "A1:H51",
          "has_header": true
        }
      ]
    }
  ]
}
```

### Example 2: Summary Report with Metadata

Combine individual summary cells with regional breakdown:

```json
{
  "output_dir": "output",
  "sheets": [
    {
      "sheet_name": "Monthly_Report",
      "output_file": "monthly_summary.csv",
      "cells": {
        "B3": {
          "field_name": "report_date",
          "transformation": {"type": "date", "format": "%Y-%m-%d"}
        },
        "E3": {
          "field_name": "total_revenue",
          "transformation": {"type": "number", "decimal_places": 2}
        }
      },
      "ranges": [
        {
          "range": "A9:E13",
          "has_header": true
        }
      ]
    }
  ]
}
```

### Example 3: Customer Data with Transformations

```json
{
  "output_dir": "output",
  "sheets": [
    {
      "sheet_name": "Customer_Data",
      "output_file": "customers.csv",
      "ranges": [
        {
          "range": "A5:H35",
          "has_header": true,
          "column_config": {
            "Email": {
              "field_name": "email",
              "transformation": {
                "type": "string",
                "lowercase": true,
                "strip": true
              }
            },
            "Join Date": {
              "field_name": "join_date",
              "transformation": {
                "type": "date",
                "format": "%Y-%m-%d"
              }
            },
            "VIP": {
              "field_name": "is_vip",
              "transformation": {
                "type": "boolean",
                "true_values": ["yes", "y", "true", "1"]
              }
            }
          }
        }
      ]
    }
  ]
}
```

## Tips for Creating Your Configuration

1. **Open your spreadsheet** in Excel to identify cell locations and ranges
2. **Start simple**: Begin with a basic configuration extracting just one range
3. **Test incrementally**: Add transformations one at a time and verify output
4. **Use descriptive field names**: Make your CSV columns database-ready
5. **Check data types**: Ensure transformations match your database schema
6. **Handle empty cells**: The tool returns empty strings for None values by default

## Troubleshooting

### "Sheet not found" Error

- Check the exact sheet name in your Excel file (case-sensitive)
- Sheet names in the configuration must match exactly

### Data Not Appearing

- Verify your cell ranges are correct (e.g., "A1:D10")
- Check if `has_header` is set correctly
- Try running with `-l DEBUG` to see detailed extraction logs

### Date Formatting Issues

- Excel dates are stored as numbers; use `data_only=True` in openpyxl (already configured)
- Ensure the source cell contains a date, not a string

### Transformation Not Applied

- Check the column name matches exactly (case-sensitive)
- Verify the transformation type is spelled correctly
- Review logs for warnings

## Project Structure

```
.
├── spreadsheet_importer.py      # Main importer program
├── generate_test_spreadsheet.py # Test data generator
├── config_example.json          # Complex configuration example
├── config_simple.json           # Simple configuration example
├── requirements.txt             # Python dependencies
├── SPREADSHEET_IMPORTER_README.md  # This file
├── test_data.xlsx              # Generated test spreadsheet
└── output/                     # Default output directory
```

## Future Enhancements

Potential improvements for future versions:

- Direct database insertion (PostgreSQL, MySQL, SQLite)
- Support for .xls files (older Excel format)
- CSV validation before database import
- Support for merged cells
- Conditional extraction (filter rows based on criteria)
- Multi-file batch processing
- Excel formula evaluation
- Custom transformation functions

## License

This project is provided as-is for educational and commercial use.

## Support

For issues or questions:
1. Check the example configurations
2. Review the troubleshooting section
3. Run with `-l DEBUG` for detailed logs
4. Verify your Excel file structure matches your configuration

## Contributing

To contribute:
1. Test your changes with the provided test spreadsheet
2. Add new transformation types in the `_apply_transformation` method
3. Update the README with new examples
4. Ensure backward compatibility with existing configurations
