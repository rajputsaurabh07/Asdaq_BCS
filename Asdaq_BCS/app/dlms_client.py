# app/dlms_client.py

import os
import json
from datetime import datetime, timedelta, time
import sys
import re
import hashlib
import time
try:
    import pyzipper
except ImportError:
    pyzipper = None

try:
    from GXDLMSSecureClient2 import GXDLMSSecureClient2
    from GXDLMSReader import GXDLMSReader
    from gurux_dlms.enums import ObjectType, Authentication, Security, DataType, InterfaceType, DateTimeSkips
    from gurux_dlms.objects import (GXDLMSClock, GXDLMSRegister, GXDLMSData, GXDLMSScriptTable,
                                   GXDLMSObject, GXDLMSDisconnectControl, GXDLMSExtendedRegister,
                                   GXDLMSProfileGeneric, GXDLMSActivityCalendar, GXDLMSImageTransfer)
    from gurux_dlms.GXReplyData import GXReplyData
    from gurux_dlms.objects.GXDLMSActionSchedule import GXDLMSActionSchedule
    from gurux_dlms.objects.GXDLMSDayProfile import GXDLMSDayProfile
    from gurux_dlms.objects.GXDLMSDayProfileAction import GXDLMSDayProfileAction
    from gurux_dlms.objects.enums import SecuritySuite
    from gurux_dlms import GXByteBuffer
    from gurux_common.enums import TraceLevel
    from gurux_serial import GXSerial
    from gurux_net import GXNet
    from gurux_net.enums import NetworkType
    from gurux_dlms.GXDateTime import GXDateTime
    from gurux_dlms.GXDLMSException import GXDLMSException
    from gurux_dlms.internal._GXCommon import _GXCommon
    from .constants import (PROFILE_OBIS_MAP, PROFILE_NAME_MAP,
                           NAMEPLATE_OBIS_ORDER, PROGRAMMABLE_OBIS_ORDER)
    from .report_generators import generate_custom_report, generate_instant_report
except ImportError as e:
    print(f"FATAL IMPORT ERROR: {e}. Make sure this script is in the 'Gurux.DLMS.Client.Example.python' folder.")
    sys.exit()

def custom_serializer(o):
    if isinstance(o, (GXDateTime, datetime)):
        if hasattr(o, 'value') and o.value is not None:
            return o.value.isoformat()
        if isinstance(o, datetime):
            return o.isoformat()
        return str(o)
    if isinstance(o, (bytes, bytearray)):
        return o.hex().upper()
    s = str(o)
    if "05:29:00" in s:
        return s.replace("05:29:00", "00:00:00")
    return s

