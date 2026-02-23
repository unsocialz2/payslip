from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
from flask_cors import CORS
import pandas as pd
import requests
from requests.auth import HTTPBasicAuth
import time
import os
from threading import Thread, Lock
from werkzeug.utils import secure_filename
import subprocess

app = Flask(__name__)
app.config['SECRET_KEY'] = 'hr-connect-secret-key'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 

CORS(app)
# التعديل هنا: ضيفنا async_mode='threading'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Global state
app_state = {
    'df': None,
    'filename': None,
    'record_count': 0,
    'is_sending': False,
    'sent_count': 0,
    'queue_count': 0,
    'progress': 0,
    'device_name': 'SMS Gateway Mode',
    'battery': 'Connected',
    'signal': 'USB Link',
    'adb_status': 'UNKNOWN'
}
state_lock = Lock()

def send_sms_worker(data, message_template):
    """Worker sending SMS via Localhost Gateway (Clean Logs)"""
    total = len(data)
    
    with state_lock:
        app_state['is_sending'] = True
        app_state['sent_count'] = 0
        app_state['queue_count'] = total
        app_state['progress'] = 0
    
    GATEWAY_URL = "http://localhost:8080/message"
    USER = "sms"
    PASS = "RpM7J_RC"
    
    socketio.emit('log', {'message': f'[{time.strftime("%H:%M:%S")}] Connecting to SMS Gateway...', 'type': 'info'})
    
    # التأكد من الكوبري
    try:
        subprocess.run('adb forward tcp:8080 tcp:8080', shell=True, creationflags=0x08000000)
    except:
        pass

    for index, row in data.iterrows():
        if not app_state['is_sending']:
            socketio.emit('log', {'message': '⚠️ Stopped.', 'type': 'warning'})
            break
        
        try:
            name = str(row['Name'])
            phone = str(row['Phone'])
            
            if not phone.startswith('+'):
                if phone.startswith('0'): phone = '+20' + phone[1:]
                else: phone = '+20' + phone
            
            msg = message_template.replace("{name}", name).replace("{phone}", phone)
            if 'Salary' in row: msg = msg.replace("{salary}", str(row['Salary']))
            if 'Code' in row: msg = msg.replace("{code}", str(row['Code']))
            
            socketio.emit('log', {'message': f'Sending to {name}...', 'type': 'info'})

            payload = {
                "textMessage": {"text": msg},
                "phoneNumbers": [phone]
            }
            
            try:
                response = requests.post(
                    GATEWAY_URL, 
                    json=payload,
                    auth=HTTPBasicAuth(USER, PASS),
                    timeout=10
                )
                
                # --- التعديل هنا: تحليل الرد ---
                if response.status_code in [200, 201, 202]:
                    resp_json = response.json()
                    # لو الحالة Pending أو Sent نعتبرها نجاح
                    state = resp_json.get('state', 'Unknown')
                    if state in ['Pending', 'Sent', 'Queued']:
                         socketio.emit('log', {'message': f'✅ Sent to {phone}', 'type': 'success'})
                    else:
                         socketio.emit('log', {'message': f'⚠️ Gateway: {state}', 'type': 'warning'})
                else:
                    socketio.emit('log', {'message': f'⚠️ Error: {response.text}', 'type': 'warning'})
                    
            except requests.exceptions.ConnectionError:
                socketio.emit('log', {'message': f'❌ Connection Lost! Check USB Cable', 'type': 'error'})
                subprocess.run('adb forward tcp:8080 tcp:8080', shell=True, creationflags=0x08000000)

            with state_lock:
                app_state['sent_count'] += 1
                app_state['queue_count'] = total - app_state['sent_count']
                app_state['progress'] = int((app_state['sent_count'] / total) * 100)
            
            socketio.emit('progress_update', {
                'progress': app_state['progress'],
                'sent': app_state['sent_count'],
                'queue': app_state['queue_count']
            })
            
            time.sleep(0.5)
            
        except Exception as e:
            socketio.emit('log', {'message': f'❌ Error: {str(e)}', 'type': 'error'})
    
    socketio.emit('log', {'message': 'Done.', 'type': 'success'})
    with state_lock: app_state['is_sending'] = False
    socketio.emit('sending_complete', {})

