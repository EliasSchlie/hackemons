"""
Enhanced EEG Emotion Visuals - Clean optimized version
Multi-layered generative art synchronized with audio
Expresses mental states through organic/geometric forms, color, and sound
"""
import os
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import threading
import time
import queue
import math
from dataclasses import dataclass
from typing import Dict

import numpy as np
from scipy.signal import welch, butter, iirnotch, filtfilt
import sounddevice as sd
import pygame
from pygame import gfxdraw

# Try to import LSL - may fail if liblsl not installed
try:
    from pylsl import StreamInlet, resolve_byprop
    LSL_AVAILABLE = True
except (ImportError, RuntimeError) as e:
    LSL_AVAILABLE = False
    StreamInlet = None
    resolve_byprop = None

# ---------- CONFIG ----------
FS_EEG = 250
N_CH = 8
SIMULATE = True  # Set to False to use real EEG via LSL
WINDOW_SEC = 0.5
STEP_SEC = 0.10
EU_50HZ = True
BANDPASS = (1.0, 45.0)
WIDTH, HEIGHT = 1280, 720

# Audio
FS_AUDIO = 48000
AUDIO_BLOCK = 1024

# ---------- FREQUENCY BANDS ----------
BANDS: Dict[str, tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta":  (13.0, 30.0),
    "gamma": (30.0, 45.0),
}
BAND_KEYS = list(BANDS.keys())

# ---------- SHARED STATE ----------
@dataclass
class FeatureState:
    timestamp: float
    band_rel: Dict[str, float]
    arousal: float
    valence: float

state_lock = threading.Lock()
shared_state = FeatureState(
    timestamp=0.0,
    band_rel={k: 0.0 for k in BAND_KEYS},
    arousal=0.0,
    valence=0.0,
)

# ---------- FILTERS ----------
def butter_bandpass(low, high, fs, order=4):
    b, a = butter(order, [low/(fs/2.0), high/(fs/2.0)], btype='band')
    return b, a

def notch_50hz(fs, q=30.0, f0=50.0):
    b, a = iirnotch(f0/(fs/2.0), Q=q)
    return b, a

BP_ba = butter_bandpass(BANDPASS[0], BANDPASS[1], FS_EEG)
NOTCH_ba = notch_50hz(FS_EEG) if EU_50HZ else None

