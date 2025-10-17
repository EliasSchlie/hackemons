#!/usr/bin/env python3
"""
Test LSL network connection
Run this to verify you can receive LSL streams from the Unicorn computer
"""

import sys
import time

print("=" * 60)
print("🔍 LSL Network Connection Test")
print("=" * 60)

# Test 1: Check pylsl import
print("\n[1/4] Testing pylsl import...")
try:
    from pylsl import resolve_streams, resolve_byprop, StreamInlet
    print("✅ pylsl imported successfully")
except (ImportError, RuntimeError) as e:
    print(f"❌ Failed to import pylsl: {e}")
    print("\nFix:")
    print("  brew install labstreaminglayer/tap/lsl")
    print("  export DYLD_LIBRARY_PATH=/opt/homebrew/lib:$DYLD_LIBRARY_PATH")
    print("  export PYLSL_LIB=/opt/homebrew/lib/liblsl.dylib")
    sys.exit(1)

# Test 2: Search for any LSL streams
print("\n[2/4] Searching for ANY LSL streams (5 second timeout)...")
print("      (Make sure Unicorn Suite is streaming on other computer)")
streams = resolve_streams(wait_time=5.0)

if len(streams) == 0:
    print("❌ No LSL streams found on network")
    print("\nTroubleshooting:")
    print("  1. Is Unicorn Suite running and streaming?")
    print("  2. Are both computers on same WiFi network?")
    print("  3. Is VPN disabled on both computers?")
    print("  4. Is Windows Firewall allowing Unicorn Suite?")
    print("\nTry:")
    print("  - Restart Unicorn Suite streaming")
    print("  - Check 'ipconfig' on Windows and 'ifconfig' on Mac")
    print("  - Both IPs should be 192.168.x.x or 10.0.x.x")
    sys.exit(1)
else:
    print(f"✅ Found {len(streams)} stream(s) on network:")
    for i, s in enumerate(streams):
        print(f"\n   Stream {i+1}:")
        print(f"   - Name: {s.name()}")
        print(f"   - Type: {s.type()}")
        print(f"   - Channels: {s.channel_count()}")
        print(f"   - Sampling Rate: {s.nominal_srate()} Hz")
        print(f"   - Source: {s.hostname()}")

# Test 3: Look specifically for EEG streams
print("\n[3/4] Searching for EEG-type streams...")
eeg_streams = resolve_byprop('type', 'EEG', timeout=2.0)

if len(eeg_streams) == 0:
    print("⚠️  No streams with type='EEG' found")
    print("    (This might be OK if stream uses different type)")
else:
    print(f"✅ Found {len(eeg_streams)} EEG stream(s)")

# Test 4: Try to connect to first stream
print("\n[4/4] Testing connection to first stream...")
try:
    inlet = StreamInlet(streams[0], max_buflen=2)
    print("✅ Connected to stream successfully")
    
    # Try pulling some data
    print("      Pulling sample data (3 second test)...")
    start_time = time.time()
    sample_count = 0
    
    while time.time() - start_time < 3.0:
        sample, timestamp = inlet.pull_sample(timeout=1.0)
        if sample:
            sample_count += 1
    
    if sample_count > 0:
        print(f"✅ Received {sample_count} samples in 3 seconds")
        print(f"   Sample shape: {len(sample)} channels")
        print(f"   Data rate: ~{sample_count/3.0:.1f} samples/sec")
    else:
        print("⚠️  Connected but no data received")
        print("    Check if Unicorn is actually recording/streaming")
    
    inlet.close_stream()
    
except Exception as e:
    print(f"❌ Connection failed: {e}")
    sys.exit(1)

# Success!
print("\n" + "=" * 60)
print("🎉 SUCCESS! LSL network connection is working")
print("=" * 60)
print("\nNext steps:")
print("1. Edit eeg_visuals_clean.py:")
print("   Set: SIMULATE = False")
print("2. Run: python eeg_visuals_clean.py")
print("3. Enjoy real-time brain visualization! 🧠")
