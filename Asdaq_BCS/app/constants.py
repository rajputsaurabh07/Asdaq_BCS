# app/constants.py

import re

#<-- START: MODIFIED SECTION -->
ADDITIONAL_PARAMS_OBIS_ORDER = [
    "0.0.94.91.18.255",
    "0.0.94.91.26.255",
    "0.0.94.96.19.255",
    "0.0.94.96.20.255",
    "0.0.94.96.21.255",
    "0.0.94.96.22.255",
    "0.0.94.96.23.255",
    "0.0.94.96.24.255",
    "0.0.94.96.25.255",
    "0.0.128.128.6.255",
    "0.0.128.128.7.255",
    "0.0.128.128.8.255",
    "0.0.19.128.0.255"
]

CUSTOM_ADDITIONAL_PARAMS = [
    "Server IP Address",
    "Meter IP Address"
]
#<-- END: MODIFIED SECTION -->

NAMEPLATE_OBIS_ORDER = [
    "0.0.42.0.0.255", 
    "0.0.96.1.0.255", 
    "0.0.96.1.1.255", 
    "1.0.0.2.0.255",
    "0.0.94.91.9.255", 
    "0.0.94.91.11.255", 
    "0.0.94.91.12.255", 
    "0.0.96.1.4.255"
]

PROGRAMMABLE_OBIS_ORDER = [
    "1.0.0.8.0.255", 
    "1.0.0.8.4.255",
    "0.0.1.0.0.255",
    "0.0.15.0.0.255"
]


EVENT_ID_MAP = {
    # Voltage Related (Table 32)
    1: "R-Phase VT link missing (Missing potential) - Occurrence",
    2: "R-Phase VT link missing (Missing potential) - Restoration",
    3: "Y-Phase VT link missing (Missing potential) - Occurrence",
    4: "Y-Phase VT link missing (Missing potential) - Restoration",
    5: "B-Phase VT link missing (Missing potential) - Occurrence",
    6: "B-Phase VT link missing (Missing potential) - Restoration",
    7: "Over voltage in any phase - Occurrence",
    8: "Over voltage in any phase - Restoration",
    9: "Low Voltage in any Phase - Occurrence",
    10: "Low voltage in any phase - Restoration",
    11: "Voltage unbalance - Occurrence",
    12: "Voltage unbalance - Restoration",
    # Current Related (Table 33)
    51: "R Phase CT reverse - Occurrence",
    52: "R Phase CT reverse - Restoration",
    53: "Y Phase CT reverse - Occurrence",
    54: "Y Phase CT reverse - Restoration",
    55: "B Phase CT reverse - Occurrence",
    56: "B Phase CT reverse - Restoration",
    57: "R Phase CT open - Occurrence",
    58: "R Phase CT open - Restoration",
    59: "Y Phase CT open - Occurrence",
    60: "Y Phase CT open - Restoration",
    61: "B Phase CT open - Occurrence",
    62: "B Phase CT open - Restoration",
    63: "Current unbalance - Occurrence",
    64: "Current unbalance - Restoration",
    65: "CT bypass - Occurrence",
    66: "CT bypass - Restoration",
    67: "Over current in any phase - Occurrence",
    68: "Over current in any phase - Restoration",
    69: "Earth fault - Occurrence",
    70: "Earth fault - Restoration",
    # Power Related (Table 34)
    101: "Power failure - Occurrence",
    102: "Power failure - Restoration",
    # Transaction Related (Table 35)
    151: "Real Time Clock - Date and Time",
    152: "Demand Integration Period",
    153: "Profile Capture Period",
    154: "Single-action Schedule for Billing Dates",
    155: "Activity Calendar for Time Zones",
    157: "New firmware activated",
    158: "Load limit (kW) set",
    159: "Enabled - load limit function",
    160: "Disabled - load limit function",
    161: "LLS secret (MR) change",
    162: "HLS key (US) change",
    163: "HLS key (FW) change",
    164: "Global key change",
    165: "ESWF change",
    166: "MD reset",
    # Other Events (Table 36)
    201: "Abnormal External Magnetic Influence - Occurrence",
    202: "Abnormal External Magnetic Influence - Restoration",
    203: "Neutral disturbance - Occurrence",
    204: "Neutral disturbance - Restoration",
    205: "LowPF - Occurrence",
    206: "LowPF - Restoration",
    207: "Neutral Missing - Occurrence",
    208: "Neutral Missing - Restoration",
    209: "Plug in Communication module removal - Occurrence",
    210: "Plug in Communication module removal - Restoration",
    211: "Configuration change to post-paid mode",
    212: "Configuration change to pre-paid mode",
    213: "Configuration change to “Forwarded” only mode",
    214: "Configuration change to “Import and Export” mode",
    215: "Overload - occurrence",
    216: "Overload - restoration",
    #Smart Meter Last Gasp and First Breath
    85: "Last gasp - Occurrence",
    86: "Last breath - Restoration",
    # Non-rollover Events (Table 37)
    251: "Meter cover opening - Occurrence",
    # Control Events (Table 38)
    301: "Meter load disconnected",
    302: "Meter load connected",
}

