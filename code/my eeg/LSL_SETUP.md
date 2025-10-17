# LSL Setup Guide for Real EEG Data

## Quick Start

To switch from simulation to real EEG data, edit `eeg_visuals_clean.py`:

```python
SIMULATE = False  # Change from True to False
```

## macOS LSL Setup

### 1. Install liblsl (native library)

Choose one method:

**Option A: Homebrew**
```bash
brew install labstreaminglayer/tap/lsl
```

**Option B: Conda**
```bash
conda install -c conda-forge liblsl
```

### 2. Set Environment Variables

Add to your `~/.zshrc`:

```bash
export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH
export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib
```

Then reload:
```bash
source ~/.zshrc
```

### 3. Verify pylsl Installation

```bash
cd "/Users/arturodalbagno/Desktop/my eeg"
source .venv/bin/activate
python -c "from pylsl import StreamInlet; print('✓ pylsl works!')"
```

## Supported EEG Devices

Any device that streams via LSL, including:

- **Unicorn Hybrid Black** (8 channels, 250 Hz)
- **Muse S/2** (4-5 channels, 256 Hz)
- **OpenBCI Cyton** (8 channels, 250 Hz)
- **g.tec g.Nautilus** (8-64 channels, variable rates)
- **Emotiv EPOC** (14 channels, 128 Hz)
- **BrainProducts actiCHamp** (32+ channels, variable rates)

## Configuration Adjustments

### Channel Count

If your device has different channels:

```python
N_CH = 4  # For Muse (4 channels)
N_CH = 14  # For Emotiv EPOC (14 channels)
```

### Sampling Rate

If your device uses different sampling rate:

```python
FS_EEG = 256  # For Muse
FS_EEG = 128  # For Emotiv EPOC
```

**Important:** Also update filter settings if sampling rate changes:
```python
BP_ba = butter_bandpass(BANDPASS[0], BANDPASS[1], FS_EEG)
NOTCH_ba = notch_50hz(FS_EEG) if EU_50HZ else None
```

### Channel Mapping

For valence asymmetry to work properly, ensure frontal channels are included:
- **Muse:** TP9, AF7, AF8, TP10 (asymmetry uses AF7 vs AF8)
- **OpenBCI:** Fp1, Fp2 should be in first channels
- **Unicorn:** Fz, C3, Cz, C4, Pz, PO7, Oz, PO8

## Testing LSL Connection

### 1. Start Your EEG Device

Make sure your device app is running and streaming to LSL:
- **Unicorn:** Use Unicorn Suite
- **Muse:** Use Mind Monitor app
- **OpenBCI:** Use OpenBCI GUI with LSL output enabled

### 2. Verify Stream with LabRecorder

Download [LabRecorder](https://github.com/labstreaminglayer/App-LabRecorder/releases) to test:
1. Open LabRecorder
2. Click "Update" - should see your device
3. If visible, LSL is working!

### 3. Run the Visualization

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
```

## Troubleshooting

### Error: "No EEG stream found"

1. Make sure device is powered on and connected
2. Verify device app is running and streaming
3. Test with LabRecorder to confirm stream is visible
4. Check that stream type is "EEG" (some devices use "ExG" or "BioSignal")

### Error: "pylsl not available"

```bash
source .venv/bin/activate
pip install pylsl
```

### Error: "liblsl.dylib not found"

```bash
brew install labstreaminglayer/tap/lsl
export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH
export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib
```

### Channel Count Mismatch Warning

If you see:
```
⚠️  Warning: Stream has 4 channels, config expects 8
```

Edit config:
```python
N_CH = 4  # Match your device
```

### Poor Signal Quality

1. Check electrode contact - all should show good impedance
2. Wet electrodes with saline solution (if using wet electrodes)
3. Reduce movement artifacts - sit still
4. Adjust notch filter for your region:
   ```python
   EU_50HZ = False  # If in US (60 Hz)
   EU_50HZ = True   # If in EU/Asia (50 Hz)
   ```

## Performance Notes

- **Latency:** ~100-300ms typical (EEG → LSL → Processing → Display)
- **CPU Usage:** 20-40% on M1/M2 Macs
- **FPS:** Should maintain 60 FPS with real data
- **Data Rate:** ~2-4 KB/s for 8 channels at 250 Hz

## Going Back to Simulation

Just change:
```python
SIMULATE = True
```

No need to disconnect device or change anything else.
