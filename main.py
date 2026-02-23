import sys
import time
import subprocess
import pandas as pd
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QPushButton, QFileDialog, 
                             QTextEdit, QProgressBar, QMessageBox, QFrame, 
                             QScrollArea)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor

# --- Theme Colors ---
THEME = {
    "primary": "#13ec80",
    "primary_dark": "#0ea356",
    "background": "#102219",
    "surface": "#162e22",
    "surface_hover": "#1a382b",
    "border": "#234a38",
    "text_main": "#e0e0e0",
    "text_dim": "#a0a0a0",
    "red": "#ff5555",
}

# Global Stylesheet
STYLESHEET = f"""
    QMainWindow {{ background-color: {THEME['background']}; }}
    QWidget {{ font-family: 'Segoe UI', sans-serif; color: {THEME['text_main']}; }}
    
    QScrollBar:vertical {{ 
        border: none; 
        background: {THEME['background']}; 
        width: 8px; 
    }}
    QScrollBar::handle:vertical {{ 
        background: {THEME['border']}; 
        border-radius: 4px; 
    }}
    QScrollBar::handle:vertical:hover {{ background: {THEME['primary']}; }}
    
    QFrame#Card {{ 
        background-color: {THEME['surface']}; 
        border: 1px solid {THEME['border']}; 
        border-radius: 12px; 
    }}
    
    QLabel#H1 {{ font-size: 20px; font-weight: bold; }}
    QLabel#H2 {{ font-size: 16px; font-weight: 600; }}
    QLabel#Dim {{ color: {THEME['text_dim']}; font-size: 12px; }}
    
    QPushButton {{
        background-color: {THEME['surface_hover']};
        border: 1px solid {THEME['border']};
        border-radius: 6px;
        padding: 10px 16px;
        color: white;
        font-weight: 600;
    }}
    QPushButton:hover {{ 
        background-color: {THEME['border']}; 
        border-color: {THEME['primary']};
        color: {THEME['primary']};
    }}
    
    QPushButton#PrimaryButton {{
        background-color: {THEME['primary']};
        color: black;
        border: none;
        font-weight: bold;
    }}
    QPushButton#PrimaryButton:hover {{ 
        background-color: {THEME['primary_dark']};
    }}
    QPushButton#PrimaryButton:disabled {{ 
        background-color: {THEME['surface']}; 
        color: {THEME['text_dim']};
    }}
    
    QProgressBar {{
        background-color: {THEME['surface_hover']};
        border: 1px solid {THEME['border']};
        border-radius: 6px;
        height: 8px;
    }}
    QProgressBar::chunk {{
        background-color: {THEME['primary']};
        border-radius: 5px;
    }}
"""

# --- Worker Thread ---
class SenderThread(QThread):
    progress_update = pyqtSignal(int)
    log_update = pyqtSignal(str)
    finished_signal = pyqtSignal()
    status_update = pyqtSignal(str, str)

    def __init__(self, data, message_template):
        super().__init__()
        self.data = data
        self.message_template = message_template
        self.is_running = True

    def run(self):
        total = len(self.data)
        success_count = 0
        
        self.log_update.emit(f"[{time.strftime('%H:%M:%S')}] Initializing ADB bridge...")
        time.sleep(0.5)
        self.log_update.emit(f"[{time.strftime('%H:%M:%S')}] Starting bulk operation for {total} contacts...")

        for index, row in self.data.iterrows():
            if not self.is_running: 
                self.log_update.emit("⚠️ Operation paused by user.")
                break
            
            try:
                name = str(row['Name'])
                phone = str(row['Phone'])
                msg = self.message_template.replace("{name}", name)
                
                # ADB Command (commented for simulation)
                # cmd = f'adb shell service call isms 7 i32 0 s16 "com.android.mms" s16 "{phone}" s16 "null" s16 "{msg}" s16 "null" s16 "null"'
                # subprocess.run(cmd, shell=True)
                
                time.sleep(0.3)
                
                timestamp = time.strftime("[%H:%M:%S]")
                self.log_update.emit(f"{timestamp} Sent to {name} ({phone}) ... OK")
                
                success_count += 1
                progress = int(((index + 1) / total) * 100)
                self.progress_update.emit(progress)
                self.status_update.emit("sent", str(success_count))
                self.status_update.emit("queue", str(total - success_count))

            except Exception as e:
                self.log_update.emit(f"❌ Error with {name}: {str(e)}")
        
        self.log_update.emit(f"[{time.strftime('%H:%M:%S')}] Operation completed.")
        self.finished_signal.emit()

    def stop(self):
        self.is_running = False

# --- Custom Widgets ---
class ModernCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")

