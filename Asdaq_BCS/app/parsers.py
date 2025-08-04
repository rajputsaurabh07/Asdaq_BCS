# app/parsers.py

import re
import hashlib
from .constants import (NAMEPLATE_OBIS_ORDER, PROGRAMMABLE_OBIS_ORDER, 
                       PROFILE_OBIS_MAP, ADDITIONAL_PARAMS_OBIS_ORDER)

def _normalize_sands_keys(raw_data):
    """
    Normalizes keys from a SANDS-generated file to match the app's internal format.
    This is a helper function for parse_out_file.
    """
    # Detect if it's likely a SANDS file by checking for a unique key.
    if "Instant scalar value" not in raw_data and "Association_LN_logical_name" not in raw_data:
        return raw_data # Not a SANDS file, do nothing.

    # --- Rename scalar keys ---
    for profile in ["Instant", "Billing", "Daily load", "Block load"]:
        sands_val_key = f"{profile} scalar value"
        sands_obis_key = f"{profile} scalar OBIS"
        
        app_val_key = f"{profile} data scalar value"
        app_obis_key = f"{profile} data scalar OBIS"

        if sands_val_key in raw_data:
            raw_data[app_val_key] = raw_data.pop(sands_val_key)
        if sands_obis_key in raw_data:
            raw_data[app_obis_key] = raw_data.pop(sands_obis_key)
            
    # --- Fix TOD data structure ---
    # The SANDS file has an extra comma: "TOD-Active,|,data..." vs app's "TOD-Active,|data..."
    for key in list(raw_data.keys()):
        if key.startswith("TOD-") and isinstance(raw_data[key], list) and raw_data[key]:
            # The value is a list of strings, we check the first one.
            if raw_data[key][0].startswith('|,'):
                # Correct the string by removing the leading comma after the pipe
                corrected_data = [item.replace('|,', '|', 1) for item in raw_data[key]]
                raw_data[key] = corrected_data

    return raw_data


