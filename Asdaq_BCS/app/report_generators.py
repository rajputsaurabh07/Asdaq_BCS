# app/report_generators.py

from datetime import datetime
import hashlib
import re
from gurux_dlms.GXDateTime import GXDateTime
from .constants import (PROFILE_OBIS_MAP, NAMEPLATE_OBIS_ORDER, 
                       PROGRAMMABLE_OBIS_ORDER, ADDITIONAL_PARAMS_OBIS_ORDER)
from .utils import convert_obis_to_hex

def _format_for_txt(value, is_hex=False):
    if value is None or value == "":
        formatted_str = "NA"
    elif isinstance(value, GXDateTime):
        if value.value is None: formatted_str = "255/255/65535 255:255:255"
        else:
            dt = value.value
            if isinstance(dt, str):
                try: dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
                except ValueError: return dt
            if hasattr(dt, 'strftime'): formatted_str = dt.strftime('%H:%M:%S %d/%m/%Y')
            else: formatted_str = str(dt)
    elif isinstance(value, datetime):
        formatted_str = value.strftime('%H:%M:%S %d/%m/%Y')
    elif isinstance(value, list):
        if len(value) > 0 and isinstance(value[0], list):
            formatted_items = []
            for item in value:
                if isinstance(item, list) and len(item) == 2:
                    time_str = _format_for_txt(item[0])
                    script_str = _format_for_txt(item[1], is_hex=True)
                    formatted_items.append(f"{time_str} {script_str}")
                else:
                    formatted_items.append(_format_for_txt(item))
            formatted_str = ','.join(formatted_items)
        else:
            formatted_str = ','.join(map(str, value))
    elif isinstance(value, (bytes, bytearray)):
        formatted_str = value.hex().upper() if is_hex else value.decode('utf-8', 'ignore').strip('\x00').strip()
    elif hasattr(value, 'value'):
        formatted_str = str(value.value)
    else:
        formatted_str = str(value)

    if "05:29:00" in formatted_str:
        return formatted_str.replace("05:29:00", "00:00:00")
    
    return formatted_str

def _get_unit_from_name(param_name):
    name = param_name.lower()
    if "kwh" in name: return "WH"
    if "kvah" in name: return "VAH"
    if "active energy" in name: return "WH"
    if "apparent energy" in name: return "VAH"
    if "active power" in name: return "W"
    if "apparent power" in name: return "VA"
    if "voltage" in name: return "V"
    if "current" in name: return "A"
    if "power factor" in name: return "PF"
    if "frequency" in name: return "Hz"
    if "duration" in name: return "min"
    return "NA"

