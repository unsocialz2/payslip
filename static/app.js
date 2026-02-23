// Initialize SocketIO connection
const socket = io();

// Global state
let fileLoaded = false;
let isSending = false;
let isPaused = false;
let deviceConnected = false;

// Connect to SocketIO
socket.on('connect', () => {
    console.log('Connected to server');
    addLog('[System] Connected to server', 'success');
});

socket.on('disconnect', () => {
    console.log('Disconnected from server');
    addLog('[System] Disconnected from server', 'error');
});

// Listen for status updates
socket.on('status_update', (data) => {
    updateStatus(data);
});

// Listen for log messages
socket.on('log', (data) => {
    addLog(data.message, data.type);
});

// Listen for progress updates
socket.on('progress_update', (data) => {
    updateProgress(data.progress, data.sent, data.queue);
});

// Listen for sending complete
socket.on('sending_complete', () => {
    isSending = false;
    isPaused = false;
    document.getElementById('send-btn').disabled = !deviceConnected || !fileLoaded;
    document.getElementById('pause-btn').disabled = true;
    document.getElementById('pause-btn').innerHTML = '<span class="material-icons">pause</span> Pause';
    document.getElementById('progress-status').textContent = 'Completed!';
});

// Update ADB status
function updateStatus(data) {
    const statusText = document.getElementById('status-text');
    const statusDot = document.getElementById('status-dot');
    const statusPulse = document.getElementById('status-pulse');
    const deviceName = document.getElementById('device-name');
    const batteryLevel = document.getElementById('battery-level');
    
    if (data.status === 'ONLINE') {
        deviceConnected = true;
        statusText.textContent = 'SYSTEM ONLINE';
        statusText.className = 'font-semibold text-sm uppercase tracking-wider text-primary';
        statusDot.className = 'relative w-2.5 h-2.5 rounded-full bg-primary border-2 border-white dark:border-background-dark';
        statusPulse.className = 'absolute w-full h-full rounded-full bg-primary status-pulse opacity-75';
        statusPulse.style.display = 'block';
        deviceName.textContent = data.device || 'Connected';
        batteryLevel.textContent = data.battery || '--';
        
        // Update signal bars
        updateSignalBars(data.signal || 3);
        
        // Enable Send button if file is loaded and not sending
        if (fileLoaded && !isSending) {
            document.getElementById('send-btn').disabled = false;
        }
    } else {
        deviceConnected = false;
        statusText.textContent = data.status || 'OFFLINE';
        statusText.className = 'font-semibold text-sm uppercase tracking-wider text-red-500';
        statusDot.className = 'relative w-2.5 h-2.5 rounded-full bg-red-500 border-2 border-white dark:border-background-dark';
        statusPulse.style.display = 'none';
        deviceName.textContent = data.device || 'Not Connected';
        batteryLevel.textContent = '--';
        updateSignalBars(0);
        
        // Disable Send button when device is offline
        document.getElementById('send-btn').disabled = true;
    }
}

// Update signal bars
function updateSignalBars(strength) {
    const signalBars = document.getElementById('signal-bars');
    const heights = ['h-2', 'h-3', 'h-4', 'h-3'];
    
    signalBars.innerHTML = '';
    for (let i = 0; i < 4; i++) {
        const bar = document.createElement('div');
        bar.className = `w-1 ${heights[i]} rounded-sm`;
        
        if (i < strength) {
            bar.classList.add('bg-primary');
        } else {
            bar.classList.add('bg-gray-600', 'opacity-30');
        }
        
        signalBars.appendChild(bar);
    }
}

// Insert variable into message textarea
function insertVariable(variable) {
    const textarea = document.getElementById('message-text');
    const cursorPos = textarea.selectionStart;
    const textBefore = textarea.value.substring(0, cursorPos);
    const textAfter = textarea.value.substring(cursorPos);
    
    textarea.value = textBefore + variable + textAfter;
    textarea.focus();
    
    // Set cursor position after inserted variable
    const newCursorPos = cursorPos + variable.length;
    textarea.setSelectionRange(newCursorPos, newCursorPos);
    
    // Trigger input event to update character count
    textarea.dispatchEvent(new Event('input'));
}

// Handle file upload
async function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    const formData = new FormData();
    formData.append('file', file);
    
    try {
        addLog(`[System] Uploading ${file.name}...`, 'info');
        
        const response = await fetch('/api/upload', {
            method: 'POST',
            body: formData
        });
        
        const data = await response.json();
        
        if (response.ok) {
            fileLoaded = true;
            
            // Update UI
            document.getElementById('no-file-box').style.display = 'none';
            document.getElementById('file-info-box').style.display = 'block';
            document.getElementById('file-info-box').className = 'border border-primary/30 bg-primary/5 rounded-lg p-4 mb-4 relative overflow-hidden group';
            document.getElementById('file-name').textContent = data.filename;
            document.getElementById('file-records').textContent = `${data.record_count} records found`;
            document.getElementById('file-size').textContent = `Size: ${data.file_size}`;
            document.getElementById('upload-btn-text').textContent = 'Change Source File';
            document.getElementById('queue-count').textContent = data.record_count;
            document.getElementById('send-btn').disabled = !deviceConnected;
            
            addLog(`[System] Loaded ${data.record_count} records from ${data.filename}`, 'success');
        } else {
            addLog(`[Error] ${data.error}`, 'error');
        }
    } catch (error) {
        addLog(`[Error] Upload failed: ${error.message}`, 'error');
    }
}

