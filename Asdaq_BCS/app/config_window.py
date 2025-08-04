# app/config_window.py

import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, time
# NEW: Import for DateEntry widget
from tkcalendar import DateEntry
from gurux_dlms.GXDateTime import GXDateTime, GXTimeZone
from gurux_dlms.enums import DateTimeSkips
from gurux_dlms.objects.GXDLMSSeasonProfile import GXDLMSSeasonProfile
from gurux_dlms.objects.GXDLMSWeekProfile import GXDLMSWeekProfile
from gurux_dlms.objects.GXDLMSDayProfile import GXDLMSDayProfile
from gurux_dlms.objects.GXDLMSDayProfileAction import GXDLMSDayProfileAction


class ConfigWindow(tk.Toplevel):
    def __init__(self, parent, main_app):
        super().__init__(parent)
        self.main_app = main_app
        self.title("Configuration")
        
        parent_x = parent.winfo_x()
        parent_y = parent.winfo_y()
        win_width = 800
        win_height = 650
        x = parent_x + (parent.winfo_width() // 2) - (win_width // 2)
        y = parent_y + (parent.winfo_height() // 2) - (win_height // 2)
        self.geometry(f'{win_width}x{win_height}+{x}+{y}')
        self.resizable(False, False)

        self.configure(bg="#2E2E2E")
        self.transient(parent)
        self.grab_set()

        self.buttons_to_disable = []

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self.rtc_tab = ttk.Frame(self.notebook, padding="10")
        self.periods_tab = ttk.Frame(self.notebook, padding="10")
        self.billing_tab = ttk.Frame(self.notebook, padding="10")
        self.tod_tab = ttk.Frame(self.notebook, padding="10")

        self.notebook.add(self.rtc_tab, text="RTC")
        self.notebook.add(self.periods_tab, text="Demand & Profile Periods")
        self.notebook.add(self.billing_tab, text="Billing Date")
        self.notebook.add(self.tod_tab, text="Time of Day (TOD)")

        self._setup_rtc_tab()
        self._setup_periods_tab()
        self._setup_billing_tab()
        self._setup_tod_tab()

    def _setup_rtc_tab(self):
        frame = self.rtc_tab
        rtc_frame = tk.LabelFrame(frame, text=" Set Meter Date & Time ", bg="#2E2E2E", fg="white", padx=10, pady=10)
        rtc_frame.pack(fill="x", pady=10)
        
        ttk.Label(rtc_frame, text="New Date/Time:", background="#2E2E2E", foreground="white").pack(side="left")
        
        self.rtc_entry_var = tk.StringVar(value=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        self.rtc_entry = ttk.Entry(rtc_frame, textvariable=self.rtc_entry_var, width=25)
        self.rtc_entry.pack(side="left", padx=5, expand=True)
        
        button_frame = tk.Frame(frame, bg="#2E2E2E", pady=10)
        button_frame.pack(fill="x")
        
        self.set_rtc_button = ttk.Button(button_frame, text="Set Time", command=self.set_meter_time)
        self.set_rtc_button.pack(side="right", padx=(5, 0))
        
        self.read_rtc_button = ttk.Button(button_frame, text="Read Time", command=self.read_meter_time)
        self.read_rtc_button.pack(side="right")
        
        self.buttons_to_disable.extend([self.set_rtc_button, self.read_rtc_button])

    def _setup_periods_tab(self):
        frame = self.periods_tab
        
        dip_frame = tk.LabelFrame(frame, text=" Demand Integration Period (DIP) ", bg="#2E2E2E", fg="white", padx=10, pady=10)
        dip_frame.pack(fill="x", pady=10)
        
        ttk.Label(dip_frame, text="Period (minutes):", background="#2E2E2E", foreground="white").pack(side="left", padx=(0,5))
        self.dip_var = tk.StringVar(value="15")
        self.dip_entry = ttk.Combobox(dip_frame, textvariable=self.dip_var, values=["15", "30"])
        self.dip_entry.pack(side="left", padx=5)
        self.set_dip_button = ttk.Button(dip_frame, text="Set DIP", command=self.set_dip)
        self.set_dip_button.pack(side="left", padx=5)
        self.read_dip_button = ttk.Button(dip_frame, text="Read DIP", command=self.read_dip)
        self.read_dip_button.pack(side="left", padx=5)
        
        pcp_frame = tk.LabelFrame(frame, text=" Profile Capture Period (PCP) ", bg="#2E2E2E", fg="white", padx=10, pady=10)
        pcp_frame.pack(fill="x", pady=10)
        
        ttk.Label(pcp_frame, text="Period (minutes):", background="#2E2E2E", foreground="white").pack(side="left", padx=(0,5))
        self.pcp_var = tk.StringVar(value="30")
        self.pcp_entry = ttk.Combobox(pcp_frame, textvariable=self.pcp_var, values=["15", "30"])
        self.pcp_entry.pack(side="left", padx=5)
        self.set_pcp_button = ttk.Button(pcp_frame, text="Set PCP", command=self.set_pcp)
        self.set_pcp_button.pack(side="left", padx=5)
        self.read_pcp_button = ttk.Button(pcp_frame, text="Read PCP", command=self.read_pcp)
        self.read_pcp_button.pack(side="left", padx=5)
        
        self.buttons_to_disable.extend([self.set_dip_button, self.read_dip_button, self.set_pcp_button, self.read_pcp_button])

    def _setup_billing_tab(self):
        frame = self.billing_tab
        billing_frame = tk.LabelFrame(frame, text=" Set Billing Date ", bg="#2E2E2E", fg="white", padx=10, pady=10)
        billing_frame.pack(fill="x", pady=10)

        button_frame = tk.Frame(billing_frame, bg="#2E2E2E")
        button_frame.pack(side="right", padx=(10, 0))

        ttk.Label(billing_frame, text="Date (DD):", background="#2E2E2E", foreground="white").pack(side="left", padx=(0,5))
        self.billing_day_var = tk.StringVar(value="1")
        self.billing_day_entry = ttk.Entry(billing_frame, textvariable=self.billing_day_var, width=10)
        self.billing_day_entry.pack(side="left", padx=5)
        
        self.set_billing_button = ttk.Button(button_frame, text="Set Billing Date", command=self.set_billing_date)
        self.set_billing_button.pack(side="top", fill="x")
        
        self.read_billing_button = ttk.Button(button_frame, text="Read Billing Date", command=self.read_billing_date)
        self.read_billing_button.pack(side="top", fill="x", pady=(5,0))

        ttk.Label(frame, text="Note: This sets a recurring monthly schedule for the specified day at midnight (00:00).", 
                  wraplength=600-40, justify="left", background="#2E2E2E", foreground="gray").pack(pady=10)
        
        action_frame = tk.LabelFrame(frame, text=" Other Meter Actions ", bg="#2E2E2E", fg="white", padx=10, pady=10)
        action_frame.pack(fill="x", pady=(10,0))
        
        self.md_reset_button = ttk.Button(action_frame, text="MD Reset", command=self.perform_md_reset)
        self.md_reset_button.pack(side="left")

        self.buttons_to_disable.extend([self.set_billing_button, self.read_billing_button, self.md_reset_button])

    def _setup_tod_tab(self):
        frame = self.tod_tab
        
        top_frame = tk.Frame(frame, bg="#2E2E2E")
        top_frame.pack(fill="x", pady=(0, 10))

        settings_frame = ttk.LabelFrame(top_frame, text=" General Settings ")
        settings_frame.pack(side="left", fill="x", expand=True)
        
        ttk.Label(settings_frame, text="Calendar Name:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.tod_calendar_name_var = tk.StringVar(value="DefaultTOD")
        ttk.Entry(settings_frame, textvariable=self.tod_calendar_name_var).grid(row=0, column=1, sticky="ew", padx=5, pady=2)
        
        ttk.Label(settings_frame, text="Number of Seasons:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.tod_season_count_var = tk.StringVar(value="1")
        self.tod_season_count_combo = ttk.Combobox(settings_frame, textvariable=self.tod_season_count_var, values=["1", "2", "3", "4"], state="readonly")
        self.tod_season_count_combo.grid(row=1, column=1, sticky="w", padx=5, pady=2)
        
        activation_frame = ttk.LabelFrame(top_frame, text=" Activation Time ")
        activation_frame.pack(side="left", fill="y", padx=(10, 0))

        ttk.Label(activation_frame, text="Date (Future):").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.tod_activation_date = DateEntry(activation_frame, date_pattern='yyyy-mm-dd', width=12)
        self.tod_activation_date.grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(activation_frame, text="Time (HH:MM):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.tod_activation_time_var = tk.StringVar(value="00:00")
        ttk.Entry(activation_frame, textvariable=self.tod_activation_time_var, width=8).grid(row=1, column=1, sticky="w", padx=5, pady=2)
        
        self.tod_notebook = ttk.Notebook(frame)
        self.tod_notebook.pack(fill="both", expand=True, pady=5)
        
        self.season_frames = {}
        for i in range(1, 5):
            season_tab = ttk.Frame(self.tod_notebook, padding="10")
            self._create_season_ui(season_tab, i)
            if i > 1:
                self.tod_notebook.add(season_tab, text=f"Season {i}", state="hidden")
            else:
                self.tod_notebook.add(season_tab, text=f"Season {i}")

        self.tod_season_count_combo.bind("<<ComboboxSelected>>", self._update_season_tabs)

        action_frame = tk.Frame(frame, bg="#2E2E2E", pady=5)
        action_frame.pack(fill="x")
        
        self.write_tod_button = ttk.Button(action_frame, text="Write TOD to Meter", command=self.set_tod)
        self.write_tod_button.pack(side="right")
        self.read_tod_button = ttk.Button(action_frame, text="Read TOD from Meter", command=self.read_tod)
        self.read_tod_button.pack(side="right", padx=(0, 10))

        self.buttons_to_disable.extend([self.write_tod_button, self.read_tod_button])
        
    def _create_season_ui(self, parent, season_num):
        top_details_frame = tk.Frame(parent, bg="#2E2E2E")
        top_details_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(top_details_frame, text="Season Start:").grid(row=0, column=0, padx=(0, 5), sticky="w")
        season_start_entry = DateEntry(top_details_frame, date_pattern='yyyy-mm-dd', width=12)
        season_start_entry.grid(row=0, column=1, sticky="w")
        month_map = {1:1, 2:4, 3:7, 4:10}
        default_date = datetime(datetime.now().year, month_map[season_num], 1)
        season_start_entry.set_date(default_date)

        ttk.Label(top_details_frame, text="Week Profile Name:").grid(row=0, column=2, padx=(20, 5), sticky="w")
        week_name_var = tk.StringVar(value=f"WEEK-{season_num}")
        week_name_entry = ttk.Entry(top_details_frame, textvariable=week_name_var)
        week_name_entry.grid(row=0, column=3, sticky="w")
        
        day_profiles_frame = ttk.LabelFrame(parent, text=f"Day Profiles for Season {season_num}")
        day_profiles_frame.pack(fill="both", expand=True)
        
        # This Day ID is what links the week profile to this day profile.
        ttk.Label(day_profiles_frame, text="Day Profile ID:").pack(side="top", anchor="w", padx=5)
        day_id_var = tk.StringVar(value=str(season_num)) # Default to season number
        ttk.Entry(day_profiles_frame, textvariable=day_id_var, width=5).pack(side="top", anchor="w", padx=5, pady=(0, 10))

        cols = ("Start Hour", "Start Minute", "Tariff ID")
        day_actions_tree = ttk.Treeview(day_profiles_frame, columns=cols, show="headings", height=6)
        day_actions_tree.pack(side="top", fill="both", expand=True)
        for col in cols:
            day_actions_tree.heading(col, text=col)
            day_actions_tree.column(col, width=100, anchor="center")
            
        edit_frame = tk.Frame(day_profiles_frame, bg="#2E2E2E")
        edit_frame.pack(fill="x", pady=5, side="bottom")

        ttk.Label(edit_frame, text="Hour:").pack(side="left", padx=(0,2))
        hour_var = tk.StringVar()
        ttk.Entry(edit_frame, textvariable=hour_var, width=5).pack(side="left")

        ttk.Label(edit_frame, text="Min:").pack(side="left", padx=(5,2))
        min_var = tk.StringVar()
        ttk.Entry(edit_frame, textvariable=min_var, width=5).pack(side="left")

        ttk.Label(edit_frame, text="Tariff ID:").pack(side="left", padx=(5,2))
        id_var = tk.StringVar()
        ttk.Entry(edit_frame, textvariable=id_var, width=5).pack(side="left")

        add_button = ttk.Button(edit_frame, text="Add Row", command=lambda s=season_num: self._add_tod_row(s))
        add_button.pack(side="left", padx=(15, 5))

        delete_button = ttk.Button(edit_frame, text="Delete Selected", command=lambda s=season_num: self._delete_tod_row(s))
        delete_button.pack(side="left")

        self.season_frames[season_num] = {
            "tab": parent, "start_date": season_start_entry, "week_name": week_name_var,
            "day_id": day_id_var, "actions_tree": day_actions_tree,
            "new_hour_var": hour_var, "new_min_var": min_var, "new_id_var": id_var
        }

    def _add_tod_row(self, season_num):
        s_frame = self.season_frames[season_num]
        tree = s_frame["actions_tree"]
        try:
            hour = int(s_frame["new_hour_var"].get())
            minute = int(s_frame["new_min_var"].get())
            tariff_id = int(s_frame["new_id_var"].get())

            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError("Hour must be 0-23 and Minute must be 0-59.")

            tree.insert("", "end", values=(hour, minute, tariff_id))
            s_frame["new_hour_var"].set("")
            s_frame["new_min_var"].set("")
            s_frame["new_id_var"].set("")
        except (ValueError, TypeError) as e:
            messagebox.showerror("Input Error", f"Invalid input: {e}", parent=self)

    def _delete_tod_row(self, season_num):
        s_frame = self.season_frames[season_num]
        tree = s_frame["actions_tree"]
        selected_item = tree.focus()
        if not selected_item:
            messagebox.showwarning("Selection Error", "Please select a row in the table to delete.", parent=self)
            return
        tree.delete(selected_item)
        
    def _update_season_tabs(self, event=None):
        count = int(self.tod_season_count_var.get())
        for i in range(1, 5):
            state = "normal" if i <= count else "hidden"
            self.tod_notebook.tab(self.season_frames[i]["tab"], state=state)

    def _toggle_buttons(self, state="disabled"):
        for btn in self.buttons_to_disable:
            if btn.winfo_exists():
                btn.config(state=state)

    def read_meter_time(self):
        self._toggle_buttons("disabled")
        self.main_app.start_read_rtc_thread(self)

    def set_meter_time(self):
        datetime_str = self.rtc_entry_var.get()
        if not datetime_str:
            messagebox.showerror("Input Error", "Date/Time field cannot be empty.", parent=self)
            return
        try:
            dt_obj = datetime.strptime(datetime_str, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            messagebox.showerror("Input Error", "Invalid Date/Time format. Please use YYYY-MM-DD HH:MM:SS.", parent=self)
            return
        self._toggle_buttons("disabled")
        self.main_app.start_write_rtc_thread(dt_obj, self)
        
    def read_dip(self):
        self._toggle_buttons("disabled")
        self.main_app.start_read_register_thread("1.0.0.8.0.255", "DIP", self)

    def read_pcp(self):
        self._toggle_buttons("disabled")
        self.main_app.start_read_register_thread("1.0.0.8.4.255", "PCP", self)
        
    def set_dip(self):
        try:
            minutes = int(self.dip_var.get())
            self._toggle_buttons("disabled")
            self.main_app.start_write_register_thread("1.0.0.8.0.255", minutes * 60, "DIP", self)
        except ValueError:
            messagebox.showerror("Input Error", "DIP must be a valid number.", parent=self)

    def set_pcp(self):
        try:
            minutes = int(self.pcp_var.get())
            self._toggle_buttons("disabled")
            self.main_app.start_write_register_thread("1.0.0.8.4.255", minutes * 60, "PCP", self)
        except ValueError:
            messagebox.showerror("Input Error", "PCP must be a valid number.", parent=self)
    
    def set_billing_date(self):
        try:
            day = int(self.billing_day_var.get())
            if not (1 <= day <= 31):
                 raise ValueError("Invalid day value.")
        except (ValueError, IndexError):
            messagebox.showerror("Input Error", "Invalid billing day. Day must be 1-31.", parent=self)
            return
        
        self._toggle_buttons("disabled")
        self.main_app.start_write_billing_date_thread(day, self)

    def read_billing_date(self):
        self._toggle_buttons("disabled")
        self.main_app.start_read_billing_date_thread(self)

    def perform_md_reset(self):
        if messagebox.askyesno("Confirm MD Reset", "Are you sure you want to perform an MD Reset? This action cannot be undone.", parent=self):
            self._toggle_buttons("disabled")
            self.main_app.start_md_reset_thread(self)

    def read_tod(self):
        self._toggle_buttons("disabled")
        self.main_app.start_read_tod_thread(self)

    def populate_tod_ui(self, calendar):
        if not calendar:
            print("Received no calendar data to populate UI.")
            return

        def to_str(val):
            if isinstance(val, (bytes, bytearray)):
                try:
                    return val.decode('utf-8', errors='ignore').strip('\x00')
                except UnicodeDecodeError:
                    return val.hex()
            return str(val)

        try:
            self.tod_calendar_name_var.set(to_str(calendar.calendarNamePassive) or "")
            if calendar.time and calendar.time.value and calendar.time.value.year > 1900:
                self.tod_activation_date.set_date(calendar.time.value)
                self.tod_activation_time_var.set(calendar.time.value.strftime('%H:%M'))
            else:
                self.tod_activation_date.set_date(datetime(2000, 1, 1))
                self.tod_activation_time_var.set("00:00")

            week_to_day_id_map = {}
            if calendar.weekProfileTablePassive:
                for week in calendar.weekProfileTablePassive:
                    week_name_str = to_str(week.name)
                    week_to_day_id_map[week_name_str] = week.monday

            day_id_to_actions_map = {}
            if calendar.dayProfileTablePassive:
                for day in calendar.dayProfileTablePassive:
                    day_id_to_actions_map[day.dayId] = day.daySchedules

            if calendar.seasonProfilePassive:
                self.tod_season_count_var.set(str(len(calendar.seasonProfilePassive)))
                self._update_season_tabs()

                for i, season in enumerate(calendar.seasonProfilePassive, 1):
                    s_frame = self.season_frames.get(i)
                    if not s_frame: continue

                    if season.start and season.start.value and season.start.value.year > 1900:
                        s_frame["start_date"].set_date(season.start.value)
                    s_frame["week_name"].set(to_str(season.weekName))

                    for item in s_frame["actions_tree"].get_children():
                        s_frame["actions_tree"].delete(item)
                    
                    day_id = week_to_day_id_map.get(to_str(season.weekName))
                    s_frame["day_id"].set(str(day_id or ''))
                    
                    if day_id and day_id in day_id_to_actions_map:
                        for action in day_id_to_actions_map[day_id]:
                            start_h = action.startTime.value.hour if action.startTime and action.startTime.value else 0
                            start_m = action.startTime.value.minute if action.startTime and action.startTime.value else 0
                            
                            tariff_id = action.scriptSelector
                            s_frame["actions_tree"].insert("", "end", values=(start_h, start_m, tariff_id))
            
            messagebox.showinfo("UI Updated", "TOD configuration UI has been populated with data from the meter.", parent=self)
        except Exception as e:
            messagebox.showerror("UI Error", f"Failed to parse and display calendar data: {e}", parent=self)

    # app/config_window.py

    def set_tod(self):
        self._toggle_buttons("disabled")

        try:
            # 1. Calendar Name
            calendar_name = self.tod_calendar_name_var.get().strip()
            if not calendar_name:
                raise ValueError("Calendar name cannot be empty.")

            # 2. Activation DateTime
            activation_date = self.tod_activation_date.get_date()
            activation_time_str = self.tod_activation_time_var.get()
            activation_time = datetime.strptime(activation_time_str, "%H:%M").time()
            activation_datetime = datetime.combine(activation_date, activation_time)
            if activation_datetime < datetime.now():
                raise ValueError("Activation time must be in the future.")

            # 3. Prepare Season, Week, and Day Profiles
            season_profiles = []
            week_profiles = []
            # This list will hold tuples: [(day_id, list_of_action_tuples), ...]
            days_data = []
            
            num_seasons = int(self.tod_season_count_var.get())
            for i in range(1, num_seasons + 1):
                s = self.season_frames[i]

                # Create Season Profile object
                season_name = f"S-{i}".encode("utf-8")
                start_date = s["start_date"].get_date()
                gxdt = GXDateTime(datetime.combine(start_date, time.min))
                gxdt.skip = (DateTimeSkips.HOUR | DateTimeSkips.MINUTE | DateTimeSkips.SECOND)
                week_name = s["week_name"].get().strip().encode("utf-8")
                season_profiles.append(GXDLMSSeasonProfile(season_name, gxdt, week_name))

                # Create Week Profile object
                week = GXDLMSWeekProfile()
                week.name = week_name
                day_id_for_week = int(s["day_id"].get())
                week.monday = day_id_for_week
                week.tuesday = day_id_for_week
                week.wednesday = day_id_for_week
                week.thursday = day_id_for_week
                week.friday = day_id_for_week
                week.saturday = day_id_for_week
                week.sunday = day_id_for_week
                week_profiles.append(week)

                # Create Day Profile data as a tuple of (id, actions_list)
                day_id = int(s["day_id"].get())
                tree = s["actions_tree"]
                actions_list = []
                for row in tree.get_children():
                    hour, minute, tariff_id = tree.item(row)['values']
                    # Create a tuple for each action: (time_obj, script_ln, script_selector)
                    action_tuple = (
                        time(int(hour), int(minute)),
                        "0.0.10.0.100.255",  # Standard script logical name
                        int(tariff_id)
                    )
                    actions_list.append(action_tuple)
                
                # Add the day profile data only if a profile with this ID doesn't exist yet,
                # to avoid duplicates since multiple seasons can share a day profile.
                if not any(d[0] == day_id for d in days_data):
                    days_data.append((day_id, actions_list))
            
            # This is the final data structure to be passed to the writer
            calendar_data = {
                "calendar_name": calendar_name,
                "activation_time": activation_datetime,
                "season_profiles": season_profiles,
                "week_profiles": week_profiles,
                "days": days_data # Pass the correctly structured list of tuples
            }

            self.main_app.start_write_tod_thread(calendar_data, self)

        except Exception as e:
            messagebox.showerror("TOD Error", f"Failed to prepare TOD data: {e}", parent=self)
            self._toggle_buttons("normal")
            
    def on_operation_complete(self):
        self._toggle_buttons("normal")

    # Add a log method for easy logging from this window
    def log(self, message):
        self.main_app.log(f"[ConfigWindow] {message}\n")