def _write_profile_section_to_list(report_lines_list, profile_key, profile_obj, scaler_list, is_event):
    attrs = {attr.get("id"): attr.get("value") for attr in profile_obj.get("attributes", [])}
    buffer_data = attrs.get(2, [])
    capture_objects_raw = attrs.get(3, [])
    if profile_key != "Event scalar":
        all_values = []
        if isinstance(buffer_data, list) and buffer_data and buffer_data != "EMPTY":
            all_values = [_format_for_txt(val) for row in buffer_data for val in row]
        report_lines_list.append(f"{profile_key} value," + ",".join(all_values) + ",END\n")
    if not capture_objects_raw:
        if profile_key != "Event scalar": report_lines_list.append(f"{profile_key} OBIS,,END\n")
        return
    param_obis_codes = [match.group(1) for s in capture_objects_raw if (match := re.search(r'(\d{1,3}(?:\.\d{1,3}){5})', str(s)))]
    obis_hex_list = [convert_obis_to_hex(o) for o in param_obis_codes]
    if profile_key != "Event scalar": report_lines_list.append(f"{profile_key} OBIS," + ",".join(obis_hex_list) + ",END\n")

    if not is_event:
        scaler_unit_list, scaler_obis_list = [], []
        if profile_key == "Event scalar":
            if isinstance(buffer_data, list) and buffer_data and buffer_data != "EMPTY":
                buffer_to_process = buffer_data[0] if len(buffer_data) == 1 and isinstance(buffer_data[0], list) else buffer_data
                all_buffer_values = [_format_for_txt(val) for row in buffer_to_process for val in row]
                scaler_list = [v for i, v in enumerate(all_buffer_values) if i % 2 == 0]

        param_idx, scaler_idx = 0, 0
        while param_idx < len(param_obis_codes):
            col_obis = param_obis_codes[param_idx]
            col_param_name = PROFILE_OBIS_MAP.get(col_obis, "Unknown")
            unit = _get_unit_from_name(col_param_name)
            is_md_pair = ' md' in col_param_name.lower() and (param_idx + 1) < len(param_obis_codes) and param_obis_codes[param_idx+1] == col_obis
            if unit != "NA":
                scaler = scaler_list[scaler_idx] if scaler_idx < len(scaler_list) else 0
                scaler_unit_list.append(f"{scaler}|{unit}")
                scaler_obis_list.append(convert_obis_to_hex(col_obis))
                scaler_idx += 1
            param_idx += 2 if is_md_pair else 1
        final_val_key = "Event scalar value" if profile_key == "Event scalar" else f"{profile_key} scalar value"
        final_obis_key = "Event scalar OBIS" if profile_key == "Event scalar" else f"{profile_key} scalar OBIS"
        report_lines_list.append(f"{final_val_key}," + ",".join(scaler_unit_list) + ",END\n")
        report_lines_list.append(f"{final_obis_key}," + ",".join(scaler_obis_list) + ",END\n")

