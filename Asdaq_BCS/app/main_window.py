# app/main_window.py

import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox, simpledialog
import threading
import queue
import os
import shutil
from datetime import datetime
import time
import sys
import subprocess
import xml.etree.ElementTree as ET
try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None
from .dlms_client import MeterReader
from gurux_dlms.GXDLMSException import GXDLMSException
from .report_viewer import ReportViewer
from gurux_common.TimeoutException import TimeoutException
from gurux_dlms.GXDateTime import GXDateTime
from .config_window import ConfigWindow
from gurux_dlms.enums import Authentication
from .multi_meter_window import MultiMeterWindow


try:
    import serial.tools.list_ports
except ImportError:
    serial = None

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class UCTestWindow(tk.Toplevel):
    """
    A new window for the UC Test functionality.
    """
    def __init__(self, parent, main_app):
        super().__init__(parent)
        self.main_app = main_app
        self.title("UC Test - Disconnect Control")
        
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        win_width = 400
        win_height = 220
        x = parent_x + (parent.winfo_width() // 2) - (win_width // 2)
        y = parent_y + (parent.winfo_height() // 2) - (win_height // 2)
        self.geometry(f'{win_width}x{win_height}+{x}+{y}')
        self.resizable(False, False)

        self.configure(bg="#2E2E2E")
        self.transient(parent)
        self.grab_set()
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.stop_test_flag = False

        main_frame = tk.Frame(self, bg="#2E2E2E", padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)
        main_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(main_frame, text="Number of Operations:").grid(row=0, column=0, sticky="w", pady=5)
        self.ops_var = tk.StringVar(value="1")
        self.ops_entry = ttk.Entry(main_frame, textvariable=self.ops_var, width=10)
        self.ops_entry.grid(row=0, column=1, sticky="w", pady=5)
        
        ttk.Label(main_frame, text="OFF Time (seconds):").grid(row=1, column=0, sticky="w", pady=5)
        self.off_time_var = tk.StringVar(value="20")
        self.off_time_entry = ttk.Entry(main_frame, textvariable=self.off_time_var, width=10)
        self.off_time_entry.grid(row=1, column=1, sticky="w", pady=5)
        
        ttk.Label(main_frame, text="ON Time (seconds):").grid(row=2, column=0, sticky="w", pady=5)
        self.on_time_var = tk.StringVar(value="20")
        self.on_time_entry = ttk.Entry(main_frame, textvariable=self.on_time_var, width=10)
        self.on_time_entry.grid(row=2, column=1, sticky="w", pady=5)
        
        button_frame = tk.Frame(main_frame, bg="#2E2E2E")
        button_frame.grid(row=3, column=0, columnspan=2, pady=10, sticky="ew")
        button_frame.grid_columnconfigure(0, weight=1)
        button_frame.grid_columnconfigure(1, weight=1)
        
        self.start_button = ttk.Button(button_frame, text="Start Test", command=self.start_test)
        self.start_button.grid(row=0, column=0, ipady=5, sticky="ew", padx=(0,5))
        
        self.cancel_button = ttk.Button(button_frame, text="Cancel", command=self.cancel_test, state="disabled")
        self.cancel_button.grid(row=0, column=1, ipady=5, sticky="ew", padx=(5,0))
        
        self.status_label = ttk.Label(main_frame, text="Status: Idle", anchor="center")
        self.status_label.grid(row=4, column=0, columnspan=2, sticky="ew")

    def on_closing(self):
        if self.start_button['state'] == "disabled":
            self.cancel_test()
        else:
            self.destroy()

    def cancel_test(self):
        self.stop_test_flag = True
        self.cancel_button.config(state="disabled")
        self.update_status("Status: Cancelling...")

    def update_status(self, message):
        if self.winfo_exists():
            self.status_label.config(text=message)

    def start_test(self):
        try:
            ops = int(self.ops_var.get())
            on_time = int(self.on_time_var.get())
            off_time = int(self.off_time_var.get())
            if ops <= 0 or on_time < 0 or off_time < 0:
                raise ValueError("Values must be positive integers.")
        except ValueError as e:
            messagebox.showerror("Invalid Input", f"Please enter valid integer values. {e}", parent=self)
            return

        self.stop_test_flag = False
        self.start_button.config(state="disabled")
        self.cancel_button.config(state="normal")
        self.main_app.start_disconnect_test_thread(self, ops, on_time, off_time)

    def on_operation_complete(self, final_message):
        if self.winfo_exists():
            self.update_status(final_message)
            self.start_button.config(state="normal")
            self.cancel_button.config(state="disabled")
        if self.stop_test_flag:
            self.destroy()


class MainApp:
    def __init__(self, window):
        self.window = window
        self.window.title("ASDAQ BCS - DLMS Meter Reader")
        self.window.state('zoomed')
        self.window.configure(bg="#2E2E2E")

        try:
            app_icon = self.load_icon("logo", (32, 32))
            if app_icon:
                self.window.iconphoto(True, app_icon)
        except Exception as e:
            print(f"Warning: Could not set main window icon. {e}")

        self.window.grid_columnconfigure(0, weight=1)
        self.window.grid_rowconfigure(1, weight=1)

        self.log_queue = queue.Queue()
        self.cancel_download_event = threading.Event()
        self.setup_styles()
        self.setup_ui()
        self.populate_com_ports()
        self.toggle_connection_fields()
        self._populate_recent_reports()
        self.window.after(100, self.process_log_queue)

    def load_icon(self, icon_name, size=(32, 32)):
        if not Image or not ImageTk:
            return None
        try:
            possible_paths = [
                f"icons/{icon_name}.png",
                f"assets/icons/{icon_name}.png",
                f"resources/{icon_name}.png",
                f"{icon_name}.png"
            ]
            for path in possible_paths:
                resolved_path = resource_path(path)
                if os.path.exists(resolved_path):
                    image = Image.open(resolved_path)
                    image = image.resize(size, Image.Resampling.LANCZOS)
                    return ImageTk.PhotoImage(image)
            return None
        except Exception as e:
            print(f"Warning: Could not load icon '{icon_name}': {e}")
            return None

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', background="#2E2E2E", foreground="white", fieldbackground="#3C3C3C", borderwidth=0, lightcolor="#2E2E2E", darkcolor="#2E2E2E")
        style.configure('Header.TLabel', background="#2E2E2E", foreground="white", font=('Segoe UI', 16, 'bold'))
        style.configure('TButton', background="#007ACC", foreground="white", padding=6, font=('Segoe UI', 10))
        style.map('TButton', background=[('active', '#005f9e'), ('disabled', '#555555')])
        style.configure('TRadiobutton', background="#2E2E2E", foreground="white")
        style.map('TRadiobutton', background=[('active', '#3C3C3C')])
        style.configure('TEntry', borderwidth=1, relief="solid")
        style.configure('TCombobox', fieldbackground="#3C3C3C", background="#3C3C3C", foreground="white")
        style.map('TCombobox',
            fieldbackground=[('readonly', '#3C3C3C')],
            background=[('readonly', '#3C3C3C')],
            selectbackground=[('readonly', '#3C3C3C')],
            selectforeground=[('readonly', 'white')]
        )
        style.configure('Treeview', rowheight=25, fieldbackground="#3C3C3C", background="#3C3C3C", foreground="white")
        style.configure('Treeview.Heading', background="#007ACC", foreground="white", font=('Arial', 10, 'bold'))
        style.map('Treeview.Heading', background=[('active', '#005f9e')])
        style.configure('TNotebook', background="#2E2E2E", borderwidth=0)
        style.configure('TNotebook.Tab', background="#3C3C3C", foreground="white", padding=[10, 5], borderwidth=0, font=('Segoe UI', 10))
        style.map('TNotebook.Tab', background=[('selected', '#007ACC')])
        style.configure('TProgressbar', background='#007ACC', troughcolor='#3C3C3C', borderwidth=0)
        style.configure('TLabelframe', background="#2E2E2E", bordercolor="#555555")
        style.configure('TLabelframe.Label', background="#2E2E2E", foreground="white", font=('Segoe UI', 9, 'italic'))

    def setup_ui(self):
        header_frame = tk.Frame(self.window, bg="#2E2E2E", pady=10)
        header_frame.grid(row=0, column=0, sticky="ew")

        header_title = ttk.Label(header_frame, text="ASDAQ BCS - DLMS Meter Reader", style="Header.TLabel")
        header_title.pack(side="left", padx=10)

        main_content_frame = tk.Frame(self.window, bg="#2E2E2E")
        main_content_frame.grid(row=1, column=0, sticky="nsew")
        main_content_frame.grid_columnconfigure(1, weight=1)
        main_content_frame.grid_rowconfigure(0, weight=1)

        # Set fixed width for control panel and remove all padding
        control_panel = tk.Frame(main_content_frame, bg="#2E2E2E", width=320)
        control_panel.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        control_panel.grid_propagate(False)  # Prevent frame from shrinking
        self._setup_control_panel(control_panel)

        right_panel = tk.Frame(main_content_frame, bg="#2E2E2E")
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(10,10), pady=10)
        right_panel.grid_rowconfigure(0, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        
        self.right_notebook = ttk.Notebook(right_panel)
        self.right_notebook.grid(row=0, column=0, sticky="nsew")

        self._create_dashboard_tab()
        self._create_log_tab()

    def _setup_control_panel(self, parent):
        # Set parent padding to 0 to eliminate extra space
        parent.configure(padx=0, pady=10)
        
        # Create a canvas and scrollbar for the control panel
        canvas = tk.Canvas(parent, bg="#2E2E2E", highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg="#2E2E2E")

        # Configure scrolling
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        # Create window in canvas
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        # Bind canvas width to scrollable frame width
        def configure_canvas_width(event):
            canvas.itemconfig(canvas_window, width=event.width)
        canvas.bind('<Configure>', configure_canvas_width)

        # Mouse wheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        
        def bind_mousewheel(widget):
            widget.bind("<MouseWheel>", _on_mousewheel)
            for child in widget.winfo_children():
                bind_mousewheel(child)
        
        bind_mousewheel(scrollable_frame)
        canvas.bind("<MouseWheel>", _on_mousewheel)

        # Configure the grid layout for the parent frame
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        # Place the canvas and scrollbar using the grid manager
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        # Now setup all the original content in scrollable_frame instead of parent
        scrollable_frame.grid_rowconfigure(6, weight=1) 

        conn_frame = ttk.LabelFrame(scrollable_frame, text=" Connection Settings ")
        conn_frame.grid(row=0, column=0, sticky="ew", pady=(0, 15), padx=5)
        conn_frame.grid_columnconfigure(1, weight=1)

        self.connection_mode = tk.StringVar(value="Serial")
        conn_type_frame = tk.Frame(conn_frame, bg="#2E2E2E")
        ttk.Radiobutton(conn_type_frame, text="Serial", variable=self.connection_mode, value="Serial", command=self.toggle_connection_fields).pack(side="left", padx=5)
        ttk.Radiobutton(conn_type_frame, text="TCP/IP", variable=self.connection_mode, value="Network", command=self.toggle_connection_fields).pack(side="left", padx=5)
        conn_type_frame.grid(row=0, column=0, columnspan=3, sticky="w", pady=5)

        self.com_port_label = ttk.Label(conn_frame, text="COM Port:")
        self.com_port_label.grid(row=1, column=0, sticky="w", padx=5, pady=5)
        self.com_port_combo = ttk.Combobox(conn_frame, width=15, state="readonly")
        self.com_port_combo.grid(row=1, column=1, sticky="ew", padx=5, pady=5)

        conn_frame.grid_columnconfigure(2, weight=0)
        try:
            self.refresh_icon = self.load_icon("refresh", (16, 16))
            if self.refresh_icon:
                self.refresh_button = ttk.Button(conn_frame, image=self.refresh_icon, command=self.populate_com_ports)
            else:
                self.refresh_button = ttk.Button(conn_frame, text="🔄", command=self.populate_com_ports, width=3)
            self.refresh_button.grid(row=1, column=2, sticky="w", padx=(0, 5))
        except Exception as e:
            self.log(f"Could not load refresh icon: {e}\n")
            self.refresh_button = ttk.Button(conn_frame, text="🔄", command=self.populate_com_ports, width=3)
            self.refresh_button.grid(row=1, column=2, sticky="w", padx=(0, 5))

        self.host_label = ttk.Label(conn_frame, text="Host:")
        self.host_label.grid(row=2, column=0, sticky="w", padx=5, pady=5)
        self.host_entry = ttk.Entry(conn_frame)
        self.host_entry.insert(0, "2401:4900:9852:5138:0::2")
        self.host_entry.grid(row=2, column=1, columnspan=2, sticky="ew", padx=5, pady=5)

        self.port_label = ttk.Label(conn_frame, text="Port:")
        self.port_label.grid(row=3, column=0, sticky="w", padx=5, pady=5)
        self.port_entry = ttk.Entry(conn_frame, width=8)
        self.port_entry.insert(0, "4059")
        self.port_entry.grid(row=3, column=1, columnspan=2, sticky="w", padx=5, pady=5)

        dl_frame = ttk.LabelFrame(scrollable_frame, text=" Download Options ")
        dl_frame.grid(row=1, column=0, sticky="ew", pady=(0, 15), padx=5)
        dl_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(dl_frame, text="Download Type:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        self.download_type_combo = ttk.Combobox(dl_frame, values=['DLMS Part-1 (Standard)', 'DLMS Part-2 (Encrypted)'], state="readonly")
        self.download_type_combo.current(1)
        self.download_type_combo.grid(row=0, column=1, sticky="ew", padx=5, pady=5)
        self.download_type_combo.bind("<<ComboboxSelected>>", self.toggle_uc_test_button)

        ttk.Label(dl_frame, text="Password:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        self.password_entry = ttk.Entry(dl_frame, show='*')
        self.password_entry.insert(0, "ABCDEFGH")
        self.password_entry.grid(row=1, column=1, sticky="ew", padx=5, pady=5)

        self.auth_key_label = ttk.Label(dl_frame, text="Auth Key:")
        self.auth_key_label.grid(row=2, column=0, sticky="w", padx=5, pady=5)
        self.auth_key_var = tk.StringVar(value="RES_UnicastAssc0")
        self.auth_key_entry = ttk.Entry(dl_frame, textvariable=self.auth_key_var)
        self.auth_key_entry.grid(row=2, column=1, sticky="ew", padx=5, pady=5)
        
        self.enc_key_label = ttk.Label(dl_frame, text="Enc Key:")
        self.enc_key_label.grid(row=3, column=0, sticky="w", padx=5, pady=5)
        self.enc_key_var = tk.StringVar(value="RES_UnicastAssc0")
        self.enc_key_entry = ttk.Entry(dl_frame, textvariable=self.enc_key_var)
        self.enc_key_entry.grid(row=3, column=1, sticky="ew", padx=5, pady=5)

        # Download Group
        download_lf = ttk.LabelFrame(scrollable_frame, text=" Download ")
        download_lf.grid(row=2, column=0, sticky="ew", pady=(0, 5), padx=5)
        download_lf.columnconfigure(0, weight=1)
        download_lf.columnconfigure(1, weight=1)

        self.download_button = ttk.Button(download_lf, text="Start Full Download", command=self.start_download_thread)
        self.download_button.grid(row=0, column=0, sticky="ew", padx=(5, 2), pady=5, ipady=3)
        
        self.download_instant_button = ttk.Button(download_lf, text="Download Instant Data", command=self.start_instant_download_thread)
        self.download_instant_button.grid(row=0, column=1, sticky="ew", padx=(2, 5), pady=5, ipady=3)

        # Standalone Cancel Button
        self.cancel_button = ttk.Button(scrollable_frame, text="Cancel Download", command=self.cancel_download, state="disabled")
        self.cancel_button.grid(row=3, column=0, sticky="ew", ipady=5, pady=(0, 10), padx=5)

        # Report Group
        report_lf = ttk.LabelFrame(scrollable_frame, text=" Reports")
        report_lf.grid(row=4, column=0, sticky="ew", pady=(0, 10), padx=5)
        report_lf.columnconfigure(0, weight=1)
        
        view_out_button = ttk.Button(report_lf, text="View All Reports (.out)", command=self.open_out_viewer)
        view_out_button.pack(fill="x", ipady=3, pady=(5, 2), padx=5)
        
        read_file_button = ttk.Button(report_lf, text="Read .out File", command=self.read_single_report_file)
        read_file_button.pack(fill="x", ipady=3, pady=(2, 5), padx=5)

        # Tools Group
        tools_lf = ttk.LabelFrame(scrollable_frame, text=" Tools ")
        tools_lf.grid(row=5, column=0, sticky="ew", pady=(0, 10), padx=5)
        tools_lf.columnconfigure(0, weight=1)

        self.config_button = ttk.Button(tools_lf, text="Configuration", command=self.open_config_window)
        self.config_button.pack(fill="x", ipady=3, pady=(5, 2), padx=5)
        
        self.uc_test_button = ttk.Button(tools_lf, text="UC Test", command=self.open_uc_test_window)
        self.uc_test_button.pack(fill="x", ipady=3, pady=(2, 5), padx=5)

        self.sands_button = ttk.Button(tools_lf, text="Read CMRI Data", command=self.launch_sands_tool)
        self.sands_button.pack(fill="x", ipady=3, pady=(2, 5), padx=5)
        
        self.multi_meter_button = ttk.Button(tools_lf, text="Multi-Meter Dashboard", command=self.open_multi_meter_window)
        self.multi_meter_button.pack(fill="x", ipady=3, pady=(2, 5), padx=5)
        
        self.firmware_update_button = ttk.Button(tools_lf, text="Firmware Update", command=self.start_firmware_update)
        self.firmware_update_button.pack(fill="x", ipady=3, pady=(2, 5), padx=5)

        self.toggle_uc_test_button()

        # Store references for later use
        self.control_canvas = canvas
        self.control_scrollbar = scrollbar
        self.control_scrollable_frame = scrollable_frame

    def _create_dashboard_tab(self):
        self.dashboard_tab = ttk.Frame(self.right_notebook, padding=10)
        self.right_notebook.add(self.dashboard_tab, text="Dashboard")

        self.dashboard_tab.grid_rowconfigure(1, weight=1)
        self.dashboard_tab.grid_columnconfigure(0, weight=1)

        ttk.Label(self.dashboard_tab, text="Welcome to the ASDAQ BCS Meter Reader.", font=("Segoe UI", 12)).grid(row=0, column=0, sticky="w", pady=(0, 15))

        reports_frame = ttk.LabelFrame(self.dashboard_tab, text=" Recent Reports ")
        reports_frame.grid(row=1, column=0, sticky="nsew")
        reports_frame.grid_rowconfigure(0, weight=1)
        reports_frame.grid_columnconfigure(0, weight=1)

        cols = ("Meter Serial", "Timestamp", "Filename")
        self.recent_reports_tree = ttk.Treeview(reports_frame, columns=cols, show="headings")

        self.recent_reports_tree.column("#0", width=0, stretch=tk.NO)

        for col in cols:
            self.recent_reports_tree.heading(col, text=col, anchor="w")
            
        self.recent_reports_tree.column("Meter Serial", width=150, anchor="w")
        self.recent_reports_tree.column("Timestamp", width=200, anchor="w")
        self.recent_reports_tree.column("Filename", width=300, anchor="w")

        vsb = ttk.Scrollbar(reports_frame, orient="vertical", command=self.recent_reports_tree.yview)
        self.recent_reports_tree.configure(yscrollcommand=vsb.set)

        self.recent_reports_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

    def _create_log_tab(self):
        self.log_tab = ttk.Frame(self.right_notebook, padding=(10, 5, 10, 10))
        self.right_notebook.add(self.log_tab, text="Live Log")

        self.log_tab.grid_rowconfigure(1, weight=1)
        self.log_tab.grid_columnconfigure(0, weight=1)

        progress_frame = tk.Frame(self.log_tab, bg="#2E2E2E")
        progress_frame.grid(row=0, column=0, sticky="ew", pady=(0,5))
        
        self.progress_bar = ttk.Progressbar(progress_frame, orient='horizontal', mode='determinate')
        self.progress_bar.pack(fill='x', expand=True, ipady=3)

        self.progress_label = tk.Label(progress_frame, text="", bg="#007ACC", fg="white", font=("Segoe UI", 8, "bold"))
        self.progress_label.place(relx=0.5, rely=0.5, anchor="center")

        self.log_text = scrolledtext.ScrolledText(self.log_tab, wrap=tk.WORD, state='disabled', bg='black', fg='limegreen', relief="solid", bd=1)
        self.log_text.grid(row=1, column=0, sticky="nsew")

    def _populate_recent_reports(self):
        for item in self.recent_reports_tree.get_children():
            self.recent_reports_tree.delete(item)

        data_dir = "data"
        if not os.path.exists(data_dir):
            return

        report_files = []
        for filename in os.listdir(data_dir):
            if filename.endswith(".out"):
                try:
                    base_name = os.path.splitext(filename)[0].replace("_INSTANT", "")
                    serial, date_str, time_str = base_name.split('_')
                    dt_obj = datetime.strptime(f"{date_str}{time_str}", "%d%m%Y%H%M%S")
                    report_files.append((dt_obj, serial, dt_obj.strftime("%Y-%m-%d %H:%M:%S"), filename))
                except (ValueError, IndexError):
                    continue
        
        report_files.sort(key=lambda x: x[0], reverse=True)

        for _, serial, ts_str, fname in report_files[:20]:
            self.recent_reports_tree.insert("", "end", values=(serial, ts_str, fname))


    def log(self, message): self.log_queue.put(message)

    def process_log_queue(self):
        while not self.log_queue.empty():
            try:
                message = self.log_queue.get_nowait()
                
                self.log_text.config(state='normal')
                self.log_text.insert(tk.END, message)
                self.log_text.see(tk.END)
                self.log_text.config(state='disabled')
                
            except queue.Empty: pass
        self.window.after(100, self.process_log_queue)
        
    def open_out_viewer(self): viewer = ReportViewer(self.window)

    def open_config_window(self): config_win = ConfigWindow(self.window, self)
    
    def open_uc_test_window(self):
        uc_win = UCTestWindow(self.window, self)

    def open_multi_meter_window(self):
        """Opens the new multi-meter monitoring window."""
        # First, check if connection mode is TCP/IP
        if self.connection_mode.get() != 'Network':
            messagebox.showwarning("Mode Error", "Multi-Meter Dashboard only works in TCP/IP connection mode.", parent=self.window)
            return
        multi_meter_win = MultiMeterWindow(self.window, self)

    def cancel_download(self):
        """Sets the event to signal the download thread to stop."""
        self.log("Cancellation requested by user...\n")
        self.cancel_download_event.set()
        self.cancel_button.config(state="disabled")

    def read_single_report_file(self):
        filepath = filedialog.askopenfilename(title="Select a .out Report File", filetypes=[("OUT files", "*.out"), ("All files", "*.*")])
        if filepath: viewer = ReportViewer(self.window, initial_filepath=filepath)

    def populate_com_ports(self):
        if serial:
            ports = serial.tools.list_ports.comports()
            port_names = sorted([port.device for port in ports])
            self.com_port_combo['values'] = port_names
            if port_names: self.com_port_combo.set(port_names[0])
            else: self.log("No COM ports found. Please connect a device.\n")
        else:
            self.log("pyserial is not installed. Cannot scan for COM ports.\n")
            self.com_port_combo.set("COM1")

    def toggle_uc_test_button(self, event=None):
        is_encrypted = self.download_type_combo.get() == 'DLMS Part-2 (Encrypted)'
        
        self.uc_test_button.config(state="normal" if is_encrypted else "disabled")
        self.firmware_update_button.config(state="normal" if is_encrypted else "disabled")

        key_widgets = [self.auth_key_label, self.auth_key_entry, self.enc_key_label, self.enc_key_entry]
        for widget in key_widgets:
            if is_encrypted:
                widget.grid()
            else:
                widget.grid_remove()

    def toggle_connection_fields(self):
        mode = self.connection_mode.get()
        
        if self.multi_meter_button:
            self.multi_meter_button.config(state="normal" if mode == "Network" else "disabled")

        if mode == "Serial":
            self.host_label.grid_remove()
            self.host_entry.grid_remove()
            self.port_label.grid_remove()
            self.port_entry.grid_remove()

            self.com_port_label.grid(row=1, column=0, sticky="w", padx=5, pady=5)
            self.com_port_combo.grid(row=1, column=1, sticky="ew", padx=5, pady=5)
            self.refresh_button.grid(row=1, column=2, sticky="w", padx=(0, 5))
        else: # Network mode
            self.com_port_label.grid_remove()
            self.com_port_combo.grid_remove()
            self.refresh_button.grid_remove()

            self.host_label.grid(row=2, column=0, sticky="w", padx=5, pady=5)
            self.host_entry.grid(row=2, column=1, columnspan=2, sticky="ew", padx=5, pady=5)
            self.port_label.grid(row=3, column=0, sticky="w", padx=5, pady=5)
            self.port_entry.grid(row=3, column=1, columnspan=2, sticky="w", padx=5, pady=5)

    def update_progress(self, value):
        self.progress_bar['value'] = value
        self.progress_label.config(text=f"{int(value)}%")

    def _get_base_connection_params(self, config_window):
        params = {}
        connection_type = self.connection_mode.get()
        if connection_type == 'Serial':
            com_port = self.com_port_combo.get()
            if not com_port:
                self.log("ERROR: COM Port not selected.\n")
                if config_window: config_window.on_operation_complete()
                return None
            params['com_port'] = com_port
        else:
            host, port_str = self.host_entry.get(), self.port_entry.get()
            if not host or not port_str:
                self.log("ERROR: Host and Port must be provided.\n")
                if config_window: config_window.on_operation_complete()
                return None
            try:
                params['port'] = int(port_str)
                params['host'] = host
            except ValueError:
                self.log("ERROR: Port must be a valid number.\n")
                if config_window: config_window.on_operation_complete()
                return None
        return params

    def start_download_thread(self):
        self.right_notebook.select(self.log_tab)
        
        self._toggle_download_buttons(state="disabled")
        self.cancel_button.config(state="normal")
        self.cancel_download_event.clear()

        self.log_text.config(state='normal'); self.log_text.delete(1.0, tk.END); self.log_text.config(state='disabled')
        self.log("Starting full download process...\n")
        self.update_progress(0)
        
        connection_params = self._get_base_connection_params(None)
        if not connection_params:
            self._toggle_download_buttons(state="normal")
            self.cancel_button.config(state="disabled")
            return

        password = self.password_entry.get()
        if not password:
            self.log("ERROR: Password not entered.\n")
            self._toggle_download_buttons(state="normal")
            self.cancel_button.config(state="disabled")
            return
        download_type = self.download_type_combo.get()
        
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        
        reader = MeterReader(connection_type=self.connection_mode.get(), client_addr=32, server_addr=1, password=password, 
            log_queue=self.log_queue, progress_callback=self.update_progress, download_type=download_type,
            cancel_event=self.cancel_download_event, auth_key=auth_key, enc_key=enc_key, **connection_params)
        threading.Thread(target=self.run_download_and_enable_button, args=(reader,), daemon=True).start()

    def run_download_and_enable_button(self, reader):
        download_successful = False
        try:
            reader.download_and_save()
            if not self.cancel_download_event.is_set():
                download_successful = True
        except TimeoutException:
            self.log("ERROR: Communication timed out. The meter did not respond in time.\n")
        except GXDLMSException as e:
            if "Authentication failure" in str(e) or "Connection is permanently rejected" in str(e):
                self.log("ERROR: Authentication failed. Please check parameters (Client Addr, Password, Keys, etc.) and try again.\n")
            else:
                self.log(f"ERROR: A DLMS communication error occurred: {e}\n")
        except Exception as e:
            self.log(f"An unexpected error occurred: {e}\n")
        finally:
            self.window.after(0, self.finish_download_operation, download_successful)

    def start_instant_download_thread(self):
        self.right_notebook.select(self.log_tab)
        
        self._toggle_download_buttons(state="disabled")
        self.cancel_button.config(state="normal")
        self.cancel_download_event.clear()

        self.log_text.config(state='normal'); self.log_text.delete(1.0, tk.END); self.log_text.config(state='disabled')
        self.log("Starting instant data download...\n")
        self.update_progress(0)
        
        connection_params = self._get_base_connection_params(None)
        if not connection_params:
            self._toggle_download_buttons(state="normal")
            self.cancel_button.config(state="disabled")
            return

        password = self.password_entry.get()
        if not password:
            self.log("ERROR: Password not entered.\n")
            self._toggle_download_buttons(state="normal")
            self.cancel_button.config(state="disabled")
            return
        download_type = self.download_type_combo.get()
        
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        
        reader = MeterReader(
            connection_type=self.connection_mode.get(), 
            client_addr=32,
            server_addr=1, 
            password=self.password_entry.get(),
            log_queue=self.log_queue, 
            progress_callback=self.update_progress, 
            download_type=download_type,
            cancel_event=self.cancel_download_event, 
            auth_key=auth_key, 
            enc_key=enc_key, 
            **connection_params
        )
        threading.Thread(target=self.run_instant_download_and_enable_button, args=(reader,), daemon=True).start()

    def run_instant_download_and_enable_button(self, reader):
        download_successful = False
        try:
            reader.download_instant_data() 
            if not self.cancel_download_event.is_set():
                download_successful = True
        except TimeoutException:
            self.log("ERROR: Communication timed out.\n")
        except GXDLMSException as e:
            self.log(f"ERROR: A DLMS communication error occurred: {e}\n")
        except Exception as e:
            self.log(f"An unexpected error occurred: {e}\n")
        finally:
            self.window.after(0, self.finish_download_operation, download_successful)

    def _toggle_download_buttons(self, state="disabled"):
        """Helper to disable/enable all download-related buttons."""
        self.download_button.config(state=state)
        self.download_instant_button.config(state=state)
        self.config_button.config(state=state)
        self.firmware_update_button.config(state=state)

    def finish_download_operation(self, success):
        self._toggle_download_buttons(state="normal")
        self.cancel_button.config(state="disabled")
        if not success:
            self.update_progress(0)
        self._populate_recent_reports()
            
    def _execute_write_operation(self, operation_func, success_msg, error_msg_prefix, config_window, *args):
        self.right_notebook.select(self.log_tab)
        self.log(f"Attempting to {error_msg_prefix}...\n")
        self._toggle_download_buttons(state="disabled")

        connection_params = self._get_base_connection_params(config_window)
        if not connection_params:
            config_window.on_operation_complete()
            self._toggle_download_buttons(state="normal")
            return
        
        download_type = self.download_type_combo.get()
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None

        writer = MeterReader(connection_type=self.connection_mode.get(), client_addr=48, server_addr=1, 
                             password="RENESAS_P6wRJ21F", log_queue=self.log_queue, 
                             download_type=download_type, auth_key=auth_key, 
                             enc_key=enc_key, **connection_params)
        
        thread_args = (writer, config_window) + args
        threading.Thread(target=self._run_generic_write_and_log, args=(operation_func, success_msg, error_msg_prefix) + thread_args, daemon=True).start()

    def _run_generic_write_and_log(self, operation_func, success_msg, error_msg_prefix, writer, config_window, *args):
        result = {"success": False, "message": "An unknown error occurred."}
        try:
            operation_func(writer, *args)
            result["success"] = True
            result["message"] = success_msg
            self.log(f"SUCCESS: {success_msg}\n")
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            msg = f"{error_msg_prefix}: {e}"
            result["message"] = msg
            self.log(f"ERROR: {msg}\n")
        finally:
            self.window.after(0, self._finish_generic_write_operation, result, config_window)
            
    def _finish_generic_write_operation(self, result, config_window):
        if result["success"]:
            messagebox.showinfo("Success", result["message"], parent=config_window)
        else:
            messagebox.showerror("Error", result["message"], parent=config_window)
        self._toggle_download_buttons(state="normal")
        if config_window and config_window.winfo_exists():
            config_window.on_operation_complete()
    
    def start_firmware_update(self):
        """
        Handles the UI flow for starting a firmware update.
        """
        # 1. Ask for the firmware file.
        filepath = filedialog.askopenfilename(
            title="Select Firmware Image File",
            filetypes=[("Binary files", "*.rbin"), ("All files", "*.*")],
            parent=self.window
        )
        if not filepath:
            return

        # 2. Ask for an Image Identifier.
        image_id = simpledialog.askstring(
            "Image Identifier",
            "Enter a unique identifier for the firmware image (e.g., FW_v1.2.3):",
            parent=self.window
        )
        if not image_id:
            return

        # 3. Confirm the dangerous action.
        msg = (f"You are about to update the meter's firmware with the file:\n"
               f"{os.path.basename(filepath)}\n\n"
               f"Identifier: {image_id}\n\n"
               f"This action is irreversible and may render the meter inoperable if the wrong file is used. "
               f"Are you absolutely sure you want to continue?")
        if not messagebox.askyesno("Confirm Firmware Update", msg, icon='warning', parent=self.window):
            return

        # 4. Standard thread setup.
        self.right_notebook.select(self.log_tab)
        self._toggle_download_buttons(state="disabled")
        self.cancel_button.config(state="normal")
        self.cancel_download_event.clear()
        self.log_text.config(state='normal'); self.log_text.delete(1.0, tk.END); self.log_text.config(state='disabled')
        self.log("Starting firmware update process...\n")
        self.update_progress(0)

        connection_params = self._get_base_connection_params(None)
        if not connection_params:
            self._toggle_download_buttons(state="normal")
            self.cancel_button.config(state="disabled")
            return
        
        #<-- START: MODIFIED SECTION -->
        # Firmware update requires HLS with client 80 and the specified password.
        writer = MeterReader(
            connection_type=self.connection_mode.get(),
            client_addr=80,
            server_addr=1,
            password="RENESAS_ABCDEFGH",
            log_queue=self.log_queue,
            progress_callback=self.update_progress,
            download_type='DLMS Part-2 (Encrypted)', # Firmware update must be secure
            cancel_event=self.cancel_download_event,
            auth_key=self.auth_key_var.get(),
            enc_key=self.enc_key_var.get(),
            **connection_params
        )
        #<-- END: MODIFIED SECTION -->

        # 5. Start the thread.
        threading.Thread(target=self.run_firmware_update_and_log, args=(writer, filepath, image_id), daemon=True).start()

    def run_firmware_update_and_log(self, writer, filepath, image_id):
        """
        Wrapper to run the firmware update in a thread and handle final UI updates.
        """
        update_successful = False
        try:
            writer.firmware_update(filepath, image_id)
            if not self.cancel_download_event.is_set():
                update_successful = True
        except (TimeoutException, GXDLMSException, ValueError, FileNotFoundError, Exception) as e:
            self.log(f"FATAL ERROR during firmware update: {e}\n")
        finally:
            self.window.after(0, self.finish_firmware_update, update_successful)

    def finish_firmware_update(self, success):
        """
        Finalizes the firmware update operation, re-enables buttons, and shows a message.
        """
        if success:
            messagebox.showinfo("Success", "Firmware update process completed successfully. The meter may now be restarting.", parent=self.window)
        else:
            if self.cancel_download_event.is_set():
                messagebox.showwarning("Cancelled", "Firmware update was cancelled by the user.", parent=self.window)
            else:
                messagebox.showerror("Error", "Firmware update failed. Check the log for details.", parent=self.window)
        
        self.finish_download_operation(success) # Re-use existing method to reset UI state

    def start_read_tod_thread(self, config_window):
        self.right_notebook.select(self.log_tab)
        self.log("Attempting to read TOD calendar from meter...\n")
        self._toggle_download_buttons(state="disabled")

        connection_params = self._get_base_connection_params(config_window)
        if not connection_params:
            config_window.on_operation_complete()
            self._toggle_download_buttons(state="normal")
            return
        
        download_type = self.download_type_combo.get()
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None

        reader = MeterReader(
            connection_type=self.connection_mode.get(), 
            client_addr=48, 
            server_addr=1, 
            password="RENESAS_P6wRJ21F", 
            log_queue=self.log_queue, 
            download_type=download_type,
            auth_key=auth_key,
            enc_key=enc_key,
            **connection_params
        )
        threading.Thread(target=self.run_read_tod_and_log, args=(reader, config_window), daemon=True).start()

    def run_read_tod_and_log(self, reader, config_window):
        result = {"success": False, "data": None, "message": "An unknown error occurred."}
        try:
            calendar_object = reader.read_tod_calendar()
            result["success"] = True
            result["data"] = calendar_object
            result["message"] = "Successfully retrieved TOD calendar."
            self.log("SUCCESS: TOD Calendar data retrieved.\n")
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            msg = f"Failed to read TOD calendar: {e}"
            result["message"] = msg
            self.log(f"ERROR: {msg}\n")
        finally:
            self.window.after(0, self._finish_read_tod_operation, result, config_window)

    def _finish_read_tod_operation(self, result, config_window):
        if result["success"]:
            messagebox.showinfo("Success", result["message"], parent=config_window)
            if config_window.winfo_exists():
                config_window.populate_tod_ui(result["data"])
        else:
            messagebox.showerror("Error", result["message"], parent=config_window)
        
        self._toggle_download_buttons(state="normal")
        if config_window.winfo_exists():
            config_window.on_operation_complete()
            
    def start_write_tod_thread(self, calendar_data, config_window):
        self._execute_write_operation(
            lambda writer, data: writer.write_tod_calendar(data),
            "TOD Calendar configuration sent to meter successfully.",
            "write TOD calendar",
            config_window,
            calendar_data
        )
    def start_write_rtc_thread(self, dt_obj, config_window):
        self._execute_write_operation(
            lambda writer, dt: writer.write_rtc(dt),
            "Meter RTC updated successfully.",
            f"set meter RTC to {dt_obj.strftime('%Y-%m-%d %H:%M:%S')}",
            config_window,
            dt_obj
        )
        
    def start_read_rtc_thread(self, config_window):
        self.right_notebook.select(self.log_tab)
        self.log("Attempting to read meter RTC...\n")
        self._toggle_download_buttons(state="disabled")
        
        connection_params = self._get_base_connection_params(config_window)
        if not connection_params:
            config_window.on_operation_complete()
            self._toggle_download_buttons(state="normal")
            return

        download_type = self.download_type_combo.get()
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        
        reader = MeterReader(connection_type=self.connection_mode.get(), client_addr=48, server_addr=1, 
                             password="RENESAS_P6wRJ21F", log_queue=self.log_queue, 
                             download_type=download_type, auth_key=auth_key,
                             enc_key=enc_key, **connection_params)
        threading.Thread(target=self.run_read_and_log, args=(reader, config_window), daemon=True).start()

    def run_read_and_log(self, reader, config_window):
        result = {"success": False, "message": "An unknown error occurred."}
        try:
            meter_time = reader.read_clock()
            result["success"] = True
            result["message"] = f"Meter time: {meter_time}"
            self.log(f"SUCCESS: Meter RTC read successfully: {meter_time}\n")
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            msg = f"Failed to read time: {e}"
            result["message"] = msg; self.log(f"ERROR: {msg}\n")
        finally:
            self.window.after(0, self._finish_generic_write_operation, result, config_window)

    def start_write_register_thread(self, obis, value, name, config_window):
        self._execute_write_operation(
            lambda writer, o, v: writer.write_register(o, v),
            f"{name} was set successfully.",
            f"set {name} to {value}",
            config_window,
            obis,
            value
        )
        
    def start_write_billing_date_thread(self, day, config_window):
        self._execute_write_operation(
            lambda writer, d: writer.write_billing_date(d),
            "Billing date was set successfully.",
            f"set billing date",
            config_window,
            day
        )

    def start_md_reset_thread(self, config_window):
        self._execute_write_operation(
            lambda writer: writer.execute_md_reset(),
            "MD Reset command sent successfully.",
            "perform MD Reset",
            config_window
        )

    def start_read_billing_date_thread(self, config_window):
        self.right_notebook.select(self.log_tab)
        self.log("Attempting to read billing date...\n")
        self._toggle_download_buttons(state="disabled")

        connection_params = self._get_base_connection_params(config_window)
        if not connection_params:
            config_window.on_operation_complete()
            self._toggle_download_buttons(state="normal")
            return
        
        download_type = self.download_type_combo.get()
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None

        reader = MeterReader(connection_type=self.connection_mode.get(), client_addr=48, server_addr=1, 
                             password="RENESAS_P6wRJ21F", log_queue=self.log_queue, 
                             download_type=download_type, auth_key=auth_key,
                             enc_key=enc_key, **connection_params)
        threading.Thread(target=self.run_read_billing_and_log, args=(reader, config_window), daemon=True).start()

    def run_read_billing_and_log(self, reader, config_window):
        result = {"success": False, "message": "An unknown error occurred."}
        try:
            billing_date = reader.read_billing_date()
            if billing_date and billing_date.value:
                date_str = billing_date.value.strftime('%Y-%m-%d %H:%M:%S')
                msg = f"Current billing date is scheduled for: {date_str}"
            else:
                msg = "No billing date is currently scheduled on the meter."
            result["success"] = True
            result["message"] = msg
            self.log(f"SUCCESS: {msg}\n")
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            msg = f"Failed to read billing date: {e}"
            result["message"] = msg
            self.log(f"ERROR: {msg}\n")
        finally:
            self.window.after(0, self._finish_generic_write_operation, result, config_window)
    
    def start_disconnect_test_thread(self, uc_window, ops, on_time, off_time):
        self.right_notebook.select(self.log_tab)
        self.log("Starting Disconnect Control Test...\n")
        
        connection_params = self._get_base_connection_params(uc_window)
        if not connection_params:
            uc_window.on_operation_complete("Error: Connection params not set.")
            return

        auth_key = self.auth_key_var.get()
        enc_key = self.enc_key_var.get()

        reader = MeterReader(
            connection_type=self.connection_mode.get(),
            client_addr=48,
            server_addr=1,
            password="RENESAS_P6wRJ21F",
            log_queue=self.log_queue,
            download_type='DLMS Part-2 (Encrypted)',
            auth_key=auth_key,
            enc_key=enc_key,
            **connection_params
        )
        
        threading.Thread(target=self.run_disconnect_test_loop, args=(reader, uc_window, ops, on_time, off_time), daemon=True).start()

    def run_disconnect_test_loop(self, reader, uc_window, total_ops, on_time, off_time):
        
        def responsive_sleep(duration_sec, window):
            for _ in range(duration_sec):
                if window.stop_test_flag:
                    return False
                time.sleep(1)
            return True

        final_message = "Test Completed"
        original_mode = None
        try:
            self.window.after(0, uc_window.update_status, "Reading original control mode...")
            original_mode = reader.read_control_mode()
            if uc_window.stop_test_flag: raise InterruptedError("Test cancelled by user.")

            self.window.after(0, uc_window.update_status, "Setting control mode to 4 for test...")
            reader.write_control_mode(4)
            if uc_window.stop_test_flag: raise InterruptedError("Test cancelled by user.")
            
            for i in range(1, total_ops + 1):
                if uc_window.stop_test_flag: final_message = "Test Cancelled"; break

                self.window.after(0, uc_window.update_status, f"Op {i}/{total_ops}: Disconnecting...")
                reader.remote_disconnect()
                
                if not responsive_sleep(off_time, uc_window): final_message = "Test Cancelled"; break
                if uc_window.stop_test_flag: final_message = "Test Cancelled"; break
                
                self.window.after(0, uc_window.update_status, f"Op {i}/{total_ops}: Reconnecting...")
                reader.remote_reconnect()
                
                if i < total_ops:
                    if not responsive_sleep(on_time, uc_window): final_message = "Test Cancelled"; break
        
        except InterruptedError:
             final_message = "Test Cancelled"
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            error_msg = f"Error during test: {e}"
            self.log(f"ERROR: {error_msg}\n")
            if uc_window.winfo_exists(): messagebox.showerror("Test Error", error_msg, parent=uc_window)
            final_message = "Test Failed"
        finally:
            if original_mode is not None:
                try:
                    self.window.after(0, uc_window.update_status, f"Restoring original control mode ({original_mode})...")
                    reader.write_control_mode(original_mode)
                    self.log(f"Successfully restored control mode to {original_mode}.\n")
                except Exception as e:
                    final_message = "Test Finished, but FAILED to restore control mode!"
                    self.log(f"CRITICAL ERROR: Failed to restore original control mode: {e}\n")
                    if uc_window.winfo_exists(): messagebox.showerror("Restore Error", f"Failed to restore original control mode: {e}", parent=uc_window)

            if uc_window.winfo_exists(): self.window.after(0, uc_window.on_operation_complete, final_message)

    def start_read_register_thread(self, obis, name, config_window):
        self.right_notebook.select(self.log_tab)
        self.log(f"Attempting to read {name}...\n")
        self._toggle_download_buttons(state="disabled")

        connection_params = self._get_base_connection_params(config_window)
        if not connection_params:
            config_window.on_operation_complete(); self._toggle_download_buttons(state="normal"); return

        download_type = self.download_type_combo.get()
        auth_key = self.auth_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None
        enc_key = self.enc_key_var.get() if download_type == 'DLMS Part-2 (Encrypted)' else None

        reader = MeterReader(connection_type=self.connection_mode.get(), client_addr=48, server_addr=1, 
                             password="RENESAS_P6wRJ21F", log_queue=self.log_queue, 
                             download_type=download_type, auth_key=auth_key, 
                             enc_key=enc_key, **connection_params)
        threading.Thread(target=self.run_read_register_and_log, args=(reader, obis, name, config_window), daemon=True).start()

    def run_read_register_and_log(self, reader, obis, name, config_window):
        result = {"success": False, "message": "An unknown error occurred."}
        try:
            value_in_seconds = reader.read_register(obis)
            value_in_minutes = int(value_in_seconds / 60)
            msg = f"Current {name} is {value_in_minutes} minutes ({value_in_seconds} seconds)."
            result["success"] = True; result["message"] = msg; self.log(f"SUCCESS: {msg}\n")
        except (TimeoutException, GXDLMSException, ValueError, Exception) as e:
            msg = f"Failed to read {name}: {e}"
            result["message"] = msg; self.log(f"ERROR: {msg}\n")
        finally:
            self.window.after(0, self._finish_generic_write_operation, result, config_window)
    # In app/main_window.py, add these two methods to the MainApp class

# app/main_window.py

# ... (other code and imports) ...

    def launch_sands_tool(self):
        """Launches the external SANDS CMRI executable after correcting its config."""
        self.log("Attempting to launch SANDS CMRI tool...\n")
        try:
            sands_exe_path = resource_path(os.path.join("sands_tool", "DLMS_FUP_UI.exe"))
            
            if not os.path.exists(sands_exe_path):
                messagebox.showerror("File Not Found", f"Could not find the SANDS executable at:\n{sands_exe_path}")
                self.log(f"ERROR: SANDS executable not found at {sands_exe_path}\n")
                return

            sands_tool_dir = os.path.dirname(sands_exe_path)
            working_dir = os.path.dirname(sands_tool_dir)
            
            # --- XML Configuration Fix ---
            # Automatically correct the output path in the SANDS tool's Settings_fup.xml file.
            settings_file_path = os.path.join(sands_tool_dir, "Settings_fup.xml") # Corrected filename
            if os.path.exists(settings_file_path):
                try:
                    self.log("Checking SANDS tool configuration (Settings_fup.xml)...\n")
                    tree = ET.parse(settings_file_path)
                    root = tree.getroot()
                    parent_drive_element = root.find('parentdrive')
                    
                    if parent_drive_element is not None and parent_drive_element.text.strip() == '..\\data':
                        self.log("Incorrect path found. Correcting '..\\data' to 'data'.\n")
                        parent_drive_element.text = 'data'
                        tree.write(settings_file_path)
                except Exception as xml_e:
                    self.log(f"WARNING: Could not read or modify Settings_fup.xml: {xml_e}\n")
            # --- End XML Fix ---

            # Launch the tool with the correct working directory
            process = subprocess.Popen([sands_exe_path], cwd=working_dir)
            self.log("SANDS CMRI tool launched successfully. Monitoring for exit...\n")
            
            self._check_sands_process(process)

        except Exception as e:
            messagebox.showerror("Launch Error", f"Failed to launch the SANDS tool: {e}")
            self.log(f"ERROR: Failed to launch SANDS tool. {e}\n")

# ... (rest of the file) ...

    def _check_sands_process(self, process):
        """Polls the SANDS process and refreshes reports when it closes."""
        if process.poll() is None:
            # Process is still running, check again in 2 seconds
            self.window.after(2000, lambda: self._check_sands_process(process))
        else:
            # Process has finished
            #self.log("SANDS CMRI tool has been closed. Refreshing report list...\\n\")
            #messagebox.showinfo("Process Complete", "SANDS CMRI tool has been closed.\\nThe report list will now be refreshed.", parent=self.window)
            self._populate_recent_reports()