import sys
import argparse
import traceback
from gurux_common.GXCommon import GXCommon
from gurux_common.IGXMediaListener import IGXMediaListener
from gurux_common.enums.TraceLevel import TraceLevel
from gurux_serial import GXSerial
from gurux_net import GXNet
from gurux_net.enums import NetworkType  # <-- ADDED MISSING IMPORT
from gurux_dlms.enums import InterfaceType, Security
from gurux_dlms.GXDLMSTranslator import GXDLMSTranslator
from gurux_dlms.GXReplyData import GXReplyData
from gurux_dlms.GXByteBuffer import GXByteBuffer
from GXDLMSSecureClient2 import GXDLMSSecureClient2

# This class implements the listener logic, based on the Gurux example.
class PushListener(IGXMediaListener):
    def __init__(self, client, media):
        self.client = client
        self.media = media
        self.translator = GXDLMSTranslator()
        self.reply = GXByteBuffer()
        self.notify = GXReplyData()

    def run(self):
        """
        Starts the listener service.
        """
        try:
            print(f"Starting push listener on {self.media}...")
            print("Press Ctrl+C to close the application.")
            self.media.addListener(self)
            self.media.open()
            # Wait until the user closes the listener.
            while True:
                pass
        except KeyboardInterrupt:
            print("Listener stopped by user.")
        except Exception as e:
            print(f"An error occurred: {e}")
            traceback.print_exc()
        finally:
            self.media.close()
            self.media.removeListener(self)

    def onError(self, sender, ex):
        print(f"An error occurred in media component: {ex}")

    def onReceived(self, sender, e):
        """
        This method is called by the media component when new data is received.
        """
        if self.media.trace >= TraceLevel.VERBOSE:
            print("Data received: " + GXCommon.toHex(e.data))
        
        self.reply.set(e.data)
        data = GXReplyData()
        try:
            if not self.client.getData(self.reply, data, self.notify):
                if self.notify.complete:
                    if not self.notify.isMoreData():
                        print("\n--- PUSH MESSAGE RECEIVED ---")
                        xml = self.translator.dataToXml(self.notify.data)
                        print(xml)

                        if isinstance(self.notify.value, list):
                            print("--- PARSED PUSH VALUES ---")
                            for item in self.notify.value:
                                self.print_parsed_data(item, 1)

                        print("---------------------------\n")

                        self.notify.clear()
                        self.reply.clear()
        except Exception as ex:
            print(f"Error parsing received data: {ex}")
            traceback.print_exc()
            self.notify.clear()
            self.reply.clear()
            
    def onMediaStateChange(self, sender, e):
        print(f"Media state changed: {e}")

    def onTrace(self, sender, e):
        print(str(e))

    def print_parsed_data(self, value, indent):
        prefix = "  " * indent
        if isinstance(value, list):
            print(prefix + "[")
            for item in value:
                self.print_parsed_data(item, indent + 1)
            print(prefix + "]")
        elif isinstance(value, (bytes, bytearray)):
            print(prefix + GXCommon.toHex(value))
        else:
            print(prefix + str(value))
    
    def onPropertyChanged(self, sender, e):
        """
        This event is raised when a property is changed on a component.
        """
        print(f"A property has changed: {e}")


def main():
    parser = argparse.ArgumentParser(description="DLMS/COSEM Push Listener.",
                                     formatter_class=argparse.RawTextHelpFormatter)
    
    # Media Options
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("-p", "--port", type=int, help="TCP/IP port to listen on.")
    group.add_argument("-S", "--serial", type=str, help="Serial Port to listen on (e.g., COM3).")
    
    # Security Options
    parser.add_argument("-c", "--client", type=int, required=True, help="Client Address (Integer). Example: 64")
    parser.add_argument("-s", "--server", type=int, default=1, help="Server Address (Integer). Default: 1")
    parser.add_argument("-P", "--password", type=str, help="Encryption Key/Password (ASCII string).")
    parser.add_argument("-T", "--client_title", type=str, help="Client (listener's) System Title (ASCII string).")
    parser.add_argument("-ST", "--server_title", type=str, help="Server (meter's) System Title (ASCII string).")
    parser.add_argument("-t", "--trace", choices=['off', 'error', 'warning', 'info', 'verbose'], 
                        default='info', help="Trace level for communication logging.")
    
    args = parser.parse_args()

    media = None
    interface = InterfaceType.WRAPPER
    if args.port:
        media = GXNet(NetworkType.TCP, None, args.port)
        media.server = True
    elif args.serial:
        interface = InterfaceType.HDLC
        media = GXSerial(port=args.serial)

    client = GXDLMSSecureClient2(useLogicalNameReferencing=True)
    client.interfaceType = interface
    client.clientAddress = args.client
    client.serverAddress = args.server

    # Configure security settings if provided
    if args.password and args.client_title and args.server_title:
        print("Configuring for High-Level Security (Encryption Only).")
        client.ciphering.security = Security.ENCRYPTION
        client.ciphering.systemTitle = args.client_title.encode('ascii')
        client.ciphering.serverSystemTitle = args.server_title.encode('ascii')
        client.ciphering.blockCipherKey = args.password.encode('ascii')
        client.ciphering.authenticationKey = None
    else:
        print("Running with no security (LLS).")

    trace_map = {'off': TraceLevel.OFF, 'error': TraceLevel.ERROR, 'warning': TraceLevel.WARNING,
                 'info': TraceLevel.INFO, 'verbose': TraceLevel.VERBOSE}
    media.trace = trace_map[args.trace]

    listener = PushListener(client, media)
    listener.run()

if __name__ == "__main__":
    main()