class MeterReader:
    def __init__(self, log_queue, progress_callback=None, download_type='DLMS Part-1 (Standard)',
                 connection_type='Serial', com_port=None, host=None, port=None,
                 serial_interface='HDLC', client_addr=32, server_addr=1, password=None,
                 cancel_event=None, auth_key=None, enc_key=None):
        self.log_queue = log_queue
        self.progress_callback = progress_callback
        self.download_type = download_type
        self.connection_type = connection_type
        self.com_port = com_port
        self.host = host
        self.port = port
        self.serial_interface = serial_interface
        self.client_addr = client_addr
        self.server_addr = server_addr
        self.password = password
        self.auth_key = auth_key
        self.enc_key = enc_key
        self.cancel_event = cancel_event
        self.invocationCounter = None
        self.BASE_TARGET_OBIS_CODES = [
            "0.0.42.0.0.255", "0.0.96.1.0.255", "0.0.96.1.1.255", "1.0.0.2.0.255",
            "0.0.94.91.9.255", "0.0.94.91.11.255", "0.0.94.91.12.255", "0.0.96.1.4.255",
            "1.0.0.8.0.255", "1.0.0.8.4.255", "1.0.0.8.5.255", "0.0.94.91.0.255",
            "0.0.0.1.0.255", "0.0.96.2.0.255", "0.0.0.1.1.255", "1.0.96.5.0.255",
            "1.0.94.91.0.255", "1.0.94.91.3.255", "1.0.99.1.0.255", "1.0.94.91.4.255",
            "1.0.99.2.0.255", "1.0.94.91.5.255", "1.0.98.1.0.255", "1.0.94.91.6.255",
            "1.0.94.91.7.255", "0.0.99.98.1.255", "0.0.99.98.2.255", "0.0.99.98.3.255",
            "0.0.99.98.4.255", "0.0.99.98.5.255", "0.0.99.98.0.255", "0.0.94.91.10.255",
            "0.0.1.0.0.255", "0.0.13.0.0.255", "0.0.15.0.0.255", "0.0.25.9.0.255",
            "0.0.25.7.0.255",
        ]
        self.SCALER_PROFILE_MAP = {
            "1.0.94.91.0.255": "1.0.94.91.3.255", "1.0.99.1.0.255": "1.0.94.91.4.255",
            "1.0.99.2.0.255": "1.0.94.91.5.255", "1.0.98.1.0.255": "1.0.94.91.6.255",
            "events": "1.0.94.91.7.255"
        }

    def log(self, message):
        if self.log_queue:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            self.log_queue.put(f"[{timestamp}] {message}\n")

    def _connect(self):
        client = GXDLMSSecureClient2(useLogicalNameReferencing=True)
        client.clientAddress = self.client_addr
        client.serverAddress = self.server_addr
        client.authentication = Authentication.HIGH
        client.password = self.password.encode('utf-8')

        if self.download_type == 'DLMS Part-2 (Encrypted)':
            self.log("HLS with Encryption: Configuring client for Part-2 configuration task.")
            client.ciphering.security = Security.AUTHENTICATION_ENCRYPTION
            client.ciphering.securitySuite = SecuritySuite.SUITE_0
            client.ciphering.systemTitle = GXByteBuffer.hexToBytes("5245535f50555348")
            auth_key_to_use = self.auth_key or "RES_UnicastAssc0"
            enc_key_to_use = self.enc_key or "RES_UnicastAssc0"
            client.ciphering.authenticationKey = auth_key_to_use.encode('utf-8')
            client.ciphering.blockCipherKey = enc_key_to_use.encode('utf-8')
        else:
            self.log("Standard Configuration: Client configured for DLMS Part-1 (No Encryption).")

        media = None
        if self.connection_type == 'Serial':
            self.log(f"Connecting via Serial Port {self.com_port}")
            media = GXSerial(port=self.com_port)
            client.interfaceType = InterfaceType.HDLC_WITH_MODE_E if self.serial_interface == 'HDLC with Mode E' else InterfaceType.HDLC
        else:
            self.log(f"Connecting via Network {self.host}:{self.port}")
            media = GXNet(NetworkType.TCP, self.host, self.port)
            client.interfaceType = InterfaceType.WRAPPER

        reader = GXDLMSReader(client=client, media=media, trace=TraceLevel.VERBOSE, invocationCounter=self.invocationCounter)

        media.open()
        self.log("Connection opened.")
        reader.initializeConnection()
        self.log("Connection initialized successfully.")
        return reader, media

    def firmware_update(self, filepath, image_identifier):
        reader, media = None, None
        try:
            reader, media = self._connect()
            self.log(f"Reading firmware image file: {os.path.basename(filepath)}")
            with open(filepath, 'rb') as f:
                firmware_data = f.read()
            image_size = len(firmware_data)
            self.log(f"Image size: {image_size} bytes")
            if self.progress_callback: self.progress_callback(5)

            # Create image transfer object and read block size
            image_transfer_obj = GXDLMSImageTransfer("0.0.44.0.0.255")
            self.log("Reading image block size from meter...")
            
            # Read the actual object to get current settings
            reader.read(image_transfer_obj, 2)  # Read image block size attribute
            meter_block_size = image_transfer_obj.imageBlockSize
            
            # Use a smaller block size to account for HDLC frame overhead
            # HDLC frame has ~30-40 bytes overhead, so we need to leave room
            max_payload_size = 200  # Safe size that accounts for DLMS + HDLC overhead
            block_size = min(meter_block_size, max_payload_size)
            
            self.log(f"Meter reported image block size: {meter_block_size} bytes")
            self.log(f"Using adjusted block size: {block_size} bytes (to fit HDLC frame limits)")
            if self.progress_callback: self.progress_callback(10)

            self.log(f"Initiating transfer with identifier: '{image_identifier}'...")
            
            # Create initiation data manually - use literal byte value 2 for STRUCTURE
            data = GXByteBuffer()
            data.setUInt8(2)  # DataType.STRUCTURE = 2 in DLMS standard
            data.setUInt8(2)  # Structure has 2 elements
            _GXCommon.setData(None, data, DataType.OCTET_STRING, image_identifier.encode('utf-8'))
            _GXCommon.setData(None, data, DataType.UINT32, image_size)
            
            # Send initiation
            reply = GXReplyData()
            packets = reader.client.method(image_transfer_obj, 1, data, DataType.ARRAY)
            reader.readDLMSPacket(packets, reply)
            self.log("Image transfer initiated successfully.")
            if self.progress_callback: self.progress_callback(15)

            # Calculate number of blocks with the adjusted block size
            num_blocks = (image_size + block_size - 1) // block_size
            self.log(f"Starting transfer of {num_blocks} blocks...")
            
            # Transfer blocks one by one
            for block_num in range(num_blocks):
                if self.cancel_event and self.cancel_event.is_set():
                    self.log("Firmware update cancelled by user.")
                    return

                start_index = block_num * block_size
                end_index = min(start_index + block_size, image_size)
                chunk = firmware_data[start_index:end_index]
                
                self.log(f"Transferring block {block_num + 1}/{num_blocks} ({len(chunk)} bytes)...")

                try:
                    # Create block transfer data - use literal byte value 2 for STRUCTURE
                    data = GXByteBuffer()
                    data.setUInt8(2)  # DataType.STRUCTURE = 2 in DLMS standard
                    data.setUInt8(2)  # Structure has 2 elements
                    
                    # Set block number
                    _GXCommon.setData(None, data, DataType.UINT32, int(block_num))
                    
                    # Set chunk data
                    _GXCommon.setData(None, data, DataType.OCTET_STRING, chunk)

                    # Send block
                    reply = GXReplyData()
                    packets = reader.client.method(image_transfer_obj, 2, data, DataType.ARRAY)
                    reader.readDLMSPacket(packets, reply)
                    
                    # Only log every 10th block to avoid spam
                    if (block_num + 1) % 10 == 0 or block_num == 0:
                        self.log(f"Block {block_num + 1} transferred successfully")

                except Exception as e:
                    self.log(f"Error in block {block_num}: {e}")
                    # If we get a frame size error, try with an even smaller block size
                    if "byte must be in range" in str(e) and block_size > 100:
                        self.log(f"Frame size too large, retrying with smaller block size...")
                        # Recursively call with a smaller max payload size
                        max_payload_size = 100
                        block_size = min(meter_block_size, max_payload_size)
                        self.log(f"Retrying with block size: {block_size} bytes")
                        # Restart the transfer process
                        return self.firmware_update(filepath, image_identifier)
                    raise

                if self.progress_callback:
                    progress = 15 + (((block_num + 1) / num_blocks) * 70)
                    self.progress_callback(progress)
            
            self.log("All blocks transferred successfully.")
            
            # Check transfer status before verification
            try:
                transfer_status = reader.read(image_transfer_obj, 6)
                self.log(f"Image transfer status: {transfer_status}")
            except Exception as e:
                self.log(f"Could not read transfer status: {e}")
            
            self.log("Verifying image on meter...")
            
            try:
                # Image verify - method 3 with parameter 0
                reply = GXReplyData()
                packets = reader.client.method(image_transfer_obj, 3, 0, DataType.INT8)
                reader.readDLMSPacket(packets, reply)
                self.log("Image verification successful.")
                if self.progress_callback: self.progress_callback(90)
            except Exception as verify_error:
                self.log(f"Image verification failed: {verify_error}")
                self.log("This may be normal - some meters don't support verification or do it automatically.")
                self.log("Proceeding with activation...")
                if self.progress_callback: self.progress_callback(90)

            self.log("Activating new firmware image...")
            
            try:
                # Image activate - method 4 with parameter 0
                reply = GXReplyData()
                packets = reader.client.method(image_transfer_obj, 4, 0, DataType.INT8)
                reader.readDLMSPacket(packets, reply)
                self.log("Firmware activation command sent successfully. Meter may restart.")
                if self.progress_callback: self.progress_callback(100)
            except Exception as activate_error:
                self.log(f"Activation error: {activate_error}")
                # Try alternative activation approach
                try:
                    self.log("Trying alternative activation method...")
                    # Some meters expect no parameter for activation
                    reply = GXReplyData()
                    packets = reader.client.method(image_transfer_obj, 4, None, DataType.NONE)
                    reader.readDLMSPacket(packets, reply)
                    self.log("Alternative activation successful. Meter may restart.")
                    if self.progress_callback: self.progress_callback(100)
                except Exception as alt_error:
                    self.log(f"Alternative activation also failed: {alt_error}")
                    self.log("Firmware transfer completed but activation may need manual intervention.")
                    if self.progress_callback: self.progress_callback(100)
                    raise

        except Exception as e:
            self.log(f"FATAL ERROR during firmware update: {e}")
            raise
        finally:
            if reader:
                try: reader.close()
                except: pass
            if media and media.isOpen():
                try: media.close()
                except: pass
            self.log("Firmware update connection closed.")
                                                            
    def execute_md_reset(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            self.log("Executing MD Reset (method 1 on 0.0.10.0.1.255)...")
            md_reset_script = GXDLMSScriptTable("0.0.10.0.1.255")
            md_reset_script.execute(reader.client, 1)
            self.log("MD Reset procedure executed successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass
    
    def write_rtc(self, new_datetime):
        reader, media = None, None
        try:
            reader, media = self._connect()
            clock = GXDLMSClock("0.0.1.0.0.255")
            clock.time = GXDateTime(new_datetime)
            self.log(f"Executing write for RTC: {new_datetime}...")
            reader.write(clock, 2)
            self.log("RTC write command sent successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def read_clock(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            clock = GXDLMSClock("0.0.1.0.0.255")
            value = reader.read(clock, 2)
            self.log(f"RTC read successfully: {value}")
            return value
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def write_register(self, obis, value):
        reader, media = None, None
        try:
            reader, media = self._connect()
            item_to_write = GXDLMSData(obis)
            item_to_write.setDataType(2, DataType.UINT16)
            item_to_write.value = value
            self.log(f"Executing write for Register {obis} with value {value}...")
            reader.write(item_to_write, 2)
            self.log(f"Register {obis} write command sent successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def read_register(self, obis):
        reader, media = None, None
        try:
            reader, media = self._connect()
            item_to_read = GXDLMSData(obis)
            value = reader.read(item_to_read, 2)
            self.log(f"Register {obis} read successfully: {value}")
            return value
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def remote_disconnect(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            self.log("Sending Remote Disconnect command...")
            item = GXDLMSDisconnectControl("0.0.96.3.10.255")
            pdu = reader.client.method(item, 1, 0, DataType.UINT8)
            reply = GXReplyData()
            reader.readDLMSPacket(pdu, reply)
            self.log("Disconnect command sent and acknowledged successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def remote_reconnect(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            self.log("Sending Remote Reconnect command...")
            item = GXDLMSDisconnectControl("0.0.96.3.10.255")
            pdu = reader.client.method(item, 2, 0, DataType.UINT8)
            reply = GXReplyData()
            reader.readDLMSPacket(pdu, reply)
            self.log("Reconnect command sent and acknowledged successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass
    
    def read_control_state(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            item = GXDLMSDisconnectControl("0.0.96.3.10.255")
            value = reader.read(item, 3)
            state_name = {0: "Disconnected", 1: "Connected", 2: "Ready for Reconnection"}.get(value, "Unknown")
            self.log(f"Read Control State: {value} ({state_name})")
            return value
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def read_control_mode(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            item = GXDLMSDisconnectControl("0.0.96.3.10.255")
            value = reader.read(item, 4)
            self.log(f"Read Control Mode: {value}")
            return value
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def write_control_mode(self, mode):
        reader, media = None, None
        try:
            reader, media = self._connect()
            self.log(f"Writing Control Mode: {mode}...")
            item = GXDLMSDisconnectControl("0.0.96.3.10.255")
            item.controlMode = mode
            reader.write(item, 4)
            self.log("Write Control Mode successful.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def read_billing_date(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            schedule = GXDLMSActionSchedule("0.0.15.0.0.255")
            dates = reader.read(schedule, 4)
            self.log(f"Billing schedule execution dates read: {dates}")
            if isinstance(dates, list) and dates:
                return dates[0]
            return None
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def write_billing_date(self, day):
        reader, media = None, None
        try:
            reader, media = self._connect()
            schedule = GXDLMSActionSchedule("0.0.15.0.0.255")

            self.log(f"Creating recurring schedule for Day={day}, Time=00:00")

            try:
                base_date = datetime.now().replace(day=day, hour=0, minute=0, second=0, microsecond=0)
            except ValueError:
                msg = f"Day {day} is not valid for the current month."
                self.log(f"ERROR: {msg}")
                raise ValueError(msg)
            
            dt = GXDateTime(base_date)
            dt.skip = (DateTimeSkips.YEAR | DateTimeSkips.MONTH | DateTimeSkips.DAY_OF_WEEK)

            schedule.executionTime = [dt]
            self.log("Writing new recurring billing schedule...")
            reader.write(schedule, 4)
            
            self.log("Billing date write command sent successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass
    
    def read_tod_calendar(self):
        reader, media = None, None
        try:
            reader, media = self._connect()
            calendar = GXDLMSActivityCalendar("0.0.13.0.0.255")

            self.log("Reading TOD Activity Calendar (0.0.13.0.0.255)...")
            
            for i in range(2, 11):
                try:
                    self.log(f"Reading attribute {i}...")
                    reader.read(calendar, i)
                except Exception as e:
                    self.log(f"Info: Could not read attribute {i}. It may not be available. Error: {e}")
            
            self.log("Successfully read TOD calendar data from meter.")
            return calendar
            
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def write_tod_calendar(self, calendar_data):
        reader, media = None, None
        try:
            reader, media = self._connect()
            calendar = GXDLMSActivityCalendar("0.0.13.0.0.255")

            calendar.calendarNamePassive = calendar_data["calendar_name"]
            calendar.seasonProfilePassive = calendar_data["season_profiles"]
            calendar.weekProfileTablePassive = calendar_data["week_profiles"]

            day_profiles = []
            for d_data in calendar_data.get("days", []):
                day = GXDLMSDayProfile()
                day.dayId = d_data[0]
                actions = []
                for a_data in d_data[1]:
                    action = GXDLMSDayProfileAction()
                    time_obj = a_data[0]
                    time_bytes = bytearray([time_obj.hour, time_obj.minute, time_obj.second, 0xFF])
                    action.startTime = time_bytes
                    action.scriptLogicalName = a_data[1]
                    action.scriptSelector = a_data[2]
                    actions.append(action)
                day.daySchedules = actions
                day_profiles.append(day)
            calendar.dayProfileTablePassive = day_profiles

            activation_dt = calendar_data["activation_time"]
            if activation_dt < datetime.now():
                raise ValueError("Activation time must be in the future.")
            calendar.time = GXDateTime(activation_dt)

            reader.write(calendar, 6)
            reader.write(calendar, 7)
            reader.write(calendar, 8)
            reader.write(calendar, 9)
            reader.write(calendar, 10)

            self.log("TOD Calendar written successfully.")
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass

    def read_instant_profile_for_multi_meter(self):
        """
        Connects to a meter, reads only the instantaneous profile efficiently, and returns
        the parsed data in a dictionary. Designed for the multi-meter dashboard.
        """
        reader, media = None, None
        try:
            client = GXDLMSSecureClient2(useLogicalNameReferencing=True)
            client.clientAddress = self.client_addr
            client.serverAddress = self.server_addr
            client.authentication = Authentication.LOW
            client.password = self.password.encode('utf-8')
            
            if self.download_type == 'DLMS Part-2 (Encrypted)':
                client.ciphering.security = Security.AUTHENTICATION_ENCRYPTION
                client.ciphering.securitySuite = SecuritySuite.SUITE_0
                client.ciphering.systemTitle = GXByteBuffer.hexToBytes("5245535f50555348")
                auth_key_to_use = self.auth_key or "RES_UnicastAssc0"
                enc_key_to_use = self.enc_key or "RES_UnicastAssc0"
                client.ciphering.authenticationKey = auth_key_to_use.encode('utf-8')
                client.ciphering.blockCipherKey = enc_key_to_use.encode('utf-8')

            media = GXNet(NetworkType.TCP, self.host, self.port)
            client.interfaceType = InterfaceType.WRAPPER
            media.timeout = 15000 # 15 seconds

            reader = GXDLMSReader(client=client, media=media, trace=TraceLevel.OFF, invocationCounter=None)
            media.open()
            reader.initializeConnection()

            instant_profile_obis = "1.0.94.91.0.255"
            scaler_profile_obis = self.SCALER_PROFILE_MAP.get(instant_profile_obis)
            
            scaler_map = {}
            if scaler_profile_obis:
                try:
                    scaler_obj = GXDLMSProfileGeneric(scaler_profile_obis)
                    scaler_buffer = reader.read(scaler_obj, 2)
                    if scaler_buffer and isinstance(scaler_buffer, list) and scaler_buffer:
                        for item in scaler_buffer[0]:
                            if isinstance(item, list) and len(item) == 2:
                                scaler_value, obis_obj = item
                                if hasattr(obis_obj, 'logicalName'):
                                    scaler_map[obis_obj.logicalName] = scaler_value[0] if isinstance(scaler_value, list) else scaler_value
                except Exception:
                    pass

            instant_profile_item = GXDLMSProfileGeneric(instant_profile_obis)
            capture_objects = reader.read(instant_profile_item, 3)
            buffer_data = reader.readRowsByEntry(instant_profile_item, 1, 1)

            if not capture_objects or not buffer_data or not buffer_data[0]:
                raise ValueError("Instantaneous profile is empty or unreadable.")

            data_row = buffer_data[0]
            parsed_data = {}

            # Create a map from OBIS code to its index in the data buffer
            obis_to_index_map = {obj_tuple[0].logicalName: index for index, obj_tuple in enumerate(capture_objects)}
            
            # Define the parameters we want to extract
            target_parameters = {
                "Voltage": "1.0.12.7.0.255",
                "Current": "1.0.11.7.0.255",
                "Active Power": "1.0.1.7.0.255",
                "Cum. Active Energy": "1.0.1.8.0.255",
                "Cum. Apparent Energy": "1.0.9.8.0.255",
                "Power Factor": "1.0.13.7.0.255"
            }

            for name, obis in target_parameters.items():
                if obis in obis_to_index_map:
                    index = obis_to_index_map[obis]
                    raw_value = data_row[index] if index < len(data_row) else ""
                    scaler = scaler_map.get(obis, 0)

                    try:
                        scaled_value = float(raw_value) * (10 ** scaler)
                        
                        if ("Power" in name) and scaler >= 0:
                            final_value = f"{scaled_value / 1000:.2f}"
                        elif ("Energy" in name) and scaler >= 0:
                            final_value = f"{scaled_value / 100:.2f}"
                        elif "Voltage" in name:
                            final_value = f"{scaled_value / 10 :.1f}"
                        elif "Power Factor" in name:
                            final_value = f"{scaled_value:.2f}"
                        elif "Current" in name:
                            final_value = f"{scaled_value:.2f}"
                        else:
                            final_value = f"{scaled_value:.3f}"
                        
                        parsed_data[name] = final_value
                    except (ValueError, TypeError):
                        continue

            return {
                'status': 'success',
                'data': parsed_data,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }

        except Exception as e:
            return {'status': 'error', 'message': type(e).__name__}
        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass
    
    def download_instant_data(self):
        reader, media = None, None
        all_data = []
        try:
            client = GXDLMSSecureClient2(useLogicalNameReferencing=True)
            client.clientAddress = self.client_addr
            client.serverAddress = self.server_addr
            client.password = self.password.encode('utf-8')

            if self.download_type == 'DLMS Part-2 (Encrypted)':
                self.log("LLS with Encryption: Configuring client for instant download.")
                client.authentication = Authentication.LOW
                client.ciphering.security = Security.AUTHENTICATION_ENCRYPTION
                client.ciphering.securitySuite = SecuritySuite.SUITE_0
                client.ciphering.systemTitle = GXByteBuffer.hexToBytes("5245535f50555348")
                auth_key_to_use = self.auth_key or "RES_UnicastAssc0"
                enc_key_to_use = self.enc_key or "RES_UnicastAssc0"
                client.ciphering.authenticationKey = auth_key_to_use.encode('utf-8')
                client.ciphering.blockCipherKey = enc_key_to_use.encode('utf-8')
            else:
                self.log("Standard LLS Download: Client configured for instant download.")
                client.authentication = Authentication.LOW

            if self.connection_type == 'Serial':
                media = GXSerial(port=self.com_port)
                client.interfaceType = InterfaceType.HDLC_WITH_MODE_E if self.serial_interface == 'HDLC with Mode E' else InterfaceType.HDLC
            else:
                media = GXNet(NetworkType.TCP, self.host, self.port)
                client.interfaceType = InterfaceType.WRAPPER

            reader = GXDLMSReader(client=client, media=media, trace=TraceLevel.VERBOSE, invocationCounter=None)
            media.open()
            self.log("Connection opened.")
            reader.initializeConnection()
            self.log("Connection successful for instant download.")

            if self.progress_callback: self.progress_callback(10)

            try:
                sn_object = GXDLMSData("0.0.96.1.0.255")
                raw_serial = reader.read(sn_object, 2)
                if isinstance(raw_serial, (bytes, bytearray)):
                    meter_serial = raw_serial.decode('utf-8', 'ignore').strip()
                else:
                    meter_serial = str(raw_serial).strip()
                self.log(f"Meter serial number found: {meter_serial}")
            except Exception as e:
                meter_serial = "UNKNOWN_METER"
                self.log(f"Could not read meter serial number. Reason: {e}")
            if self.progress_callback: self.progress_callback(20)

            instant_profile_obis = "1.0.94.91.0.255"
            scaler_profile_obis = self.SCALER_PROFILE_MAP.get(instant_profile_obis)
            scaler_data_map = {}
            if scaler_profile_obis:
                try:
                    self.log(f"Reading scaler profile: {scaler_profile_obis}")
                    scaler_obj = GXDLMSProfileGeneric(scaler_profile_obis)
                    reader.read(scaler_obj, 3)
                    scaler_buffer = reader.read(scaler_obj, 2)
                    if scaler_buffer and isinstance(scaler_buffer, list) and scaler_buffer:
                        if scaler_buffer[0] is not None:
                            scaler_list = [pair[0] for pair in scaler_buffer[0] if isinstance(pair, list)]
                            scaler_data_map[instant_profile_obis] = scaler_list
                    self.log("Scaler data read successfully.")
                except Exception as e:
                    self.log(f"Warning: Could not read scaler profile {scaler_profile_obis}. Error: {e}")
            if self.progress_callback: self.progress_callback(50)

            self.log(f"Reading instantaneous profile: {instant_profile_obis}")
            instant_profile_item = GXDLMSProfileGeneric(instant_profile_obis)
            obj_data = self.read_required_attributes(reader, instant_profile_item)
            if obj_data:
                all_data.append(obj_data)
            self.log("Instantaneous profile read successfully.")
            if self.progress_callback: self.progress_callback(80)

            if not (self.cancel_event and self.cancel_event.is_set()) and all_data:
                data_dir = "data"
                os.makedirs(data_dir, exist_ok=True)
                out_timestamp = datetime.now().strftime("%d%m%Y_%H%M%S")
                out_filename = os.path.join(data_dir, f"{meter_serial}_{out_timestamp}_INSTANT.out")
                
                self.log("Generating instant data report...")
                generate_instant_report(all_data, scaler_data_map, out_filename)
                self.log(f"Successfully saved instant data report to {out_filename}")
            elif not all_data:
                 self.log("ERROR: No data was read from the instantaneous profile.")

            if self.progress_callback: self.progress_callback(100)

        finally:
            if reader:
                try: reader.close()
                except Exception: pass
            if media and media.isOpen():
                try: media.close()
                except Exception: pass
            self.log("Instant download connection closed.")

    def download_and_save(self):
        reader, media = None, None
        all_data = []
        start_time = time.monotonic()
        try:
            client = GXDLMSSecureClient2(useLogicalNameReferencing=True)
            client.clientAddress = self.client_addr
            client.serverAddress = self.server_addr
            client.password = self.password.encode('utf-8')
            
            target_obis_list = self.BASE_TARGET_OBIS_CODES.copy()

            if self.download_type == 'DLMS Part-2 (Encrypted)':
                self.log("LLS with Encryption: Configuring client for Part-2 download.")
                client.authentication = Authentication.LOW
                client.ciphering.security = Security.AUTHENTICATION_ENCRYPTION
                client.ciphering.securitySuite = SecuritySuite.SUITE_0
                client.ciphering.systemTitle = GXByteBuffer.hexToBytes("5245535f50555348")
                auth_key_to_use = self.auth_key or "RES_UnicastAssc0"
                enc_key_to_use = self.enc_key or "RES_UnicastAssc0"
                client.ciphering.authenticationKey = auth_key_to_use.encode('utf-8')
                client.ciphering.blockCipherKey = enc_key_to_use.encode('utf-8')
                
                extra_obis_codes = [
                    "0.0.94.91.18.255", "0.0.94.91.26.255", "0.0.94.96.19.255",
                    "0.0.94.96.20.255", "0.0.94.96.21.255", "0.0.94.96.22.255",
                    "0.0.94.96.23.255", "0.0.94.96.24.255", "0.0.94.96.25.255",
                    "0.0.128.128.6.255", "0.0.128.128.7.255", "0.0.128.128.8.255",
                    "0.0.19.128.0.255", "0.0.99.98.6.255"
                ]
                target_obis_list.extend(extra_obis_codes)
            else:
                self.log("Standard LLS Download: Client configured for Part-1 download.")
                client.authentication = Authentication.LOW

            if self.connection_type == 'Serial':
                self.log(f"Using Serial Port {self.com_port} with interface {self.serial_interface}")
                client.interfaceType = InterfaceType.HDLC_WITH_MODE_E if self.serial_interface == 'HDLC with Mode E' else InterfaceType.HDLC
                media = GXSerial(port=self.com_port)
            else:
                self.log(f"Using Network {self.host}:{self.port}")
                media = GXNet(NetworkType.TCP, self.host, self.port)
                client.interfaceType = InterfaceType.WRAPPER

            reader = GXDLMSReader(client=client, media=media, trace=TraceLevel.VERBOSE, invocationCounter=None)
            media.open()
            self.log("Connection opened.")
            self.log("Initializing connection...")
            reader.initializeConnection()
            self.log("Connection successful.")

            if self.progress_callback: self.progress_callback(5)
            self.log("Downloading full object list from meter...")
            reader.getAssociationView()
            if self.progress_callback: self.progress_callback(10)

            scaler_data_map = {}
            for prof, scaler_prof in self.SCALER_PROFILE_MAP.items():
                try:
                    scaler_obj = next((o for o in client.objects if o.logicalName == scaler_prof), None)
                    if not scaler_obj: continue
                    reader.read(scaler_obj, 3)
                    scaler_buffer = reader.read(scaler_obj, 2)
                    if scaler_buffer and isinstance(scaler_buffer, list) and len(scaler_buffer) > 0:
                        if scaler_buffer[0] is not None:
                            scaler_list = [pair[0] for pair in scaler_buffer[0] if isinstance(pair, list)]
                            key = prof if prof != "events" else scaler_prof
                            scaler_data_map[key] = scaler_list
                except Exception: pass
            try:
                sn_object = next((o for o in client.objects if o.logicalName == "0.0.96.1.0.255"))
                meter_serial = str(reader.read(sn_object, 2)).strip()
                self.log(f"Meter serial number found: {meter_serial}")
            except Exception as e:
                meter_serial = "UNKNOWN_METER"; self.log(f"Could not read meter serial number. Reason: {e}")
            
            data_dir = "data"; os.makedirs(data_dir, exist_ok=True)
            out_timestamp = datetime.now().strftime("%d%m%Y_%H%M%S")
            out_filename = os.path.join(data_dir, f"{meter_serial}_{out_timestamp}.out")
            object_map = {o.logicalName: o for o in client.objects}
            
            objects_to_read = [object_map[obis] for obis in target_obis_list if obis in object_map]

            download_group_map = {
                "1.0.94.91.0.255": "Instantaneous Profile", "1.0.99.1.0.255": "Block Load Profile",
                "1.0.99.2.0.255": "Daily Load Profile", "1.0.98.1.0.255": "Billing Profile",
                "0.0.99.98.0.255": "Event Logs", "0.0.99.98.1.255": "Event Logs", "0.0.99.98.2.255": "Event Logs",
                "0.0.99.98.3.255": "Event Logs", "0.0.99.98.4.255": "Event Logs", "0.0.99.98.5.255": "Event Logs",
                "0.0.13.0.0.255": "TOD Settings", "0.0.99.98.6.255": "Event Logs",
            }
            for obis in NAMEPLATE_OBIS_ORDER: download_group_map[obis] = "Name Plate Details"
            for obis in PROGRAMMABLE_OBIS_ORDER: download_group_map[obis] = "Programmable Settings"

            last_logged_group = ""
            for i, item in enumerate(objects_to_read):
                if self.cancel_event and self.cancel_event.is_set():
                    self.log("Download cancelled by user.")
                    break
                
                group_name = download_group_map.get(item.logicalName)

                if group_name and group_name != last_logged_group:
                    if group_name == "Event Logs" and self.connection_type == 'Network':
                        self.log("Network connection: Re-establishing session before reading large event logs to prevent timeout...")
                        if reader: reader.close()
                        if media and media.isOpen(): media.close()
                        media.open()
                        reader.initializeConnection()
                        self.log("Connection re-established successfully.")

                    if last_logged_group:
                        current_time = time.monotonic(); elapsed_seconds = current_time - start_time; minutes, seconds = divmod(elapsed_seconds, 60)
                        self.log(f" -> {last_logged_group}: OK (Elapsed: {int(minutes)}m {int(seconds)}s)")

                    self.log(f"Downloading {group_name}...")
                    last_logged_group = group_name
                
                try:
                    obj_data = self.read_required_attributes(reader, item)
                    if obj_data:
                        all_data.append(obj_data)
                except Exception as e:
                    self.log(f"WARNING: Could not read object {item.logicalName}. Skipping. Reason: {e}")

                if self.progress_callback: self.progress_callback(10 + ((i + 1) / len(objects_to_read) * 90))

            if last_logged_group and not (self.cancel_event and self.cancel_event.is_set()):
                current_time = time.monotonic(); elapsed_seconds = current_time - start_time; minutes, seconds = divmod(elapsed_seconds, 60)
                self.log(f" -> {last_logged_group}: OK (Elapsed: {int(minutes)}m {int(seconds)}s)")
            
            if not (self.cancel_event and self.cancel_event.is_set()):
                self.log("Data read complete.")
                generate_custom_report(all_data, scaler_data_map, out_filename, self.download_type)
                self.log(f"Successfully saved consolidated text report to {out_filename}")

                if pyzipper is None:
                    self.log("ERROR: `pyzipper` library not found. Cannot create encrypted archive.")
                else:
                    try:
                        secure_dir = os.path.join("data", "Secure Data"); os.makedirs(secure_dir, exist_ok=True)
                        out_basename = os.path.basename(out_filename); zip_basename = os.path.splitext(out_basename)[0] + '.zip'
                        zip_filepath = os.path.join(secure_dir, zip_basename); pwd_bytes = "asdaq".encode('utf-8')
                        with pyzipper.AESZipFile(zip_filepath, 'w', compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zf:
                            zf.setpassword(pwd_bytes); zf.write(out_filename, arcname=out_basename)
                    except Exception as e: self.log(f"ERROR: Could not create encrypted archive: {e}")
            
        finally:
            if reader or media: self.log("Closing connection...")
            if reader:
                try: reader.close()
                except Exception as e: self.log(f"Info: Error during DLMS reader closure: {e}")
            if media and media.isOpen():
                try: media.close(); self.log("Connection closed successfully.")
                except Exception as e: self.log(f"Info: Error during media (COM port/socket) closure: {e}")

    def read_required_attributes(self, reader, item):
        object_type_enum = ObjectType(int(item.objectType))
        obj_data = {"logicalName": item.logicalName, "objectType": object_type_enum.name, "attributes": []}
        try:
            if item.logicalName == "0.0.15.0.0.255":
                val = reader.read(item, 4)
                obj_data["attributes"].append({"id": 4, "value": self.format_raw_value(val)})
            elif item.logicalName == "0.0.25.9.0.255":
                val = reader.read(item, 3)
                obj_data["attributes"].append({"id": 3, "value": self.format_raw_value(val)})
            elif item.logicalName == "0.0.25.7.0.255":
                val = reader.read(item, 4)
                obj_data["attributes"].append({"id": 4, "value": self.format_raw_value(val)})
            elif item.logicalName == "0.0.13.0.0.255":
                for attr_id in [3, 4, 5, 7, 8, 9, 10]:
                    try:
                        val = reader.read(item, attr_id)
                        obj_data["attributes"].append({"id": attr_id, "value": self.format_raw_value(val)})
                    except GXDLMSException:
                        self.log(f"Info: Could not read TOD attribute {attr_id} for {item.logicalName}.")
            elif object_type_enum == ObjectType.PROFILE_GENERIC:
                entries_in_use = reader.read(item, 7)
                obj_data["attributes"].append({"id": 7, "value": entries_in_use})
                
                for attr_id in [1, 3, 4, 5, 6, 8]:
                    try:
                        val = reader.read(item, attr_id)
                        obj_data["attributes"].append({"id": attr_id, "value": self.format_raw_value(val)})
                    except (GXDLMSException, ValueError, TypeError):
                        pass
                
                if entries_in_use > 0:
                    buffer = reader.readRowsByEntry(item, 1, int(entries_in_use))
                    obj_data["attributes"].append({"id": 2, "value": self.format_raw_value(buffer)})
                else:
                    obj_data["attributes"].append({"id": 2, "value": "EMPTY"})

            elif object_type_enum in [ObjectType.REGISTER, ObjectType.EXTENDED_REGISTER]:
                value = reader.read(item, 2)
                scaler = reader.read(item, 3)
                obj_data["attributes"].append({"id": 2, "value": {"value": value, "scaler": scaler}})
            elif object_type_enum in [ObjectType.DATA, ObjectType.CLOCK]:
                value = reader.read(item, 2)
                obj_data["attributes"].append({"id": 2, "value": self.format_raw_value(value)})
            else:
                try:
                    value = reader.read(item, 2)
                    obj_data["attributes"].append({"id": 2, "value": self.format_raw_value(value)})
                except GXDLMSException:
                    self.log(f"Info: Could not read default attribute 2 for {item.logicalName}.")
            return obj_data
        except Exception as e:
            self.log(f"Failed to read required attributes for {item.logicalName}. Error: {e}")
            return None

    def format_raw_value(self, value):
        if isinstance(value, GXDateTime): return value
        if isinstance(value, (bytes, bytearray)):
            try: return value.decode('utf-8', errors='ignore').strip('\x00').strip()
            except UnicodeDecodeError: return value.hex().upper()
        if isinstance(value, list):
            if value and isinstance(value[0], tuple) and len(value[0]) > 0 and isinstance(value[0][0], GXDLMSObject):
                items = []
                for obj, attr in value:
                    try:
                        obj_type_name = obj.objectType.name if hasattr(obj.objectType, 'name') else ObjectType(int(obj.objectType)).name
                    except (ValueError, TypeError): obj_type_name = str(obj.objectType)
                    items.append(f"{obj_type_name}: {obj.logicalName}, attr:{attr}")
                return items
            return [self.format_raw_value(v) for v in value]
        if hasattr(value, 'value'): return value.value
        return value