// Clear file
function clearFile() {
    fileLoaded = false;
    document.getElementById('no-file-box').style.display = 'block';
    document.getElementById('file-info-box').style.display = 'none';
    document.getElementById('upload-btn-text').textContent = 'Load Excel File';
    document.getElementById('send-btn').disabled = true;
    document.getElementById('queue-count').textContent = '0';
    document.getElementById('sent-count').textContent = '0';
    document.getElementById('file-input').value = '';
    addLog('[System] File cleared', 'info');
}

// Start sending
async function startSending() {
    if (!fileLoaded || isSending) return;
    
    if (!deviceConnected) {
        addLog('[Error] Device not connected! Please connect your Android device via ADB.', 'error');
        return;
    }
    
    const message = document.getElementById('message-text').value;
    if (!message.trim()) {
        addLog('[Error] Message cannot be empty', 'error');
        return;
    }
    
    try {
        const response = await fetch('/api/send', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ message })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            isSending = true;
            isPaused = false;
            document.getElementById('send-btn').disabled = true;
            document.getElementById('pause-btn').disabled = false;
            document.getElementById('pause-btn').innerHTML = '<span class="material-icons">pause</span> Pause';
            document.getElementById('progress-status').textContent = 'Sending messages...';
        } else {
            addLog(`[Error] ${data.error}`, 'error');
        }
    } catch (error) {
        addLog(`[Error] Failed to start: ${error.message}`, 'error');
    }
}

// Pause/Resume sending
async function pauseSending() {
    if (isPaused) {
        // Resume
        try {
            const message = document.getElementById('message-text').value;
            const response = await fetch('/api/send', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message })
            });
            
            if (response.ok) {
                isPaused = false;
                isSending = true;
                document.getElementById('pause-btn').innerHTML = '<span class="material-icons">pause</span> Pause';
                document.getElementById('progress-status').textContent = 'Resuming...';
                addLog('[System] Resuming operation...', 'info');
            }
        } catch (error) {
            addLog(`[Error] Failed to resume: ${error.message}`, 'error');
        }
    } else {
        // Pause
        try {
            const response = await fetch('/api/pause', {
                method: 'POST'
            });
            
            if (response.ok) {
                isPaused = true;
                isSending = false;
                document.getElementById('pause-btn').innerHTML = '<span class="material-icons">play_arrow</span> Resume';
                document.getElementById('progress-status').textContent = 'Paused';
                addLog('[System] Operation paused', 'warning');
            }
        } catch (error) {
            addLog(`[Error] Failed to pause: ${error.message}`, 'error');
        }
    }
}

// Update progress
function updateProgress(progress, sent, queue) {
    document.getElementById('progress-bar').style.width = `${progress}%`;
    document.getElementById('progress-percent').textContent = `${progress}%`;
    document.getElementById('sent-count').textContent = sent;
    document.getElementById('queue-count').textContent = queue;
    
    if (progress > 0) {
        document.getElementById('progress-status').textContent = `Processing... ${sent} of ${sent + queue}`;
    }
}

// Add log message
function addLog(message, type = 'info') {
    const logContainer = document.getElementById('activity-log');
    const logEntry = document.createElement('div');
    logEntry.className = 'flex gap-3';
    
    let colorClass = 'text-gray-400';
    if (type === 'success') colorClass = 'text-green-400';
    else if (type === 'error') colorClass = 'text-red-400';
    else if (type === 'warning') colorClass = 'text-yellow-400';
    
    logEntry.innerHTML = `<span class="${colorClass}">${message}</span>`;
    logContainer.appendChild(logEntry);
    
    // Auto-scroll to bottom
    logContainer.scrollTop = logContainer.scrollHeight;
}

// Clear log
function clearLog() {
    const logContainer = document.getElementById('activity-log');
    logContainer.innerHTML = '<div class="flex gap-3 text-gray-500"><span class="opacity-50">[System]</span><span>Log cleared</span></div>';
}

// Update character count
document.getElementById('message-text').addEventListener('input', (e) => {
    const text = e.target.value;
    const length = text.length;
    const smsCount = Math.ceil(length / 160) || 1;
    document.getElementById('char-count').textContent = `${length} / 160 chars (${smsCount} SMS)`;
});

// Load initial status
fetch('/api/status')
    .then(res => res.json())
    .then(data => {
        if (data.file_loaded) {
            fileLoaded = true;
            document.getElementById('no-file-box').style.display = 'none';
            document.getElementById('file-info-box').style.display = 'block';
            document.getElementById('file-name').textContent = data.filename;
            document.getElementById('file-records').textContent = `${data.record_count} records found`;
            document.getElementById('upload-btn-text').textContent = 'Change Source File';
            document.getElementById('send-btn').disabled = false;
        }
        
        document.getElementById('sent-count').textContent = data.sent;
        document.getElementById('queue-count').textContent = data.queue;
        updateProgress(data.progress, data.sent, data.queue);
    })
    .catch(err => console.error('Failed to load status:', err));