# --- Routes (زي ما هي بالظبط) ---
@app.route('/')
def index(): return render_template('index.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    with state_lock:
        return jsonify({
            'adb_status': app_state['adb_status'],
            'device': app_state['device_name'],
            'battery': app_state['battery'],
            'signal': app_state['signal'],
            'sent': app_state['sent_count'],
            'queue': app_state['queue_count'],
            'progress': app_state['progress'],
            'is_sending': app_state['is_sending'],
            'file_loaded': app_state['df'] is not None,
            'filename': app_state['filename'],
            'record_count': app_state['record_count']
        })

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files: return jsonify({'error': 'No file'}), 400
    file = request.files['file']
    if file.filename == '': return jsonify({'error': 'No file'}), 400
    try:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        df = pd.read_excel(filepath)
        column_mapping = {'الاسم': 'Name', 'رقم  الشخصى': 'Phone', 'رقم الشخصى': 'Phone', 'الراتب': 'Salary', 'الكود': 'Code'}
        for ar, en in column_mapping.items():
            if ar in df.columns: df.rename(columns={ar: en}, inplace=True)
        if 'Name' not in df.columns or 'Phone' not in df.columns: return jsonify({'error': 'Columns missing'}), 400
        df['Phone'] = df['Phone'].astype(int).astype(str)
        with state_lock:
            app_state['df'] = df
            app_state['filename'] = filename
            app_state['record_count'] = len(df)
            app_state['queue_count'] = len(df)
        return jsonify({'success': True, 'filename': filename, 'record_count': len(df)})
    except Exception as e: return jsonify({'error': str(e)}), 500

@app.route('/api/send', methods=['POST'])
def start_sending():
    data = request.get_json()
    message = data.get('message', '')
    if not message: return jsonify({'error': 'Message required'}), 400
    with state_lock:
        if app_state['df'] is None: return jsonify({'error': 'No file'}), 400
        if app_state['is_sending']: return jsonify({'error': 'Busy'}), 400
        df_copy = app_state['df'].copy()
    thread = Thread(target=send_sms_worker, args=(df_copy, message))
    thread.daemon = True
    thread.start()
    return jsonify({'success': True})

@app.route('/api/pause', methods=['POST'])
def pause_sending():
    with state_lock: app_state['is_sending'] = False
    return jsonify({'success': True})

@socketio.on('connect')
def handle_connect():
    with state_lock:
        status = app_state.get('adb_status', 'UNKNOWN')
        device = app_state['device_name']
        battery = app_state['battery']
        signal = 3 if status == 'ONLINE' else 0
        
    emit('status_update', {
        'status': status, 
        'device': device,
        'battery': battery,
        'signal': signal
    })

def monitor_device_status():
    """Background thread to check ADB device status"""
    last_status = 'UNKNOWN'
    
    # Resolve ADB path relative to this script
    adb_exe = 'adb.exe' if os.name == 'nt' else 'adb'
    adb_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), adb_exe)
    if not os.path.exists(adb_path):
        adb_path = 'adb' # Fallback to PATH
    
    print(f"Monitor: using ADB at {adb_path}")
    
    while True:
        try:
            # Check adb devices
            # creationflags=0x08000000 (CREATE_NO_WINDOW) prevents console window on Windows
            creation_flags = 0x08000000 if os.name == 'nt' else 0
            
            result = subprocess.run(
                [adb_path, 'devices'], 
                capture_output=True, 
                text=True, 
                creationflags=creation_flags
            )
            output = result.stdout.strip().split('\n')
            
            # Simple parsing: check if any device is listed as 'device'
            # First line is usually "List of devices attached"
            connected = False
            for line in output[1:]:
                if '\tdevice' in line:
                    connected = True
                    break
            
            new_status = 'ONLINE' if connected else 'OFFLINE'
            
            with state_lock:
                 # Update state logic
                 app_state['adb_status'] = new_status
                 if connected:
                     app_state['battery'] = 'Connected' # Placeholder
                     app_state['signal'] = 'USB Link'
                 else:
                     app_state['battery'] = '--'
                     app_state['signal'] = 'No Signal'

            # Emit status update if changed
            if new_status != last_status:
                last_status = new_status
                socketio.emit('status_update', {
                    'status': new_status,
                    'device': app_state['device_name'],
                    'battery': app_state['battery'],
                    'signal': 3 if connected else 0
                })
                
        except Exception as e:
            print(f"Monitor Error: {e}")
            # If adb fails, we are probably offline or adb is missing
            with state_lock:
                 app_state['adb_status'] = 'ERROR'
            
        time.sleep(3)

if __name__ == '__main__':
    # Start monitoring thread
    monitor_thread = Thread(target=monitor_device_status)
    monitor_thread.daemon = True
    monitor_thread.start()
    
    socketio.run(app, debug=True, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)