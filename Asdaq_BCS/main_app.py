# main_app.py

from app.login_window import LoginWindow

if __name__ == "__main__":
    """
    Main entry point for the DLMS Meter Reader application.
    Starts the application by showing the login window.
    """
    # Instantiate and run the login window.
    # The LoginWindow class will handle the transition to the main app upon successful login.
    login_window = LoginWindow()
    login_window.run()
