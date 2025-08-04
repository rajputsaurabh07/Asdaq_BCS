# app/pdf_reporter.py

import os
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox
from datetime import datetime

from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from .constants import PROFILE_NAME_MAP, PROFILE_OBIS_MAP, ADDITIONAL_PARAMS_OBIS_ORDER
from .utils import format_billing_schedule, parse_tod_day_profile, parse_week_profile, get_unit_from_name
import re

class PDFReporter:
    def __init__(self, parent_view):
        self.parent = parent_view
        self.styles = getSampleStyleSheet()
        self.styles.add(ParagraphStyle(name='TableHead', fontName='Helvetica-Bold', textColor=colors.whitesmoke, alignment=TA_LEFT,fontSize=9.5))
        self.styles.add(ParagraphStyle(name='TableCell', fontName='Helvetica', alignment=TA_LEFT,fontSize=7.5))
        self.styles.add(ParagraphStyle(name='SubHead', fontName='Helvetica-Bold', alignment=TA_LEFT, backColor=colors.HexColor("#E0E0E0")))
        self.header_data_cache = {}


    def _get_mapped_event_headers(self, tree):
        """Maps the GUI Treeview headers to the desired PDF headers for the Event Log."""
        original_headers = tree["columns"]
        
        def map_header(h):
            if "Date and Time" in h: return "Date Time"
            if "Duration" in h: return "Duration Days HH:MM:SS"
            if "Event Name" in h: return "Event Name"
            if "Active Energy" in h: return "KWh"
            if "Current" in h: return "Current (A)"
            if "Voltage" in h: return "Voltage (V)"
            if "Power Factor" in h: return "PF"
            if "Cumulative Tamper Count" in h: return "Cum. TC"
            return h
        
        return [map_header(h) for h in original_headers]

    def _get_value(self, data, obis_code):
        obj = next((o for o in data if o.get("logicalName") == obis_code), None)
        if obj:
            attr = next((a for a in obj.get("attributes", []) if a.get("id") == 2), None)
            if attr: return attr.get("value")
        return "N/A"

    def _get_header_data(self):
        """Fetches and caches the data required for the page headers."""
        if self.header_data_cache:
            return self.header_data_cache

        header_item_order = {
            "Meter Serial Number": "0.0.96.1.0.255",
            "Firmware Version": "1.0.0.2.0.255",
            "Manufacturer Year": "0.0.96.1.4.255",
            "Data upload Time(BCS)": "DOWNLOAD_TIME",
            "Category": "0.0.94.91.11.255",
            "Meter Manufacturer": "0.0.96.1.1.255",
            "Meter Type": "0.0.94.91.9.255",
            "Current Rating": "0.0.94.91.12.255",
        }
        
        data = {}
        for label, obis in header_item_order.items():
            formatted_value = "N/A"
            if obis == "DOWNLOAD_TIME":
                if self.parent.selected_display_name:
                    try:
                        parts = self.parent.selected_display_name.split('_')
                        timestamp_str = "_".join(parts[-2:])
                        dt_obj = datetime.strptime(timestamp_str, "%d%m%Y_%H%M%S")
                        formatted_value = dt_obj.strftime("%d-%m-%Y %H:%M:%S")
                    except (IndexError, ValueError): pass
            else:
                raw_value = self._get_value(self.parent.data, obis)
                raw_val_inner = raw_value.get("value") if isinstance(raw_value, dict) else raw_value
                formatted_value = self.parent.format_value(raw_value)
                if obis == "0.0.94.91.9.255" and str(raw_val_inner) == "5":
                    formatted_value = "1P - 2W"
                if obis == "0.0.94.91.9.255" and str(raw_val_inner) == "6":
                    formatted_value = "1P - 2W Smart Meter"     
            data[label] = formatted_value
        
        self.header_data_cache = data
        return data

    def _draw_header(self, canvas, doc):
        """Draws the header on each page."""
        canvas.saveState()
        header_content = self._get_header_data()
        
        mfg_name = header_content.get("Meter Manufacturer", "")
        if "IndotechSwitchgear" in mfg_name:
            mfg_name = "Indotech Switchgear & Controls Pvt. Ltd."
            
        main_heading_text_style = ParagraphStyle(
            name='MainHeadText',
            fontName='Helvetica-Bold',
            fontSize=15,
            alignment=TA_CENTER,
            textColor=colors.whitesmoke
        )
        main_heading_paragraph = Paragraph(mfg_name, main_heading_text_style)

        heading_table = Table([[main_heading_paragraph]], colWidths=[doc.width])
        heading_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), colors.HexColor("#007ACC")),
            ('TOPPADDING', (0, 0), (0, 0), 8),
            ('BOTTOMPADDING', (0, 0), (0, 0), 8),
            ('VALIGN', (0, 0), (0, 0), 'MIDDLE'),
        ]))
        
        w_main, h_main = heading_table.wrapOn(canvas, doc.width, doc.topMargin)
        heading_table.drawOn(canvas, doc.leftMargin, doc.pagesize[1] - h_main - (0.5 * inch))
        
        table_data = [
            [Paragraph("<b>Meter Serial Number</b>", self.styles['Normal']), Paragraph(header_content.get("Meter Serial Number", "N/A"), self.styles['Normal']),
            Paragraph("<b>Category</b>", self.styles['Normal']), Paragraph(header_content.get("Category", "N/A"), self.styles['Normal'])],
            [Paragraph("<b>Firmware Version</b>", self.styles['Normal']), Paragraph(header_content.get("Firmware Version", "N/A"), self.styles['Normal']),
            Paragraph("<b>Meter Manufacturer</b>", self.styles['Normal']), Paragraph(header_content.get("Meter Manufacturer", "N/A"), self.styles['Normal'])],
            [Paragraph("<b>Manufacturer Year</b>", self.styles['Normal']), Paragraph(header_content.get("Manufacturer Year", "N/A"), self.styles['Normal']),
            Paragraph("<b>Meter Type</b>", self.styles['Normal']), Paragraph(header_content.get("Meter Type", "N/A"), self.styles['Normal'])],
            [Paragraph("<b>Data upload Time(BCS)</b>", self.styles['Normal']), Paragraph(header_content.get("Data upload Time(BCS)", "N/A"), self.styles['Normal']),
            Paragraph("<b>Current Rating</b>", self.styles['Normal']), Paragraph(header_content.get("Current Rating", "N/A"), self.styles['Normal'])]
        ]
        
        col_width = doc.width / 4
        header_table = Table(table_data, colWidths=[col_width, col_width, col_width, col_width])
        header_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('BACKGROUND', (0, 0), (-1, -1), colors.white)
        ]))

        w_table, h_table = header_table.wrapOn(canvas, doc.width, doc.topMargin)
        table_y_pos = doc.pagesize[1] - h_main - (0.5 * inch) - h_table - (0.4 * inch)
        header_table.drawOn(canvas, doc.leftMargin, table_y_pos)

        line_y_pos = doc.height + doc.bottomMargin
        canvas.line(doc.leftMargin, line_y_pos, doc.leftMargin + doc.width, line_y_pos)
        
        canvas.restoreState()

    def _create_nameplate_pdf_elements(self):
        nameplate_item_order = {
            "Data upload Time(BCS)": "DOWNLOAD_TIME",
            "Logical Device Name": "0.0.42.0.0.255",
            "Meter Serial Number": "0.0.96.1.0.255",
            "Firmware Version": "1.0.0.2.0.255",
            "Meter Type": "0.0.94.91.9.255",
            "Meter RTC": "0.0.1.0.0.255",
            "Billing Date": "0.0.15.0.0.255",
            "Category": "0.0.94.91.11.255",
            "Current Rating": "0.0.94.91.12.255",
            "Manufacturer Year": "0.0.96.1.4.255",
            "Demand Integration Period": "1.0.0.8.0.255",
            "Profile Capture Period": "1.0.0.8.4.255",
            "Manufacturer Name": "0.0.96.1.1.255",
        }

        serial_number = self.parent.format_value(self._get_value(self.parent.data, "0.0.96.1.0.255"))
        title = Paragraph(f"NamePlate Details For Meter : {serial_number}", self.styles['h1'])

        header = [
            Paragraph("Parameter", self.styles['TableHead']),
            Paragraph("Value", self.styles['TableHead'])
        ]
        table_rows = [header]

        for label, obis in nameplate_item_order.items():
            formatted_value = "N/A"
            
            if obis == "DOWNLOAD_TIME":
                if self.parent.selected_display_name:
                    try:
                        parts = self.parent.selected_display_name.split('_')
                        timestamp_str = "_".join(parts[-2:])
                        dt_obj = datetime.strptime(timestamp_str, "%d%m%Y_%H%M%S")
                        formatted_value = dt_obj.strftime("%d-%m-%Y %H:%M:%S")
                    except (IndexError, ValueError): pass
            else:
                raw_value = self._get_value(self.parent.data, obis)

                if obis == "0.0.15.0.0.255":
                    # Get billing date from the more reliable 'SAS-Billing Date' in raw_data
                    billing_date_str = ""
                    # The parent (ReportViewer) holds the raw_data dictionary
                    raw_val = self.parent.raw_data.get("SAS-Billing Date")
                    if raw_val and isinstance(raw_val, list) and raw_val[0]:
                        billing_date_str = raw_val[0]
                    
                    if billing_date_str and "00/00/0000" not in billing_date_str:
                        try:
                            # The raw string format is 'HH:MM:SS dd/mm/YYYY'
                            dt_obj = datetime.strptime(billing_date_str, '%H:%M:%S %d/%m/%Y')
                            # Use the utility function to get the descriptive format
                            formatted_value = format_billing_schedule(dt_obj)
                        except (ValueError, TypeError):
                            # Fallback if the string is not in the expected format
                            formatted_value = "Not Set"
                    else:
                        # Handle cases where the date is not set or marked as invalid
                        formatted_value = "Not Set"
                else:
                    raw_val_inner = raw_value.get("value") if isinstance(raw_value, dict) else raw_value
                    formatted_value = self.parent.format_value(raw_value)
                    
                    if obis == "0.0.94.91.9.255" and str(raw_val_inner) == "5":
                        formatted_value = "1P - 2W"
                    elif obis == "0.0.94.91.9.255" and str(raw_val_inner) == "6":
                        formatted_value = "1P - 2W Smart Meter"
                    elif obis in ["1.0.0.8.0.255", "1.0.0.8.4.255"]:
                        try: 
                            formatted_value = f"{int(int(raw_val_inner) / 60)} min"
                        except (ValueError, TypeError): pass
                    elif obis == "0.0.94.91.12.255":
                        if "A" not in formatted_value:
                            formatted_value = f"{formatted_value} A"
            
            row = [Paragraph(label, self.styles['TableCell']), Paragraph(formatted_value, self.styles['TableCell'])]
            table_rows.append(row)

        meter_status_obj = next((o for o in self.parent.data if o.get("logicalName") == "1.0.96.5.0.255"), None)
        if meter_status_obj:
            try:
                attr = next((a for a in meter_status_obj.get("attributes", []) if a.get("id") == 2), None)
                if attr:
                    raw_value_obj = attr.get("value")
                    raw_value = raw_value_obj.get("value") if isinstance(raw_value_obj, dict) else raw_value_obj
                    val = int(raw_value)
                    
                    rtc_status = "OK" if (val & 1) == 0 else "Not OK"
                    nvm_status = "OK" if (val & 2) == 0 else "Not OK"
                    battery_status = "OK" if (val & 4) == 0 else "Not OK"
                    
                    table_rows.append([Paragraph("<b>--- Meter Status ---</b>", self.styles['TableCell']), Paragraph("", self.styles['TableCell'])])
                    table_rows.append([Paragraph("RTC Status", self.styles['TableCell']), Paragraph(rtc_status, self.styles['TableCell'])])
                    table_rows.append([Paragraph("NVM Status", self.styles['TableCell']), Paragraph(nvm_status, self.styles['TableCell'])])
                    table_rows.append([Paragraph("Battery Status", self.styles['TableCell']), Paragraph(battery_status, self.styles['TableCell'])])
            except (ValueError, TypeError, StopIteration):
                pass

        data_table = Table(table_rows, colWidths=[3.5 * inch, 3.5 * inch])
        return [title, Spacer(1, 0.2 * inch), data_table]

    def _create_additional_params_pdf_elements(self):
        skip_obis = {"0.0.94.91.18.255", "0.0.94.91.26.255"}
        
        serial_number = self.parent.format_value(self._get_value(self.parent.data, "0.0.96.1.0.255"))
        title = Paragraph(f"Additional Parameters For Meter : {serial_number}", self.styles['h1'])

        header = [
            Paragraph("Parameter", self.styles['TableHead']),
            Paragraph("Value", self.styles['TableHead'])
        ]
        table_rows = [header]

        for obis in ADDITIONAL_PARAMS_OBIS_ORDER:
            if obis in skip_obis:
                continue

            param_name = PROFILE_OBIS_MAP.get(obis, obis)
            raw_value = self._get_value(self.parent.data, obis)
            
            raw_val_inner = raw_value.get("value") if isinstance(raw_value, dict) else raw_value
            formatted_value = self.parent.format_value(raw_value)

            if obis == "0.0.94.96.19.255":
                if str(raw_val_inner) == "0": formatted_value = "Forwarded only Metering Mode"
                elif str(raw_val_inner) == "1": formatted_value = "Net Metering Mode"
            elif obis == "0.0.94.96.20.255":
                if str(raw_val_inner) == "0": formatted_value = "Postpaid Meter"
                elif str(raw_val_inner) == "1": formatted_value = "Pre-paid Meter"
            elif obis in ["0.0.94.96.21.255", "0.0.94.96.23.255", "0.0.94.96.24.255"]:
                try:
                    formatted_value = f"{float(formatted_value):.2f}"
                except (ValueError, TypeError):
                    pass
            #<-- START: MODIFIED SECTION -->
            elif obis in ["0.0.94.96.22.255", "0.0.94.96.25.255"] and formatted_value == "NA":
                # When the value is not available, display a zeroed timestamp like in the GUI.
                formatted_value = "00-00-0000 00:00:00"
            #<-- END: MODIFIED SECTION -->
            
            row = [Paragraph(param_name, self.styles['TableCell']), Paragraph(formatted_value, self.styles['TableCell'])]
            table_rows.append(row)

        # <<< START: MODIFIED SECTION >>>
        # Add Custom Parameters (Server IP Address, Port, Meter IP Address) from raw_data
        # This mimics the logic from the ReportViewer GUI
        raw_val_list = self.parent.raw_data.get("Server IP Address")
        if raw_val_list and isinstance(raw_val_list, list) and len(raw_val_list) > 1:
            address_with_port = raw_val_list[1]
            final_ip = address_with_port
            port = "N/A"
            try:
                cleaned_address = address_with_port.strip('\'"')
                parts = cleaned_address.rsplit(':', 1)
                if len(parts) == 2:
                    ip_part, port_part = parts
                    final_ip = ip_part.strip('[]')
                    port = port_part
                else:
                    final_ip = cleaned_address.strip('[]')
            except (IndexError, AttributeError):
                final_ip = address_with_port.strip('\'"[]')

            table_rows.append([Paragraph("Server IP Address", self.styles['TableCell']), Paragraph(final_ip, self.styles['TableCell'])])
            table_rows.append([Paragraph("Port", self.styles['TableCell']), Paragraph(port, self.styles['TableCell'])])

        meter_ip_list = self.parent.raw_data.get("Meter IP Address")
        if meter_ip_list and isinstance(meter_ip_list, list):
            meter_ip = ",".join(meter_ip_list)
            table_rows.append([Paragraph("Meter IP Address", self.styles['TableCell']), Paragraph(meter_ip, self.styles['TableCell'])])
        # <<< END: MODIFIED SECTION >>>

        data_table = Table(table_rows, colWidths=[3.5 * inch, 3.5 * inch])
        return [title, Spacer(1, 0.2 * inch), data_table]
        
    def _get_tree_data_for_pdf(self, tree):
        headers = tree["columns"]
        data = [[Paragraph(h, self.styles['TableHead']) for h in headers]]
        for parent_id in tree.get_children(''):
            is_group_header = 'group_header' in tree.item(parent_id, 'tags')
            style = self.styles['TableHead'] if is_group_header else self.styles['TableCell']
            parent_row = [Paragraph(str(tree.set(parent_id, col)), style) for col in headers]
            data.append(parent_row)
            for child_id in tree.get_children(parent_id):
                child_row = [Paragraph(str(tree.set(child_id, col)), self.styles['TableCell']) for col in headers]
                data.append(child_row)
        return data

    def _prepare_instantaneous_data(self, capture_objects, buffer_data):
        header = [Paragraph("Parameter", self.styles['TableHead']), Paragraph("Value", self.styles['TableHead'])]
        table_rows = [header]

        data_row = buffer_data[0] if isinstance(buffer_data, list) and buffer_data else []

        i = 0
        while i < len(capture_objects):
            param_obj = capture_objects[i]
            obis = param_obj.get("logicalName")
            name = PROFILE_OBIS_MAP.get(obis, obis)
            if name == "Cumulative Tamper Count":
                name = "Cum. TC"
            unit = param_obj.get("unit", "")
            scaler = param_obj.get("scaler")

            raw_value = data_row[i] if i < len(data_row) else ""
            scaled_value_str = self.parent.format_value({"value": raw_value, "scaler": scaler})
            
            display_unit = unit
            display_value_str = scaled_value_str

            units_to_convert = {"WH": "KWh", "VAH": "KVah", "W": "KW", "VA": "KVa"}
            if unit.upper() in units_to_convert:
                try:
                    val_float = float(scaled_value_str)
                    display_value_str = f"{val_float / 1000:.3f}"
                    display_unit = units_to_convert[unit.upper()]
                except (ValueError, TypeError): pass

            if obis == "0.0.17.0.0.255":
                try:
                    val_float = float(scaled_value_str)
                    display_value_str = f"{val_float / 1000:.3f}"
                    display_unit = "KW"
                except (ValueError, TypeError): pass
            
            if "Power Factor" in name:
                try:
                    val_float = float(scaled_value_str)
                    display_value_str = f"{val_float:.2f}"
                except (ValueError, TypeError): pass

            if str(display_value_str).strip() == "NA": display_value_str = ""
            if str(display_unit).strip().upper() == "NA": display_unit = ""
            
            value_with_unit = f"{display_value_str} {display_unit}".strip()

            if ' md' in name.lower() and (i + 1) < len(capture_objects) and capture_objects[i+1].get("logicalName") == obis:
                timestamp_raw = data_row[i + 1] if (i + 1) < len(data_row) else "N/A"
                timestamp_value = self.parent.format_value(timestamp_raw)
                
                table_rows.append([Paragraph(name, self.styles['TableCell']), Paragraph(value_with_unit, self.styles['TableCell'])])
                table_rows.append([Paragraph(f"{name} Time", self.styles['TableCell']), Paragraph(timestamp_value, self.styles['TableCell'])])
                i += 2
            else:
                table_rows.append([Paragraph(name, self.styles['TableCell']), Paragraph(value_with_unit, self.styles['TableCell'])])
                i += 1
        return table_rows
    
    def _prepare_billing_data(self, capture_objects, buffer_data):
        all_billing_elements = []
        param_names = [
            PROFILE_OBIS_MAP.get(obj.get("logicalName"), obj.get("logicalName"))
            for obj in capture_objects
        ]

        PARAM_KEYS = {
            'billing_date': 'Billing Date', 'kwh': 'Cum. Active Energy', 'kvah': 'Cum. Apparent Energy',
            'kw_md': 'Active Power MD', 'kva_md': 'Apparent Power MD', 'pf': 'Avg Power Factor (Billing)',
            'power_on': 'Billing Power On Duration'
        }
        TOD_SUFFIX = " (T{zone_number})"

        try:
            date_col_idx = -1
            for i, obj in enumerate(capture_objects):
                if obj.get("logicalName") == "0.0.0.1.2.255":
                    date_col_idx = i
                    break
            if date_col_idx != -1:
                buffer_data.sort(key=lambda row: row[date_col_idx] if len(row) > date_col_idx else "")
        except (ValueError, IndexError):
            pass

        tod_times = []
        try:
            day_id_to_use = '1'
            week_profiles_raw = self.parent.raw_data.get("TOD-week-Active", [])
            if week_profiles_raw:
                week_profile = parse_week_profile(week_profiles_raw[0])
                if week_profile and week_profile.get("days"):
                    day_id_to_use = week_profile["days"][0]

            day_profiles_raw = self.parent.raw_data.get("TOD-Active", [])
            for day_str in day_profiles_raw:
                actions = parse_tod_day_profile(day_str)
                if actions and actions[0]['day_id'] == day_id_to_use:
                    tod_times = [action['start_time'][:5] for action in actions]
                    break
        except Exception:
            tod_times = []
        
        final_table_headers = ["Parameter", "Value"]
        if tod_times:
            for i, t in enumerate(tod_times):
                final_table_headers.append(f"Tod{i+1}\n({t})")
        else:
            final_table_headers.extend([
                "Tod1\n(00:00)", "Tod2\n(06:00)", "Tod3\n(12:00)", "Tod4\n(18:00)",
                "Tod5", "Tod6", "Tod7", "Tod8"
            ])
        while len(final_table_headers) < 10:
            final_table_headers.append(f"Tod{len(final_table_headers)-1}")

        for row_index, data_row in enumerate(reversed(buffer_data)):
            clean_data_map = {}
            obj_idx = 0
            i = 0
            while i < len(data_row) and obj_idx < len(capture_objects):
                param_obj = capture_objects[obj_idx]
                name = PROFILE_OBIS_MAP.get(param_obj.get("logicalName"), param_obj.get("logicalName"))
                scaler = param_obj.get("scaler")
                value = data_row[i]
                value_with_scaler = {"value": value, "scaler": scaler}

                if ' md' in name.lower() and (obj_idx + 1) < len(capture_objects) and capture_objects[obj_idx+1].get("logicalName") == param_obj.get("logicalName"):
                    timestamp_val = data_row[i + 1]
                    clean_data_map[name] = [value_with_scaler, timestamp_val]
                    i += 2
                    obj_idx += 2
                else:
                    clean_data_map[name] = value_with_scaler
                    i += 1
                    obj_idx += 1

            billing_date_formatted = self.parent.format_value(clean_data_map.get(PARAM_KEYS['billing_date'], ''))
            header_text = f"Current Date {billing_date_formatted}" if row_index == 0 else f"Bill Date {billing_date_formatted}"
            section_style = ParagraphStyle(name='BillDateHead', fontName='Helvetica-Bold', textColor=colors.whitesmoke, backColor=colors.HexColor("#007ACC"), alignment=TA_LEFT, leftIndent=-6, rightIndent=-6, leading=14, spaceAfter=6)
            all_billing_elements.append(Paragraph(header_text, section_style))

            table_rows = [[Paragraph(h, self.styles['TableHead']) for h in final_table_headers]]
            display_order = ['kWh', 'kVAh', 'kW', 'kVA', 'kW - Time', 'kVA - Time']
            
            def format_pdf_cell(name, value_obj):
                # Define default missing values based on the parameter name
                default_missing = "--"
                if name in ('kW', 'kVA'):
                    default_missing = "0.000"
                elif name in ('kW - Time', 'kVA - Time'):
                    default_missing = "00:00"
                elif name in ('kWh', 'kVAh'):   
                    default_missing = "0.000"

                scaled_str = self.parent.format_value(value_obj)
                
                # If the scaled value is empty, invalid, or a known placeholder, return the specific default
                if not scaled_str or scaled_str == "NA" or '01-01-2000' in str(scaled_str) or '255' in str(scaled_str):
                    return default_missing

                try:
                    # Handle time values which are strings
                    if 'Time' in name:
                        formatted_time = self.parent.format_value(value_obj)
                        # Check again after formatting in case format_value itself produces an invalid string
                        if 'NA' in formatted_time or '255' in formatted_time:
                            return default_missing
                        return formatted_time

                    # Handle numeric values
                    val_float = float(scaled_str)
                    if 'kWh' in name or 'kVAh' in name:
                        return f"{val_float / 1000:.2f}"
                    if 'kW' in name or 'kVA' in name:
                        return f"{val_float / 1000:.3f}"
                    if 'PF' in name:
                        return f"{val_float:.2f}"
                    return scaled_str
                except (ValueError, TypeError):
                    # If any conversion fails, it's not a valid number, so return the default
                    return default_missing

            for display_name in display_order:
                pdf_row = [Paragraph(display_name, self.styles['TableCell'])]
                
                is_time_row = '- Time' in display_name
                data_index = 1 if is_time_row else 0
                
                base_display_name = display_name.replace(' - Time', '')
                param_key_map = {'kWh': 'kwh', 'kVAh': 'kvah', 'kW': 'kw_md', 'kVA': 'kva_md'}
                base_key = PARAM_KEYS.get(param_key_map.get(base_display_name))

                if not base_key: continue

                # Define default_missing for this row
                if display_name in ('kW', 'kVA'):
                    default_missing = "0.000"
                elif display_name in ('kW - Time', 'kVA - Time'):
                    default_missing = "00:00"
                elif display_name in ('kWh', 'kVAh'):
                    default_missing = "0.00"
                else:
                    default_missing = "--"

                raw_cumulative = clean_data_map.get(base_key, '')
                
                cell_val = ''
                if isinstance(raw_cumulative, (list, tuple)) and len(raw_cumulative) > data_index:
                    cell_val = format_pdf_cell(display_name, raw_cumulative[data_index])
                elif not isinstance(raw_cumulative, (list, tuple)) and not is_time_row:
                    cell_val = format_pdf_cell(display_name, raw_cumulative)
                
                pdf_row.append(Paragraph(cell_val or default_missing, self.styles['TableCell']))

                for i in range(1, 9):
                    tod_key = base_key + TOD_SUFFIX.format(zone_number=i)
                    raw_tod = clean_data_map.get(tod_key, '')
                    cell_val_tod = ''
                    if isinstance(raw_tod, (list, tuple)) and len(raw_tod) > data_index:
                        cell_val_tod = format_pdf_cell(display_name, raw_tod[data_index])
                    elif not isinstance(raw_tod, (list, tuple)) and not is_time_row:
                        cell_val_tod = format_pdf_cell(display_name, raw_tod)
                    
                    pdf_row.append(Paragraph(cell_val_tod or "--", self.styles['TableCell']))

                table_rows.append(pdf_row)

            col_widths = [0.9*inch, 0.7*inch] + [0.7*inch]*8
            main_data_table = Table(table_rows, colWidths=col_widths, repeatRows=1)
            all_billing_elements.append(main_data_table)
            all_billing_elements.append(Spacer(1, 0.1 * inch))

            pf_val = format_pdf_cell("PF", clean_data_map.get(PARAM_KEYS['pf'], ''))
            power_on_val = self.parent.format_value(clean_data_map.get(PARAM_KEYS['power_on'], ''))

            summary_data = [
                [Paragraph("PF - Billing Period", self.styles['TableCell']), Paragraph(pf_val or "--", self.styles['TableCell']),
                 Paragraph("Total Power On Duration(Mins)", self.styles['TableCell']), Paragraph(power_on_val or "--", self.styles['TableCell'])]
            ]
            summary_table = Table(summary_data, colWidths=[1.4*inch, 1.2*inch, 2.0*inch, 2.2*inch])
            summary_table.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'LEFT'), ('VALIGN', (0,0), (-1,-1), 'TOP')]))
            all_billing_elements.append(summary_table)
            all_billing_elements.append(Spacer(1, 0.3 * inch))

        return all_billing_elements
    
    def _prepare_default_profile_data(self, buffer_data, headers, capture_objects):
        """Prepares profile data for profiles like Block Load and Daily Load."""
        formatted_data = [[Paragraph(h, self.styles['TableHead']) for h in headers]]
        
        # Check if the first column is a timestamp
        has_timestamp = headers and "Date and Time" in headers[0]

        for row in buffer_data:
            if isinstance(row, list):
                formatted_row = []
                
                # The column index from which data (non-timestamp) values start
                start_index = 1 if has_timestamp else 0

                # Handle timestamp formatting if it exists
                if has_timestamp:
                    formatted_row.append(Paragraph(self.parent.format_value(row[0]), self.styles['TableCell']))

                # Process the actual data columns
                for i, val in enumerate(row[start_index:]):
                    
                    # The index for the a list corresponds to the column in the original buffer row
                    capture_obj_index = i + start_index
                    
                    # Get scaler from the corresponding capture object
                    scaler = 0
                    param_name = ""
                    if capture_obj_index < len(capture_objects):
                        capture_obj = capture_objects[capture_obj_index]
                        scaler = capture_obj.get("scaler", 0)
                        param_name = PROFILE_OBIS_MAP.get(capture_obj.get("logicalName"), "")

                    # Format the value with its scaler
                    value_with_scaler = {"value": val, "scaler": scaler}
                    scaled_str = self.parent.format_value(value_with_scaler)
                    
                    # Apply special formatting for the PDF, similar to the ReportViewer GUI
                    final_val = scaled_str
                    try:
                        val_float = float(scaled_str)
                        
                        # Logic matching report_viewer.py for energy/power values
                        if "Energy" in param_name or "Power MD" in param_name or "KWh" in param_name or "KVah" in param_name:
                            final_val = f"{val_float / 1000:.2f}"
                        # Keep additional formatting for voltage, current, etc. for better presentation
                        elif 'Voltage' in param_name:
                            final_val = f"{val_float:.1f}"
                        elif 'Current' in param_name:
                            final_val = f"{val_float:.2f}"
                        elif 'Power Factor' in param_name:
                            final_val = f"{val_float:.2f}"
                    except (ValueError, TypeError, IndexError):
                        pass # Keep the scaled string if conversion fails
                    
                    formatted_row.append(Paragraph(str(final_val), self.styles['TableCell']))
                
                formatted_data.append(formatted_row)
                
        return formatted_data

    def _get_profile_data_for_pdf(self, obis):
        profile_obj = next((o for o in self.parent.data if o.get("logicalName") == obis), None)
        if not profile_obj: return None, None

        title = PROFILE_NAME_MAP.get(obis, obis)
        attrs = profile_obj.get("attributes", [])
        capture_objects = next((a.get("value") for a in attrs if a.get("id") == 3), [])
        buffer_data = next((a.get("value") for a in attrs if a.get("id") == 2), [])

        if not capture_objects or not buffer_data:
            return title, [[Paragraph("No data available.", self.styles['TableCell'])]]

        if title == "Instantaneous Profile":
            return title, self._prepare_instantaneous_data(capture_objects, buffer_data)
        elif title == "Billing Profile":
            return title, self._prepare_billing_data(capture_objects, buffer_data)
        else:
            headers = []
            for s in capture_objects:
                header = str(s)
                match = re.search(r'(\d{1,3}(?:\.\d{1,3}){5})', str(s))
                if match:
                    obis_code = match.group(1)
                    name = PROFILE_OBIS_MAP.get(obis_code, obis_code)
                    if name == "Cumulative Tamper Count":
                        header = "Cum. TC"
                    else:
                        unit = get_unit_from_name(name)
                        if unit:
                             header = f"{name} ({unit})"
                        else:
                            header = name
                headers.append(header)
            return title, self._prepare_default_profile_data(buffer_data, headers, capture_objects)

    def _write_pdf(self, filepath, elements):
        doc = SimpleDocTemplate(filepath,
                                topMargin=3.5*inch,
                                bottomMargin=0.5*inch,
                                leftMargin=0.5*inch,
                                rightMargin=0.5*inch)
        
        table_style_commands = [
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#007ACC")), 
            ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke), 
            ('ALIGN', (0,0), (-1,-1), 'LEFT'), 
            ('VALIGN', (0,0), (-1,-1), 'TOP'), 
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), 
            ('BOTTOMPADDING', (0,0), (-1,0), 10),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BACKGROUND', (0,1), (-1,-1), colors.HexColor("#F7F7F7")), 
            ('GRID', (0,0), (-1,-1), 1, colors.black)
        ]
        
        temp_elements = []
        for element in elements:
            if isinstance(element, Table):
                is_summary_table = False
                try:
                    # Check if it's the 4-column summary table
                    if len(element._cellvalues) == 1 and len(element._cellvalues[0]) == 4:
                        if isinstance(element._cellvalues[0][0], Paragraph) and "PF - Billing Period" in element._cellvalues[0][0].text:
                            is_summary_table = True
                except IndexError: pass

                if not is_summary_table:
                    style = TableStyle(table_style_commands)
                    element.setStyle(style)

                if element._argW:
                    if None in element._argW:
                        pass
                    else:
                        current_total_width = sum(element._argW)
                        if current_total_width > 0 and abs(current_total_width - doc.width) > 0.01:
                            scale_factor = doc.width / current_total_width
                            element._argW = [w * scale_factor for w in element._argW]
                else: 
                    num_cols = element._ncols
                    if num_cols > 0:
                        element._argW = [doc.width / num_cols] * num_cols
            
            temp_elements.append(element)
        elements = temp_elements

        doc.build(elements, onFirstPage=self._draw_header, onLaterPages=self._draw_header)
        webbrowser.open('file://' + os.path.realpath(filepath))

    def export_current_tab_to_pdf(self):
        self.header_data_cache = {}
        if not self.parent.data:
            messagebox.showwarning("Export Failed", "No data file is loaded.")
            return
        try:
            active_tab_text = self.parent.display_notebook.tab(self.parent.display_notebook.select(), "text")
        except tk.TclError:
            messagebox.showwarning("Export Failed", "No data tab selected.")
            return

        if active_tab_text == "Programmable":
            messagebox.showinfo("Info", "Programmable details are now in the 'Name Plate' PDF export.")
            return
        if active_tab_text == "Time of Day (TOD)":
            messagebox.showwarning("Export Warning", "The TOD tab cannot be exported to PDF.")
            return
        if active_tab_text == "Graph":
            messagebox.showwarning("Export Failed", "Cannot export the graph to PDF.")
            return

        filepath = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")], initialfile=f"meter_export_{active_tab_text.replace(' ', '_')}.pdf")
        if not filepath:
            return

        try:
            elements = []
            
            if active_tab_text == "Name Plate":
                elements.extend(self._create_nameplate_pdf_elements())
            elif active_tab_text == "Additional Parameters":
                if self.parent.download_mode != 'DLMS Part-2 (Encrypted)':
                    messagebox.showwarning("Export Failed", "No additional parameters data to export for this download mode.")
                    return
                elements.extend(self._create_additional_params_pdf_elements())
            elif active_tab_text == "Event Log":
                tree = self.parent.event_log_tree
                if not tree.get_children():
                    messagebox.showwarning("Export Failed", "No event data to export.")
                    return

                elements.append(Paragraph("Event Log", self.styles['h1']))
                elements.append(Spacer(1, 0.2 * inch))

                original_headers = tree["columns"]
                pdf_headers = self._get_mapped_event_headers(tree)
                table_headers_row = [Paragraph(h, self.styles['TableHead']) for h in pdf_headers]

                col_widths = []
                for h in pdf_headers:
                    if h == "Date Time": col_widths.append(1.2 * inch)
                    elif h == "Duration Days HH:MM:SS": col_widths.append(1.1 * inch)
                    elif h == "Event Name": col_widths.append(1.5 * inch)
                    elif h == "PF": col_widths.append(0.6 * inch)
                    else: col_widths.append(0.7 * inch)
                
                doc_width, final_widths = 7 * inch, None
                current_total_width = sum(col_widths)
                if current_total_width > 0:
                    final_widths = [w * (doc_width / current_total_width) for w in col_widths]

                for category_id in tree.get_children(''):
                    try:
                        category_title = tree.item(category_id, 'values')[2]
                    except IndexError:
                        category_title = "Event Category"
                    elements.append(Paragraph(category_title, self.styles['h2']))

                    for group_id in tree.get_children(category_id):
                        group_title = tree.set(group_id, original_headers[2])
                        elements.append(Paragraph(group_title, self.styles['h3']))
                        
                        event_rows = []
                        for event_id in tree.get_children(group_id):
                            row_data = [Paragraph(str(tree.set(event_id, col)), self.styles['TableCell']) for col in original_headers]
                            event_rows.append(row_data)
                        
                        if event_rows:
                            group_table = Table([table_headers_row] + event_rows, colWidths=final_widths, repeatRows=1)
                            elements.append(group_table)
                        elements.append(Spacer(1, 0.2 * inch))
            
            elif active_tab_text == "Profile Data":
                sel = self.parent.profiles_listbox.curselection()
                if not sel:
                    messagebox.showwarning("Export Failed", "No profile selected.")
                    return
                profile_name = self.parent.profiles_listbox.get(sel)
                obis_code = self.parent.REVERSE_PROFILE_NAME_MAP.get(profile_name, profile_name)
                title, data = self._get_profile_data_for_pdf(obis_code)
                if data:
                    elements.append(Paragraph(f"{title}", self.styles['h1']))
                    elements.append(Spacer(1, 0.2 * inch))
                    if title == "Billing Profile":
                        elements.extend(data)
                    else:
                        elements.append(Table(data, repeatRows=1))
                else:
                    messagebox.showwarning("Export Failed", "No data to export for this profile.")
                    return
            
            if not elements:
                 messagebox.showwarning("Export Failed", "No data to export for this view.")
                 return

            self._write_pdf(filepath, elements)
            messagebox.showinfo("Export Successful", f"Successfully saved data to {filepath}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to generate PDF: {e}")

    def export_all_to_pdf(self):
        self.header_data_cache = {}
        if not self.parent.data:
            messagebox.showwarning("Export Failed", "No data file is loaded.")
            return
        filepath = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")], initialfile="meter_export_full_report.pdf")
        if not filepath:
            return

        try:
            elements = []

            # Helper function to add a profile to the PDF elements
            def add_profile_to_pdf(profile_name):
                # We need the reverse map from the parent view.
                obis_code = self.parent.REVERSE_PROFILE_NAME_MAP.get(profile_name)
                if not obis_code: return

                # Check if this profile exists in the loaded data
                if not any(o.get("logicalName") == obis_code for o in self.parent.data):
                    return

                title, data = self._get_profile_data_for_pdf(obis_code)
                if data:
                    elements.append(Paragraph(f"{title}", self.styles['h1']))
                    elements.append(Spacer(1, 0.2 * inch))
                    if title == "Billing Profile":
                        elements.extend(data)
                    else:
                        elements.append(Table(data, repeatRows=1))
                    elements.append(PageBreak())

            # 1. Name Plate
            elements.extend(self._create_nameplate_pdf_elements())
            elements.append(PageBreak())
            
            # 2. Additional Parameters (if applicable)
            if self.parent.download_mode == 'DLMS Part-2 (Encrypted)':
                elements.extend(self._create_additional_params_pdf_elements())
                elements.append(PageBreak())

            # 3. Instantaneous Profile
            add_profile_to_pdf("Instantaneous Profile")

            # 4. Billing Profile
            add_profile_to_pdf("Billing Profile")
            
            # 5. Events
            if self.parent.event_log_tree.get_children():
                tree = self.parent.event_log_tree
                elements.append(Paragraph("Event Log", self.styles['h1']))
                elements.append(Spacer(1, 0.2 * inch))
                
                original_headers = tree["columns"]
                pdf_headers = self._get_mapped_event_headers(tree)
                table_headers_row = [Paragraph(h, self.styles['TableHead']) for h in pdf_headers]
                
                col_widths = []
                for h in pdf_headers:
                    if h == "Date Time": col_widths.append(1.2 * inch)
                    elif h == "Duration Days HH:MM:SS": col_widths.append(1.1 * inch)
                    elif h == "Event Name": col_widths.append(1.5 * inch)
                    elif h == "PF": col_widths.append(0.6 * inch)
                    else: col_widths.append(0.7 * inch)
                
                doc_width, final_widths = 7 * inch, None
                current_total_width = sum(col_widths)
                if current_total_width > 0:
                    final_widths = [w * (doc_width / current_total_width) for w in col_widths]

                for category_id in tree.get_children(''):
                    try: category_title = tree.item(category_id, 'values')[2]
                    except IndexError: category_title = "Event Category"
                    elements.append(Paragraph(category_title, self.styles['h2']))

                    for group_id in tree.get_children(category_id):
                        group_title = tree.set(group_id, original_headers[2])
                        elements.append(Paragraph(group_title, self.styles['h3']))
                        
                        event_rows = []
                        for event_id in tree.get_children(group_id):
                            row_data = [Paragraph(str(tree.set(event_id, col)), self.styles['TableCell']) for col in original_headers]
                            event_rows.append(row_data)
                        
                        if event_rows:
                            group_table = Table([table_headers_row] + event_rows, colWidths=final_widths, repeatRows=1)
                            elements.append(group_table)
                        elements.append(Spacer(1, 0.2 * inch))
                elements.append(PageBreak())
            
            # 6. Block Load Profile
            add_profile_to_pdf("Block Load Profile")

            # 7. Daily Load Profile
            add_profile_to_pdf("Daily Load Profile")

            if len(elements) <= 1: 
                messagebox.showwarning("Export Failed", "No data to export.")
                return
                
            self._write_pdf(filepath, elements)
            messagebox.showinfo("Export Successful", f"Successfully saved full report to {filepath}")
        except Exception as e: 
            messagebox.showerror("Export Error", f"Failed to generate PDF: {e}")