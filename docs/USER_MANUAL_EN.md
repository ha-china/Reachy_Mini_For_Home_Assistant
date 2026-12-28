# Reachy Mini Voice Assistant - User Manual

## Requirements

### Hardware
- Reachy Mini robot (with ReSpeaker XVF3800 microphone)
- WiFi network connection

### Software
- Home Assistant (2024.1 or later)
- ESPHome integration enabled in Home Assistant

---

## Installation

### Step 1: Install the App
Install `reachy_mini_home_assistant` from the Reachy Mini App Store.

### Step 2: Start the App
The app will automatically:
- Start the ESPHome server on port 6053
- Load pre-packaged wake word models
- Register with mDNS for auto-discovery
- Connect to Sendspin server if available on network

### Step 3: Connect to Home Assistant
**Automatic (Recommended):**
Home Assistant will auto-discover Reachy Mini via mDNS.

**Manual:**
1. Go to Settings → Devices & Services
2. Click "Add Integration"
3. Select "ESPHome"
4. Enter the robot's IP address and port 6053

---

## Features

### Voice Assistant
- **Wake Word Detection**: Say "Okay Nabu" to activate (local processing)
- **Stop Word**: Say "Stop" to end conversation
- **Continuous Conversation Mode**: Keep talking without repeating wake word
- **Wake Word Second Verification**: When Home Assistant requests it (Voice support app), the audio before the wake word is sent to Home Assistant to double-check the detection. False alarms end quietly without a sound or a conversation
- **STT/TTS**: Uses Home Assistant's configured speech engines

**Supported Wake Words:**
- Okay Nabu (default)
- Hey Jarvis
- Alexa
- Hey Luna

### Face Tracking
- SDK daemon-side YuNet face tracking
- Head follows detected face
- Body follows head when turned far
- Runtime switchable from Home Assistant
- The YuNet model is bundled with the app, so no runtime download is needed

### Gesture Detection
Detected gestures are published to Home Assistant as entity state updates.
The default runtime does not trigger built-in robot actions from gestures.

| Output | Description |
|--------|-------------|
| `gesture_detected` | Current gesture label |
| `gesture_confidence` | Detection confidence |

### Emotion Responses
The robot can play 35 different emotions:
- Basic: Happy, Sad, Angry, Fear, Surprise, Disgust
- Extended: Laughing, Loving, Proud, Grateful, Enthusiastic, Curious, Amazed, Shy, Confused, Thoughtful, Anxious, Scared, Frustrated, Irritated, Furious, Contempt, Bored, Tired, Exhausted, Lonely, Downcast, Resigned, Uncertain, Uncomfortable

### Audio Features
- Speaker volume control (0-100%)
- Mute switch for voice pipeline pause/resume
- Wake sound and timer-finished sound playback
- Home Assistant handles STT/TTS engines

### Sendspin Multi-Room Audio
- Automatic discovery of Sendspin servers via mDNS
- Synchronized multi-room audio playback
- Reachy Mini acts as a PLAYER to receive audio streams
- Auto-pause during voice conversations
- No user configuration required

### DOA Sound Tracking
- Direction of Arrival detection
- Robot turns toward sound source on wake word
- Can be enabled/disabled via switch

---

## Home Assistant Entities

### Phase 1: Basic Status
| Entity | Type | Description |
|--------|------|-------------|
| Daemon State | Text Sensor | Robot daemon status |
| Backend Ready | Binary Sensor | Backend connection status |
| Mute | Switch | Suspend/resume voice pipeline |
| Speaker Volume | Number (0-100%) | Speaker volume control |
| Disable Camera | Switch | Suspend/resume camera service |
| Idle Behavior | Switch | Unified idle motion + idle antenna + idle micro-actions |
| Sendspin | Switch | Enable/disable Sendspin discovery and playback |
| Face Tracking | Switch | Enable/disable face tracking |
| Gesture Detection | Switch | Enable/disable gesture detection |
| Continuous Conversation | Switch | Multi-turn conversation mode |
| Thinking Sound | Switch | Enable/disable the thinking sound |
| Wake Word Sensitivity | Number | Wake word detection sensitivity |
| Stop Word Sensitivity | Number | Stop word detection sensitivity |

### Phase 2: Runtime State
| Entity | Type | Description |
|--------|------|-------------|
| Services Suspended | Binary Sensor | Running when services are active |

Note: App-managed sleep/wake control has been removed; the Reachy Mini SDK handles robot sleep/wake transitions and is treated as the source of truth.

### Phase 3: Pose Control
| Entity | Type | Range |
|--------|------|-------|
| Head X/Y/Z | Number | ±50mm |
| Head Roll/Pitch/Yaw | Number | ±40° |
| Body Yaw | Number | ±160° |
| Antenna Left/Right | Number | ±90° |

### Phase 4: Look At Control
| Entity | Type | Description |
|--------|------|-------------|
| Look At X/Y/Z | Number | World coordinates for gaze target |

### Phase 5: DOA (Direction of Arrival)
| Entity | Type | Description |
|--------|------|-------------|
| DOA Angle | Sensor (°) | Sound source direction |
| Speech Detected | Binary Sensor | Voice activity detection |
| DOA Sound Tracking | Switch | Enable/disable DOA tracking |