def generate_custom_report(all_data, scaler_data_map, txt_report_filename, download_type):
    report_lines = []

    def get_attr(obis_code, attr_id):
        obj = next((o for o in all_data if o.get("logicalName") == obis_code), None)
        if obj and obj.get("attributes"):
            attr = next((a for a in obj["attributes"] if a.get("id") == attr_id), None)
            if attr and 'value' in attr:
                raw_val = attr['value']
                return raw_val.get('value') if isinstance(raw_val, dict) else raw_val
        return None
    
    def format_list_for_report(value_list):
        if not value_list: return ""
        if not isinstance(value_list, list):
            return _format_for_txt(value_list)
        return ",".join([_format_for_txt(v) for v in value_list])

    np_values = [_format_for_txt(get_attr(o, 2)) for o in NAMEPLATE_OBIS_ORDER]
    report_lines.append(f"Name plate details,{','.join(np_values)},END\n")
    
    prog_values = [_format_for_txt(get_attr(o,2)) for o in PROGRAMMABLE_OBIS_ORDER]
    report_lines.append(f"Programmable datas,{','.join(prog_values)},END\n")
    
    additional_values = [_format_for_txt(get_attr(o, 2)) for o in ADDITIONAL_PARAMS_OBIS_ORDER]
    if any(v != "NA" for v in additional_values):
        report_lines.append(f"Additional Paramaters,{','.join(additional_values)},END\n")
    
    server_addr_val = "NA"
    push_obj = next((o for o in all_data if o.get("logicalName") == "0.0.25.9.0.255"), None)
    if push_obj:
        attr3 = next((a for a in push_obj.get("attributes", []) if a.get("id") == 3), None)
        if attr3 and attr3.get("value"):
            server_addr_val = _format_for_txt(attr3.get("value"))
    report_lines.append(f"Server IP Address,{server_addr_val},END\n")

    meter_ip_val = "NA"
    ipv6_obj = next((o for o in all_data if o.get("logicalName") == "0.0.25.7.0.255"), None)
    if ipv6_obj:
        attr4 = next((a for a in ipv6_obj.get("attributes", []) if a.get("id") == 4), None)
        if attr4:
             meter_ip_val = _format_for_txt(attr4.get("value"))
    report_lines.append(f"Meter IP Address,{meter_ip_val},END\n")

    meter_status_val = get_attr("1.0.96.5.0.255", 2)
    if meter_status_val is not None:
        report_lines.append(f"Self Diagnostic,{_format_for_txt(meter_status_val)},END\n")

    sas_val = get_attr("0.0.15.0.0.255", 4)
    sas_time = "00:00:00 00/00/0000"
    if isinstance(sas_val, list) and sas_val:
        formatted_val = _format_for_txt(sas_val[0])
        if "255" not in formatted_val:
            sas_time = formatted_val
    report_lines.append(f"SAS-Billing Date,{sas_time},END\n")

    cal_obis = "0.0.13.0.0.255"
    report_lines.append(f"TOD-Active,|{format_list_for_report(get_attr(cal_obis, 5))},END\n")
    report_lines.append(f"TOD-Passive,|{format_list_for_report(get_attr(cal_obis, 9))},END\n")
    report_lines.append(f"TOD-Season-Active,|{format_list_for_report(get_attr(cal_obis, 3))},END\n")
    report_lines.append(f"TOD-week-Active,|{format_list_for_report(get_attr(cal_obis, 4))},END\n")
    report_lines.append(f"TOD-Season-Passive,|{format_list_for_report(get_attr(cal_obis, 7))},END\n")
    report_lines.append(f"TOD-Week-Passive,|{format_list_for_report(get_attr(cal_obis, 8))},END\n")
    report_lines.append(f"TOD-Activate-Date,{_format_for_txt(get_attr(cal_obis, 10))},END\n")

    profile_map = { "Instant data": "1.0.94.91.0.255", "Billing data": "1.0.98.1.0.255", "Daily load data": "1.0.99.2.0.255", "Block load data": "1.0.99.1.0.255" }
    for key, obis in profile_map.items():
        profile_obj = next((o for o in all_data if o.get("logicalName") == obis), None)
        if profile_obj: _write_profile_section_to_list(report_lines, key, profile_obj, scaler_data_map.get(obis, []), is_event=False)

    event_scaler_obis = "1.0.94.91.7.255"
    event_scaler_profile_obj = next((o for o in all_data if o.get("logicalName") == event_scaler_obis), None)
    if event_scaler_profile_obj: _write_profile_section_to_list(report_lines, "Event scalar", event_scaler_profile_obj, [], is_event=False)

    event_map = { "Voltage event data": "0.0.99.98.0.255", "Current event data": "0.0.99.98.1.255", "Power fail event data": "0.0.99.98.2.255", "Transaction event data": "0.0.99.98.3.255", "Other event data": "0.0.99.98.4.255", "Non-rollover event data": "0.0.99.98.5.255", "Control event data": "0.0.99.98.6.255"}
    for key, obis in event_map.items():
        profile_obj = next((o for o in all_data if o.get("logicalName") == obis), None)
        if profile_obj: _write_profile_section_to_list(report_lines, key, profile_obj, [], is_event=True)

    full_report_content = "".join(report_lines)

    sha256_hash = hashlib.sha256()
    sha256_hash.update(full_report_content.encode('utf-8'))
    checksum = sha256_hash.hexdigest()

    with open(txt_report_filename, 'w', encoding='utf-8') as f:
        f.write(full_report_content)
        f.write(f"Checksum,{checksum},END\n")

#<-- START: MODIFIED SECTION -->
def generate_instant_report(all_data, scaler_data_map, txt_report_filename):
    """
    Generates a simplified .out report containing only the instantaneous profile data.
    """
    report_lines = []
    
    profile_obj = next((o for o in all_data if o.get("logicalName") == "1.0.94.91.0.255"), None)
    
    if profile_obj:
        profile_key = "Instant data"
        obis = profile_obj.get("logicalName")
        _write_profile_section_to_list(report_lines, profile_key, profile_obj, scaler_data_map.get(obis, []), is_event=False)
    
    full_report_content = "".join(report_lines)

    sha256_hash = hashlib.sha256()
    sha256_hash.update(full_report_content.encode('utf-8'))
    checksum = sha256_hash.hexdigest()

    with open(txt_report_filename, 'w', encoding='utf-8') as f:
        f.write(full_report_content)
        f.write(f"Checksum,{checksum},END\n")
#<-- END: MODIFIED SECTION -->