PROFILE_OBIS_MAP = {
    # Name Plate
    "0.0.96.1.0.255": "Meter Serial Number", "0.0.96.1.1.255": "Manufacturer Name",
    "1.0.0.2.0.255": "Firmware Version", "0.0.94.91.9.255": "Meter Type",
    "0.0.94.91.11.255": "Category", "0.0.94.91.12.255": "Current Rating",
    "0.0.96.1.4.255": "Meter Year of Manufacture",
    "0.0.42.0.0.255": "Logical Device Name",
    
    # Instantaneous & Event Profile
    "0.0.1.0.0.255": "Date and Time", "1.0.12.7.0.255": "Voltage",
    "1.0.11.7.0.255": "Current", "1.0.31.7.0.255": "Current - IR",
    "1.0.32.7.0.255": "Voltage - VR", "1.0.52.7.0.255": "Voltage - VY", "1.0.72.7.0.255": "Voltage - VB",
    "1.0.51.7.0.255": "Current - IY", "1.0.71.7.0.255": "Current - IB",
    "1.0.91.7.0.255": "L0 current", "1.0.13.7.0.255": "Power Factor",
    "1.0.14.7.0.255": "Frequency", "1.0.9.7.0.255": "Apparent Power",
    "1.0.1.7.0.255": "Active Power", "1.0.94.91.14.255": "Current",
    "1.0.2.8.0.255": "Cum. Active Energy(Exp)","1.0.10.8.0.255": "Cum. Apparent Energy(Exp)",

    
    # Billing & Cumulative Registers
    "0.0.0.1.2.255": "Billing Date",
    "1.0.1.8.0.255": "Cum. Active Energy", "1.0.1.8.1.255": "Cum. Active Energy (T1)", "1.0.1.8.2.255": "Cum. Active Energy (T2)", "1.0.1.8.3.255": "Cum. Active Energy (T3)", "1.0.1.8.4.255": "Cum. Active Energy (T4)","1.0.1.8.5.255": "Cum. Active Energy (T5)","1.0.1.8.6.255": "Cum. Active Energy (T6)","1.0.1.8.7.255": "Cum. Active Energy (T7)","1.0.1.8.8.255": "Cum. Active Energy (T8)",
    "1.0.9.8.0.255": "Cum. Apparent Energy", "1.0.9.8.1.255": "Cum. Apparent Energy (T1)", "1.0.9.8.2.255": "Cum. Apparent Energy (T2)","1.0.9.8.3.255": "Cum. Apparent Energy (T3)","1.0.9.8.4.255": "Cum. Apparent Energy (T4)","1.0.9.8.5.255": "Cum. Apparent Energy (T5)","1.0.9.8.6.255": "Cum. Apparent Energy (T6)","1.0.9.8.7.255": "Cum. Apparent Energy (T7)","1.0.9.8.8.255": "Cum. Apparent Energy (T8)",
    "1.0.1.6.0.255": "Active Power MD", "1.0.1.6.1.255": "Active Power MD (T1)", "1.0.1.6.2.255": "Active Power MD (T2)","1.0.1.6.3.255": "Active Power MD (T3)","1.0.1.6.4.255": "Active Power MD (T4)","1.0.1.6.5.255": "Active Power MD (T5)","1.0.1.6.6.255": "Active Power MD (T6)","1.0.1.6.7.255": "Active Power MD (T7)","1.0.1.6.8.255": "Active Power MD (T8)",
    "1.0.9.6.0.255": "Apparent Power MD", "1.0.9.6.1.255": "Apparent Power MD (T1)", "1.0.9.6.2.255": "Apparent Power MD (T2)","1.0.9.6.3.255": "Apparent Power MD (T3)","1.0.9.6.4.255": "Apparent Power MD (T4)","1.0.9.6.5.255": "Apparent Power MD (T5)","1.0.9.6.6.255": "Apparent Power MD (T6)","1.0.9.6.7.255": "Apparent Power MD (T7)","1.0.9.6.8.255": "Apparent Power MD (T8)",
    "0.0.94.91.13.255": "Power On Duration", "1.0.13.0.0.255": "Avg Power Factor","0.0.94.91.127.255": "PowerOn Minutes","0.0.94.91.251.255": "TC",

    # Other
    "1.0.96.5.0.255"  : "Meter Status",
    "0.0.94.91.14.255": "Cumulative Power ON Duration", "0.0.94.91.0.255": "Cumulative Tamper Count",
    "0.0.0.1.0.255"   : "Billing Period Counter", "0.0.96.2.0.255": "Configuration Program Changes",
    "0.0.96.3.10.255" : "Load Limit Function Status","0.0.17.0.0.255":"Load Limit Value", 
    "0.0.96.2.0.255"  : "Cum. Programming Count",
    
    # Load Profile
    "1.0.1.29.0.255": "Block KWh(Imp)", "1.0.9.29.0.255": "Block KVah(Imp)",  
    "1.0.2.29.0.255": "Block KWh(Exp)", "1.0.10.29.0.255":"Block KVah(Exp)",
    "1.0.11.27.0.255": "Avg. Current","1.0.12.27.0.255": "Avg. Voltage",
 
    # Programmable
    "1.0.0.8.0.255": "Demand Integration Period", "1.0.0.8.4.255": "Profile Capture Period",
    "0.0.15.0.0.255": "Billing Date", 
    "0.0.25.9.0.255": "Instant Push Setup",
    "0.0.25.7.0.255": "IPv6 Setup",

    # Additional Parameters
    "0.0.94.91.18.255": "Event Status Word 1 (ESW-1)",
    "0.0.94.91.26.255": "Event Status Word Filter (ESWF)",
    "0.0.94.96.19.255": "Metering Mode",
    "0.0.94.96.20.255": "Payment Mode",
    "0.0.94.96.21.255": "Last Token Recharge Amount",
    "0.0.94.96.22.255": "Last Token Recharge Time",
    "0.0.94.96.23.255": "Total Amount At Last Recharge",
    "0.0.94.96.24.255": "Current Balance Amount",
    "0.0.94.96.25.255": "Current Balance Time",
    "0.0.128.128.6.255": "Recharge Key",
    "0.0.128.128.7.255": "Tariff Index",
    "0.0.128.128.8.255": "Token Carrier",
    "0.0.19.128.0.255": "Special Day Table",

    # Event Name & Virtual OBIS for Meter Status
    "0.0.96.11.0.255": "Event Code", "0.0.96.11.1.255": "Event Code", "0.0.96.11.2.255": "Event Code",
    "0.0.96.11.3.255": "Event Code", "0.0.96.11.4.255": "Event Code", "0.0.96.11.5.255": "Event Code", "0.0.96.11.6.255": "Event Code",
    "VIRTUAL_RTC": "RTC Status", "VIRTUAL_NVM": "NVM Status", "VIRTUAL_BATTERY": "Battery Status"
}