### Phase 6: Diagnostics
| Entity | Type | Description |
|--------|------|-------------|
| Control Loop Frequency | Sensor (Hz) | Motion control loop rate |
| SDK Version | Text Sensor | Reachy Mini SDK version |
| Robot Name | Text Sensor | Device name |
| Wireless Version | Binary Sensor | Wireless model flag |
| Simulation Mode | Binary Sensor | Simulation flag |
| WLAN IP | Text Sensor | WiFi IP address |
| Error Message | Text Sensor | Current error |

### Phase 7: IMU Sensors (Wireless version only)
| Entity | Type | Description |
|--------|------|-------------|
| IMU Accel X/Y/Z | Sensor (m/s²) | Accelerometer |
| IMU Gyro X/Y/Z | Sensor (rad/s) | Gyroscope |
| IMU Temperature | Sensor (°C) | IMU temperature |

### Phase 8: Emotion Control
| Entity | Type | Description |
|--------|------|-------------|
| Emotion | Select | Choose emotion to play (35 options) |

### Phase 10: Camera
| Entity | Type | Description |
|--------|------|-------------|
| Camera | Camera | Live MJPEG stream |

### 3D Visualization Card
A custom Lovelace card is available for real-time 3D visualization of the Reachy Mini robot in Home Assistant.

Install from: [ha-reachy-mini](https://github.com/Desmond-Dong/ha-reachy-mini)

Features:
- Real-time 3D robot visualization
- Interactive view of robot state
- Connects to robot daemon for live updates

### Phase 21: Conversation
| Entity | Type | Description |
|--------|------|-------------|
| Continuous Conversation | Switch | Multi-turn conversation mode |

### Phase 22: Gesture Detection
| Entity | Type | Description |
|--------|------|-------------|
| Gesture Detected | Text Sensor | Current gesture name |
| Gesture Confidence | Sensor (%) | Detection confidence |

### Phase 23: Face Detection
| Entity | Type | Description |
|--------|------|-------------|
| Face Detected | Binary Sensor | Face in view |

### Phase 24: System Diagnostics
| Entity | Type | Description |
|--------|------|-------------|
| CPU Percent | Sensor (%) | CPU usage |
| CPU Temperature | Sensor (°C) | CPU temperature |
| Memory Percent | Sensor (%) | RAM usage |
| Memory Used | Sensor (GB) | RAM used |
| Disk Percent | Sensor (%) | Disk usage |
| Disk Free | Sensor (GB) | Disk free space |
| Uptime | Sensor (hours) | System uptime |
| Process CPU | Sensor (%) | App CPU usage |
| Process Memory | Sensor (MB) | App memory usage |

---

## Sleep Mode

The app does not manage robot sleep/wake transitions. Robot sleep/wake is handled by the Reachy Mini SDK; the app stays aligned with the current SDK behavior and does not expose sleep/wake control entities.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Not responding to wake word | Check Mute is off, reduce background noise, verify Home Assistant is connected |
| Face tracking not working | Ensure adequate lighting, check Face Detected sensor |
| No audio output | Check Speaker Volume, verify TTS engine in HA |
| Can't connect to HA | Verify same network, check port 6053 |
| Gestures not detected | Ensure good lighting, face the camera directly |

---

## Quick Reference

```
Wake Word:     "Okay Nabu"
Stop Word:     "Stop"
ESPHome Port:  6053
Camera Port:   8081 (MJPEG)
```

---

*Reachy Mini Voice Assistant v1.0.9*

### Sendspin Headless Pairing

The robot has no screen, so when the Sendspin server (Home Assistant) starts pairing it expects a code "shown on the device". The code is surfaced through these entities:

| Entity | Type | Description |
|--------|------|-------------|
| Sendspin Pairing Code | Text Sensor | Shows the dynamic pairing code during server pairing; cleared afterwards |
| Sendspin Pairing Window | Switch | Opens a 5-minute pairing window (the headless equivalent of a pairing button) |

Flow: enable **Sendspin Pairing Window** -> start pairing from the HA Sendspin server -> read the code from **Sendspin Pairing Code** -> confirm in HA. Pairing persists (identity + records are stored on disk); no re-pairing after restart.

#### Pairing Code Speech

The robot also **speaks** the pairing code, automatically in the language Home Assistant is configured in. The speech is synthesized on demand through HA's TTS REST API (`/api/tts_get_url`), using whatever TTS integration Home Assistant already has configured - no bundled audio files and no duplicated TTS setup. Provide HA REST access via config or environment variables:

| Environment variable | Description | Default |
|----------------------|-------------|---------|
| `REACHY_HA_URL` | Home Assistant base URL (e.g. `http://192.168.1.100:8123`) | empty (not spoken) |
| `REACHY_HA_TOKEN` | HA long-lived access token (Profile -> Security -> Create token) | empty |
| `REACHY_HA_TTS_PLATFORM` | TTS platform name, only needed to override when several TTS integrations exist | empty (auto-detected from HA's configured TTS) |

Without configuration the code is still shown in the entity and the log - it is just not spoken.
