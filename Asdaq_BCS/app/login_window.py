# app/login_window.py

import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
#print(f"THIS SCRIPT IS RUNNING WITH: {sys.executable}")
from PIL import Image, ImageTk
from ._version import __version__ # <-- ADD THIS LINE

# --- Helper Function for PyInstaller ---
def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

class LoginWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ASDAQ BCS - Login")
        self.root.resizable(False, False)

        # Define window dimensions
        win_width = 400
        win_height = 610

        # Get screen dimensions
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()

        # Calculate center position
        x = (screen_width // 2) - (win_width // 2)
        y = (screen_height // 2) - (win_height // 2)

        # Set geometry (size and position) in a single command
        self.root.geometry(f'{win_width}x{win_height}+{x}+{y}')

        self.root.configure(bg="#1e3c72")
        self.setup_styles()

        try:
            app_icon = self.load_icon("logo", (32, 32))
            if app_icon:
                self.root.iconphoto(True, app_icon)
        except Exception as e:
            print(f"Warning: Could not set window icon. {e}")

        self.create_login_ui()
        
    def setup_styles(self):
        """Setup custom styles for the login window"""
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure('Login.TLabel', background='#1e3c72', foreground='white', font=('Segoe UI', 10))
        style.configure('Header.TLabel', background='#1e3c72', foreground='white', font=('Segoe UI', 40, 'bold'))
        style.configure('Title.TLabel', background='#1e3c72', foreground='white', font=('Segoe UI', 24, 'bold'))
        style.configure('Subtitle.TLabel', background='#1e3c72', foreground='#a8d8ff', font=('Segoe UI', 12))
        style.configure('Login.TEntry', fieldbackground='#2a5298', foreground='white', borderwidth=0, insertcolor='white', font=('Segoe UI', 11))
        
        # Updated button styles - Option 1: Modern Blue Theme
        style.configure('Login.TButton', 
            background='#ffffff', 
            foreground='#1e3c72', 
            font=('Segoe UI', 12, 'bold'), 
            borderwidth=0, 
            focuscolor='none')
        style.map('Login.TButton', 
            background=[('active', '#f0f8ff'), ('pressed', '#e6f3ff')])
        
        style.configure('Cancel.TButton', 
            background='#4a5568', 
            foreground='white', 
            font=('Segoe UI', 12, 'bold'), 
            borderwidth=0, 
            focuscolor='none')
        style.map('Cancel.TButton', 
            background=[('active', '#2d3748'), ('pressed', '#1a202c')])
        
    def load_icon(self, icon_name, size=(32, 32)):
        """
        Load an icon from the icons folder using the resource_path helper.
        """
        try:
            possible_paths = [
                f"icons/{icon_name}.png",
                f"assets/icons/{icon_name}.png",
                f"resources/{icon_name}.png",
                f"{icon_name}.png"
            ]
            
            for path in possible_paths:
                # MODIFIED: Use the helper function to get the correct path
                resolved_path = resource_path(path)
                if os.path.exists(resolved_path):
                    image = Image.open(resolved_path)
                    image = image.resize(size, Image.Resampling.LANCZOS)
                    return ImageTk.PhotoImage(image)
            
            return None
            
        except Exception as e:
            print(f"Warning: Could not load icon '{icon_name}': {e}")
            return None
    
    def create_gradient_frame(self, parent, color1, color2, height=50):
        """Create a frame with a gradient-like effect using multiple thin frames."""
        gradient_frame = tk.Frame(parent, height=height, bg=color1)
        gradient_frame.pack(fill='x', pady=2)
        gradient_frame.pack_propagate(False)
        
        for i in range(height):
            ratio = i / height
            r1, g1, b1 = int(color1[1:3], 16), int(color1[3:5], 16), int(color1[5:7], 16)
            r2, g2, b2 = int(color2[1:3], 16), int(color2[3:5], 16), int(color2[5:7], 16)
            r = int(r1 + (r2 - r1) * ratio)
            g = int(g1 + (g2 - g1) * ratio)
            b = int(b1 + (b2 - b1) * ratio)
            color = f"#{r:02x}{g:02x}{b:02x}"
            line = tk.Frame(gradient_frame, height=1, bg=color)
            line.pack(fill='x')
        
        return gradient_frame
    
    def create_login_ui(self):
        """Create the login user interface elements."""
        main_frame = tk.Frame(self.root, bg="#1e3c72")
        main_frame.pack(fill="both", expand=True, padx=40, pady=25)
        
        header_frame = tk.Frame(main_frame, bg="#1e3c72")
        header_frame.pack(fill="x", pady=(0, 20))
        
        asdaq_label = ttk.Label(header_frame, text="ASDAQ", style="Header.TLabel")
        asdaq_label.pack(pady=0)
        
        title_label = ttk.Label(header_frame, text="DLMS Meter", style="Title.TLabel")
        title_label.pack()
        subtitle_label = ttk.Label(header_frame, text="Reader", style="Subtitle.TLabel")
        subtitle_label.pack()
        
        self.create_gradient_frame(main_frame, "#2a5298", "#1e3c72", 3)
        
        form_frame = tk.Frame(main_frame, bg="#1e3c72")
        form_frame.pack(fill="x", pady=20)
        
        username_frame = tk.Frame(form_frame, bg="#1e3c72")
        username_frame.pack(fill="x", pady=(0, 15))
        
        user_header = tk.Frame(username_frame, bg="#1e3c72")
        user_header.pack(fill="x", pady=(0, 5))
        
        user_icon = self.load_icon("user", (20, 20))
        if user_icon:
            user_icon_label = tk.Label(user_header, image=user_icon, bg="#1e3c72")
            user_icon_label.image = user_icon
            user_icon_label.pack(side="left")
        
        ttk.Label(user_header, text="Username", style="Login.TLabel").pack(side="left", padx=(5, 0))
        
        self.username_var = tk.StringVar(value="ASDAQ")
        self.username_entry = ttk.Entry(username_frame, textvariable=self.username_var, style="Login.TEntry", font=('Segoe UI', 12))
        self.username_entry.pack(fill="x", ipady=8)
        
        password_frame = tk.Frame(form_frame, bg="#1e3c72")
        password_frame.pack(fill="x", pady=(0, 20))
        
        pass_header = tk.Frame(password_frame, bg="#1e3c72")
        pass_header.pack(fill="x", pady=(0, 5))
        
        lock_icon = self.load_icon("lock", (20, 20))
        if lock_icon:
            lock_icon_label = tk.Label(pass_header, image=lock_icon, bg="#1e3c72")
            lock_icon_label.image = lock_icon
            lock_icon_label.pack(side="left")
        
        ttk.Label(pass_header, text="Password", style="Login.TLabel").pack(side="left", padx=(5, 0))
        
        self.password_var = tk.StringVar(value="password")
        self.password_entry = ttk.Entry(password_frame, textvariable=self.password_var, show="*", style="Login.TEntry", font=('Segoe UI', 12))
        self.password_entry.pack(fill="x", ipady=8)
        
        button_frame = tk.Frame(form_frame, bg="#1e3c72")
        button_frame.pack(fill="x", pady=(10, 0))
        
        # Updated button padding for better appearance
        self.login_button = ttk.Button(button_frame, text="LOGIN", command=self.handle_login, style="Login.TButton")
        self.login_button.pack(fill="x", ipady=12, pady=(0, 10))
        
        self.cancel_button = ttk.Button(button_frame, text="CANCEL", command=self.handle_cancel, style="Cancel.TButton")
        self.cancel_button.pack(fill="x", ipady=12)
        
        footer_frame = tk.Frame(main_frame, bg="#1e3c72")
        footer_frame.pack(side="bottom", fill="x", pady=(15, 0))
        
        footer_text = f"© 2025 ASDAQ BCS. All rights reserved. | Version {__version__}"
        footer_label = ttk.Label(footer_frame, text=footer_text, style="Login.TLabel", font=('Segoe UI', 8))
        footer_label.pack()
        
        self.root.bind('<Return>', lambda event: self.handle_login())
        self.username_entry.focus_set()
    
    def handle_login(self):
        """Handle the login attempt."""
        username = self.username_var.get().strip()
        password = self.password_var.get().strip()
        
        if username == "ASDAQ" and password == "password":
            self.root.destroy()
            self.launch_main_app()
        else:
            messagebox.showerror("Login Failed", "Invalid username or password.\nPlease try again.", parent=self.root)
            self.password_entry.delete(0, tk.END)
            self.password_entry.focus_set()
    
    def handle_cancel(self):
        """Handle the cancel button click."""
        self.root.destroy()
    
    def launch_main_app(self):
        """Launch the main application window after a successful login."""
        from app.main_window import MainApp
        
        root = tk.Tk()
        app = MainApp(root)
        root.mainloop()
    
    def run(self):
        """Start the login window's main loop."""
        self.root.mainloop()