def parse_out_file(filepath):
    """
    Parses the .out file. Returns a tuple: (parsed_data, was_checksum_validated).
    Raises ValueError on checksum mismatch or other parsing errors.
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    if not lines:
        raise ValueError("File is empty.")

    content_lines = lines
    checksum_validated = False
    checksum_line_index = -1
    
    # Check for Checksum or SANDS Authenticator
    for i, line in enumerate(reversed(lines)):
        stripped_line = line.strip()
        if stripped_line.startswith("Checksum,") or stripped_line.startswith("AUTHENTICATOR,"):
            checksum_line_index = len(lines) - 1 - i
            break

    if checksum_line_index != -1:
        checksum_line = lines[checksum_line_index].strip()
        
        if checksum_line.startswith("Checksum,"):
            content_lines = lines[:checksum_line_index]
            try:
                stored_checksum = checksum_line.split(',')[1]
                content_to_hash = "".join(content_lines)
                sha256_hash = hashlib.sha256(content_to_hash.encode('utf-8'))
                calculated_checksum = sha256_hash.hexdigest()

                #<-- START: MODIFIED SECTION (Restore strict validation) -->
                if stored_checksum != calculated_checksum:
                    raise ValueError("Checksum mismatch! File may be corrupt or tampered with.")
                checksum_validated = True
                #<-- END: MODIFIED SECTION -->
            except IndexError:
                raise ValueError("Checksum line is malformed.")
    
    clean_lines = [line.strip() for line in content_lines if line.strip().endswith(",END")]
    
    raw_data = {}
    for line in clean_lines:
        content = line[:-4]
        parts = content.split(',', 1)
        key = parts[0]
        
        if len(parts) > 1:
            values_str = parts[1]
            if values_str.startswith('|'):
                actual_values = values_str[1:].split(',')
                raw_data[key] = [v.strip() for v in actual_values if v.strip()]
            else:
                raw_data[key] = [v.strip() for v in values_str.split(',') if v.strip()]
        else:
            raw_data[key] = []

    # Normalize keys if it's a SANDS file before processing
    raw_data = _normalize_sands_keys(raw_data)

    # ... (rest of the function is unchanged) ...
    # Infer download mode based on the presence of the "Additional Paramaters" key
    download_mode = "DLMS Part-1 (Standard)"
    if "Additional Paramaters" in raw_data:
        download_mode = "DLMS Part-2 (Encrypted)"

    all_objects = []
    
    def hex_to_obis(hex_str):
        if not hex_str or len(hex_str) != 12: return hex_str
        return ".".join(str(int(hex_str[i:i+2], 16)) for i in range(0, 12, 2))

    master_scaler_map = {}
    
    scaler_sections = [
        ("Instant data", "Instant data scalar value", "Instant data scalar OBIS"),
        ("Billing data", "Billing data scalar value", "Billing data scalar OBIS"),
        ("Daily load data", "Daily load data scalar value", "Daily load data scalar OBIS"),
        ("Block load data", "Block load data scalar value", "Block load data scalar OBIS"),
        ("Event scalar", "Event scalar value", "Event scalar OBIS")
    ]
    
    for section_name, value_key, obis_key in scaler_sections:
        scaler_values = raw_data.get(value_key, [])
        scaler_obis_hex = raw_data.get(obis_key, [])
        
        if not scaler_values or not scaler_obis_hex or scaler_values == ['']:
            continue
            
        temp_map = {}
        for i, hex_obis in enumerate(scaler_obis_hex):
            if i < len(scaler_values):
                obis = hex_to_obis(hex_obis)
                parts = scaler_values[i].split('|')
                try:
                    scaler = int(parts[0])
                    unit = parts[1] if len(parts) > 1 else 'NA'
                    
                    if section_name == "Billing data":
                        param_name = PROFILE_OBIS_MAP.get(obis, "")
                        if obis == "1.0.13.0.0.255" and scaler == 0:
                            scaler = -2
                        elif "Cum. Active Energy" in param_name and scaler == -2:
                            scaler = 1
                        elif "Active Power MD" in param_name and scaler == 1:
                            scaler = 0
                        elif "Apparent Power MD" in param_name and scaler == 1:
                            scaler = 0
                            
                    temp_map[obis] = (scaler, unit)
                except (ValueError, IndexError):
                    continue
        
        master_scaler_map[section_name] = temp_map

    static_mappings = {
        "Name plate details": NAMEPLATE_OBIS_ORDER, 
        "Programmable datas": PROGRAMMABLE_OBIS_ORDER,
        "Additional Paramaters": ADDITIONAL_PARAMS_OBIS_ORDER
    }
    
    for key, obis_order_list in static_mappings.items():
        values = raw_data.get(key, [])
        
        if key == "Name plate details":
            # SANDS format has 11+ fields, ours has 8. Detect and re-map.
            if len(values) >= 11:
                # Map SANDS field positions to our expected order
                values = [
                    values[0],  # Logical Device Name
                    values[1],  # Meter Serial Number
                    values[2],  # Manufacturer Name
                    values[3],  # Firmware Version
                    values[4],  # Meter Type
                    values[7],  # Category (skipping fields 5 and 6)
                    values[8],  # Current Rating
                    values[9]   # Meter Year of Manufacture
                ]
        elif key == "Programmable datas":
            # SANDS format has RTC first. Native format has DIP (a number) first.
            if values and ':' in values[0]:
                # It's the SANDS format: [RTC, DIP, PCP]
                # Re-map to our expected order: [DIP, PCP, RTC, Billing Date]
                values = [
                    values[1] if len(values) > 1 else "NA",  # DIP
                    values[2] if len(values) > 2 else "NA",  # PCP
                    values[0],                               # RTC
                    "NA"                                     # Billing Date is not in this line
                ]

        for i, obis in enumerate(obis_order_list):
            if i < len(values):
                all_objects.append({
                    "logicalName": obis, 
                    "objectType": "REGISTER", 
                    "attributes": [{"id": 2, "value": values[i]}]
                })
    
    if "Self Diagnostic" in raw_data and raw_data["Self Diagnostic"]:
        all_objects.append({
            "logicalName": "1.0.96.5.0.255",
            "objectType": "REGISTER", 
            "attributes": [{"id": 2, "value": raw_data["Self Diagnostic"][0]}]
        })
    
    profile_definitions = {
        "Instant data": ("1.0.94.91.0.255", "Instant data"),
        "Billing data": ("1.0.98.1.0.255", "Billing data"),
        "Daily load data": ("1.0.99.2.0.255", "Daily load data"),
        "Block load data": ("1.0.99.1.0.255", "Block load data"),
        "Voltage event data": ("0.0.99.98.0.255", "Event scalar"),
        "Current event data": ("0.0.99.98.1.255", "Event scalar"),
        "Power fail event data": ("0.0.99.98.2.255", "Event scalar"),
        "Transaction event data": ("0.0.99.98.3.255", "Event scalar"),
        "Other event data": ("0.0.99.98.4.255", "Event scalar"),
        "Non-rollover event data": ("0.0.99.98.5.255", "Event scalar"),
        "Control event data": ("0.0.99.98.6.255", "Event scalar")
    }
    
    for key, (obis_code, scaler_section) in profile_definitions.items():
        obis_list_hex = raw_data.get(f"{key} OBIS", [])
        if not obis_list_hex or obis_list_hex == ['']:
            continue
            
        scaler_unit_map = master_scaler_map.get(scaler_section, {})

        capture_objects = []
        for o_hex in obis_list_hex:
            obis = hex_to_obis(o_hex)
            scaler, unit = scaler_unit_map.get(obis, (0, 'NA'))
            capture_objects.append({
                "logicalName": obis, 
                "scaler": scaler, 
                "unit": unit
            })

        values_flat = raw_data.get(f"{key} value", [])
        buffer = []
        num_cols = len(obis_list_hex)
        
        if num_cols > 0 and values_flat and values_flat != ['']:
            for i in range(0, len(values_flat), num_cols):
                buffer.append(values_flat[i:i+num_cols])

        profile_obj = {
            "logicalName": obis_code, 
            "objectType": "PROFILE_GENERIC",
            "attributes": [
                {"id": 2, "value": buffer}, 
                {"id": 3, "value": capture_objects}
            ]
        }
        all_objects.append(profile_obj)

    return all_objects, checksum_validated, raw_data, download_mode