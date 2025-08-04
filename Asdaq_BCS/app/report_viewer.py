# app/report_viewer.py

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import json
import os
import re
import hashlib # <--- ADD THIS IMPORT
import shutil
from collections import defaultdict
from datetime import datetime
import traceback
from matplotlib.lines import Line2D
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
import numpy as np


from .constants import (EVENT_ID_MAP, PROFILE_OBIS_MAP, PROFILE_NAME_MAP,
                       SIMPLE_VIEW_PROFILES, EXCLUDED_PROFILES,
                       STATIC_OBIS_MAP, EVENT_LOG_REGEX,
                       NAMEPLATE_OBIS_ORDER, PROGRAMMABLE_OBIS_ORDER, ADDITIONAL_PARAMS_OBIS_ORDER,
                       CUSTOM_ADDITIONAL_PARAMS)
from .parsers import parse_out_file
from .utils import (parse_meter_status, format_billing_schedule, parse_tod_day_profile,
                   parse_season_profile, parse_week_profile, get_unit_from_name)
from .plotters import ReportPlotter


class ReportViewer(tk.Toplevel):
    def __init__(self, parent, initial_filepath=None):
        super().__init__(parent)
        self.title("View Parsed Meter Report (.out)")
        self.state('zoomed')
        self.configure(bg="#2E2E2E")
        
        self.data = None
        self.raw_data = {}
        self.selected_display_name = None
        self.download_mode = None
        self.REVERSE_PROFILE_NAME_MAP = {v: k for k, v in PROFILE_NAME_MAP.items()}

        from .pdf_reporter import PDFReporter
        self.pdf_reporter = PDFReporter(self)
        self.plotter = ReportPlotter(self)

        self.setup_gui()
        self.load_out_files()

        if initial_filepath:
            self.process_and_display_file(initial_filepath)

    def setup_gui(self):
        main_frame = tk.Frame(self, bg="#2E2E2E"); main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        left_frame = tk.Frame(main_frame, bg="#2E2E2E", width=300); left_frame.pack(side="left", fill="y", padx=(0, 10))
        left_frame.pack_propagate(False) # Prevent frame from shrinking
        right_frame = tk.Frame(main_frame, bg="#2E2E2E"); right_frame.pack(side="right", fill="both", expand=True)

        # <-- START: MODIFIED SECTION -->
        
        # --- Section for Saved Reports Treeview with Scrollbar ---
        tk.Label(left_frame, text="Saved Reports (.out):", bg="#2E2E2E", fg="white").pack(pady=5, anchor='w')
        
        reports_container = tk.Frame(left_frame, bg="#2E2E2E")
        reports_container.pack(fill="both", expand=True)
        reports_container.grid_rowconfigure(0, weight=1)
        reports_container.grid_columnconfigure(0, weight=1)

        self.reports_tree = ttk.Treeview(reports_container, show="tree", selectmode="browse")
        self.reports_tree.heading("#0", text="Saved Reports", anchor='w')
        self.reports_tree.grid(row=0, column=0, sticky='nsew')
        
        self.reports_tree.bind("<<TreeviewSelect>>", self.on_file_select)
        
        reports_scrollbar = ttk.Scrollbar(reports_container, orient="vertical", command=self.reports_tree.yview)
        reports_scrollbar.grid(row=0, column=1, sticky='ns')
        self.reports_tree.configure(yscrollcommand=reports_scrollbar.set)

        # --- Section for Available Profiles Listbox ---
        tk.Label(left_frame, text="Available Profiles:", bg="#2E2E2E", fg="white").pack(pady=5, anchor='w')

        # Removed fixed width to allow it to fill the parent frame's width
        self.profiles_listbox = tk.Listbox(left_frame, height=10, bg="#3C3C3C", fg="white", selectbackground="#007ACC", exportselection=False, borderwidth=0, highlightthickness=0)
        self.profiles_listbox.pack(fill="x", pady=(0, 5))
        self.profiles_listbox.bind("<<ListboxSelect>>", self.on_profile_select)

        # <-- END: MODIFIED SECTION -->
        
        button_frame = tk.Frame(right_frame, bg="#2E2E2E")
        button_frame.pack(fill='x', side='bottom', pady=(5,0))
        
        self.display_notebook = ttk.Notebook(right_frame)
        self.display_notebook.pack(fill="both", expand=True, pady=(0, 10))

        self.export_all_button = ttk.Button(button_frame, text="Save All to PDF", command=self.pdf_reporter.export_all_to_pdf)
        self.export_all_button.pack(side="right")
        self.export_tab_button = ttk.Button(button_frame, text="Save Tab to PDF", command=self.pdf_reporter.export_current_tab_to_pdf)
        self.export_tab_button.pack(side="right", padx=(0, 5))

        self.setup_tabs()
        
    def create_table(self, parent, columns, height=None, v_scroll=True, h_scroll=True):
        container = tk.Frame(parent, bg="#2E2E2E")
        tree = ttk.Treeview(container, columns=columns, show="headings", height=height)
        for col in columns:
            tree.heading(col, text=col, command=lambda _col=col: self.treeview_sort_column(tree, _col, False), anchor="w")
            tree.column(col, anchor="w")

        yscroll_cmd, xscroll_cmd = None, None
        if v_scroll:
            vsb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
            vsb.grid(row=0, column=1, sticky='ns')
            yscroll_cmd = vsb.set
        if h_scroll:
            hsb = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
            hsb.grid(row=1, column=0, sticky='ew')
            xscroll_cmd = hsb.set
        
        tree.configure(yscrollcommand=yscroll_cmd, xscrollcommand=xscroll_cmd)
        tree.grid(row=0, column=0, sticky='nsew')
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        return tree, container

    def setup_tabs(self):
        def create_tab_frame(name):
            frame = ttk.Frame(self.display_notebook, padding=5); self.display_notebook.add(frame, text=name)
            return frame

        nameplate_frame = create_tab_frame("Name Plate")
        self.nameplate_tree, container = self.create_table(nameplate_frame, ("Parameter", "OBIS", "Value"))
        container.pack(fill="both", expand=True); self.nameplate_tree.column("Parameter", width=300); self.nameplate_tree.column("OBIS", width=200); self.nameplate_tree.column("Value", width=250)

        prog_frame = create_tab_frame("Programmable")
        self.prog_tree, container = self.create_table(prog_frame, ("Parameter", "OBIS", "Value"))
        container.pack(fill="both", expand=True); self.prog_tree.column("Parameter", width=300); self.prog_tree.column("OBIS", width=200); self.prog_tree.column("Value", width=250)
        
        self.additional_frame = create_tab_frame("Additional Parameters")
        self.additional_params_tree, container = self.create_table(self.additional_frame, ("Parameter", "OBIS", "Value"))
        container.pack(fill="both", expand=True)
        self.additional_params_tree.column("Parameter", width=300)
        self.additional_params_tree.column("OBIS", width=200)
        self.additional_params_tree.column("Value", width=250)
        
        tod_frame = create_tab_frame("Time of Day (TOD)")
        tod_main_notebook = ttk.Notebook(tod_frame)
        tod_main_notebook.pack(fill="both", expand=True)

        activation_frame = ttk.Frame(tod_main_notebook, padding=5)
        tod_main_notebook.add(activation_frame, text="Activation Date")
        self.activation_date_tree, container_activation = self.create_table(activation_frame, ("Parameter", "Value"), height=1, v_scroll=False, h_scroll=False)
        container_activation.pack(fill="x", pady=5)
        self.activation_date_tree.column("Parameter", width=200, anchor="w")
        self.activation_date_tree.column("Value", width=400, anchor="w")

        active_tod_frame = ttk.Frame(tod_main_notebook, padding=5)
        tod_main_notebook.add(active_tod_frame, text="Active Calendar")
        self.active_season_notebook = ttk.Notebook(active_tod_frame)
        self.active_season_notebook.pack(fill="both", expand=True)
        
        passive_tod_frame = ttk.Frame(tod_main_notebook, padding=5)
        tod_main_notebook.add(passive_tod_frame, text="Passive Calendar")
        self.passive_season_notebook = ttk.Notebook(passive_tod_frame)
        self.passive_season_notebook.pack(fill="both", expand=True)

        event_log_frame = create_tab_frame("Event Log")
        self.event_log_tree, container = self.create_table(event_log_frame, ("Timestamp", "Event Name"))
        container.pack(fill="both", expand=True)
        self.event_log_tree.tag_configure('occurrence', foreground='#FF9999'); self.event_log_tree.tag_configure('restoration', foreground='#90EE90')
        self.event_log_tree.tag_configure('group_header', font=('Arial', 10, 'bold')); self.event_log_tree.tag_configure('category_header', font=('Arial', 11, 'bold'), background='#3C3C3C')

        # MODIFICATION: Prepare the tab, but don't create the tables yet.
        self.profile_data_tab = create_tab_frame("Profile Data")
        self.profile_tree = None
        self.profile_tree_container = None
        self.simple_tree = None
        self.simple_tree_container = None

        self.phasor_frame = ttk.Frame(self.display_notebook, padding=5)
        self.phasor_canvas_widget = None
        
        self.graph_frame = ttk.Frame(self.display_notebook, padding=5)
        self.canvas_widget = None

    def load_out_files(self):
        # This function is now reverted to its simple, original state.
        # It works because all files will be renamed to a standard format on import.
        if not os.path.exists('data'): return
        self.reports_tree.delete(*self.reports_tree.get_children())
        grouped_files = defaultdict(list)
        for filename in [f for f in os.listdir('data') if f.endswith(".out")]:
            base_name = os.path.splitext(filename)[0]
            try:
                serial, timestamp = base_name.split('_', 1)
                grouped_files[serial].append((timestamp, filename))
            except (ValueError, IndexError):
                grouped_files["Uncategorized"].append((base_name, filename))
        for serial in sorted(grouped_files.keys()):
            parent_id = self.reports_tree.insert("", "end", text=serial, open=False)
            for timestamp, full_filename in sorted(grouped_files[serial], key=lambda x: x[0], reverse=True):
                self.reports_tree.insert(parent_id, "end", text=full_filename)

