#!/usr/bin/env python3
"""
Spreadsheet Importer - Extract data from Excel spreadsheets to CSV files
Based on configurable JSON mapping files.
"""

import json
import csv
import logging
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
import openpyxl
from openpyxl.worksheet.worksheet import Worksheet


class SpreadsheetImporter:
    """Main class for importing data from Excel spreadsheets to CSV files."""

    def __init__(self, config_path: str, log_level: str = "INFO"):
        """
        Initialize the importer.

        Args:
            config_path: Path to the JSON configuration file
            log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
        """
        self.config_path = Path(config_path)
        self._setup_logging(log_level)
        self.config = self._load_config()
        self.workbook = None

    def _setup_logging(self, log_level: str):
        """Configure logging."""
        logging.basicConfig(
            level=getattr(logging, log_level.upper()),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)

    def _load_config(self) -> Dict:
        """Load and validate the JSON configuration file."""
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            self.logger.info(f"Configuration loaded from {self.config_path}")
            return config
        except FileNotFoundError:
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in configuration file: {e}")

    def load_workbook(self, excel_path: str):
        """
        Load the Excel workbook.

        Args:
            excel_path: Path to the Excel file
        """
        excel_path = Path(excel_path)
        if not excel_path.exists():
            raise FileNotFoundError(f"Excel file not found: {excel_path}")

        self.logger.info(f"Loading workbook: {excel_path}")
        self.workbook = openpyxl.load_workbook(excel_path, data_only=True)
        self.logger.info(f"Workbook loaded. Available sheets: {self.workbook.sheetnames}")

    def _get_cell_value(self, worksheet: Worksheet, cell_ref: str) -> Any:
        """
        Get value from a specific cell.

        Args:
            worksheet: The worksheet object
            cell_ref: Cell reference (e.g., 'A1')

        Returns:
            Cell value
        """
        return worksheet[cell_ref].value

    def _get_range_values(self, worksheet: Worksheet, range_ref: str) -> List[List[Any]]:
        """
        Get values from a cell range.

        Args:
            worksheet: The worksheet object
            range_ref: Range reference (e.g., 'A1:D10')

        Returns:
            List of rows, each containing list of cell values
        """
        cell_range = worksheet[range_ref]
        return [[cell.value for cell in row] for row in cell_range]

    def _apply_transformation(self, value: Any, transformation: Dict) -> Any:
        """
        Apply transformation to a value.

        Args:
            value: The value to transform
            transformation: Dictionary containing transformation rules

        Returns:
            Transformed value
        """
        if value is None:
            return transformation.get('default', '')

        trans_type = transformation.get('type')

        if trans_type == 'date':
            return self._transform_date(value, transformation)
        elif trans_type == 'number':
            return self._transform_number(value, transformation)
        elif trans_type == 'string':
            return self._transform_string(value, transformation)
        elif trans_type == 'boolean':
            return self._transform_boolean(value, transformation)

        return value

    def _transform_date(self, value: Any, transformation: Dict) -> str:
        """Transform date values."""
        date_format = transformation.get('format', '%Y-%m-%d')

        if isinstance(value, datetime):
            return value.strftime(date_format)
        elif isinstance(value, str):
            # Try to parse string to date if input_format is provided
            input_format = transformation.get('input_format')
            if input_format:
                try:
                    parsed_date = datetime.strptime(value, input_format)
                    return parsed_date.strftime(date_format)
                except ValueError:
                    self.logger.warning(f"Could not parse date: {value}")
            return value
        return str(value)

    def _transform_number(self, value: Any, transformation: Dict) -> Union[int, float, str]:
        """Transform number values."""
        try:
            if transformation.get('decimal_places') is not None:
                decimal_places = transformation['decimal_places']
                return round(float(value), decimal_places)
            elif transformation.get('as_integer'):
                return int(float(value))
            else:
                return float(value)
        except (ValueError, TypeError):
            self.logger.warning(f"Could not convert to number: {value}")
            return transformation.get('default', '')

    def _transform_string(self, value: Any, transformation: Dict) -> str:
        """Transform string values."""
        str_value = str(value) if value is not None else ''

        if transformation.get('uppercase'):
            str_value = str_value.upper()
        elif transformation.get('lowercase'):
            str_value = str_value.lower()

        if transformation.get('strip'):
            str_value = str_value.strip()

        if transformation.get('replace'):
            for old, new in transformation['replace'].items():
                str_value = str_value.replace(old, new)

        return str_value

    def _transform_boolean(self, value: Any, transformation: Dict) -> bool:
        """Transform boolean values."""
        true_values = transformation.get('true_values', ['true', 'yes', '1', 'y'])
        false_values = transformation.get('false_values', ['false', 'no', '0', 'n'])

        str_value = str(value).lower().strip()

        if str_value in true_values:
            return True
        elif str_value in false_values:
            return False

        return bool(value)

    def _extract_single_cells(self, worksheet: Worksheet, cells_config: Dict) -> Dict[str, Any]:
        """
        Extract data from individual cells.

        Args:
            worksheet: The worksheet object
            cells_config: Configuration for individual cells

        Returns:
            Dictionary of field_name: value pairs
        """
        data = {}

        for cell_ref, field_config in cells_config.items():
            if isinstance(field_config, str):
                # Simple mapping: cell_ref -> field_name
                field_name = field_config
                value = self._get_cell_value(worksheet, cell_ref)
                data[field_name] = value
            elif isinstance(field_config, dict):
                # Complex mapping with transformations
                field_name = field_config['field_name']
                value = self._get_cell_value(worksheet, cell_ref)

                if 'transformation' in field_config:
                    value = self._apply_transformation(value, field_config['transformation'])

                data[field_name] = value

        return data

    def _extract_range_data(self, worksheet: Worksheet, range_config: Dict) -> List[Dict[str, Any]]:
        """
        Extract data from a cell range (table).

        Args:
            worksheet: The worksheet object
            range_config: Configuration for the range

        Returns:
            List of dictionaries, one per row
        """
        range_ref = range_config['range']
        has_header = range_config.get('has_header', True)
        skip_rows = range_config.get('skip_rows', 0)

        raw_data = self._get_range_values(worksheet, range_ref)

        # Skip rows if specified
        if skip_rows > 0:
            raw_data = raw_data[skip_rows:]

        if not raw_data:
            return []

        # Determine column names
        if has_header:
            headers = raw_data[0]
            data_rows = raw_data[1:]
        else:
            # Use provided column names or generate them
            if 'columns' in range_config:
                headers = range_config['columns']
            else:
                headers = [f"column_{i}" for i in range(len(raw_data[0]))]
            data_rows = raw_data

        # Column mappings and transformations
        column_config = range_config.get('column_config', {})

        result = []
        for row in data_rows:
            # Skip empty rows
            if all(cell is None or cell == '' for cell in row):
                continue

            row_data = {}
            for idx, (header, value) in enumerate(zip(headers, row)):
                # Check if this column has specific configuration
                if header in column_config:
                    col_cfg = column_config[header]
                    field_name = col_cfg.get('field_name', header)

                    if 'transformation' in col_cfg:
                        value = self._apply_transformation(value, col_cfg['transformation'])
                else:
                    field_name = header

                row_data[field_name] = value

            result.append(row_data)

        return result

    def process_sheet(self, sheet_config: Dict) -> List[Dict[str, Any]]:
        """
        Process a single sheet according to its configuration.

        Args:
            sheet_config: Configuration for the sheet

        Returns:
            List of data records
        """
        sheet_name = sheet_config['sheet_name']
        self.logger.info(f"Processing sheet: {sheet_name}")

        if sheet_name not in self.workbook.sheetnames:
            self.logger.error(f"Sheet '{sheet_name}' not found in workbook")
            return []

        worksheet = self.workbook[sheet_name]
        all_data = []

        # Extract individual cells
        if 'cells' in sheet_config:
            cell_data = self._extract_single_cells(worksheet, sheet_config['cells'])

            # If there are also ranges, we'll combine cell data with each range row
            if 'ranges' in sheet_config:
                self.cell_data_cache = cell_data
            else:
                # Only cells, create single record
                all_data.append(cell_data)

        # Extract ranges (tables)
        if 'ranges' in sheet_config:
            for range_config in sheet_config['ranges']:
                range_data = self._extract_range_data(worksheet, range_config)

                # If we have cached cell data, add it to each row
                if hasattr(self, 'cell_data_cache'):
                    for row in range_data:
                        row.update(self.cell_data_cache)

                all_data.extend(range_data)

            # Clear cache
            if hasattr(self, 'cell_data_cache'):
                delattr(self, 'cell_data_cache')

        self.logger.info(f"Extracted {len(all_data)} records from sheet '{sheet_name}'")
        return all_data

    def write_to_csv(self, data: List[Dict[str, Any]], output_path: str):
        """
        Write data to a CSV file.

        Args:
            data: List of dictionaries to write
            output_path: Path for the output CSV file
        """
        if not data:
            self.logger.warning(f"No data to write to {output_path}")
            return

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Get all unique fieldnames
        fieldnames = []
        for record in data:
            for key in record.keys():
                if key not in fieldnames:
                    fieldnames.append(key)

        self.logger.info(f"Writing {len(data)} records to {output_path}")

        with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)

        self.logger.info(f"CSV file created: {output_path}")

    def process(self, excel_path: str, output_dir: Optional[str] = None):
        """
        Process the entire workbook according to configuration.

        Args:
            excel_path: Path to the Excel file
            output_dir: Directory for output CSV files (optional)
        """
        self.load_workbook(excel_path)

        if output_dir is None:
            output_dir = self.config.get('output_dir', 'output')

        output_dir = Path(output_dir)

        for sheet_config in self.config['sheets']:
            data = self.process_sheet(sheet_config)

            if data:
                output_file = sheet_config.get('output_file', f"{sheet_config['sheet_name']}.csv")
                output_path = output_dir / output_file
                self.write_to_csv(data, str(output_path))

        self.logger.info("Processing complete!")


def main():
    """Main entry point for command-line usage."""
    import argparse

    parser = argparse.ArgumentParser(
        description='Extract data from Excel spreadsheets to CSV files based on JSON configuration'
    )
    parser.add_argument('excel_file', help='Path to the Excel file')
    parser.add_argument('config_file', help='Path to the JSON configuration file')
    parser.add_argument('-o', '--output-dir', help='Output directory for CSV files', default='output')
    parser.add_argument('-l', '--log-level', help='Logging level',
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'], default='INFO')

    args = parser.parse_args()

    try:
        importer = SpreadsheetImporter(args.config_file, args.log_level)
        importer.process(args.excel_file, args.output_dir)
    except Exception as e:
        print(f"Error: {e}")
        raise


if __name__ == '__main__':
    main()