class StatusDot(QWidget):
    def __init__(self, active=False):
        super().__init__()
        self.active = active
        self.setFixedSize(16, 16)
        
    def set_active(self, active):
        self.active = active
        self.update()
        
    def paintEvent(self, event):
        from PyQt5.QtGui import QPainter, QBrush
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        color = QColor(THEME['primary']) if self.active else QColor(THEME['red'])
        painter.setBrush(QBrush(color))
        
        if self.active:
            painter.setOpacity(0.3)
            painter.drawEllipse(0, 0, 16, 16)
            painter.setOpacity(1.0)
        
        painter.drawEllipse(4, 4, 8, 8)

# --- Main Application ---
class HRAssistantApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HR Connect - Bulk SMS Dashboard")
        self.resize(1100, 750)
        self.df = None
        self.setStyleSheet(STYLESHEET)
        self.initUI()
        
        # ADB Check Timer
        self.check_timer = QTimer()
        self.check_timer.timeout.connect(self.check_adb_connection)
        self.check_timer.start(3000)
        QTimer.singleShot(500, self.check_adb_connection)

    def initUI(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # === SIDEBAR ===
        sidebar = self.create_sidebar()
        main_layout.addWidget(sidebar)

        # === MAIN CONTENT ===
        content = self.create_content()
        main_layout.addWidget(content)

    def create_sidebar(self):
        sidebar = QFrame()
        sidebar.setStyleSheet(f"background-color: {THEME['background']}; border-right: 1px solid {THEME['border']};")
        sidebar.setFixedWidth(280)
        
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(20, 30, 20, 20)
        layout.setSpacing(20)

        # Logo
        logo_layout = QHBoxLayout()
        logo_icon = QLabel("💬")
        logo_icon.setStyleSheet(f"background-color: {THEME['surface']}; color: {THEME['primary']}; font-size: 24px; padding: 10px; border-radius: 8px;")
        logo_text = QLabel("HR Connect")
        logo_text.setObjectName("H1")
        logo_layout.addWidget(logo_icon)
        logo_layout.addWidget(logo_text)
        logo_layout.addStretch()
        layout.addLayout(logo_layout)

        # Status Card
        status_card = ModernCard()
        status_layout = QVBoxLayout(status_card)
        
        status_header = QHBoxLayout()
        self.status_dot = StatusDot(False)
        self.status_text = QLabel("OFFLINE")
        self.status_text.setStyleSheet(f"color: {THEME['red']}; font-weight: bold; letter-spacing: 1px;")
        status_header.addWidget(self.status_dot)
        status_header.addWidget(self.status_text)
        status_header.addStretch()
        status_layout.addLayout(status_header)
        
        self.lbl_device = QLabel("Device: Searching...", objectName="Dim")
        self.lbl_battery = QLabel("Battery: --", objectName="Dim")
        status_layout.addWidget(self.lbl_device)
        status_layout.addWidget(self.lbl_battery)
        
        layout.addWidget(status_card)

        # Stats
        stats_layout = QHBoxLayout()
        
        sent_card = ModernCard()
        sent_layout = QVBoxLayout(sent_card)
        sent_layout.setContentsMargins(10, 10, 10, 10)
        sent_layout.addWidget(QLabel("Sent", objectName="Dim"))
        self.lbl_sent = QLabel("0", objectName="H1")
        sent_layout.addWidget(self.lbl_sent)
        stats_layout.addWidget(sent_card)

        queue_card = ModernCard()
        queue_layout = QVBoxLayout(queue_card)
        queue_layout.setContentsMargins(10, 10, 10, 10)
        queue_layout.addWidget(QLabel("Queue", objectName="Dim"))
        self.lbl_queue = QLabel("0", objectName="H1")
        self.lbl_queue.setStyleSheet(f"color: {THEME['primary']}")
        queue_layout.addWidget(self.lbl_queue)
        stats_layout.addWidget(queue_card)

        layout.addLayout(stats_layout)
        layout.addStretch()
        
        # Config Button
        btn_config = QPushButton("⚙  Configuration")
        layout.addWidget(btn_config)
        
        return sidebar

    def create_content(self):
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        # Header
        header = QHBoxLayout()
        header.addWidget(QLabel("Campaign Dashboard", objectName="H1"))
        header.addStretch()
        
        avatar = QLabel("HR")
        avatar.setFixedSize(36, 36)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet(f"background: {THEME['primary']}; color: black; border-radius: 18px; font-weight: bold;")
        header.addWidget(avatar)
        layout.addLayout(header)

        # Scrollable Area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent; border: none;")
        
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        # Grid: Data Source + Message Composer
        grid = QHBoxLayout()
        grid.addWidget(self.create_data_source_card(), 1)
        grid.addWidget(self.create_message_composer_card(), 2)
        scroll_layout.addLayout(grid)

        # Progress Section
        scroll_layout.addWidget(self.create_progress_card())

        # Activity Log
        scroll_layout.addWidget(self.create_log_console())

        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)
        
        return content

    def create_data_source_card(self):
        card = ModernCard()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Header
        header = QHBoxLayout()
        icon = QLabel("📄")
        icon.setStyleSheet(f"background: {THEME['surface_hover']}; padding: 8px; border-radius: 6px; font-size: 18px;")
        header.addWidget(icon)
        header.addWidget(QLabel("Data Source", objectName="H2"))
        header.addStretch()
        layout.addLayout(header)
        
        # File Info Box - Matches HTML: border-primary/30 bg-primary/5
        self.file_info_box = QFrame()
        self.file_info_box.setStyleSheet(f"""
            QFrame {{
                background-color: rgba(19, 236, 128, 0.05);
                border: 1px solid rgba(19, 236, 128, 0.3);
                border-radius: 8px;
                padding: 12px;
            }}
        """)
        self.file_info_box.setMinimumHeight(70)
        
        file_layout = QVBoxLayout(self.file_info_box)
        file_layout.setAlignment(Qt.AlignCenter)
        
        self.lbl_filename = QLabel("No file loaded")
        self.lbl_filename.setStyleSheet("color: #666; font-style: italic;")
        self.lbl_file_count = QLabel("")
        self.lbl_file_count.setStyleSheet(f"color: {THEME['primary']}; font-size: 11px;")
        
        file_layout.addWidget(self.lbl_filename)
        file_layout.addWidget(self.lbl_file_count)
        
        layout.addWidget(self.file_info_box)

        # Import Button
        self.btn_import = QPushButton("+ Change Source File")
        self.btn_import.clicked.connect(self.import_file)
        layout.addWidget(self.btn_import)
        
        layout.addStretch()
        return card

    def create_message_composer_card(self):
        card = ModernCard()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Header
        header = QHBoxLayout()
        icon = QLabel("📝")
        icon.setStyleSheet(f"background: {THEME['surface_hover']}; padding: 8px; border-radius: 6px; font-size: 18px;")
        header.addWidget(icon)
        header.addWidget(QLabel("Message Composer", objectName="H2"))
        header.addStretch()
        
        # Variable Tags
        for tag in ["{name}", "{phone}", "{date}"]:
            tag_label = QLabel(tag)
            tag_label.setStyleSheet(f"""
                background: {THEME['surface_hover']}; 
                color: {THEME['text_dim']}; 
                border: 1px solid {THEME['border']};
                border-radius: 4px; 
                padding: 3px 8px;
                font-size: 10px;
            """)
            header.addWidget(tag_label)
        
        layout.addLayout(header)
        
        # Text Editor - Matches HTML: bg-surface-dark border-border-dark
        self.txt_msg = QTextEdit()
        self.txt_msg.setStyleSheet(f"""
            QTextEdit {{
                background-color: {THEME['surface_hover']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                color: {THEME['text_main']};
                padding: 12px;
                font-size: 13px;
            }}
            QTextEdit:focus {{
                border: 2px solid {THEME['primary']};
                outline: none;
            }}
        """)
        self.txt_msg.setPlaceholderText("Type your message here...")
        self.txt_msg.setText("Hello {name},\n\nThis is a reminder regarding your salary transfer.\n\nThanks, HR Team.")
        layout.addWidget(self.txt_msg)
        
        return card

    def create_progress_card(self):
        card = ModernCard()
        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Left: Progress Info
        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("Sending Progress", objectName="H2"))
        
        self.lbl_progress_status = QLabel("Ready to start...", objectName="Dim")
        left_layout.addWidget(self.lbl_progress_status)
        
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setFixedHeight(10)
        self.progress.setTextVisible(False)
        left_layout.addWidget(self.progress)
        
        layout.addLayout(left_layout, 1)
        layout.addSpacing(20)
        
        # Right: Send Button
        self.btn_send = QPushButton("🚀 Send Bulk SMS")
        self.btn_send.setObjectName("PrimaryButton")
        self.btn_send.setFixedSize(180, 50)
        self.btn_send.setEnabled(False)
        self.btn_send.clicked.connect(self.start_sending)
        layout.addWidget(self.btn_send)
        
        return card

    def create_log_console(self):
        log_frame = QFrame()
        log_frame.setStyleSheet(f"""
            QFrame {{
                background-color: black;
                border: 2px solid #333;
                border-radius: 12px;
            }}
        """)
        log_frame.setMinimumHeight(220)
        
        layout = QVBoxLayout(log_frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Header Bar
        header = QFrame()
        header.setStyleSheet("background-color: #111; border-bottom: 1px solid #333; border-top-left-radius: 12px; border-top-right-radius: 12px;")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(15, 8, 15, 8)
        
        header_layout.addWidget(QLabel(">_ Activity Log", styleSheet="color: #666; font-family: 'Consolas'; font-size: 11px;"))
        header_layout.addStretch()
        
        btn_clear = QPushButton("Clear")
        btn_clear.setFixedSize(60, 25)
        btn_clear.setStyleSheet("background: transparent; border: none; color: #666; font-size: 11px;")
        btn_clear.clicked.connect(lambda: self.txt_log.clear())
        header_layout.addWidget(btn_clear)
        
        layout.addWidget(header)
        
        # Log Text Area
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                border: none;
                color: {THEME['primary']};
                font-family: 'Consolas', monospace;
                font-size: 11px;
                padding: 10px;
            }}
        """)
        layout.addWidget(self.txt_log)
        
        return log_frame

    # --- Logic Methods ---
    def check_adb_connection(self):
        try:
            output = subprocess.check_output("adb devices", shell=True, creationflags=0x08000000).decode()
            if "device" in output and len(output.splitlines()) > 2:
                if "OFFLINE" in self.status_text.text():
                    self.status_text.setText("ONLINE")
                    self.status_text.setStyleSheet(f"color: {THEME['primary']}; font-weight: bold;")
                    self.status_dot.set_active(True)
                    self.fetch_device_info()
            else:
                self.status_text.setText("OFFLINE")
                self.status_text.setStyleSheet(f"color: {THEME['red']}; font-weight: bold;")
                self.status_dot.set_active(False)
                self.lbl_device.setText("Device: Not Connected")
                self.lbl_battery.setText("Battery: --")
        except:
            self.status_text.setText("ERROR")
            self.status_text.setStyleSheet(f"color: {THEME['red']}; font-weight: bold;")

    def fetch_device_info(self):
        try:
            model = subprocess.check_output("adb shell getprop ro.product.model", shell=True, creationflags=0x08000000).decode().strip()
            self.lbl_device.setText(f"Device: {model}")
            
            dumpsys = subprocess.check_output("adb shell dumpsys battery", shell=True, creationflags=0x08000000).decode()
            for line in dumpsys.splitlines():
                if "level" in line:
                    level = line.split(":")[1].strip()
                    self.lbl_battery.setText(f"Battery: {level}% 🔋")
                    break
        except:
            self.lbl_device.setText("Device: Unknown")

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Excel", "", "Excel (*.xlsx *.xls)")
        if path:
            try:
                self.df = pd.read_excel(path)
                if 'Name' in self.df.columns and 'Phone' in self.df.columns:
                    count = len(self.df)
                    
                    # Update file info box - active state
                    self.file_info_box.setStyleSheet(f"""
                        QFrame {{
                            background-color: rgba(19, 236, 128, 0.05);
                            border: 1px solid {THEME['primary']};
                            border-radius: 8px;
                            padding: 12px;
                        }}
                    """)
                    
                    self.lbl_filename.setText(path.split('/')[-1].split('\\')[-1])
                    self.lbl_filename.setStyleSheet("color: white; font-weight: bold;")
                    self.lbl_file_count.setText(f"{count} records found")
                    
                    self.btn_send.setEnabled(True)
                    self.btn_import.setText("Change Source File")
                    self.lbl_queue.setText(str(count))
                    
                    self.txt_log.append(f"✅ Loaded {count} records from {path}")
                else:
                    QMessageBox.warning(self, "Error", "Excel must have 'Name' and 'Phone' columns!")
            except Exception as e:
                QMessageBox.critical(self, "Error", str(e))

    def start_sending(self):
        msg = self.txt_msg.toPlainText()
        if not msg: 
            return
        
        self.btn_send.setEnabled(False)
        self.lbl_progress_status.setText("Sending messages...")
        
        self.sender_thread = SenderThread(self.df, msg)
        self.sender_thread.progress_update.connect(self.progress.setValue)
        self.sender_thread.log_update.connect(self.txt_log.append)
        self.sender_thread.status_update.connect(self.update_stat)
        self.sender_thread.finished_signal.connect(self.on_finished)
        self.sender_thread.start()

    def update_stat(self, key, val):
        if key == "sent": 
            self.lbl_sent.setText(val)
        if key == "queue": 
            self.lbl_queue.setText(val)

    def on_finished(self):
        self.btn_send.setEnabled(True)
        self.lbl_progress_status.setText("Completed!")
        QMessageBox.information(self, "Done", "Bulk SMS sending completed!")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = HRAssistantApp()
    window.show()
    sys.exit(app.exec_())