# app/report_viewer.py

# ... (other code and imports) ...

    def process_and_display_file(self, filepath):
        try:
            data_dir = 'data'
            if not os.path.exists(data_dir):
                os.makedirs(data_dir)

            original_basename = os.path.splitext(os.path.basename(filepath))[0]
            
            # --- Renaming and Standardization Logic ---
            parts = original_basename.split('_')
            serial = parts[0]
            date_str, time_str, suffix = "", "", ""

            temp_parts = list(parts)
            if len(temp_parts) > 1 and temp_parts[-1].upper() == 'INSTANT':
                suffix = f"_{temp_parts.pop()}"

            if len(temp_parts) >= 3:
                time_str = temp_parts[-1]
                date_str = temp_parts[-2]

                if len(date_str) == 6:
                    day, month, year = date_str[0:2], date_str[2:4], date_str[4:6]
                    date_str = f"{day}{month}20{year}"

            if date_str and time_str:
                new_basename = f"{serial}_{date_str}_{time_str}{suffix}"
                new_filename = f"{new_basename}.out"
            else:
                new_filename = os.path.basename(filepath)
            
            destination_path = os.path.join(data_dir, new_filename)
            # --- End of Renaming Logic ---

            file_was_imported = False
            if not os.path.realpath(filepath) == os.path.realpath(destination_path):
                file_was_imported = True
                
                with open(filepath, 'r', encoding='utf-8') as f_in:
                    lines = f_in.readlines()

                while lines and not lines[-1].strip():
                    lines.pop()

                content_str = "".join(lines)
                has_checksum = lines and lines[-1].strip().startswith("Checksum,")

                if not has_checksum:
                    #<-- START: MODIFIED SECTION -->
                    # Corrected the variable from 'filename' to 'os.path.basename(filepath)'
                    self.log_to_console(f"No checksum found in '{os.path.basename(filepath)}'. Calculating and adding one.")
                    #<-- END: MODIFIED SECTION -->
                    sha256_hash = hashlib.sha256(content_str.encode('utf-8'))
                    calculated_checksum = sha256_hash.hexdigest()
                    if content_str and not content_str.endswith('\n'):
                        lines.append('\n')
                    lines.append(f"Checksum,{calculated_checksum},END\n")

                with open(destination_path, 'w', encoding='utf-8') as f_out:
                    f_out.writelines(lines)

            self.data, checksum_validated, self.raw_data, self.download_mode = parse_out_file(destination_path)

            if not checksum_validated:
                messagebox.showwarning("Integrity Warning",
                                     "This file has a mismatched checksum and its integrity cannot be verified.",
                                     parent=self)

            if file_was_imported:
                self.load_out_files()

            self.selected_display_name = os.path.splitext(new_filename)[0]

        except (ValueError, Exception) as e:
            messagebox.showerror("File Error", f"Could not process file: {os.path.basename(filepath)}\n\nReason: {e}", parent=self)
            traceback.print_exc()
            return

        self.clear_all_views()
        self.populate_static_tabs()
        self.populate_additional_params_tab()
        self.populate_tod_tab()
        self.populate_event_log()
        self.populate_available_profiles()
        self.update_tabs_visibility()
        if self.profiles_listbox.size() > 0:
            self.profiles_listbox.selection_set(0)
            self.on_profile_select(None)
            