def clean_window(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    if NOTCH_ba is not None:
        b, a = NOTCH_ba
        try:
            x = filtfilt(b, a, x, axis=0, method='gust')
        except:
            pass
    b, a = BP_ba
    try:
        x = filtfilt(b, a, x, axis=0, method='gust')
    except:
        pass
    return x

# ---------- EEG READER ----------
class EEGReader(threading.Thread):
    def __init__(self, out_q: queue.Queue):
        super().__init__(daemon=True)
        self.out_q = out_q
        self.running = True

    def run(self):
        if SIMULATE:
            self._sim_loop()
        else:
            self._lsl_loop()
    
    def _lsl_loop(self):
        """Read real EEG data from LSL stream"""
        if not LSL_AVAILABLE:
            print("❌ Error: pylsl not available. Set SIMULATE=True or install pylsl")
            return
        
        print("🔍 Searching for EEG stream...")
        try:
            streams = resolve_byprop('type', 'EEG', timeout=5.0)
            if not streams:
                print("❌ No EEG stream found. Make sure device is streaming.")
                print("   Set SIMULATE=True to use simulation mode.")
                return
            
            inlet = StreamInlet(streams[0], max_buflen=2)
            info = inlet.info()
            actual_fs = info.nominal_srate()
            actual_ch = info.channel_count()
            
            print(f"✅ Connected to EEG stream:")
            print(f"   Device: {info.name()}")
            print(f"   Channels: {actual_ch}")
            print(f"   Sampling rate: {actual_fs} Hz")
            
            if actual_ch != N_CH:
                print(f"⚠️  Warning: Stream has {actual_ch} channels, config expects {N_CH}")
                print(f"   Using min({actual_ch}, {N_CH}) channels")
            
            hop = max(1, int(STEP_SEC*FS_EEG))
            buffer = []
            
            while self.running:
                samples, timestamps = inlet.pull_chunk(timeout=1.0, max_samples=hop*2)
                if samples:
                    arr = np.array(samples, dtype=np.float32)
                    # Use only N_CH channels
                    arr = arr[:, :min(N_CH, actual_ch)]
                    # Pad if fewer channels
                    if arr.shape[1] < N_CH:
                        arr = np.pad(arr, ((0, 0), (0, N_CH - arr.shape[1])), mode='constant')
                    buffer.extend(arr)
                    
                    # Emit chunks at regular intervals
                    while len(buffer) >= hop:
                        chunk = np.array(buffer[:hop], dtype=np.float32)
                        buffer = buffer[hop:]
                        self.out_q.put((chunk, time.time()))
                else:
                    time.sleep(0.001)
                    
        except Exception as e:
            print(f"❌ LSL Error: {e}")
            print("   Set SIMULATE=True to use simulation mode.")
    
    def _sim_loop(self):
        """Generate simulated EEG data"""
        rng = np.random.default_rng(42)
        hop = max(1, int(STEP_SEC*FS_EEG))
        phase = np.zeros(N_CH)
        base_freqs = np.array([9, 7, 10, 12, 18, 22, 30, 4], dtype=float)
        
        print("📊 EEG simulation started")
        cycle_time = 0
        
        while self.running:
            cycle_time += STEP_SEC
            state_phase = (cycle_time / 15.0) % 1.0
            
            # State profiles for smooth transitions
            state_profiles = [
                np.array([0.8, 1.0, 1.5, 1.3, 0.6, 0.5, 0.4, 0.9]),
                np.array([0.5, 0.7, 0.9, 1.8, 1.5, 1.2, 0.8, 0.6]),
                np.array([0.4, 0.5, 0.6, 1.2, 1.8, 2.0, 1.6, 0.5]),
                np.array([1.2, 1.8, 0.8, 0.6, 0.4, 0.3, 0.2, 1.5])
            ]
            
            # Smooth interpolation
            scaled_phase = state_phase * 4.0
            state_idx = int(scaled_phase) % 4
            next_idx = (state_idx + 1) % 4
            blend = scaled_phase - int(scaled_phase)
            blend_smooth = blend * blend * (3 - 2 * blend)
            
            freqs = base_freqs * (state_profiles[state_idx] * (1 - blend_smooth) + 
                                 state_profiles[next_idx] * blend_smooth)
            
            ns = hop
            t = (np.arange(ns)/FS_EEG)[:, None]
            phase += 2*np.pi*freqs*(ns/FS_EEG)
            block = 0.6*np.sin(2*np.pi*freqs[None,:]*t + phase[None,:])
            block += 0.05*rng.standard_normal(size=block.shape)
            block = np.clip(block, -1.0, 1.0)
            self.out_q.put((block.astype(np.float32), time.time()))
            time.sleep(STEP_SEC*0.9)

# ---------- FEATURE EXTRACTION ----------
class FeatureWorker(threading.Thread):
    def __init__(self, in_q: queue.Queue):
        super().__init__(daemon=True)
        self.in_q = in_q
        self.running = True
        self.buffer = np.zeros((0, N_CH), dtype=np.float32)
        self.target = int(WINDOW_SEC*FS_EEG)
        self.alpha = 0.15
        self._band_rel = {k: 0.2 for k in BAND_KEYS}
        self._arousal = 0.0
        self._valence = 0.0

    def run(self):
        print("🧠 Feature extraction started")
        while self.running:
            try:
                block, ts = self.in_q.get(timeout=0.2)
            except queue.Empty:
                continue
            self.buffer = np.vstack([self.buffer, block])
            if len(self.buffer) >= self.target:
                win = self.buffer[-self.target:]
                self.compute_and_publish(win, ts)
            if len(self.buffer) > 3*self.target:
                self.buffer = self.buffer[-3*self.target:]

    def compute_and_publish(self, win: np.ndarray, ts: float):
        try:
            sig = clean_window(win)
        except:
            sig = win
        
        nper = min(len(sig), int(0.5*FS_EEG))
        nper = max(nper, int(0.25*FS_EEG))
        freqs, psd = welch(sig, fs=FS_EEG, nperseg=nper, axis=0)
        total = np.trapezoid(psd, freqs, axis=0) + 1e-12
        
        new_rel = {}
        for k,(f1,f2) in BANDS.items():
            idx = (freqs>=f1) & (freqs<f2)
            bp = np.trapezoid(psd[idx], freqs[idx], axis=0)
            new_rel[k] = float(np.mean(bp / total))
        
        s = sum(new_rel.values()) + 1e-9
        new_rel = {k: v/s for k,v in new_rel.items()}

        ar = (new_rel["beta"] + new_rel["gamma"]) / (new_rel["alpha"] + new_rel["theta"] + 1e-6)
        ar = float(np.clip(np.tanh(0.8*ar), 0.0, 1.0))
        va = float(np.clip((new_rel["alpha"] - 0.3) * 2.0, -1.0, 1.0))

        a = self.alpha
        for k in BAND_KEYS:
            self._band_rel[k] = (1-a)*self._band_rel[k] + a*new_rel[k]
        self._arousal = (1-a)*self._arousal + a*ar
        self._valence = (1-a)*self._valence + a*va

        with state_lock:
            shared_state.timestamp = ts
            shared_state.band_rel = dict(self._band_rel)
            shared_state.arousal = float(self._arousal)
            shared_state.valence = float(self._valence)

# ---------- AUDIO ENGINE ----------
class EEGSynth:
    def __init__(self, fs=FS_AUDIO):
        self.fs = fs
        self.base = 110.0
        self.partials = np.array([1.0, 2.0, 3.0, 4.0, 5.0], dtype=np.float64)
        self.phase = np.zeros_like(self.partials)
        self.amp = np.zeros_like(self.partials)
        self.target_amp = np.zeros_like(self.partials)
        self.slew = 0.008
        self.lfo_phase = 0.0
        print("🔊 Audio synthesis initialized")

    def map_features(self):
        with state_lock:
            b = shared_state.band_rel.copy()
            ar = shared_state.arousal
            va = shared_state.valence
        
        self.target_amp = np.array([
            0.5 * b["delta"],
            0.7 * b["theta"],
            0.9 * b["alpha"],
            0.6 * b["beta"],
            0.4 * b["gamma"]
        ], dtype=np.float64)
        
        brightness = np.array([1.0, 1.0, 0.8 + 0.3*ar, 0.7 + 0.5*ar, 0.6 + 0.7*ar])
        self.target_amp *= brightness
        
        detune = 1.0 + (va * 0.02)
        freqs = self.base * self.partials * detune
        bpm = 40 + 100 * ar
        
        return freqs, bpm, va

    def callback(self, outdata, frames, time_info, status):
        freqs, bpm, va = self.map_features()
        
        self.amp += self.slew * (self.target_amp - self.amp)
        
        sig = np.zeros(frames, dtype=np.float64)
        inc = (2 * np.pi * freqs) / self.fs
        
        for i in range(len(freqs)):
            ph = self.phase[i] + inc[i] * np.arange(frames)
            sig += self.amp[i] * np.sin(ph)
            self.phase[i] = (ph[-1] + inc[i]) % (2 * np.pi)
        
        lfo_f = bpm / 60.0
        lfo_inc = 2 * np.pi * lfo_f / self.fs
        ph = self.lfo_phase + lfo_inc * np.arange(frames)
        self.lfo_phase = (ph[-1] + lfo_inc) % (2 * np.pi)
        
        pulse = ((np.sin(ph) + 1.0) / 2.0) ** 2
        depth = 0.3 + 0.5 * min(1.0, bpm / 140)
        mod = (1.0 - depth) + depth * pulse
        sig *= mod
        
        sig = np.tanh(0.8 * sig)
        
        left = 0.5 + 0.2 * va
        right = 1.0 - left
        out = np.stack([left * sig, right * sig], axis=1).astype(np.float32)
        outdata[:] = out * 0.3

# ---------- VISUALS ----------
class EnhancedVisuals:
    def __init__(self, width=WIDTH, height=HEIGHT):
        pygame.init()
        pygame.display.set_caption("EEG Emotion Visuals - Enhanced")
        self.screen = pygame.display.set_mode((width, height), pygame.DOUBLEBUF)
        self.clock = pygame.time.Clock()
        self.width, self.height = width, height
        self.cx, self.cy = width // 2, height // 2
        
        self.flow_field = self._init_flow_field(600)
        self.organic_shapes = self._init_organic_shapes()
        self.geometric_nodes = self._init_geometric_nodes()
        
        self.organic_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.geometric_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.mandala_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.flow_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        
        self.font_large = pygame.font.SysFont("Arial", 32, bold=True)
        self.font_small = pygame.font.SysFont("Arial", 16)
        
        self.time = 0.0
        self.smooth_color = (100, 100, 200)
        self.smooth_arousal = 0.0
        self.smooth_valence = 0.0
        self.color_lerp_speed = 0.05
        self.audio_stream = None
        
        print("🎨 Enhanced visual system initialized")

    def _init_flow_field(self, n_particles):
        return {
            'pos': np.random.rand(n_particles, 2),
            'vel': np.random.randn(n_particles, 2) * 0.001,
            'age': np.random.rand(n_particles),
        }

    def _init_organic_shapes(self):
        n_blobs = 8
        return [{
            'angle': i * 2 * math.pi / n_blobs,
            'phase': np.random.rand() * 2 * math.pi,
            'radius': 0.0,
        } for i in range(n_blobs)]

    def _init_geometric_nodes(self):
        n_nodes = 24
        return [{
            'angle': i * 2 * math.pi / n_nodes,
            'distance': 200 + np.random.rand() * 100,
            'phase': np.random.rand() * 2 * math.pi,
        } for i in range(n_nodes)]

    def get_mental_state_color(self, bands: Dict[str, float], arousal: float, valence: float):
        if bands["delta"] > 0.3 or bands["theta"] > 0.35:
            hue = 240 + valence * 40
            sat = 0.7 + arousal * 0.2
            val = 0.3 + arousal * 0.4
            state = "Deep Rest"
        elif bands["alpha"] > 0.35:
            hue = 180 + valence * 30
            sat = 0.6 + arousal * 0.3
            val = 0.5 + arousal * 0.4
            state = "Relaxed"
        elif bands["beta"] > 0.3:
            hue = 30 + valence * 20
            sat = 0.7 + arousal * 0.2
            val = 0.6 + arousal * 0.3
            state = "Focused"
        else:
            hue = 340 + valence * 30
            sat = 0.8 + arousal * 0.15
            val = 0.5 + arousal * 0.4
            state = "Intense"
        
        return self.hsv_to_rgb(hue % 360, sat, val), state

    @staticmethod
    def hsv_to_rgb(h_deg, s, v):
        h = (h_deg % 360) / 360.0
        i = int(h * 6.0) % 6
        f = h * 6.0 - i
        p = v * (1.0 - s)
        q = v * (1.0 - f * s)
        t = v * (1.0 - (1.0 - f) * s)
        if i == 0: r, g, b = v, t, p
        elif i == 1: r, g, b = q, v, p
        elif i == 2: r, g, b = p, v, t
        elif i == 3: r, g, b = p, q, v
        elif i == 4: r, g, b = t, p, v
        else: r, g, b = v, p, q
        return (int(255*r), int(255*g), int(255*b))

    def draw_organic_forms(self, color, bands: Dict[str, float], arousal: float):
        alpha_power = bands["alpha"]
        theta_power = bands["theta"]
        
        if alpha_power > 0.25 or theta_power > 0.25:
            base_radius = 150 + alpha_power * 300
            complexity = int(6 + alpha_power * 12)
            
            for blob in self.organic_shapes:
                blob['phase'] += 0.02 * (1.0 - arousal)
                blob['radius'] = base_radius + 50 * math.sin(blob['phase'])
                
                points = []
                for i in range(complexity):
                    angle = blob['angle'] + (i * 2 * math.pi / complexity)
                    noise = math.sin(angle * 3 + blob['phase']) * 30
                    r = blob['radius'] + noise
                    x = self.cx + r * math.cos(angle)
                    y = self.cy + r * math.sin(angle)
                    points.append((int(x), int(y)))
                
                if len(points) > 2:
                    alpha_val = int(40 + alpha_power * 80)
                    col = (*color, alpha_val)
                    pygame.draw.polygon(self.organic_surface, col, points)
                    self.screen.blit(self.organic_surface, (0, 0))
                    self.organic_surface.fill((0, 0, 0, 0))

    def draw_geometric_network(self, color, bands: Dict[str, float], arousal: float):
        beta_power = bands["beta"]
        gamma_power = bands["gamma"]
        
        if beta_power > 0.25 or gamma_power > 0.2:
            complexity = arousal
            
            for i, node in enumerate(self.geometric_nodes):
                node['phase'] += 0.03 * (0.5 + arousal)
                
                angle = node['angle'] + node['phase'] * 0.1
                dist = node['distance'] + 50 * math.sin(node['phase'])
                x = self.cx + dist * math.cos(angle)
                y = self.cy + dist * math.sin(angle)
                
                node_size = int(3 + beta_power * 8)
                gfxdraw.filled_circle(self.screen, int(x), int(y), node_size, color)
                gfxdraw.aacircle(self.screen, int(x), int(y), node_size, color)
                
                if i < len(self.geometric_nodes) - 1:
                    j = i + 1
                    other = self.geometric_nodes[j]
                    angle2 = other['angle'] + other['phase'] * 0.1
                    dist2 = other['distance'] + 50 * math.sin(other['phase'])
                    x2 = self.cx + dist2 * math.cos(angle2)
                    y2 = self.cy + dist2 * math.sin(angle2)
                    
                    alpha_val = int(30 + complexity * 80)
                    col = (*color, alpha_val)
                    pygame.draw.aaline(self.geometric_surface, col, (int(x), int(y)), (int(x2), int(y2)), 1)

    def draw_flow_field(self, color, bands: Dict[str, float], arousal: float):
        field = self.flow_field
        n_particles = len(field['pos'])
        self.flow_surface.fill((0, 0, 0, 0))
        
        turbulence = bands["gamma"] * 0.5 + bands["beta"] * 0.3
        
        x = field['pos'][:, 0] * self.width
        y = field['pos'][:, 1] * self.height
        
        dx_center = (self.cx - x) / self.width
        dy_center = (self.cy - y) / self.height
        center_pull = bands["beta"] * 0.0001
        
        angle_to_center = np.arctan2(y - self.cy, x - self.cx)
        circ_strength = bands["alpha"] * 0.0003
        dx_circ = -np.sin(angle_to_center) * circ_strength
        dy_circ = np.cos(angle_to_center) * circ_strength
        
        noise_x = np.sin(y / 100.0 + self.time) * turbulence * 0.0002
        noise_y = np.cos(x / 100.0 + self.time) * turbulence * 0.0002
        
        field['vel'][:, 0] += dx_center * center_pull + dx_circ + noise_x
        field['vel'][:, 1] += dy_center * center_pull + dy_circ + noise_y
        field['vel'] *= 0.95
        
        field['pos'] += field['vel']
        field['pos'] = field['pos'] % 1.0
        
        field['age'] += 0.01
        field['age'] = field['age'] % 1.0
        
        x = (field['pos'][:, 0] * self.width).astype(int)
        y = (field['pos'][:, 1] * self.height).astype(int)
        ages = field['age']
        
        size = max(1, int(1 + arousal * 3))
        
        for i in range(0, n_particles, 3):
            age = ages[i]
            alpha_val = int(255 * (1.0 - age) * 0.6)
            if alpha_val > 10 and 0 <= x[i] < self.width and 0 <= y[i] < self.height:
                col = (*color, alpha_val)
                gfxdraw.filled_circle(self.flow_surface, x[i], y[i], size, col)
        
        self.screen.blit(self.flow_surface, (0, 0))

    def draw_center_mandala(self, color, bands: Dict[str, float], arousal: float):
        self.mandala_surface.fill((0, 0, 0, 0))
        
        n_layers = int(2 + arousal * 4)
        
        for layer in range(n_layers):
            radius = 50 + layer * 40 + bands["alpha"] * 100
            n_points = int(6 + layer * 3)
            
            points = []
            for i in range(n_points):
                angle = (i * 2 * math.pi / n_points) + self.time * (0.5 + arousal)
                petal_r = radius + 20 * math.sin(angle * (3 + layer) + self.time * 2)
                x = self.cx + petal_r * math.cos(angle)
                y = self.cy + petal_r * math.sin(angle)
                points.append((int(x), int(y)))
            
            if len(points) > 2:
                alpha_val = int(60 + (1.0 - layer / n_layers) * 100)
                col = (*color, alpha_val)
                pygame.draw.polygon(self.mandala_surface, col, points, max(1, 3 - layer))
        
        self.screen.blit(self.mandala_surface, (0, 0))

    def draw_hud(self, bands: Dict[str, float], arousal: float, valence: float, state: str):
        padding = 20
        
        state_text = self.font_large.render(f"State: {state}", True, (255, 255, 255))
        self.screen.blit(state_text, (padding, padding))
        
        y_offset = 80
        bar_width = 200
        bar_height = 20
        
        colors = {
            "delta": (100, 100, 200),
            "theta": (100, 200, 200),
            "alpha": (100, 255, 100),
            "beta": (255, 200, 100),
            "gamma": (255, 100, 100)
        }
        
        for band_name in BAND_KEYS:
            power = bands[band_name]
            label = self.font_small.render(f"{band_name}: {power:.2f}", True, (200, 200, 200))
            self.screen.blit(label, (padding, y_offset))
            
            filled_width = int(bar_width * power)
            pygame.draw.rect(self.screen, (50, 50, 50), 
                           (padding + 120, y_offset, bar_width, bar_height))
            pygame.draw.rect(self.screen, colors[band_name], 
                           (padding + 120, y_offset, filled_width, bar_height))
            
            y_offset += 35
        
        y_offset += 20
        arousal_text = self.font_small.render(f"Arousal: {arousal:.2f}", True, (255, 200, 100))
        valence_text = self.font_small.render(f"Valence: {valence:+.2f}", True, (100, 200, 255))
        self.screen.blit(arousal_text, (padding, y_offset))
        self.screen.blit(valence_text, (padding, y_offset + 25))
        
        fps_text = self.font_small.render(f"FPS: {self.clock.get_fps():.1f}", True, (150, 150, 150))
        self.screen.blit(fps_text, (self.width - 100, padding))

    def lerp_color(self, c1, c2, t):
        return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    
    def run(self, synth):
        running = True
        
        try:
            self.audio_stream = sd.OutputStream(
                channels=2,
                callback=synth.callback,
                samplerate=FS_AUDIO,
                blocksize=AUDIO_BLOCK,
                latency='low',
            )
            self.audio_stream.start()
            print("🔊 Audio stream started successfully")
        except Exception as e:
            print(f"⚠️  Audio could not start: {e}")
            print("   Continuing with visuals only...")
            self.audio_stream = None
        
        print("▶️  Enhanced visualization running - Close window to exit")
        
        while running:
            self.time += 0.016
            
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    running = False
            
            with state_lock:
                bands = shared_state.band_rel.copy()
                arousal = shared_state.arousal
                valence = shared_state.valence
            
            self.smooth_arousal += (arousal - self.smooth_arousal) * 0.08
            self.smooth_valence += (valence - self.smooth_valence) * 0.08
            arousal = self.smooth_arousal
            valence = self.smooth_valence
            
            bg_base = int(5 + arousal * 15)
            self.screen.fill((bg_base, bg_base, bg_base + 5))
            
            target_color, state_name = self.get_mental_state_color(bands, arousal, valence)
            self.smooth_color = self.lerp_color(self.smooth_color, target_color, self.color_lerp_speed)
            color = self.smooth_color
            
            self.draw_flow_field(color, bands, arousal)
            self.draw_organic_forms(color, bands, arousal)
            self.draw_geometric_network(color, bands, arousal)
            
            self.screen.blit(self.geometric_surface, (0, 0))
            self.geometric_surface.fill((0, 0, 0, 0))
            
            self.draw_center_mandala(color, bands, arousal)
            self.draw_hud(bands, arousal, valence, state_name)
            
            pygame.display.flip()
            self.clock.tick(60)
        
        if self.audio_stream:
            try:
                self.audio_stream.stop()
                self.audio_stream.close()
                print("🔇 Audio stream stopped")
            except:
                pass
        
        pygame.quit()
        print("✓ Enhanced visualization closed")

# ---------- MAIN ----------
def main():
    print("=" * 60)
    print("🎨 EEG Enhanced Generative Visualization + Audio")
    print("=" * 60)
    
    if SIMULATE:
        print("🎮 Mode: SIMULATION (Set SIMULATE=False for real EEG via LSL)")
    else:
        print("📡 Mode: LSL STREAMING (Searching for EEG device...)")
        if not LSL_AVAILABLE:
            print("❌ pylsl not installed! Install with: pip install pylsl")
            print("   Or set SIMULATE=True in config")
            return
    
    print("-" * 60)
    
    q = queue.Queue()
    reader = EEGReader(q)
    feats = FeatureWorker(q)
    synth = EEGSynth()
    
    reader.start()
    feats.start()
    
    time.sleep(0.5)
    
    vis = EnhancedVisuals(WIDTH, HEIGHT)
    try:
        vis.run(synth)
    finally:
        reader.running = False
        feats.running = False
        print("✓ App stopped")

if __name__ == "__main__":
    main()