# Mapping of profile OBIS codes to their standard names
PROFILE_NAME_MAP = {
    "1.0.94.91.0.255": "Instantaneous Profile", "1.0.99.1.0.255": "Block Load Profile",
    "1.0.99.2.0.255": "Daily Load Profile", "1.0.98.1.0.255": "Billing Profile"
}

# List of profiles that should use the simple 2-column (key-value) view
SIMPLE_VIEW_PROFILES = ["1.0.94.91.0.255"]

# List of profiles to exclude from the listbox
EXCLUDED_PROFILES = {"1.0.94.91.2.255", "1.0.94.91.3.255", "1.0.94.91.4.255", "1.0.94.91.5.255", "1.0.94.91.6.255", "1.0.94.91.7.255", "0.0.94.91.10.255"}

# Static OBIS codes for Nameplate and Programmable sections
STATIC_OBIS_MAP = {
    "nameplate": {"0.0.42.0.0.255", "0.0.96.1.0.255", "0.0.96.1.1.255", "1.0.0.2.0.255", "0.0.94.91.9.255", "0.0.94.91.11.255", "0.0.94.91.12.255", "0.0.96.1.4.255"},
    "programmable": {"1.0.0.8.0.255", "1.0.0.8.4.255", "0.0.1.0.0.255", "0.0.15.0.0.255"}
}

# Regex to identify event log objects
EVENT_LOG_REGEX = re.compile(r"0\.0\.99\.98\.\d+\.255")