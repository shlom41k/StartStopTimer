import json
import sys
import tkinter as tk
from tkinter import messagebox
from datetime import datetime
from pathlib import Path
import winreg

import pystray
from PIL import Image, ImageDraw


# =========================================================
# Configuration
# =========================================================

APP_NAME = "Work Time Tracker"

# Files are stored next to the executable/script.

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

LOG_FILE = BASE_DIR / "work_time.log"
STATE_FILE = BASE_DIR / "work_timer_state.json"

# Name used for the Windows startup registry entry.
STARTUP_REGISTRY_NAME = "WorkTimeTracker"


# =========================================================
# Helper functions
# =========================================================

def format_duration(seconds):
    """
    Convert seconds into HH:MM:SS format.
    """

    seconds = max(0, int(seconds))

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    seconds = seconds % 60

    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_duration(time_string):
    """
    Convert HH:MM:SS into seconds.
    """

    hours, minutes, seconds = map(int, time_string.split(":"))

    return hours * 3600 + minutes * 60 + seconds


def create_default_icon():
    """
    Create a simple stopwatch icon for the system tray.
    """

    size = 64

    image = Image.new(
        "RGBA",
        (size, size),
        (255, 255, 255, 0)
    )

    draw = ImageDraw.Draw(image)

    # Stopwatch body
    draw.ellipse(
        (10, 14, 54, 58),
        fill="#4CAF50",
        outline="#2E7D32",
        width=3
    )

    # Stopwatch top button
    draw.rectangle(
        (27, 5, 37, 15),
        fill="#333333"
    )

    # Stopwatch side button
    draw.rectangle(
        (49, 18, 58, 25),
        fill="#333333"
    )

    # Clock hands
    draw.line(
        (32, 36, 32, 23),
        fill="white",
        width=4
    )

    draw.line(
        (32, 36, 42, 42),
        fill="white",
        width=4
    )

    return image


# =========================================================
# Main application
# =========================================================