# ... (rest of the file) ...    
    def update_tabs_visibility(self):
        try:
            # Use insert to place the tab at a specific index (after "Programmable")
            # and hide to remove it from view without destroying it.
            if self.download_mode == 'DLMS Part-2 (Encrypted)':
                self.display_notebook.insert(2, self.additional_frame, text='Additional Parameters')
            else:
                self.display_notebook.hide(self.additional_frame)
        except tk.TclError:
            # This can happen if the tab is already in the desired state.
            pass

    def on_file_select(self, event):
        selection_id = self.reports_tree.selection()
        if not selection_id or not self.reports_tree.parent(selection_id[0]):
            return
        
        selected_filename = self.reports_tree.item(selection_id[0], "text")
        filepath = os.path.join('data', selected_filename)
        self.process_and_display_file(filepath)
    
    def on_profile_select(self, event):
        selection = self.profiles_listbox.curselection()
        if not selection or not self.data: return
        selected_item = self.profiles_listbox.get(selection[0])
        self.populate_profile_data(self.REVERSE_PROFILE_NAME_MAP.get(selected_item, selected_item))

    def clear_all_views(self):
        for tree in [self.nameplate_tree, self.prog_tree, self.event_log_tree, 
                     self.activation_date_tree, self.additional_params_tree]:
            if tree:
                tree.delete(*tree.get_children())
        
        for notebook in [self.active_season_notebook, self.passive_season_notebook]:
            if notebook:
                for tab in list(notebook.tabs()):
                    notebook.forget(tab)

        self.profiles_listbox.delete(0, tk.END)
        self.clear_profile_views()

    def clear_profile_views(self):
        if self.simple_tree_container and self.simple_tree_container.winfo_exists():
            self.simple_tree_container.destroy()
        if self.profile_tree_container and self.profile_tree_container.winfo_exists():
            self.profile_tree_container.destroy()
        
        # Nullify references
        self.simple_tree, self.simple_tree_container = None, None
        self.profile_tree, self.profile_tree_container = None, None
        
        # Cleanup the Load Profile Graph
        if self.canvas_widget: 
            self.canvas_widget.get_tk_widget().destroy()
            self.canvas_widget = None
        try:
            self.display_notebook.hide(self.graph_frame)
        except tk.TclError:
            pass
        
        # Cleanup the Phasor Diagram
        if self.phasor_canvas_widget:
            self.phasor_canvas_widget.get_tk_widget().destroy()
            self.phasor_canvas_widget = None
        try:
            self.display_notebook.hide(self.phasor_frame)
        except tk.TclError:
            pass

    def populate_profile_data(self, obis):
        self.clear_profile_views()
        profile_obj = next((o for o in self.data if o.get("logicalName") == obis), None)
        if not profile_obj: return
        
        if obis in SIMPLE_VIEW_PROFILES:
            self.show_simple_view(profile_obj)
            # Instantaneous profile is the only simple view, so we plot the phasor diagram.
            self.plotter.create_phasor_diagram(profile_obj)
        else:
            self.show_tabular_view(profile_obj)

    def _format_tabular_cell(self, header, raw_value):
        formatted_v = self.format_value(raw_value)
        try:
            if "Energy" in header or "Power MD" in header or "Avg Active Power" in header or "Avg Apparent Power" in header: formatted_v = f"{float(formatted_v) / 1000:.3f}"
            elif "Avg Power Factor" in header: formatted_v = f"{float(formatted_v):.3f}"
            elif "Avg Voltage" in header: formatted_v = f"{float(formatted_v):.1f}"
        except (ValueError, TypeError): pass
        return formatted_v

    def _format_simple_view_parameter(self, name, value):
        is_timestamp = ':' in str(value) and '-' in str(value)
        if name == "Voltage": name = "Voltage (V)"
        elif name == "Current": name = "Phase Current (A)"
        elif name == "L0 current": name = "Neutral Current (A)"
        elif name == "Power Factor": name = "Power Factor (PF)"
        elif name == "Frequency": name = "Frequency (Hz)"
        elif name == "Apparent Power": name = "Apparent Power (KVa)"
        elif name == "Active Power": name = "Active Power (KW)"
        elif name == "Cum. Active Energy": name = "Cum. Active Energy (KWh)"
        elif name == "Cum. Apparent Energy": name = "Cum. Apparent Energy (KVah)"
        elif name == "Active Power MD": name = "Active Power MD (KW)"
        elif name == "Apparent Power MD": name = "Apparent Power MD (KVa)"
        elif name == "Cumulative Power ON Duration": name = "Cumulative Power ON Duration (min.)"
        
        if not is_timestamp:
            try:
                if "(A)" in name or "(PF)" in name: value = f"{float(value):.3f}"
                elif "(V)" in name or "(Hz)" in name: value = f"{float(value):.2f}"
                elif "KVa" in name or "KW" in name: value = f"{float(value) / 1000:.3f}"
                elif "KWh" in name or "KVah" in name: value = f"{float(value) / 1000:.3f}"
            except (ValueError, TypeError): pass
        return name, value

    def show_simple_view(self, profile_obj):
        # MODIFICATION: Create the table and its columns from scratch.
        columns = ("Parameter", "OBIS", "Value")
        self.simple_tree, self.simple_tree_container = self.create_table(self.profile_data_tab, columns)
        self.simple_tree.column("Parameter", width=300)
        self.simple_tree.column("OBIS", width=150)
        self.simple_tree.column("Value", width=200)
        self.simple_tree_container.pack(fill="both", expand=True)

        attrs = profile_obj.get("attributes", [])
        buffer_data_list = next((a.get("value") for a in attrs if a.get("id") == 2), [])
        capture_objects = next((a.get("value") for a in attrs if a.get("id") == 3), [])

        if not capture_objects or not buffer_data_list:
            return

        data_row = buffer_data_list[0] if isinstance(buffer_data_list, list) and buffer_data_list else []

        i = 0
        while i < len(capture_objects):
            param_obj = capture_objects[i]
            obis = param_obj.get("logicalName")
            name = PROFILE_OBIS_MAP.get(obis, obis)
            unit = param_obj.get("unit", "")
            scaler = param_obj.get("scaler")
            
            raw_value = data_row[i] if i < len(data_row) else ""
            scaled_value_str = self.format_value({"value": raw_value, "scaler": scaler})
            
            display_unit = unit
            display_value_str = scaled_value_str

            units_to_convert = {"WH": "KWh", "VAH": "KVah", "W": "KW", "VA": "KVa"}
            if unit.upper() in units_to_convert:
                try:
                    val_float = float(scaled_value_str)
                    display_value_str = f"{val_float / 1000:.3f}"
                    display_unit = units_to_convert[unit.upper()]
                except (ValueError, TypeError):
                    pass
            if obis == "0.0.17.0.0.255":
                try:
                    val_float = float(scaled_value_str)
                    display_value_str = f"{val_float / 1000:.3f}"
                    display_unit = "KW"
                except (ValueError, TypeError):
                    pass
            
            if str(display_value_str).strip() == "NA":
                display_value_str = ""
            if str(display_unit).strip().upper() == "NA":
                display_unit = ""
            
            value_with_unit = f"{display_value_str} {display_unit}".strip()

            if ' md' in name.lower() and (i + 1) < len(capture_objects) and capture_objects[i+1].get("logicalName") == obis:
                timestamp_raw = data_row[i + 1] if (i + 1) < len(data_row) else "N/A"
                timestamp_value = self.format_value(timestamp_raw)

                self.simple_tree.insert("", tk.END, values=(name, obis, value_with_unit))
                self.simple_tree.insert("", tk.END, values=(f"{name} Time", obis, timestamp_value))
                i += 2
            else:
                self.simple_tree.insert("", tk.END, values=(name, obis, value_with_unit))
                i += 1

        meter_status_obj = next((o for o in self.data if o.get("logicalName") == "1.0.96.5.0.255"), None)
        if meter_status_obj:
            attr = next((a for a in meter_status_obj.get("attributes", []) if a.get("id") == 2), None)
            if attr:
                raw_value = attr.get("value")
                statuses = parse_meter_status(raw_value)
                if statuses:
                    self.simple_tree.insert("", tk.END, values=("--- Meter Status ---", "", ""))
                    for name, status in statuses.items():
                        self.simple_tree.insert("", tk.END, values=(name, "", status))

    def show_tabular_view(self, profile_obj):
        attrs = profile_obj.get("attributes", [])
        buffer_data = next((a.get("value") for a in attrs if a.get("id") == 2), [])
        capture_objects = next((a.get("value") for a in attrs if a.get("id") == 3), [])
        if not capture_objects or not buffer_data or not isinstance(buffer_data, list): return
        
        display_headers, i = [], 0
        while i < len(capture_objects):
            param_obj = capture_objects[i]
            obis = param_obj.get("logicalName")
            name = PROFILE_OBIS_MAP.get(obis, obis)
            header = f"{name} ({obis})"
            if name and ' md' in name.lower() and (i + 1) < len(capture_objects) and capture_objects[i+1].get("logicalName") == obis:
                base_name = name.replace(" MD", "")
                display_headers.extend([f"{base_name} MD ({obis})", f"{base_name} MD Time ({obis})"])
                i += 2
            else:
                display_headers.append(header)
                i += 1

        # MODIFICATION: Create the tree widget and container from scratch
        self.profile_tree, self.profile_tree_container = self.create_table(self.profile_data_tab, display_headers)
        self.profile_tree_container.pack(fill="both", expand=True)

        profile_obis = profile_obj.get("logicalName")
        
        PROFILE_COLUMN_WIDTHS = {}
        width_settings = PROFILE_COLUMN_WIDTHS.get(profile_obis, {})
        DEFAULT_COLUMN_WIDTH = 300

        # Configure the columns of the newly created tree
        for col in display_headers:
            assigned_width = DEFAULT_COLUMN_WIDTH
            for header_key, width in width_settings.items():
                if header_key in col:
                    assigned_width = width
                    break
            self.profile_tree.column(col, width=assigned_width, anchor="w")
        
        for row in buffer_data:
            if isinstance(row, list):
                formatted_row = []
                temp_capture_objects = list(capture_objects)
                col_idx = 0
                while col_idx < len(row):
                    param_obj = temp_capture_objects.pop(0)
                    value_to_format = {"value": row[col_idx], "scaler": param_obj.get("scaler", 0)}
                    formatted_val = self.format_value(value_to_format)
                    
                    if profile_obis in ["1.0.98.1.0.255", "1.0.99.1.0.255", "1.0.99.2.0.255"]:
                        param_name = PROFILE_OBIS_MAP.get(param_obj.get("logicalName"), "")
                        if "Energy" in param_name or "Power MD" in param_name or "KWh" in param_name or "KVah" in param_name:
                            try:
                                formatted_val = f"{float(formatted_val) / 1000:.3f}"
                            except (ValueError, TypeError):
                                pass
                    
                    formatted_row.append(formatted_val)
                    
                    if ' md' in PROFILE_OBIS_MAP.get(param_obj.get("logicalName"), "").lower():
                        temp_capture_objects.pop(0) 
                        col_idx +=1
                        if col_idx < len(row):
                            formatted_row.append(self.format_value(row[col_idx]))
                    col_idx +=1
                
                if len(formatted_row) == len(display_headers):
                    self.profile_tree.insert("", tk.END, values=formatted_row)
        
        if profile_obj.get("logicalName") == "1.0.99.1.0.255":
            try:
                self.plotter.create_load_profile_graph(capture_objects, buffer_data)
            except (ValueError, IndexError):
                self.log_to_console(f"Skipping graph: Required data columns not found.")
                
    def log_to_console(self, message):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] [ReportViewer] {message}")

    def format_value(self, data):
        val_to_process = ""
        scaler = 0
        has_scaler = False

        if isinstance(data, dict) and "value" in data:
            val_to_process = data.get("value")
            scaler_val = data.get("scaler")
            scaler = int(scaler_val) if scaler_val is not None else 0
            has_scaler = True
        else:
            val_to_process = data

        if isinstance(val_to_process, datetime):
            return val_to_process.strftime('%d-%m-%Y %H:%M:%S')
        
        if isinstance(val_to_process, (bytes, bytearray)):
            try:
                return val_to_process.decode('utf-8', errors='ignore').strip('\x00').strip().rstrip(';')
            except UnicodeDecodeError:
                return val_to_process.hex().upper()

        val_str = str(val_to_process)

        if '255/255/65535' in val_str:
            return "00/00/0000 00:00:00"

        if has_scaler:
            try:
                real_val = float(val_str) * (10 ** scaler)
                return f"{real_val:.{abs(scaler) if scaler < 0 else 0}f}"
            except (ValueError, TypeError):
                pass

        if 'T' in val_str or val_str.count('-') > 1:
            try:
                return datetime.fromisoformat(val_str.replace('Z', '+00:00')).strftime('%d-%m-%Y %H:%M:%S')
            except ValueError:
                pass 
    
        try:
            return datetime.strptime(val_str, '%H:%M:%S %d/%m/%Y').strftime('%d-%m-%Y %H:%M:%S')
        except (ValueError, TypeError):
            pass 
        
        if isinstance(val_to_process, float):
            return f"{val_to_process:.4f}".rstrip('0').rstrip('.')

        return val_str
    
    def populate_static_tabs(self):
        for tree in [self.nameplate_tree, self.prog_tree]:
            tree.delete(*tree.get_children())

        data_map = {o.get("logicalName"): o for o in self.data}

        for obis in NAMEPLATE_OBIS_ORDER:
            if obis not in data_map:
                continue
            
            obj = data_map[obis]
            attr = next((a for a in obj.get("attributes", []) if a.get("id") == 2), None)
            if not attr:
                continue

            raw_value_obj = attr.get("value")
            formatted_val = self.format_value(raw_value_obj)
            
            if obis == "0.0.94.91.9.255":
                if str(raw_value_obj) == "5":
                    formatted_val = "1P - 2W"
                elif str(raw_value_obj) == "6":
                    formatted_val = "1P - 2W Smart Meter"
            
            param_name = PROFILE_OBIS_MAP.get(obis, obis)
            self.nameplate_tree.insert("", tk.END, values=(param_name, obis, formatted_val))

        for obis in PROGRAMMABLE_OBIS_ORDER:
            param_name = PROFILE_OBIS_MAP.get(obis, obis)
            formatted_val = "N/A"

            if obis == "0.0.15.0.0.255":
                billing_date_str = ""
                raw_val = self.raw_data.get("SAS-Billing Date")
                if raw_val and isinstance(raw_val, list) and raw_val[0]:
                    billing_date_str = raw_val[0]
                
                try:
                    # Manually parse string to ignore invalid month/year
                    # Expected format: "HH:MM:SS dd/mm/YYYY"
                    parts = billing_date_str.split(' ')
                    time_part = parts[0]
                    date_part = parts[1]
                    
                    day = int(date_part.split('/')[0])
                    
                    # Re-create a temporary datetime object with a valid month/year,
                    # as the formatter only needs the day and time.
                    # We use 1900-01 as a placeholder month/year.
                    temp_dt_obj = datetime.strptime(f'1900-01-{day} {time_part}', '%Y-%m-%d %H:%M:%S')

                    # Use the existing utility function to get the final formatted string
                    formatted_val = format_billing_schedule(temp_dt_obj)

                except (ValueError, IndexError, TypeError):
                    # If parsing fails for any reason, it remains "Not Set"
                    formatted_val = "Not Set"
            elif obis in data_map:
                obj = data_map[obis]
                attr = next((a for a in obj.get("attributes", []) if a.get("id") == 2), None)
                if attr:
                    raw_value = attr.get("value")
                    if obis in ["1.0.0.8.0.255", "1.0.0.8.4.255"]:
                        try:
                            minutes = int(raw_value) // 60
                            formatted_val = f"{minutes} min"
                        except (ValueError, TypeError):
                            formatted_val = self.format_value(raw_value)
                    else:
                        formatted_val = self.format_value(raw_value)

            self.prog_tree.insert("", tk.END, values=(param_name, obis, formatted_val))

    def populate_additional_params_tab(self):
        self.additional_params_tree.delete(*self.additional_params_tree.get_children())
        data_map = {o.get("logicalName"): o for o in self.data}

        for obis in ADDITIONAL_PARAMS_OBIS_ORDER:
            if obis not in data_map:
                continue
            
            obj = data_map[obis]
            attr = next((a for a in obj.get("attributes", []) if a.get("id") == 2), None)
            if not attr:
                continue

            raw_value_obj = attr.get("value")
            param_name = PROFILE_OBIS_MAP.get(obis, obis)
            
            formatted_val = self.format_value(raw_value_obj)
            raw_val_str = str(raw_value_obj.get("value") if isinstance(raw_value_obj, dict) else raw_value_obj)

            if obis == "0.0.94.96.19.255": # Metering Mode
                if raw_val_str == "0":
                    formatted_val = "Forwarded only Metering Mode"
                elif raw_val_str == "1":
                    formatted_val = "Net Metering Mode"
            elif obis == "0.0.94.96.20.255": # Payment Mode
                if raw_val_str == "0":
                    formatted_val = "Postpaid Meter"
                elif raw_val_str == "1":
                    formatted_val = "Pre-paid Meter"
            elif obis in ["0.0.94.96.21.255", "0.0.94.96.23.255", "0.0.94.96.24.255"]: # Amount fields
                try:
                    formatted_val = f"{float(formatted_val):.2f}"
                except (ValueError, TypeError):
                    pass
            elif obis in ["0.0.94.96.22.255", "0.0.94.96.25.255"] and formatted_val == "NA":
                formatted_val = "00-00-0000 00:00:00"

            self.additional_params_tree.insert("", tk.END, values=(param_name, obis, formatted_val))
        
        # Add custom parameters read from the .out file's raw_data
        for param_name in CUSTOM_ADDITIONAL_PARAMS:
            raw_val_list = self.raw_data.get(param_name)
            
            if param_name == "Server IP Address":
                obis_code = "0.0.25.9.0.255"
                # The raw_val_list is like: ['1', '[2402:3a80...]:4059', '0']
                if raw_val_list and isinstance(raw_val_list, list) and len(raw_val_list) > 1:
                    address_with_port = raw_val_list[1]
                    final_ip = address_with_port
                    port = "N/A"
                    try:
                        # First, strip any outer quotes from the whole string
                        cleaned_address = address_with_port.strip('\'"')
                        
                        # Then, split the IP and port
                        parts = cleaned_address.rsplit(':', 1)
                        if len(parts) == 2:
                            ip_part, port_part = parts
                            # The IP part may still have brackets
                            final_ip = ip_part.strip('[]')
                            port = port_part
                        else:
                            # Handle case with no port, just strip brackets
                            final_ip = cleaned_address.strip('[]')
                    except (IndexError, AttributeError):
                        # Fallback if parsing fails, just clean the whole string
                        final_ip = address_with_port.strip('\'"[]')
                    
                    self.additional_params_tree.insert("", tk.END, values=(param_name, obis_code, final_ip))
                    self.additional_params_tree.insert("", tk.END, values=("Port", obis_code, port))
                
                elif raw_val_list: # Fallback for other formats
                     self.additional_params_tree.insert("", tk.END, values=(param_name, obis_code, ",".join(raw_val_list)))
            
            elif param_name == "Meter IP Address":
                obis_code = "0.0.25.7.0.255"
                if raw_val_list and isinstance(raw_val_list, list):
                    formatted_val = ",".join(raw_val_list)
                    self.additional_params_tree.insert("", tk.END, values=(param_name, obis_code, formatted_val))


    def get_raw_list(self, key):
        """Gets a list of values for a given key from the raw_data dictionary."""
        return self.raw_data.get(key, [])

    def populate_tod_tab(self):
        self.activation_date_tree.delete(*self.activation_date_tree.get_children())
        for notebook in [self.active_season_notebook, self.passive_season_notebook]:
            for tab in list(notebook.tabs()):
                notebook.forget(tab)

        if not self.raw_data:
            return

        activation_date_list = self.get_raw_list("TOD-Activate-Date")
        if activation_date_list:
            formatted_date = self.format_value(activation_date_list[0])
            self.activation_date_tree.insert("", "end", values=("Activation Date", formatted_date))

        self._populate_calendar_view(is_active=True)
        self._populate_calendar_view(is_active=False)

    def _populate_calendar_view(self, is_active):
        if is_active:
            s_key, w_key, d_key = "TOD-Season-Active", "TOD-week-Active", "TOD-Active"
            notebook = self.active_season_notebook
        else:
            s_key, w_key, d_key = "TOD-Season-Passive", "TOD-Week-Passive", "TOD-Passive"
            notebook = self.passive_season_notebook
        
        all_seasons = [parse_season_profile(s) for s in self.get_raw_list(s_key)]
        all_weeks = {w['name']: w for w in [parse_week_profile(s) for s in self.get_raw_list(w_key)]}
        
        all_day_profiles = {}
        for day_str in self.get_raw_list(d_key):
            day_actions = parse_tod_day_profile(day_str)
            if day_actions:
                day_id = day_actions[0]['day_id']
                all_day_profiles[day_id] = day_actions
        
        for season in all_seasons:
            season_tab_frame = ttk.Frame(notebook, padding=5)
            notebook.add(season_tab_frame, text=season['name'])
            
            tk.Label(season_tab_frame, text="Season Profile", font=("Arial", 10, "bold"), fg="white", bg="#3C3C3C").pack(fill="x", anchor='w', pady=(5,0))
            season_cols = ("Season Name", "Start Date Time", "Week Name")
            season_tree, s_container = self.create_table(season_tab_frame, season_cols, height=1, v_scroll=False, h_scroll=False)
            season_tree.column("Season Name", width=200, anchor="w")
            season_tree.column("Start Date Time", width=250, anchor="center")
            season_tree.heading("Start Date Time", anchor="center")
            season_tree.column("Week Name", width=200, anchor="w")
            s_container.pack(fill="x", pady=(1, 10))

            tk.Label(season_tab_frame, text="Week Profile", font=("Arial", 10, "bold"), fg="white", bg="#3C3C3C").pack(fill="x", anchor='w', pady=(5,0))
            week_cols = ("Week Name",) + tuple(f"Day {i}" for i in range(1, 8))
            week_tree, w_container = self.create_table(season_tab_frame, week_cols, height=1, v_scroll=False, h_scroll=False)
            week_tree.column("Week Name", width=120, anchor="w")
            for i in range(1, 8):
                col_name = f"Day {i}"
                week_tree.column(col_name, width=40, anchor="center")
                week_tree.heading(col_name, anchor="center")
            w_container.pack(fill="x", pady=(1, 10))

            tk.Label(season_tab_frame, text="Day Profiles", font=("Arial", 10, "bold"), fg="white", bg="#3C3C3C").pack(fill="x", anchor='w', pady=(5,0))
            day_tree, d_container = self.create_table(season_tab_frame, ("Day ID", "Start Time", "OBIS", "Script ID"), height=8, v_scroll=True, h_scroll=False)
            d_container.pack(fill="x", expand=False, pady=(1,0))

            season_tree.insert("", "end", values=(season["name"], season["datetime_str"], season["week_name"]))

            week_name_for_season = season.get("week_name")
            week_info = all_weeks.get(week_name_for_season)
            
            if week_info:
                week_tree.insert("", "end", values=(week_info["name"], *week_info["days"]))
                day_ids_for_week = set(week_info.get("days", []))
                
                added_day_ids = set()
                for day_id in day_ids_for_week:
                    if day_id in all_day_profiles and day_id not in added_day_ids:
                        for action in all_day_profiles[day_id]:
                            day_tree.insert("", "end", values=(action["day_id"], action["start_time"], action["obis"], action["script_id"]))
                        added_day_ids.add(day_id)


    def populate_event_log(self):
        self.event_log_tree.delete(*self.event_log_tree.get_children())
        EVENT_CATEGORY_MAP = {"0.0.99.98.0.255": "Voltage", "0.0.99.98.1.255": "Current", "0.0.99.98.2.255": "Power Failure", "0.0.99.98.3.255": "Transaction", "0.0.99.98.4.255": "Other", "0.0.99.98.5.255": "Non-Rollover", "0.0.99.98.6.255": "Control"}
        event_log_objects = [o for o in self.data if EVENT_LOG_REGEX.match(o.get("logicalName", ""))]
        if not event_log_objects: return
        
        event_param_objects = next((a.get("value") for e in event_log_objects for a in e.get("attributes", []) if a.get("id") == 3 and len(a.get("value", [])) > 2), [])
        
        param_headers = []
        if event_param_objects:
            for item_obj in event_param_objects[2:]:
                obis = item_obj["logicalName"]
                name = PROFILE_OBIS_MAP.get(obis, obis)
                unit = get_unit_from_name(name)
                if unit:
                    header = f"{name} ({unit})"
                else:
                    header = f"{name}"
                param_headers.append(header)
        
        final_headers = [
            "Date and Time of event",
            "Event Code",
            "Duration (d.HH.mm.ss)",
            "Event Name"
        ] + param_headers
        self.event_log_tree["columns"] = final_headers
        for col in final_headers:
            width = 100 if "Event Code" in col else 350 if "Event Name" in col else 175
            self.event_log_tree.heading(col, text=col, command=lambda _c=col: self.treeview_sort_column(self.event_log_tree, _c, False), anchor="w")
            self.event_log_tree.column(col, anchor="w", width=width)

        categorized_events = defaultdict(list)
        for obj in event_log_objects:
            category = EVENT_CATEGORY_MAP.get(obj.get("logicalName"), "Other") + " Events"
            buffer = next((a.get("value") for a in obj.get("attributes", []) if a.get("id") == 2), [])
            if not isinstance(buffer, list): continue
            for row in buffer:
                if not isinstance(row, list) or len(row) < 2: continue
                try:
                    ts_str = self.format_value(row[0])
                    ts_dt = None
                    
                    # NEW: Flexible timestamp parsing to handle both formats
                    try:
                        # First, try the format with dashes (e.g., from "our" files)
                        ts_dt = datetime.strptime(ts_str, '%d-%m-%Y %H:%M:%S')
                    except ValueError:
                        # If that fails, try the format with slashes (e.g., from "sands" files)
                        ts_dt = datetime.strptime(ts_str, '%d/%m/%Y %H:%M:%S')

                    # If a valid datetime object was created, add the event
                    if ts_dt:
                        categorized_events[category].append({"ts": ts_dt, "id": int(row[1]), "params": row[2:]})

                except (ValueError, TypeError, IndexError): 
                    continue # Silently skip rows that have other malformed data

        for category, event_list in sorted(categorized_events.items()):
            if not event_list: continue
            
            category_header_values = ["", "", "", category] + [""] * len(param_headers)
            category_id = self.event_log_tree.insert("", tk.END, values=category_header_values, tags=('category_header',), open=True)

            all_events_in_category = sorted(event_list, key=lambda x: x["ts"]); open_events, grouped_by_name = {}, defaultdict(list)
            for event in all_events_in_category:
                event_name = EVENT_ID_MAP.get(event["id"], f"Unknown: {event['id']}"); tag = 'occurrence' if "Occurrence" in event_name else 'restoration' if "Restoration" in event_name else ''
                base_name, duration_str = event_name.replace(" - Occurrence", "").replace(" - Restoration", ""), "--"
                if "Occurrence" in event_name: open_events[base_name] = event["ts"]
                elif "Restoration" in event_name and base_name in open_events:
                    delta = event["ts"] - open_events.pop(base_name); days, rem = divmod(delta.total_seconds(), 86400); h, rem = divmod(rem, 3600); m, s = divmod(rem, 60)
                    duration_str = f"{int(days)}d {int(h):02}:{int(m):02}:{int(s):02}"
                formatted_params = []
                for i, p_val in enumerate(event["params"]):
                    scaler = event_param_objects[i+2].get("scaler", 0) if event_param_objects and (i+2) < len(event_param_objects) else 0
                    formatted_p = self.format_value({"value": p_val, "scaler": scaler})
                    if i < len(param_headers) and "Active Energy" in param_headers[i]:
                        try:
                            formatted_p = f"{float(formatted_p) / 1000:.3f}"
                        except (ValueError, TypeError):
                            pass
                    formatted_params.append(formatted_p)
                padded_params = (formatted_params + [""] * len(param_headers))[:len(param_headers)]
                
                row_values = (self.format_value(event["ts"]), event["id"], duration_str, event_name, *padded_params)
                grouped_by_name[base_name].append({'values': row_values, 'tags': (tag,)})

            for base_name, rows in sorted(grouped_by_name.items()):
                is_paired_event_type = any('occurrence' in row.get('tags', ()) or 'restoration' in row.get('tags', ()) for row in rows)
                
                if is_paired_event_type:
                    count = sum(1 for row in rows if 'occurrence' in row.get('tags', ()))
                else:
                    count = len(rows)

                header_values = ["", "", "", f"{base_name} ({count})"] + [""] * len(param_headers)
                group_id = self.event_log_tree.insert(category_id, tk.END, values=header_values, tags=('group_header',), open=True)
                for row_data in reversed(rows): self.event_log_tree.insert(group_id, tk.END, values=row_data['values'], tags=row_data['tags'])

    def populate_available_profiles(self):
        self.profiles_listbox.delete(0, tk.END)
        
        ordered_profile_names = [
            "Instantaneous Profile",
            "Billing Profile",
            "Block Load Profile",
            "Daily Load Profile"
        ]

        all_available_profiles = {}
        for obj in self.data:
            ln = obj.get("logicalName")
            if (obj.get("objectType") == "PROFILE_GENERIC" and
                ln not in EXCLUDED_PROFILES and
                ln not in STATIC_OBIS_MAP["nameplate"] and
                ln not in STATIC_OBIS_MAP["programmable"] and
                not EVENT_LOG_REGEX.match(ln)):
                display_name = PROFILE_NAME_MAP.get(ln, ln)
                all_available_profiles[display_name] = ln

        for name in ordered_profile_names:
            if name in all_available_profiles:
                self.profiles_listbox.insert(tk.END, name)
                del all_available_profiles[name]

        for name in sorted(all_available_profiles.keys()):
            self.profiles_listbox.insert(tk.END, name)
                       
    def treeview_sort_column(self, tv, col, reverse):
        l = [(tv.set(k, col), k) for k in tv.get_children('')]
        try: l.sort(key=lambda t: float(str(t[0]).replace(',','')), reverse=reverse)
        except (ValueError, TypeError): l.sort(key=lambda t: str(t[0]), reverse=reverse)
        for index, (val, k) in enumerate(l): tv.move(k, '', index)
        tv.heading(col, command=lambda: self.treeview_sort_column(tv, col, not reverse))