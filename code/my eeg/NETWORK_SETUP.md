# Network LSL Setup Guide

## Overview

Your setup:
- **Computer 1 (Windows/Unicorn):** Unicorn Hybrid Black + Unicorn Suite → LSL stream
- **Computer 2 (Your Mac):** This visualization receives stream over network

LSL automatically discovers streams across the local network - no manual IP configuration needed!

## Step-by-Step Setup

### On Computer 1 (Unicorn Computer)

1. **Connect Unicorn Hybrid Black**
   - Power on the device
   - Pair via Bluetooth
   - Verify connection in Unicorn Suite

2. **Start LSL Streaming in Unicorn Suite**
   - Open Unicorn Suite
   - Go to **"Unicorn LSL"** or **"Streaming"** settings
   - Enable **"LSL Output"** or **"Network Streaming"**
   - Click **"Start Streaming"**
   
   You should see a message like: `"LSL stream active: UN-2021.09.15"`

3. **Verify Network Connection**
   - Both computers must be on the **same WiFi network** or connected via Ethernet
   - Check IP addresses are in same subnet (e.g., both `192.168.1.x`)
   - Disable VPNs that might block local network traffic

4. **Test with LabRecorder (Optional)**
   - Download [LabRecorder](https://github.com/labstreaminglayer/App-LabRecorder/releases) on Computer 1
   - Open LabRecorder
   - Click **"Update"** - should see Unicorn stream
   - This confirms LSL is broadcasting

### On Computer 2 (Your Mac - This Computer)

1. **Install liblsl Native Library**
   ```bash
   brew install labstreaminglayer/tap/lsl
   ```

2. **Set Environment Variables**
   
   Add to `~/.zshrc`:
   ```bash
   export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH
   export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib
   ```
   
   Then reload:
   ```bash
   source ~/.zshrc
   ```

3. **Verify pylsl Installation**
   ```bash
   cd "/Users/arturodalbagno/Desktop/my eeg"
   source .venv/bin/activate
   python -c "from pylsl import resolve_byprop; print('✓ pylsl works!')"
   ```

4. **Configure Visualization for LSL Mode**
   
   Edit `eeg_visuals_clean.py` line 29:
   ```python
   SIMULATE = False  # Change from True to False
   ```

5. **Run the Visualization**
   ```bash
   cd "/Users/arturodalbagno/Desktop/my eeg"
   source .venv/bin/activate
   python eeg_visuals_clean.py
   ```

Expected output:
```
📡 Mode: LSL STREAMING (Searching for EEG device...)
🔍 Searching for EEG stream...
✅ Connected to EEG stream:
   Device: UN-2021.09.15
   Channels: 8
   Sampling rate: 250.0 Hz
🧠 Feature extraction started
🔊 Audio stream started successfully
▶️  Enhanced visualization running
```

## Network Requirements

### Same Network
Both computers **MUST** be on the same local network:
- ✅ Same WiFi network
- ✅ Same Ethernet network
- ✅ WiFi (Computer 1) ↔ Ethernet (Computer 2) on same router
- ❌ Different WiFi networks
- ❌ Mobile hotspot (often blocks multicast)
- ❌ VPN active on either computer

### Firewall Settings

**Windows (Computer 1):**
- Allow Unicorn Suite through firewall
- Allow LSL multicast (UDP port 16571)
- Windows Firewall → Allow an app → Unicorn Suite

**macOS (Computer 2):**
- System Preferences → Security & Privacy → Firewall
- If enabled: Firewall Options → Allow Python
- Usually no changes needed if firewall is off

### Port Information
LSL uses:
- **UDP port 16571** for stream discovery (multicast)
- **Random TCP ports** for data transmission (ephemeral ports)

Most home routers allow this by default.

## Troubleshooting

### "No EEG stream found"

1. **Verify both computers on same network:**
   ```bash
   # On Mac, check IP:
   ifconfig | grep "inet "
   # On Windows, check IP:
   ipconfig
   # Both should be in same subnet (e.g., 192.168.1.x)
   ```

2. **Check Unicorn Suite is streaming:**
   - Look for "LSL Active" or "Streaming" indicator
   - Try stopping and restarting stream
   - Check Unicorn Suite log for errors

3. **Test stream discovery on Windows:**
   - Download [LabRecorder](https://github.com/labstreaminglayer/App-LabRecorder/releases)
   - Open on Windows computer
   - Click "Update" - should see Unicorn stream
   - If visible there, network is working

4. **Increase timeout on Mac:**
   Edit `eeg_visuals_clean.py` line ~113:
   ```python
   streams = resolve_byprop('type', 'EEG', timeout=10.0)  # Increase from 5.0
   ```

5. **Check for stream name:**
   Sometimes Unicorn uses different stream names. Try this test:
   ```bash
   cd "/Users/arturodalbagno/Desktop/my eeg"
   source .venv/bin/activate
   python -c "
   from pylsl import resolve_streams
   import time
   print('Searching for ANY LSL streams...')
   streams = resolve_streams(wait_time=5.0)
   print(f'Found {len(streams)} stream(s):')
   for s in streams:
       info = s
       print(f'  - Name: {info.name()}, Type: {info.type()}, Channels: {info.channel_count()}')
   "
   ```

6. **Disable VPN/Antivirus:**
   - Turn off VPN on both computers
   - Temporarily disable antivirus
   - Check Windows Defender isn't blocking

### "pylsl not available"

```bash
cd "/Users/arturodalbagno/Desktop/my eeg"
source .venv/bin/activate
pip install pylsl
```

### "liblsl.dylib not found"

```bash
# Install via Homebrew
brew install labstreaminglayer/tap/lsl

# Set environment variables in ~/.zshrc
export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH
export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib

# Reload shell
source ~/.zshrc
```

### Connection drops/stutters

- **WiFi interference:** Use 5GHz band instead of 2.4GHz
- **Distance:** Move computers closer to router
- **Network load:** Close bandwidth-heavy apps (streaming, downloads)
- **Buffer size:** LSL uses 360s buffer by default - should handle brief interruptions

### Latency issues

Expected latency: **100-500ms** (network + processing)

To check actual latency:
- LSL timestamps are included in data
- System prints processing time in console
- Visual response should feel near real-time for attention/relaxation changes

## Unicorn Suite Settings

Recommended settings in Unicorn Suite:

| Setting | Value | Notes |
|---------|-------|-------|
| **Sample Rate** | 250 Hz | Standard for Unicorn |
| **LSL Stream Name** | UN-2021.09.15 | Auto-generated |
| **LSL Stream Type** | EEG | Required for auto-detection |
| **Channels** | 8 | Fz, C3, Cz, C4, Pz, PO7, Oz, PO8 |
| **Send Markers** | Optional | Event markers (not used currently) |

## Alternative: Manual IP Configuration (If Needed)

If multicast discovery fails, you can manually specify the stream source:

1. **Get Windows computer IP:**
   ```cmd
   ipconfig
   # Look for IPv4 Address, e.g., 192.168.1.100
   ```

2. **Edit `eeg_visuals_clean.py`** around line 113:
   ```python
   # Instead of:
   streams = resolve_byprop('type', 'EEG', timeout=5.0)
   
   # Use:
   from pylsl import StreamInfo, resolve_stream
   streams = resolve_stream('name', 'UN-2021.09.15')  # Use actual stream name
   ```

This is rarely needed - LSL multicast usually works fine.

## Testing Checklist

Before running visualization:

- [ ] Unicorn connected and powered on
- [ ] Unicorn Suite open and streaming (LSL indicator active)
- [ ] Both computers on same WiFi/network
- [ ] liblsl installed on Mac (`brew install labstreaminglayer/tap/lsl`)
- [ ] Environment variables set in `~/.zshrc`
- [ ] `SIMULATE = False` in `eeg_visuals_clean.py`
- [ ] No VPN active on either computer
- [ ] Firewall allows Python (Mac) and Unicorn Suite (Windows)

## Success Indicators

When working correctly, you'll see:

**On Mac console:**
```
📡 Mode: LSL STREAMING (Searching for EEG device...)
🔍 Searching for EEG stream...
✅ Connected to EEG stream:
   Device: UN-2021.09.15
   Channels: 8
   Sampling rate: 250.0 Hz
🧠 Feature extraction started
🔊 Audio stream started successfully
```

**Visualization window:**
- Real-time updates based on actual brain activity
- HUD shows live band powers
- Colors/shapes change with mental state
- Audio pitch/rhythm reflects brain waves

## Performance Over Network

| Metric | Local | Network | Notes |
|--------|-------|---------|-------|
| **Latency** | ~100ms | ~200-500ms | Acceptable for visualization |
| **Bandwidth** | N/A | ~8 KB/s | Minimal network load |
| **Reliability** | 100% | 99%+ | Occasional packet loss OK |
| **FPS** | 60 | 60 | No visual impact |

Network streaming is very reliable for this use case!

## Going Back to Simulation

If you need to test without the Unicorn:

```python
SIMULATE = True  # Change back in eeg_visuals_clean.py
```

System immediately switches to synthetic EEG.

## Advanced: Multiple Streams

If you have multiple EEG devices streaming:

```python
# List all EEG streams
streams = resolve_byprop('type', 'EEG', timeout=5.0)
for i, s in enumerate(streams):
    print(f"{i}: {s.name()} - {s.channel_count()} channels")

# Use specific stream
inlet = StreamInlet(streams[0])  # First stream
```

## Support

If issues persist:
1. Test with LabRecorder on both computers
2. Check router settings (multicast should be enabled)
3. Try wired Ethernet connection for testing
4. Contact g.tec support for Unicorn Suite streaming issues

LSL is battle-tested for multi-computer setups - this should work smoothly! 🚀