class WorkTimerApp:

    def __init__(self, root):

        self.root = root

        self.root.title(APP_NAME)
        self.root.geometry("500x300")
        self.root.resizable(False, False)

        # Current session state
        self.start_time = None
        self.running = False

        # Total completed work time in seconds
        self.total_seconds = self.load_total_time()

        # System tray state
        self.tray_icon = None
        self.tray_running = False

        # Create GUI
        self.create_interface()

        # Restore previously active session if one exists
        self.restore_session()

        # Start timer updates
        self.update_timers()

        # IMPORTANT:
        # The normal Windows "X" button closes the application.
        # Minimizing is handled by the normal Windows minimize button.
        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.exit_application
        )

        # Intercept the minimize event.
        self.root.bind(
            "<Unmap>",
            self.on_window_minimize
        )

    # =====================================================
    # GUI
    # =====================================================

    def create_interface(self):

        main_frame = tk.Frame(
            self.root,
            padx=20,
            pady=20
        )

        main_frame.pack(
            fill="both",
            expand=True
        )

        # -------------------------------------------------
        # Two-column layout
        # -------------------------------------------------
        #
        # Column 0:
        # START
        # Current work time
        #
        # Column 1:
        # STOP
        # Total time
        #
        # Everything is centered relative to its button.
        # -------------------------------------------------

        columns_frame = tk.Frame(main_frame)

        columns_frame.pack(
            fill="both",
            expand=True
        )

        columns_frame.columnconfigure(
            0,
            weight=1
        )

        columns_frame.columnconfigure(
            1,
            weight=1
        )

        # -------------------------------------------------
        # START button
        # -------------------------------------------------

        self.start_button = tk.Button(
            columns_frame,
            text="START",
            font=("Arial", 14, "bold"),
            width=15,
            height=2,
            bg="#4CAF50",
            fg="white",
            activebackground="#45A049",
            activeforeground="white",
            command=self.start_work
        )

        self.start_button.grid(
            row=0,
            column=0,
            pady=(10, 15)
        )

        # -------------------------------------------------
        # STOP button
        # -------------------------------------------------

        self.stop_button = tk.Button(
            columns_frame,
            text="STOP",
            font=("Arial", 14, "bold"),
            width=15,
            height=2,
            bg="#F44336",
            fg="white",
            activebackground="#D32F2F",
            activeforeground="white",
            command=self.stop_work
        )

        self.stop_button.grid(
            row=0,
            column=1,
            pady=(10, 15)
        )

        # -------------------------------------------------
        # Current work time
        # -------------------------------------------------

        current_title_label = tk.Label(
            columns_frame,
            text="Current work time",
            font=("Arial", 11)
        )

        current_title_label.grid(
            row=1,
            column=0,
            pady=(0, 3)
        )

        self.current_time_label = tk.Label(
            columns_frame,
            text="00:00:00",
            font=("Arial", 22, "bold"),
            fg="#333333"
        )

        self.current_time_label.grid(
            row=2,
            column=0
        )

        # -------------------------------------------------
        # Total time
        # -------------------------------------------------

        total_title_label = tk.Label(
            columns_frame,
            text="Total time",
            font=("Arial", 11)
        )

        total_title_label.grid(
            row=1,
            column=1,
            pady=(0, 3)
        )

        self.total_time_label = tk.Label(
            columns_frame,
            text=format_duration(self.total_seconds),
            font=("Arial", 22, "bold"),
            fg="#333333"
        )

        self.total_time_label.grid(
            row=2,
            column=1
        )

        # -------------------------------------------------
        # Status
        # -------------------------------------------------

        self.status_label = tk.Label(
            main_frame,
            text="Ready",
            font=("Arial", 10),
            fg="#777777"
        )

        self.status_label.pack(
            side="bottom",
            pady=(10, 0)
        )

        # STOP is disabled until START is pressed.
        self.stop_button.config(
            state="disabled"
        )

    # =====================================================
    # START
    # =====================================================

    def start_work(self):

        if self.running:
            return

        self.start_time = datetime.now()
        self.running = True

        # Save state immediately.
        self.save_state()

        self.start_button.config(
            state="disabled"
        )

        self.stop_button.config(
            state="normal"
        )

        self.status_label.config(
            text="Working..."
        )

    # =====================================================
    # STOP
    # =====================================================

    def stop_work(self):

        if not self.running or self.start_time is None:
            return

        stop_time = datetime.now()

        session_seconds = int(
            (stop_time - self.start_time).total_seconds()
        )

        # Add current session to total time.
        self.total_seconds += session_seconds

        # Write completed session to log.
        self.write_log(
            self.start_time,
            stop_time,
            session_seconds
        )

        # Clear active session.
        self.start_time = None
        self.running = False

        # Remove saved state.
        self.clear_state()

        # Update interface.
        self.current_time_label.config(
            text="00:00:00"
        )

        self.total_time_label.config(
            text=format_duration(self.total_seconds)
        )

        self.start_button.config(
            state="normal"
        )

        self.stop_button.config(
            state="disabled"
        )

        self.status_label.config(
            text="Ready"
        )

    # =====================================================
    # Timer updates
    # =====================================================

    def update_timers(self):

        current_session_seconds = 0

        if self.running and self.start_time is not None:

            now = datetime.now()

            current_session_seconds = int(
                (now - self.start_time).total_seconds()
            )

            # Update Current work time every second.
            self.current_time_label.config(
                text=format_duration(
                    current_session_seconds
                )
            )

            # Update saved state.
            self.save_state()

        else:

            self.current_time_label.config(
                text="00:00:00"
            )

        # Total time includes the current active session.
        displayed_total = (
            self.total_seconds +
            current_session_seconds
        )

        # Update Total time every second.
        self.total_time_label.config(
            text=format_duration(displayed_total)
        )

        # Schedule next update.
        self.root.after(
            1000,
            self.update_timers
        )

    # =====================================================
    # Log file
    # =====================================================

    def write_log(
        self,
        start_time,
        stop_time,
        session_seconds
    ):

        # Create the log file if it does not exist.
        if not LOG_FILE.exists():

            LOG_FILE.write_text(
                "Total time: 00:00:00\n",
                encoding="utf-8"
            )

        lines = LOG_FILE.read_text(
            encoding="utf-8"
        ).splitlines()

        # Update Total time in the first line.
        if lines:

            lines[0] = (
                f"Total time: "
                f"{format_duration(self.total_seconds)}"
            )

        # Create session record.
        session_line = (
            f"Start time: "
            f"{start_time.strftime('%Y-%m-%d %H:%M:%S')};     "
            f"Stop time: "
            f"{stop_time.strftime('%Y-%m-%d %H:%M:%S')};     "
            f"Session time: "
            f"{format_duration(session_seconds)}"
        )

        lines.append(session_line)

        LOG_FILE.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8"
        )

    # =====================================================
    # Load total time
    # =====================================================

    def load_total_time(self):

        if not LOG_FILE.exists():
            return 0

        try:

            lines = LOG_FILE.read_text(
                encoding="utf-8"
            ).splitlines()

            if not lines:
                return 0

            first_line = lines[0]

            if ":" not in first_line:
                return 0

            time_string = first_line.split(
                "Total time:",
                1
            )[1].strip()

            return parse_duration(time_string)

        except Exception:
            return 0

    # =====================================================
    # State file
    # =====================================================

    def save_state(self):

        """
        Save the currently running session so it can be
        restored after application or Windows restart.
        """

        if not self.running or self.start_time is None:
            return

        state = {
            "running": True,
            "start_time": self.start_time.isoformat()
        }

        try:

            STATE_FILE.write_text(
                json.dumps(
                    state,
                    indent=4
                ),
                encoding="utf-8"
            )

        except Exception as error:

            print(
                f"Could not save state: {error}"
            )

    def restore_session(self):

        """
        Restore an unfinished session from the state file.
        """

        if not STATE_FILE.exists():
            return

        try:

            state = json.loads(
                STATE_FILE.read_text(
                    encoding="utf-8"
                )
            )

            if state.get("running"):

                saved_start_time = datetime.fromisoformat(
                    state["start_time"]
                )

                self.start_time = saved_start_time
                self.running = True

                self.start_button.config(
                    state="disabled"
                )

                self.stop_button.config(
                    state="normal"
                )

                self.status_label.config(
                    text="Restored active session"
                )

        except Exception as error:

            print(
                f"Could not restore state: {error}"
            )

    def clear_state(self):

        """
        Remove the saved active-session state.
        """

        try:

            if STATE_FILE.exists():
                STATE_FILE.unlink()

        except Exception as error:

            print(
                f"Could not clear state: {error}"
            )

    # =====================================================
    # System tray
    # =====================================================

    def on_window_minimize(self, event):

        """
        When the window is minimized, hide it and move
        the application to the system tray.

        The normal Windows close button (X) is not affected.
        """

        # Ignore events that are not related to the main window.
        if event.widget != self.root:
            return

        # Check whether the window is actually minimized.
        try:

            if self.root.state() == "iconic":

                self.root.withdraw()

                if not self.tray_running:
                    self.start_tray()

        except Exception:
            pass

    def start_tray(self):

        """
        Create and start the system tray icon.
        """

        self.tray_running = True

        image = create_default_icon()

        menu = pystray.Menu(
            pystray.MenuItem(
                "Show",
                self.show_from_tray
            ),
            pystray.MenuItem(
                "Start",
                self.tray_start
            ),
            pystray.MenuItem(
                "Stop",
                self.tray_stop
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Exit",
                self.exit_from_tray
            )
        )

        self.tray_icon = pystray.Icon(
            APP_NAME,
            image,
            APP_NAME,
            menu
        )

        self.tray_icon.run_detached()

    def show_from_tray(self, icon=None, item=None):

        self.root.after(
            0,
            self.show_window
        )

    def show_window(self):

        self.root.deiconify()

        self.root.state("normal")

        self.root.after(
            100,
            self.root.lift
        )

        self.root.focus_force()

    def tray_start(self, icon=None, item=None):

        self.root.after(
            0,
            self.start_work
        )

    def tray_stop(self, icon=None, item=None):

        self.root.after(
            0,
            self.stop_work
        )

    def exit_from_tray(self, icon=None, item=None):

        self.root.after(
            0,
            self.exit_application
        )

    # =====================================================
    # Application exit
    # =====================================================

    def exit_application(self):

        """
        Completely close the application.

        If a session is running, save its state so it can
        be restored after the next launch.
        """

        if self.running:
            self.save_state()

        else:
            self.clear_state()

        # Stop the system tray icon.
        if self.tray_icon is not None:

            try:
                self.tray_icon.stop()
            except Exception:
                pass

        self.root.destroy()

    # =====================================================
    # Windows startup
    # =====================================================

    def enable_windows_startup(self):

        """
        Add the application to Windows startup.
        """

        try:

            executable = sys.executable

            if getattr(sys, "frozen", False):

                command = f'"{executable}"'

            else:

                script_path = Path(
                    __file__
                ).resolve()

                command = (
                    f'"{executable}" '
                    f'"{script_path}"'
                )

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE
            )

            winreg.SetValueEx(
                key,
                STARTUP_REGISTRY_NAME,
                0,
                winreg.REG_SZ,
                command
            )

            winreg.CloseKey(key)

        except Exception as error:

            messagebox.showerror(
                "Startup error",
                f"Could not enable Windows startup:\n\n{error}"
            )

    def disable_windows_startup(self):

        """
        Remove the application from Windows startup.
        """

        try:

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE
            )

            try:

                winreg.DeleteValue(
                    key,
                    STARTUP_REGISTRY_NAME
                )

            except FileNotFoundError:
                pass

            winreg.CloseKey(key)

        except Exception as error:

            messagebox.showerror(
                "Startup error",
                f"Could not disable Windows startup:\n\n{error}"
            )


# =========================================================
# Start application
# =========================================================

if __name__ == "__main__":

    root = tk.Tk()

    app = WorkTimerApp(root)

    root.mainloop()
