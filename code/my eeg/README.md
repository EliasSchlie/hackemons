# EEG Emotion Visualization System

Real-time generative art + synchronized audio that visualizes## Hardware Integration

### Local Device (Direct USB/Bluetooth)
**See `LSL_SETUP.md` for complete guide.**

### Network Streaming (Unicorn on Another Computer) 🌐
**See `NETWORK_SETUP.md` for complete guide.**

**Quick Setup for Network:**
1. **Computer 1:** Run Unicorn Suite with LSL streaming enabled
2. **Computer 2 (This Mac):** Install liblsl and set environment variables
3. Set `SIMULATE = False` in `eeg_visuals_clean.py`
4. Run visualization - LSL auto-discovers streams on local network!

**Key Requirements:**
- Both computers on same WiFi/Ethernet network
- Unicorn Suite actively streaming
- No VPN blocking multicast traffic

Supported devices: Unicorn Black, Muse, OpenBCI, Emotiv, g.tec, BrainProducts from EEG data.

**🎮 Simulation Mode:** Works out of the box with synthetic EEG  
**📡 LSL Mode:** Connect to real EEG devices via Lab Streaming Layer

## Features

### Visual Layers
- **Particle Flow Field** - 600 particles flowing based on mental state
- **Organic Shapes** - Soft forms that emerge during relaxed states  
- **Geometric Network** - Sharp patterns during focused states
- **Center Mandala** - Sacred geometry that morphs with arousal

### Mental State Color Mapping
- 🔵 **Deep Blue/Purple** - Deep rest (Delta/Theta) - sleep-like
- 🔷 **Cyan/Teal** - Relaxed (Alpha) - meditation  
- 🟠 **Orange/Amber** - Focused (Beta) - concentration
- 🔴 **Red/Magenta** - Intense (Gamma) - peak activity

## Installation

### Setup Virtual Environment
```bash
cd "/Users/arturodalbagno/Desktop/my eeg"
python3 -m venv .venv
source .venv/bin/activate  # On macOS/Linux
pip install -r requirements.txt
```

### Requirements
```
numpy
scipy
pygame
sounddevice
mne
pylsl
```

All dependencies included in `requirements.txt`.

## Running

### Simulation Mode (Default)
```bash
source .venv/bin/activate
python eeg_visuals_clean.py
```

The system will start in **simulation mode** with synthetic EEG data cycling through 4 mental states.

### Real EEG Mode

1. **Edit Configuration** in `eeg_visuals_clean.py`:
   ```python
   SIMULATE = False  # Change to False for real EEG
   ```

2. **Follow LSL Setup:** See `LSL_SETUP.md` for detailed instructions

3. **Run:** Same command as above - the system auto-detects LSL streams

## Performance Optimizations

The enhanced visuals include several optimizations for 60fps smooth rendering:

1. **Pre-allocated Surfaces** - Reusable surfaces for alpha blending layers
2. **Reduced Particle Count** - 600 particles instead of 1200
3. **Batch Rendering** - Draw to surfaces then blit once
4. **Simplified Geometry** - Fewer connection lines and polygon points
5. **Optimized Resolution** - 1280x720 default (change in config if needed)
6. **Integer Type Casting** - Pre-calculate positions as integers
7. **Reduced Drawing Frequency** - Every 3rd particle drawn

## Configuration

Edit constants in the script files:

```python
WIDTH, HEIGHT = 1280, 720  # Resolution
FS_EEG = 250               # EEG sample rate
WINDOW_SEC = 0.5           # Feature window size
STEP_SEC = 0.10            # Update interval
```

## Mental State Cycle

Simulation cycles through 4 states every 10 seconds:
1. **Relaxed/Alpha** (0-2.5s)
2. **Focused/Beta** (2.5-5s)  
3. **High Arousal/Gamma** (5-7.5s)
4. **Deep Rest/Theta-Delta** (7.5-10s)

Watch how visuals transform between states!

## Hardware Integration

To use with real EEG hardware:

1. Set `SIMULATE = False` in the script
2. Install LSL library: `brew install labstreaminglayer/tap/lsl`
3. Set environment variables:
   ```bash
   export DYLD_LIBRARY_PATH=/opt/homebrew/lib
   export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib
   ```
4. Install pylsl: `pip install pylsl`
5. Ensure EEG device streams via LSL

## Troubleshooting

### Window doesn't open (Exit code 137)
- Check Python has display/accessibility permissions in System Preferences
- Try running without audio first (`run_visual_only.py`)
- Reduce resolution in config

### Low FPS
- Reduce `WIDTH` and `HEIGHT` 
- Decrease particle count in `_init_flow_field()`
- Disable some visual layers

### Audio not working
- Check `sounddevice` installation
- Verify audio devices: `python -c "import sounddevice; print(sounddevice.query_devices())"`
- macOS may require additional audio permissions

## Files

- `eeg_visuals_clean.py` - **✨ Main visualization system** (audio + visuals, simulation + LSL)
- `requirements.txt` - Python dependencies
- `README.md` - This file (quick start)
- `LSL_SETUP.md` - Detailed guide for real EEG hardware integration

## Controls

- **Close window** or **Ctrl+C** to exit
- Window shows real-time FPS counter
- HUD displays frequency bands and mental state

## Credits

Developed for EEG emotion visualization hackathon.
Uses pygame for rendering, scipy for signal processing, MNE for EEG analysis.
