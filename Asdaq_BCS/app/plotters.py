    # app/plotters.py

import tkinter as tk
import traceback
from datetime import datetime
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.lines import Line2D

from .constants import PROFILE_OBIS_MAP

class ReportPlotter:
    def __init__(self, viewer):
        """
        Initializes the plotter with a reference to the main ReportViewer instance.
        
        Args:
            viewer: The ReportViewer instance.
        """
        self.viewer = viewer

    def create_load_profile_graph(self, capture_objects, buffer_data):
        """
        Creates and embeds the Load Profile graph into the viewer's graph_frame.
        """
        if self.viewer.canvas_widget: 
            self.viewer.canvas_widget.get_tk_widget().destroy()
        
        # Mandatory plot data
        try:
            ts_idx = next(i for i, o in enumerate(capture_objects) if o["logicalName"] == "0.0.1.0.0.255")
            ap_obj = next(o for o in capture_objects if o["logicalName"] == "1.0.1.29.0.255"); ap_idx = capture_objects.index(ap_obj)
            v_obj = next(o for o in capture_objects if o["logicalName"] == "1.0.12.27.0.255"); v_idx = capture_objects.index(v_obj)
        except (ValueError, StopIteration):
            self.viewer.log_to_console("Could not find required OBIS codes (Time, Energy, Voltage) for plotting.")
            return

        # Optional plot data
        c_obj, c_idx = None, None
        try:
            c_obj = next(o for o in capture_objects if o["logicalName"] == "1.0.11.27.0.255")
            c_idx = capture_objects.index(c_obj)
        except (ValueError, StopIteration):
            self.viewer.log_to_console("Avg Current data not found. Plotting without it.")

        timestamps, active_energy, voltage, avg_current = [], [], [], []
        for row in buffer_data:
            if not isinstance(row, list): continue
            try:
                timestamps.append(datetime.strptime(self.viewer.format_value(row[ts_idx]), '%d-%m-%Y %H:%M:%S'))
                ap_value = float(self.viewer.format_value({"value": row[ap_idx], "scaler": ap_obj.get("scaler")})) / 1000
                v_value = float(self.viewer.format_value({"value": row[v_idx], "scaler": v_obj.get("scaler")}))
                active_energy.append(ap_value)
                voltage.append(v_value)
                
                if c_idx is not None:
                    c_value = float(self.viewer.format_value({"value": row[c_idx], "scaler": c_obj.get("scaler")}))
                    avg_current.append(c_value)
            except (ValueError, IndexError): 
                continue
        if not timestamps: return
        
        # Dynamically create plots based on available data
        if avg_current:
            fig = Figure(figsize=(10, 8), dpi=100, facecolor="#3C3C3C")
            fig.suptitle("Load Profile Analysis", color="white")
            ax1 = fig.add_subplot(311)
            ax2 = fig.add_subplot(312, sharex=ax1)
            ax3 = fig.add_subplot(313, sharex=ax1)
            
            ax3.plot(timestamps, avg_current, label="Avg Current (A)", color="#FFD700")
            ax3.set_xlabel("Timestamp", color="white")
            ax3.set_ylabel("Current (A)", color="white")
            ax3.tick_params(axis='y', labelcolor="white")
            ax3.tick_params(axis='x', labelcolor="gray")
            ax3.set_facecolor("#2E2E2E")
            ax3.legend()
        else:
            fig = Figure(figsize=(10, 6), dpi=100, facecolor="#3C3C3C")
            fig.suptitle("Load Profile Analysis", color="white")
            ax1 = fig.add_subplot(211)
            ax2 = fig.add_subplot(212, sharex=ax1)
            ax2.set_xlabel("Timestamp", color="white")

        ax1.plot(timestamps, active_energy, label="Energy (kWh)", color="#00AEEF")
        ax1.set_ylabel("Energy (kWh)", color="white")
        ax1.tick_params(axis='y', labelcolor="white")
        ax1.tick_params(axis='x', labelcolor="gray")
        ax1.set_facecolor("#2E2E2E")
        ax1.legend()

        ax2.plot(timestamps, voltage, label="Avg Voltage R-Ph (V)", color="#90EE90")
        ax2.set_ylabel("Voltage (V)", color="white")
        ax2.tick_params(axis='y', labelcolor="white")
        ax2.tick_params(axis='x', labelcolor="gray")
        ax2.set_facecolor("#2E2E2E")
        ax2.legend()
        
        fig.tight_layout(rect=[0, 0.03, 1, 0.95])
        
        self.viewer.canvas_widget = FigureCanvasTkAgg(fig, master=self.viewer.graph_frame)
        toolbar = NavigationToolbar2Tk(self.viewer.canvas_widget, self.viewer.graph_frame, pack_toolbar=False)
        toolbar.config(background="#2E2E2E")
        for button in toolbar.winfo_children():
            button.config(background="#2E2E2E")
        toolbar.update()
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.viewer.canvas_widget.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.viewer.canvas_widget.draw()
        
        self.viewer.display_notebook.add(self.viewer.graph_frame, text="Graph")

    def create_phasor_diagram(self, profile_obj):
        """
        Creates and embeds the Phasor Diagram graph into the viewer's phasor_frame.
        """
        if self.viewer.phasor_canvas_widget:
            self.viewer.phasor_canvas_widget.get_tk_widget().destroy()
            self.viewer.phasor_canvas_widget = None
        for widget in self.viewer.phasor_frame.winfo_children():
            widget.destroy()

        try:
            self.viewer.display_notebook.add(self.viewer.phasor_frame, text="Phasor Diagram")
        except tk.TclError:
            self.viewer.display_notebook.select(self.viewer.phasor_frame)

        try:
            attrs = profile_obj.get("attributes", [])
            capture_objects = next((a.get("value") for a in attrs if a.get("id") == 3), [])
            buffer_data_list = next((a.get("value") for a in attrs if a.get("id") == 2), [])
            if not all([capture_objects, buffer_data_list]):
                raise ValueError("Instantaneous profile is empty or missing core data.")

            phasor_data = {}
            target_obis = {
                "VR": "1.0.32.7.0.255", "VY": "1.0.52.7.0.255", "VB": "1.0.72.7.0.255",
                "IR": "1.0.31.7.0.255", "IY": "1.0.51.7.0.255", "IB": "1.0.71.7.0.255",
                "V": "1.0.12.7.0.255", "I": "1.0.11.7.0.255", "PF": "1.0.13.7.0.255"
            }
            obis_to_name = {v: k for k, v in target_obis.items()}
            data_row = buffer_data_list[0] if buffer_data_list else []
            for i, cap_obj in enumerate(capture_objects):
                obis = cap_obj.get("logicalName")
                if obis in obis_to_name:
                    name = obis_to_name[obis]
                    raw_value = data_row[i] if i < len(data_row) else "0"
                    scaler = cap_obj.get("scaler")
                    phasor_data[name] = float(self.viewer.format_value({"value": raw_value, "scaler": scaler}))
            
            volt_keys = [k for k in phasor_data if k.startswith('V')]
            curr_keys = [k for k in phasor_data if k.startswith('I')]
            if not volt_keys and not curr_keys:
                raise ValueError("No Voltage or Current OBIS codes found in the profile.")

            is_three_phase = "VR" in phasor_data
            angles_rad, plot_notes = {}, []
            if is_three_phase:
                angles_deg = {'V': {'R': 0, 'Y': -120, 'B': 120}, 'I': {'R': 0, 'Y': -120, 'B': 120}}
                for name in phasor_data:
                    if name == 'PF': continue
                    type_key, phase_key = name[0], name[1]
                    angles_rad[name] = np.deg2rad(angles_deg[type_key][phase_key])
                plot_notes.append("Note: 3-Phase angles are fixed. Current angle derived from PF is not used.")
            else:
                if 'V' in volt_keys: angles_rad['V'] = 0
                if 'I' in curr_keys:
                    pf = phasor_data.get('PF', 1.0)
                    current_angle = -np.arccos(np.clip(pf, -1.0, 1.0))
                    angles_rad['I'] = current_angle
                    plot_notes.append(f"Note: Current angle ({np.rad2deg(current_angle):.1f}°) derived from PF.")

            pf_val = phasor_data.get('PF', 'N/A')
            try:
                pf_str = f"{float(pf_val):.3f}"
            except (ValueError, TypeError):
                pf_str = "N/A"

            fig = Figure(figsize=(8, 7), dpi=100, facecolor="#3C3C3C")
            fig.suptitle(f"Phasor Diagram (PF: {pf_str})", color="white", fontsize=14)
            ax = fig.add_subplot(1, 1, 1, polar=True)
            ax.set_facecolor("#2E2E2E")

            all_magnitudes = [phasor_data.get(k, 0) for k in volt_keys + curr_keys]
            max_mag = max(all_magnitudes) if all_magnitudes and max(all_magnitudes) > 0 else 1.0
            ax.set_ylim(0, max_mag * 1.4)
            ax.set_yticklabels([])

            for key in volt_keys:
                angle, magnitude = angles_rad.get(key, 0), phasor_data.get(key, 0)
                ax.annotate('', xy=(angle, magnitude), xytext=(angle, 0), arrowprops=dict(facecolor='#00AEEF', edgecolor='#00AEEF', width=1, headwidth=10))
                ax.annotate(f'{key}: {magnitude:.2f}V', xy=(angle, magnitude), xytext=(angle, magnitude * 1.15), color='white', ha='center', va='center', fontsize=9)

            for key in curr_keys:
                angle, magnitude = angles_rad.get(key, 0), phasor_data.get(key, 0)
                ax.annotate('', xy=(angle, magnitude), xytext=(angle, 0), arrowprops=dict(facecolor='#FFD700', edgecolor='#FFD700', width=1, headwidth=10))
                ax.annotate(f'{key}: {magnitude:.2f}A', xy=(angle, magnitude), xytext=(angle, magnitude * 1.15), color='white', ha='center', va='center', fontsize=9)

            legend_elements = [Line2D([0], [0], color='#00AEEF', lw=4, label='Voltage'),
                               Line2D([0], [0], color='#FFD700', lw=4, label='Current')]
            legend = ax.legend(handles=legend_elements, loc='upper right', bbox_to_anchor=(1.25, 1.1))
            for text in legend.get_texts():
                text.set_color("white")
            frame = legend.get_frame()
            frame.set_facecolor('#3C3C3C')
            frame.set_edgecolor('gray')

            ax.grid(color='gray', linestyle='--', linewidth=0.5)
            ax.tick_params(axis='x', colors='white')
            ax.set_thetagrids(range(0, 360, 30))

            for i, note in enumerate(plot_notes):
                fig.text(0.5, 0.05 - (i * 0.03), note, ha='center', color='gray', style='italic', fontsize=8)
            
            fig.tight_layout(rect=[0, 0.08, 1, 0.92])
            
            self.viewer.phasor_canvas_widget = FigureCanvasTkAgg(fig, master=self.viewer.phasor_frame)
            self.viewer.phasor_canvas_widget.draw()
            self.viewer.phasor_canvas_widget.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        except Exception:
            error_info = traceback.format_exc()
            error_label = tk.Label(self.viewer.phasor_frame,
                                    text=f"Could not render phasor diagram.\n\nReason:\n{error_info}",
                                    wraplength=self.viewer.phasor_frame.winfo_width() - 40,
                                    justify="left", foreground="#FF9999", background="#2E2E2E")
            error_label.pack(pady=20, padx=20, fill='both', expand=True)
            self.viewer.log_to_console(f"ERROR rendering phasor diagram:\n{error_info}")