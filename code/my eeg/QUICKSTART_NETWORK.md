# Quick Start: Network EEG Setup

Your setup: **Unicorn on Computer 1 → Network → Visualization on Computer 2 (Mac)**

## 🎯 Step-by-Step Checklist

### On Computer 1 (Windows with Unicorn)

- [ ] **Power on Unicorn Hybrid Black**
- [ ] **Open Unicorn Suite**
- [ ] **Enable LSL streaming** in Unicorn Suite settings
- [ ] **Start recording/streaming** - look for "LSL Active" indicator
- [ ] **Note the network:** What WiFi network is it connected to?

### On Computer 2 (Your Mac)

#### One-Time Setup (First Time Only)

- [ ] **Install liblsl:**
  ```bash
  brew install labstreaminglayer/tap/lsl
  ```

- [ ] **Add to `~/.zshrc`:**
  ```bash
  echo 'export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH' >> ~/.zshrc
  echo 'export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib' >> ~/.zshrc
  source ~/.zshrc
  ```

- [ ] **Verify pylsl works:**
  ```bash
  cd "/Users/arturodalbagno/Desktop/my eeg"
  source .venv/bin/activate
  python -c "from pylsl import resolve_streams; print('✓ Works!')"
  ```

#### Every Time You Run

- [ ] **Connect to SAME WiFi** as Computer 1
- [ ] **Edit `eeg_visuals_clean.py`** line 29:
  ```python
  SIMULATE = False  # Change from True
  ```

- [ ] **Test connection (optional but recommended):**
  ```bash
  cd "/Users/arturodalbagno/Desktop/my eeg"
  source .venv/bin/activate
  python test_lsl_connection.py
  ```

- [ ] **Run visualization:**
  ```bash
  cd "/Users/arturodalbagno/Desktop/my eeg"
  source .venv/bin/activate
  python eeg_visuals_clean.py
  ```

## ✅ Expected Output (Success)

```
====================================================
🎨 EEG Enhanced Generative Visualization + Audio
====================================================
📡 Mode: LSL STREAMING (Searching for EEG device...)
----------------------------------------------------
🔍 Searching for EEG stream...
✅ Connected to EEG stream:
   Device: UN-2021.09.15
   Channels: 8
   Sampling rate: 250.0 Hz
🧠 Feature extraction started
🔊 Audio stream started successfully
▶️  Enhanced visualization running - Close window to exit
```

Then you should see:
- Window opens with visualizations
- Visuals respond to real brain activity
- Audio synthesizes based on brain waves
- HUD shows live frequency band powers

## ❌ Common Issues

### "No EEG stream found"

**Cause:** Computers not on same network or Unicorn not streaming

**Fix:**
1. Check both computers on SAME WiFi:
   - Mac: Click WiFi icon, check network name
   - Windows: Click WiFi icon, check network name
2. Restart LSL streaming in Unicorn Suite
3. Run `python test_lsl_connection.py` to diagnose

### "pylsl not available" or "liblsl not found"

**Fix:**
```bash
brew install labstreaminglayer/tap/lsl
export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH
export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib
source ~/.zshrc
```

### Stream found but no data

**Cause:** Unicorn not actively recording

**Fix:** In Unicorn Suite, click "Start Recording" or "Start Acquisition"

## 📚 More Help

- **Detailed network setup:** See `NETWORK_SETUP.md`
- **General LSL setup:** See `LSL_SETUP.md`
- **Test connection:** Run `python test_lsl_connection.py`

## 🔄 Switch Back to Simulation

To test without Unicorn:
```python
SIMULATE = True  # Change back in eeg_visuals_clean.py
```

## 📞 Quick Test Command

Copy-paste this to test everything at once:

```bash
cd "/Users/arturodalbagno/Desktop/my eeg" && \
source .venv/bin/activate && \
echo "Testing LSL..." && \
python test_lsl_connection.py && \
echo -e "\n✅ Ready! Now edit SIMULATE=False and run:\npython eeg_visuals_clean.py"
```
