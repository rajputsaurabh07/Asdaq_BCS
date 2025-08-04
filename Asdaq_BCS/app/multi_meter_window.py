# app/multi_meter_window.py

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import queue
from datetime import datetime
import time

from .dlms_client import MeterReader

class MultiMeterWindow(tk.Toplevel):
    """
    A new window for monitoring multiple meters' instantaneous data.
    """
    def __init__(self, parent, main_app):
        super().__init__(parent)
        self.main_app = main_app
        self.title("Multi-Meter Instantaneous Dashboard")
        
        # Center the window relative to the parent
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        win_width = 1200
        win_height = 600
        x = parent_x + (parent.winfo_width() // 2) - (win_width // 2)
        y = parent_y + (parent.winfo_height() // 2) - (win_height // 2)
        self.geometry(f'{win_width}x{win_height}+{x}+{y}')
        self.minsize(800, 400)
        self.state('zoomed')

        self.configure(bg="#2E2E2E")
        self.transient(parent)
        self.grab_set()
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.timer_job = None
        self.is_running = False
        self.data_queue = queue.Queue()

        self.setup_ui()
        self.after(100, self.process_queue)

    def setup_ui(self):
        main_frame = tk.Frame(self, bg="#2E2E2E", padx=15, pady=15)
        main_frame.pack(fill="both", expand=True)
        main_frame.grid_columnconfigure(1, weight=1)
        main_frame.grid_rowconfigure(1, weight=1)

        # --- Controls Frame ---
        controls_frame = ttk.LabelFrame(main_frame, text=" Controls & Meter List ")
        controls_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        controls_frame.grid_columnconfigure(1, weight=1)

        # Meter List
        ttk.Label(controls_frame, text="Meter IPs (one per line):").grid(row=0, column=0, padx=5, pady=5, sticky="nw")
        self.meter_list_text = scrolledtext.ScrolledText(controls_frame, height=5, width=40, wrap=tk.WORD)
        self.meter_list_text.grid(row=0, column=1, rowspan=2, padx=5, pady=5, sticky="ew")
        default_ips = "2401:4900:9852:513a::2\n2401:4900:9852:5139::2\n"
        self.meter_list_text.insert(tk.END, default_ips)

        # Timer
        ttk.Label(controls_frame, text="Refresh Interval (s):").grid(row=0, column=2, padx=5, pady=5, sticky="e")
        self.interval_var = tk.StringVar(value="60")
        self.interval_entry = ttk.Entry(controls_frame, textvariable=self.interval_var, width=10)
        self.interval_entry.grid(row=0, column=3, padx=5, pady=5, sticky="w")
        
        # Buttons
        button_container = tk.Frame(controls_frame, bg="#2E2E2E")
        button_container.grid(row=1, column=2, columnspan=2, sticky="sew")
        
        self.refresh_now_button = ttk.Button(button_container, text="Refresh Now", command=self.start_refresh)
        self.refresh_now_button.pack(side="left", fill="x", expand=True, padx=2)
        
        self.start_timer_button = ttk.Button(button_container, text="Start Timer", command=self.start_timer)
        self.start_timer_button.pack(side="left", fill="x", expand=True, padx=2)

        self.stop_timer_button = ttk.Button(button_container, text="Stop Timer", command=self.stop_timer, state="disabled")
        self.stop_timer_button.pack(side="left", fill="x", expand=True, padx=2)

        # --- Table Frame ---
        table_frame = ttk.LabelFrame(main_frame, text=" Meter Data ")
        table_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        #<-- START: MODIFIED SECTION -->
        cols = ('Meter IP', 'Status', 'Timestamp', 'Volt(V)', 'Curr(A)', 'Power(kW)', 'Energy(kWh)', 'Energy(kVAh)', 'PF')
        self.data_tree = ttk.Treeview(table_frame, columns=cols, show="headings")
        for col in cols:
            self.data_tree.heading(col, text=col, anchor="w")
            width = 150 if col == 'Meter IP' else 120 if col == 'Status' else 140 if col == 'Timestamp' else 120
            self.data_tree.column(col, width=width, anchor="w")
        #<-- END: MODIFIED SECTION -->
        
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.data_tree.yview)
        self.data_tree.configure(yscrollcommand=vsb.set)
        
        self.data_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        # --- Status Bar ---
        self.status_label = ttk.Label(main_frame, text="Status: Idle", anchor="w")
        self.status_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5,0))

    def get_meter_list(self):
        """Retrieves and validates the list of meter IPs from the text widget."""
        raw_text = self.meter_list_text.get("1.0", tk.END)
        meter_ips = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if not meter_ips:
            messagebox.showerror("Input Error", "Meter list is empty.", parent=self)
            return []
        if len(meter_ips) > 50:
            messagebox.showwarning("Input Warning", "Monitoring is limited to 50 meters. Only the first 50 will be used.", parent=self)
            return meter_ips[:50]
        return meter_ips

    def start_refresh(self, from_timer=False):
        """Initiates the data fetching process for all meters in the list."""
        if self.is_running:
            if not from_timer:
                messagebox.showinfo("In Progress", "A refresh cycle is already in progress.", parent=self)
            return

        meter_ips = self.get_meter_list()
        if not meter_ips:
            return

        self.is_running = True
        self.update_status("Status: Refreshing...")
        self.refresh_now_button.config(state="disabled")
        
        # Clear previous data and populate with new meters
        self.data_tree.delete(*self.data_tree.get_children())
        for ip in meter_ips:
            self.data_tree.insert("", "end", iid=ip, values=(ip, "Connecting...", "", "", "", "", "", "", ""))

        # Start fetching data in worker threads
        for ip in meter_ips:
            thread = threading.Thread(target=self.fetch_meter_data, args=(ip,), daemon=True)
            thread.start()

    def fetch_meter_data(self, host):
        """Worker thread function to fetch data for a single meter."""
        try:
            # Use connection settings from the main app window
            main_app = self.main_app
            connection_params = {'host': host, 'port': int(main_app.port_entry.get())}
            
            download_type = main_app.download_type_combo.get()
            auth_key = main_app.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
            enc_key = main_app.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None

            reader = MeterReader(
                connection_type='Network',
                client_addr=32,
                server_addr=1,
                password=main_app.password_entry.get(),
                log_queue=None, # Don't log to main window's log
                download_type=download_type,
                auth_key=auth_key,
                enc_key=enc_key,
                **connection_params
            )
            result = reader.read_instant_profile_for_multi_meter()
            result['meter_ip'] = host
            self.data_queue.put(result)

        except Exception as e:
            self.data_queue.put({'status': 'error', 'meter_ip': host, 'message': str(e)})

    def process_queue(self):
        """Processes results from the data queue to update the UI."""
        try:
            while not self.data_queue.empty():
                result = self.data_queue.get_nowait()
                meter_ip = result['meter_ip']

                if result['status'] == 'success':
                    data = result['data']
                    #<-- START: MODIFIED SECTION -->
                    values = (
                        meter_ip,
                        "Success",
                        result.get('timestamp', ''),
                        data.get('Voltage', 'N/A'),
                        data.get('Current', 'N/A'),
                        data.get('Active Power', 'N/A'),
                        data.get('Cum. Active Energy', 'N/A'),
                        data.get('Cum. Apparent Energy', 'N/A'),
                        data.get('Power Factor', 'N/A')
                    )
                    #<-- END: MODIFIED SECTION -->
                    self.data_tree.item(meter_ip, values=values)
                else:
                    values = (meter_ip, f"Error: {result['message']}", "", "", "", "", "", "", "")
                    self.data_tree.item(meter_ip, values=values)
                    self.data_tree.tag_configure('error', foreground='red')
                    self.data_tree.item(meter_ip, tags=('error',))

            # Check if all meters have reported back
            if self.is_running:
                all_iids = self.data_tree.get_children()
                finished_count = 0
                for iid in all_iids:
                    status = self.data_tree.item(iid, 'values')[1]
                    if status != "Connecting...":
                        finished_count += 1
                
                if finished_count == len(all_iids):
                    self.is_running = False
                    self.update_status(f"Status: Idle. Last refresh at {datetime.now().strftime('%H:%M:%S')}")
                    self.refresh_now_button.config(state="normal")

        finally:
            self.after(200, self.process_queue)
            
    def start_timer(self):
        try:
            interval_sec = int(self.interval_var.get())
            if interval_sec < 5:
                messagebox.showerror("Input Error", "Interval must be at least 5 seconds.", parent=self)
                return
        except ValueError:
            messagebox.showerror("Input Error", "Please enter a valid number for the interval.", parent=self)
            return

        self.start_timer_button.config(state="disabled")
        self.stop_timer_button.config(state="normal")
        self.interval_entry.config(state="disabled")
        self.update_status(f"Status: Timer running. Refreshing every {interval_sec} seconds.")
        
        def timer_loop():
            self.start_refresh(from_timer=True)
            self.timer_job = self.after(interval_sec * 1000, timer_loop)

        timer_loop()

    def stop_timer(self):
        if self.timer_job:
            self.after_cancel(self.timer_job)
            self.timer_job = None
        
        self.start_timer_button.config(state="normal")
        self.stop_timer_button.config(state="disabled")
        self.interval_entry.config(state="normal")
        self.update_status("Status: Timer stopped.")

    def update_status(self, message):
        self.status_label.config(text=message)

    def on_closing(self):
        self.stop_timer()
        self.grab_release()
        self.destroy()
