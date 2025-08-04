#!/usr/bin/env python3
import socket
import threading
import time
from datetime import datetime

def handle_client(client_socket, address):
    """Handle incoming client connections"""
    print(f"[{datetime.now()}] New connection from {address}")
    
    try:
        while True:
            # Receive data from client
            data = client_socket.recv(1024)
            if not data:
                break
                
            print(f"[{datetime.now()}] Received {len(data)} bytes from {address}:")
            print(f"Raw data: {data}")
            print(f"Hex data: {data.hex()}")
            print(f"ASCII (if printable): {data.decode('ascii', errors='replace')}")
            print("-" * 50)
            
    except Exception as e:
        print(f"[{datetime.now()}] Error handling client {address}: {e}")
    finally:
        print(f"[{datetime.now()}] Connection from {address} closed")
        client_socket.close()

def start_tcp_monitor(port=4059, host='0.0.0.0'):
    """Start TCP port monitor"""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server_socket.bind((host, port))
        server_socket.listen(5)
        print(f"[{datetime.now()}] TCP Monitor listening on {host}:{port}")
        print("Waiting for connections... (Press Ctrl+C to stop)")
        
        while True:
            client_socket, address = server_socket.accept()
            # Handle each client in a separate thread
            client_thread = threading.Thread(
                target=handle_client, 
                args=(client_socket, address)
            )
            client_thread.daemon = True
            client_thread.start()
            
    except KeyboardInterrupt:
        print(f"\n[{datetime.now()}] Stopping TCP monitor...")
    except Exception as e:
        print(f"[{datetime.now()}] Error: {e}")
    finally:
        server_socket.close()

if __name__ == "__main__":
    import sys
    
    port = 4059
    if len(sys.argv) > 1:
        port = int(sys.argv[1])
        
    print("TCP Port Monitor")
    print("Usage: python tcp_monitor.py [port]")
    print(f"Monitoring port: {port}")
    print()
    
    start_tcp_monitor(port)