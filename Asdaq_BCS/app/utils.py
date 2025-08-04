# app/utils.py

from datetime import datetime

def get_unit_from_name(param_name):
    """Derives a unit from a parameter name."""
    name = param_name.lower()
    if "active energy" in name: return "KWh"
    if "apparent energy" in name: return "KVAh"
    if "active power md" in name: return "KW"
    if "apparent power md" in name: return "KVA"
    if "active power" in name: return "KW"
    if "apparent power" in name: return "KVA"
    if "voltage" in name: return "V"
    if "current" in name: return "A"
    if "power factor" in name: return "PF"
    if "frequency" in name: return "Hz"
    if "duration" in name: return "min"
    return ""

def parse_meter_status(raw_value):
    """
    Parses the raw meter status value and returns a dictionary with the status of each component.
    """
    statuses = {}
    try:
        val = int(raw_value)
        # Bit 0: RTC status (0=OK, 1=Not OK)
        statuses["RTC Status"] = "OK" if (val & 1) == 0 else "Not OK"
        # Bit 1: NVM status (0=OK, 1=Not OK)
        statuses["NVM Status"] = "OK" if (val & 2) == 0 else "Not OK"
        # Bit 2: Battery status (0=OK, 1=Not OK)
        statuses["Battery Status"] = "OK" if (val & 4) == 0 else "Not OK"
    except (ValueError, TypeError):
        # Return empty dict if value is not a valid number
        return {}
    return statuses

def format_billing_schedule(dt_obj):
    """
    Formats a datetime object into a descriptive billing schedule string.
    Example: "1st of every month at 00:00hrs"
    """
    if not isinstance(dt_obj, datetime):
        return ""
    
    day = dt_obj.day
    if 4 <= day <= 20 or 24 <= day <= 30:
        suffix = "th"
    else:
        suffix = ["st", "nd", "rd"][day % 10 - 1]
    
    day_str = f"{day}{suffix}"
    time_str = dt_obj.strftime("%H:%Mhrs")
    
    return f"{day_str} of every month at {time_str}"

def convert_obis_to_hex(obis_string):
    """Converts a standard OBIS code string to its hex representation."""
    if not isinstance(obis_string, str) or obis_string.count('.') != 5:
        return obis_string
    return "".join(f"{int(p):02X}" for p in obis_string.split('.'))

def hex_to_obis(hex_str):
    """Converts a hex representation of an OBIS code back to its string format."""
    if not isinstance(hex_str, str) or len(hex_str) != 12:
        return hex_str
    try:
        return ".".join(str(int(hex_str[i:i+2], 16)) for i in range(0, 12, 2))
    except (ValueError, TypeError):
        return hex_str

def parse_season_profile(profile_str):
    """
    Parses a season profile string. Now handles both comma-separated and space-separated formats.
    """
    if not profile_str or not isinstance(profile_str, str):
        return {"name": "N/A", "datetime_str": "N/A", "week_name": "N/A"}

    # NEW: Logic to handle comma-separated "sands" format
    if ',' in profile_str:
        parts = [p.strip() for p in profile_str.split(',')]
        if len(parts) == 3:
            name, datetime_full_str, week_name = parts
            datetime_display = datetime_full_str
            try:
                # Try to format the date nicely if it's a valid format
                dt = datetime.strptime(datetime_full_str, '%d/%m/%Y %H:%M:%S')
                datetime_display = f"{dt.strftime('%d-%b')} {dt.strftime('%H:%M:%S')}"
            except ValueError:
                # Otherwise, just show the raw string (e.g., "00/00/0000 00:00:00")
                pass
            return {"name": name, "datetime_str": datetime_display, "week_name": week_name}

    # ORIGINAL: Fallback to original logic for space-separated "our" format
    parts = profile_str.strip().split()
    if len(parts) >= 4:
        name = parts[0]
        date_str = parts[1]
        time_str = parts[2]
        week_name = " ".join(parts[3:])
        try:
            dt = datetime.strptime(date_str, '%m/%d')
            datetime_display = f"{dt.strftime('%d-%b')} {time_str}"
        except ValueError:
            datetime_display = f"N/A {time_str}"
        return {"name": name, "datetime_str": datetime_display, "week_name": week_name}
    elif len(parts) == 3:
        time_str = parts[1]
        datetime_display = f"00-00 {time_str}"
        return {"name": parts[0], "datetime_str": datetime_display, "week_name": parts[2]}
    else:
        return {"name": profile_str, "datetime_str": "N/A", "week_name": "N/A"}


def parse_week_profile(profile_str):
    """
    Parses a week profile string. Now handles both comma-separated and space-separated formats.
    """
    if not profile_str or not isinstance(profile_str, str):
        return {"name": "N/A", "days": ["N/A"] * 7}

    # NEW: Logic to handle comma-separated "sands" format
    if ',' in profile_str:
        parts = [p.strip() for p in profile_str.strip().split(',')]
        if len(parts) == 8: # Name + 7 days
            return {"name": parts[0], "days": parts[1:8]}

    # ORIGINAL: Fallback for space-separated "our" format
    parts = profile_str.strip().split()
    if len(parts) >= 8:
        return {"name": parts[0], "days": parts[1:8]}
    
    return {"name": profile_str, "days": ["N/A"] * 7}
    
def parse_tod_day_profile(profile_string):
    """
    Parses a TOD day profile string. Now handles both comma-separated and space-separated formats.
    """
    if not profile_string or not isinstance(profile_string, str):
        return []

    # NEW: Logic for comma-separated "sands" format ('1,22:00:00 00000A0064FF 1,06:00:00...')
    if ',' in profile_string:
        parts = [p.strip() for p in profile_string.split(',')]
        if len(parts) < 2:
            return []
        day_id = parts[0]
        actions_parts = parts[1:]
        actions = []
        for action_str in actions_parts:
            # Each action is like '22:00:00 00000A0064FF 1'
            action_components = action_str.split()
            if len(action_components) == 3:
                start_time = action_components[0]
                hex_obis = action_components[1]
                script_id = action_components[2]
                actions.append({
                    "day_id": day_id,
                    "start_time": start_time,
                    "obis": hex_to_obis(hex_obis), # Convert hex back to OBIS string
                    "script_id": script_id
                })
        return actions

    # ORIGINAL: Fallback for space-separated "our" format ('1 22:00:00 0.0.10.0.100.255:1 ...')
    parts = profile_string.strip().split()
    if len(parts) < 3:
        return []

    day_id = parts[0]
    schedule_parts = parts[1:]
    
    actions = []
    for i in range(0, len(schedule_parts), 2):
        if i + 1 < len(schedule_parts):
            start_time = schedule_parts[i]
            script_selector = schedule_parts[i+1]
            
            try:
                logical_name, script_id = script_selector.rsplit(':', 1)
                actions.append({
                    "day_id": day_id,
                    "start_time": start_time,
                    "obis": logical_name,
                    "script_id": script_id
                })
            except ValueError:
                continue
                
    return actions