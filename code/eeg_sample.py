#!/usr/bin/env python3
"""
EEG Unicorn → Enhanced Animation (merged)
- Reads real-time EEG from Unicorn LSL ("UnicornRecorderLSLStream")
- Applies HP, Notch(50/100), optional CAR (EEG-only)
- Extracts band relatives and drives visuals + audio
"""

import os
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import threading
import time
import queue
import math
from dataclasses import dataclass
from typing import Dict, List

import numpy as np
from scipy.signal import welch, butter, iirnotch, filtfilt
import sounddevice as sd
import pygame
from pygame import gfxdraw

# ----- LSL -----
try:
    from pylsl import StreamInlet, resolve_stream, resolve_byprop
    LSL_AVAILABLE = True
except (ImportError, RuntimeError):
    LSL_AVAILABLE = False
    StreamInlet = None
    resolve_stream = None
    resolve_byprop = None

# =========================
# SETTINGS
# =========================
# Stream/device
STREAM_NAME = "UnicornRecorderLSLStream"  # Unicorn default
SIMULATE = False                           # set False for real cap
FS_EEG = 250                               # Unicorn nominal Fs
N_CH_EXPECTED = 8                          # Unicorn EEG channels (excl. trigger)
INCLUDE_TRIGGER = False                    # set True to keep trigger column (last)

# Filtering / referencing (from your Unicorn FFT script)
HP_CUTOFF_HZ = 1.0                         # try 2.0 for snappier visuals
USE_NOTCH_50 = True
USE_NOTCH_100 = False
CAR_EEG_ONLY = True                        # CAR only on EEG channels

# Feature extraction windowing
WINDOW_SEC = 0.5                           # analysis window for features (seconds)
STEP_SEC = 0.10                            # hop size (seconds)

# Bandpass guard rails used in animation worker
BANDPASS = (1.0, 45.0)                     # safety bandpass if needed
EU_50HZ = True                             # keep True in EU

# Pygame / audio
WIDTH, HEIGHT = 1280, 720
FS_AUDIO = 48000
AUDIO_BLOCK = 1024

# ---------- BANDS ----------
BANDS: Dict[str, tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 12.0),
    "beta":  (13.0, 30.0),
    "gamma": (30.0, 45.0),
}
BAND_KEYS = list(BANDS.keys())

# =========================
# FILTER DESIGN (Unicorn-style)
# =========================
def butter_highpass(cut_hz, fs, order=2):
    b, a = butter(order, cut_hz/(fs/2), btype='highpass')
    return b, a

def mains_notch(line_hz, fs, q=30):
    b, a = iirnotch(w0=line_hz/(fs/2), Q=q)
    return b, a

HP_BA = butter_highpass(HP_CUTOFF_HZ, FS_EEG, order=2)
NOTCH50_BA = mains_notch(50.0, FS_EEG, q=30) if USE_NOTCH_50 else None
NOTCH100_BA = mains_notch(100.0, FS_EEG, q=30) if USE_NOTCH_100 else None

def apply_unicorn_filters(window: np.ndarray, eeg_cols: List[int]) -> np.ndarray:
    """
    window: (samples, n_channels)
    eeg_cols: indices to apply CAR
    Steps: de-mean -> HP -> Notch(50/100) -> CAR(EEG only)
    """
    x = window.copy()

    # de-mean per channel
    x -= x.mean(axis=0, keepdims=True)

    # high-pass
    try:
        x = filtfilt(*HP_BA, x, axis=0)
    except Exception:
        pass

    # notch mains
    if NOTCH50_BA is not None:
        try:
            x = filtfilt(*NOTCH50_BA, x, axis=0)
        except Exception:
            pass
    if NOTCH100_BA is not None:
        try:
            x = filtfilt(*NOTCH100_BA, x, axis=0)
        except Exception:
            pass

    # CAR (EEG only)
    if CAR_EEG_ONLY and len(eeg_cols) > 1:
        eeg_mean = x[:, eeg_cols].mean(axis=1, keepdims=True)
        x[:, eeg_cols] = x[:, eeg_cols] - eeg_mean
    elif not CAR_EEG_ONLY:
        x = x - x.mean(axis=1, keepdims=True)

    return x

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

# ---------- EEG READER ----------
class EEGReader(threading.Thread):
    """
    Emits blocks of raw EEG (float32) with shape (hop_samples, n_channels_used)
    """
    def __init__(self, out_q: queue.Queue):
        super().__init__(daemon=True)
        self.out_q = out_q
        self.running = True

    def run(self):
        if SIMULATE:
            self._sim_loop()
        else:
            self._lsl_loop()

    def _resolve_unicorn_stream(self):
        # First try by NAME (fast for Unicorn); fallback to TYPE='EEG'
        streams = []
        try:
            streams = resolve_stream('name', STREAM_NAME)
        except Exception:
            pass

        if not streams:
            try:
                streams = resolve_byprop('type', 'EEG', timeout=5.0)
            except Exception:
                streams = []

        return streams

    def _lsl_loop(self):
        if not LSL_AVAILABLE:
            print("pylsl not available. Set SIMULATE=True or install pylsl.")
            return

        print("Searching for LSL stream...")
        streams = self._resolve_unicorn_stream()
        if not streams:
            print("No EEG LSL stream found. Is the Unicorn app streaming?")
            return

        inlet = StreamInlet(streams[0], max_buflen=60)
        info = inlet.info()
        n_channels = info.channel_count()
        fs_nom = info.nominal_srate()
        print(f"Connected: {info.name()} | Type={info.type()} | Fs={fs_nom} Hz | nCh={n_channels}")

        # Decide which channels to keep
        if INCLUDE_TRIGGER:
            ch_indices = list(range(n_channels))
        else:
            ch_indices = list(range(min(N_CH_EXPECTED, n_channels)))  # first 8 are EEG

        eeg_cols = list(range(min(N_CH_EXPECTED, n_channels)))  # for CAR

        hop = max(1, int(STEP_SEC * FS_EEG))
        buffer = []

        while self.running:
            chunk, ts = inlet.pull_chunk(timeout=1.0, max_samples=hop*2)
            if not ts:
                time.sleep(0.001)
                continue

            arr = np.asarray(chunk, dtype=np.float32)  # (nsamp, n_channels)
            # Select columns
            arr = arr[:, ch_indices]
            # Pad if fewer than expected
            if arr.shape[1] < len(ch_indices):
                arr = np.pad(arr, ((0, 0), (0, len(ch_indices)-arr.shape[1])), mode='constant')

            buffer.extend(arr)

            # Emit fixed-size hops
            while len(buffer) >= hop:
                block = np.array(buffer[:hop], dtype=np.float32)
                buffer = buffer[hop:]
                # Put both the block and the meta indices for later CAR
                self.out_q.put((block, time.time(), ch_indices, eeg_cols))

    def _sim_loop(self):
        rng = np.random.default_rng(42)
        hop = max(1, int(STEP_SEC*FS_EEG))
        phase = np.zeros(N_CH_EXPECTED)
        base_freqs = np.array([9, 7, 10, 12, 18, 22, 30, 4], dtype=float)

        print("EEG simulation started")
        cycle_time = 0

        ch_indices = list(range(N_CH_EXPECTED))
        eeg_cols = list(range(N_CH_EXPECTED))

        while self.running:
            cycle_time += STEP_SEC
            state_phase = (cycle_time / 15.0) % 1.0

            profiles = [
                np.array([0.8, 1.0, 1.5, 1.3, 0.6, 0.5, 0.4, 0.9]),
                np.array([0.5, 0.7, 0.9, 1.8, 1.5, 1.2, 0.8, 0.6]),
                np.array([0.4, 0.5, 0.6, 1.2, 1.8, 2.0, 1.6, 0.5]),
                np.array([1.2, 1.8, 0.8, 0.6, 0.4, 0.3, 0.2, 1.5])
            ]

            scaled = state_phase * 4.0
            i0 = int(scaled) % 4
            i1 = (i0 + 1) % 4
            t = scaled - int(scaled)
            t = t * t * (3 - 2 * t)

            freqs = base_freqs * (profiles[i0]*(1-t) + profiles[i1]*t)

            ns = hop
            tvec = (np.arange(ns)/FS_EEG)[:, None]
            phase += 2*np.pi*freqs*(ns/FS_EEG)
            block = 0.6*np.sin(2*np.pi*freqs[None,:]*tvec + phase[None,:])
            block += 0.05*rng.standard_normal(size=block.shape)
            block = np.clip(block, -1.0, 1.0).astype(np.float32)
            self.out_q.put((block, time.time(), ch_indices, eeg_cols))
            time.sleep(STEP_SEC*0.9)

# ---------- FEATURE EXTRACTION ----------
class FeatureWorker(threading.Thread):
    """
    Accumulates blocks, applies Unicorn-like filters (HP/Notch/CAR),
    computes Welch PSD, band relatives, and arousal/valence.
    """
    def __init__(self, in_q: queue.Queue):
        super().__init__(daemon=True)
        self.in_q = in_q
        self.running = True
        self.buffer = np.zeros((0, N_CH_EXPECTED), dtype=np.float32)
        self.target = int(WINDOW_SEC*FS_EEG)
        self.alpha = 0.15
        self._band_rel = {k: 0.2 for k in BAND_KEYS}
        self._arousal = 0.0
        self._valence = 0.0
        self._last_ch_indices = None
        self._last_eeg_cols = None

    def run(self):
        print("Feature extraction started")
        while self.running:
            try:
                block, ts, ch_indices, eeg_cols = self.in_q.get(timeout=0.2)
            except queue.Empty:
                continue

            self._last_ch_indices = ch_indices
            self._last_eeg_cols = eeg_cols

            # Maintain a rolling buffer only for channels we're using
            if self.buffer.shape[1] != len(ch_indices):
                self.buffer = np.zeros((0, len(ch_indices)), dtype=np.float32)

            self.buffer = np.vstack([self.buffer, block])

            if len(self.buffer) >= self.target:
                win = self.buffer[-self.target:]
                self.compute_and_publish(win, ts, eeg_cols)

            if len(self.buffer) > 3*self.target:
                self.buffer = self.buffer[-3*self.target:]

    def compute_and_publish(self, win: np.ndarray, ts: float, eeg_cols: List[int]):
        # Apply Unicorn-like preprocessing
        try:
            sig = apply_unicorn_filters(win, eeg_cols=eeg_cols)
        except Exception:
            sig = win

        # As a guard, also apply a gentle bandpass (1-45) used by visuals worker originally
        try:
            b_bp, a_bp = butter(4, [BANDPASS[0]/(FS_EEG/2.0), BANDPASS[1]/(FS_EEG/2.0)], btype='band')
            sig = filtfilt(b_bp, a_bp, sig, axis=0)
        except Exception:
            pass

        # Welch
        nper = min(len(sig), int(0.5*FS_EEG))
        nper = max(nper, int(0.25*FS_EEG))
        freqs, psd = welch(sig, fs=FS_EEG, nperseg=nper, axis=0)
        total = np.trapz(psd, freqs, axis=0) + 1e-12

        # Band relatives averaged across channels (you can change to per-channel mapping if desired)
        new_rel = {}
        for k,(f1,f2) in BANDS.items():
            idx = (freqs>=f1) & (freqs<f2)
            bp = np.trapz(psd[idx], freqs[idx], axis=0)  # (channels,)
            new_rel[k] = float(np.mean(bp / total))      # average over channels

        # Normalize to sum to 1 (nice for visuals)
        s = sum(new_rel.values()) + 1e-9
        new_rel = {k: v/s for k,v in new_rel.items()}

        # Simple arousal/valence proxies
        ar = (new_rel["beta"] + new_rel["gamma"]) / (new_rel["alpha"] + new_rel["theta"] + 1e-6)
        ar = float(np.clip(np.tanh(0.8*ar), 0.0, 1.0))
        va = float(np.clip((new_rel["alpha"] - 0.3) * 2.0, -1.0, 1.0))

        # EMA smoothing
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
        print("Audio synthesis initialized")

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
    class ShardEmitter:
        def __init__(self, width, height, n=220):
            self.width, self.height = width, height
            self.pos = np.zeros((n, 2), dtype=np.float32)
            self.vel = np.zeros((n, 2), dtype=np.float32)
            self.life = np.zeros(n, dtype=np.float32)
            self.n = n
            self._rng = np.random.default_rng(2)
            self._spawn_ring()

        def _spawn_ring(self):
            r = min(self.width, self.height) * 0.08
            ang = self._rng.uniform(0, 2*np.pi, size=self.n)
            self.pos[:, 0] = self.width/2  + r*np.cos(ang)
            self.pos[:, 1] = self.height/2 + r*np.sin(ang)
            # outward initial vel
            self.vel[:, 0] = 90*np.cos(ang)
            self.vel[:, 1] = 90*np.sin(ang)
            self.life[:] = self._rng.uniform(0.3, 1.0, size=self.n)

        def update(self, dt, gamma_speed):
            # accelerate outward + jitter (gamma controls magnitude)
            acc_scale = 140 * gamma_speed
            jitter = self._rng.normal(0, 1.0, size=self.vel.shape) * (35 * gamma_speed)
            # vector from center
            cx, cy = self.width/2, self.height/2
            v2c = self.pos - np.array([[cx, cy]], dtype=np.float32)
            norm = np.linalg.norm(v2c, axis=1, keepdims=True) + 1e-6
            dir = v2c / norm
            self.vel += (dir * acc_scale + jitter) * dt
            self.pos += self.vel * dt
            self.life -= dt * (0.3 + 1.5*gamma_speed)
            dead = self.life <= 0
            if np.any(dead):
                # respawn near center with outward kick
                k = np.where(dead)[0]
                ang = self._rng.uniform(0, 2*np.pi, size=len(k))
                r = self._rng.uniform(4, 20, size=len(k))
                self.pos[k, 0] = cx + r*np.cos(ang)
                self.pos[k, 1] = cy + r*np.sin(ang)
                self.vel[k, 0] = (220 + 380*gamma_speed)*np.cos(ang)
                self.vel[k, 1] = (220 + 380*gamma_speed)*np.sin(ang)
                self.life[k] = self._rng.uniform(0.6, 1.2, size=len(k))

    def __init__(self, width=WIDTH, height=HEIGHT):
        pygame.init()
        pygame.display.set_caption("EEG Band-Driven Visuals")
        self.screen = pygame.display.set_mode((width, height), pygame.DOUBLEBUF)
        self.clock = pygame.time.Clock()
        self.width, self.height = width, height
        self.cx, self.cy = width // 2, height // 2

        # Layers per band
        self.layer_delta  = pygame.Surface((width, height), pygame.SRCALPHA)
        self.layer_theta  = pygame.Surface((width, height), pygame.SRCALPHA)
        self.layer_alpha  = pygame.Surface((width, height), pygame.SRCALPHA)
        self.layer_beta   = pygame.Surface((width, height), pygame.SRCALPHA)
        self.layer_gamma  = pygame.Surface((width, height), pygame.SRCALPHA)

        # Delta blob state
        self.delta_phase = 0.0
        self.delta_radius_sm = 0.0

        # Theta flow field
        self.theta_field = {
            'pos': np.random.rand(600, 2).astype(np.float32),
            'vel': np.zeros((600, 2), dtype=np.float32)
        }

        # Alpha mandala state
        self.alpha_rot = 0.0

        # Beta geometry nodes (edgy)
        self.beta_nodes = [{
            'ang': i * 2*np.pi/28,
            'dist': 210 + np.random.rand()*120,
            'phase': np.random.rand()*2*np.pi
        } for i in range(28)]
        self.beta_poly_phase = 0.0

        # Gamma shards
        self.gamma_emitter = self.ShardEmitter(width, height, n=260)

        # Color & smoothers
        self.time = 0.0
        self.smooth_color = (100, 100, 200)
        self.smooth_arousal = 0.0
        self.smooth_valence = 0.0

        # Fonts (optional HUD off by default)
        self.font_small = pygame.font.SysFont("Arial", 14)

        self.audio_stream = None
        print("Visual system initialized (band-specific shapes & speeds)")

    @staticmethod
    def hsv_to_rgb(h_deg, s, v):
        h = (h_deg % 360) / 360.0
        i = int(h * 6.0) % 6
        f = h * 6.0 - i
        p = v * (1.0 - s); q = v * (1.0 - f * s); t = v * (1.0 - (1.0 - f) * s)
        if   i == 0: r, g, b = v, t, p
        elif i == 1: r, g, b = q, v, p
        elif i == 2: r, g, b = p, v, t
        elif i == 3: r, g, b = p, q, v
        elif i == 4: r, g, b = t, p, v
        else:        r, g, b = v, p, q
        return (int(255*r), int(255*g), int(255*b))

    def get_state_color(self, bands, arousal, valence):
        # keep your emotional palette mapping but simpler
        if bands["delta"] > 0.32 or bands["theta"] > 0.36:
            hue = 225 + valence * 35; sat = 0.6 + 0.25*arousal; val = 0.35 + 0.45*arousal
        elif bands["alpha"] > 0.35:
            hue = 180 + valence * 30; sat = 0.55 + 0.35*arousal; val = 0.5 + 0.4*arousal
        elif bands["beta"] > 0.3:
            hue = 30 + valence * 20;  sat = 0.7 + 0.2*arousal;  val = 0.6 + 0.3*arousal
        else:
            hue = 340 + valence * 30; sat = 0.8 + 0.15*arousal; val = 0.52 + 0.38*arousal
        return self.hsv_to_rgb(hue % 360, sat, val)

    def lerp_color(self, c1, c2, t):
        return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))

    # --------------------
    # Band renderers
    # --------------------
    def draw_delta_blob(self, color, delta_power, dt):
        # Very smooth, slow, breathing blob
        self.layer_delta.fill((0, 0, 0, 0))
        speed = 0.15 + 0.6 * delta_power
        self.delta_phase += dt * speed

        base_r = min(self.width, self.height) * (0.18 + 0.22 * delta_power)
        pulse = 1.0 + 0.06 * np.sin(self.delta_phase * 2*np.pi)
        target_r = base_r * pulse
        # heavy smoothing
        self.delta_radius_sm += (target_r - self.delta_radius_sm) * 0.02

        # soft 12-point blob via sinusoidal radius
        pts = []
        k = 12
        for i in range(k):
            ang = i * 2*np.pi / k
            r = self.delta_radius_sm * (1.0 + 0.12*np.sin(ang*2 + self.delta_phase))
            x = self.cx + r * np.cos(ang)
            y = self.cy + r * np.sin(ang)
            pts.append((int(x), int(y)))

        col = (*color, int(55 + 140 * delta_power))
        if len(pts) > 2:
            pygame.draw.polygon(self.layer_delta, col, pts)
        self.screen.blit(self.layer_delta, (0, 0))

    def draw_theta_ribbons(self, color, theta_power, dt):
        # Smooth flow ribbons (slow)
        self.layer_theta.fill((0, 0, 0, 0))
        field = self.theta_field
        pos, vel = field['pos'], field['vel']

        # gentle speeds; small turbulence grows with theta
        base = 14 + 60 * theta_power
        curl = 0.25 + 0.7 * theta_power
        noise = 6 + 20 * theta_power

        # vector field: curl around center + noise
        x = pos[:, 0] * self.width
        y = pos[:, 1] * self.height
        ang = np.arctan2(y - self.cy, x - self.cx)
        vx = -np.sin(ang) * curl + np.sin(y*0.01 + self.time*0.6) * (noise*1e-2)
        vy =  np.cos(ang) * curl + np.cos(x*0.01 + self.time*0.6) * (noise*1e-2)

        vel[:, 0] += vx * dt
        vel[:, 1] += vy * dt
        vel *= 0.96
        pos += (vel * (base * dt)) / np.array([[self.width, self.height]], dtype=np.float32)
        pos[:] = pos % 1.0

        # draw as faint ribbon dots
        alpha_val = int(35 + 120 * theta_power)
        col = (*color, alpha_val)
        xs = (pos[:, 0] * self.width).astype(int)
        ys = (pos[:, 1] * self.height).astype(int)
        for i in range(0, len(xs), 3):
            pygame.gfxdraw.pixel(self.layer_theta, xs[i], ys[i], col)
        self.screen.blit(self.layer_theta, (0, 0))

    def draw_alpha_mandala(self, color, alpha_power, arousal, dt):
        # Calm, symmetric petals; rotate slowly with alpha
        self.layer_alpha.fill((0, 0, 0, 0))
        rot_speed = (0.25 + 0.9 * alpha_power) * (0.5 + 0.5*(1.0 - arousal))
        self.alpha_rot += dt * rot_speed

        n_layers = int(2 + 6 * alpha_power)
        for L in range(n_layers):
            radius = 60 + L * 42 + alpha_power * 140
            n_points = int(6 + L * 3)
            pts = []
            for i in range(n_points):
                ang = (i * 2*np.pi / n_points) + self.alpha_rot
                petal = radius + 18 * np.sin(ang * (3 + L) + self.time * 1.0)
                x = self.cx + petal * np.cos(ang)
                y = self.cy + petal * np.sin(ang)
                pts.append((int(x), int(y)))
            if len(pts) > 2:
                a = int(40 + (1.0 - L / max(1, n_layers)) * (130 + 60*alpha_power))
                col = (*color, a)
                pygame.draw.polygon(self.layer_alpha, col, pts, max(1, 3 - L))
        self.screen.blit(self.layer_alpha, (0, 0))

    def draw_beta_geometry(self, color, beta_power, arousal, dt):
        # Edgy polygons + fast node network
        self.layer_beta.fill((0, 0, 0, 0))
        # rotating spiky polygon
        spikes = int(5 + 10 * beta_power)
        self.beta_poly_phase += dt * (1.8 + 3.2 * beta_power + 0.8*arousal)
        R = 180 + 160 * beta_power
        pts = []
        for i in range(spikes):
            ang = self.beta_poly_phase + i * 2*np.pi / spikes
            r = R * (1.0 + 0.25*np.sign(np.sin(ang*3)))
            x = self.cx + r * np.cos(ang)
            y = self.cy + r * np.sin(ang)
            pts.append((int(x), int(y)))
        if len(pts) > 2:
            col = (*color, int(60 + 140 * beta_power))
            pygame.draw.polygon(self.layer_beta, col, pts, 2)

        # fast node network
        for i, node in enumerate(self.beta_nodes):
            node['phase'] += dt * (2.0 + 4.0 * beta_power + 1.0*arousal)
            ang = node['ang'] + 0.08 * node['phase']
            dist = node['dist'] + 42 * np.sin(node['phase']*1.4)
            x = self.cx + dist * np.cos(ang)
            y = self.cy + dist * np.sin(ang)
            r = int(2 + 6 * beta_power)
            pygame.gfxdraw.filled_circle(self.layer_beta, int(x), int(y), r, (*color, 220))
            if i < len(self.beta_nodes) - 1:
                other = self.beta_nodes[i+1]
                ang2 = other['ang'] + 0.08 * other['phase']
                dist2 = other['dist'] + 42 * np.sin(other['phase']*1.4)
                x2 = self.cx + dist2 * np.cos(ang2)
                y2 = self.cy + dist2 * np.sin(ang2)
                pygame.draw.aaline(self.layer_beta, (*color, int(90 + 120*beta_power)), (int(x), int(y)), (int(x2), int(y2)), 1)

        self.screen.blit(self.layer_beta, (0, 0))

    def draw_gamma_shards(self, color, gamma_power, dt):
        # Fast triangular shards with outward acceleration & jitter
        self.layer_gamma.fill((0, 0, 0, 0))
        gamma_speed = 0.7 + 2.4 * gamma_power
        self.gamma_emitter.update(dt, gamma_speed)

        pos = self.gamma_emitter.pos
        vel = self.gamma_emitter.vel
        life = self.gamma_emitter.life

        # draw triangles pointing along velocity
        for i in range(0, len(pos), 2):
            x, y = pos[i]
            vx, vy = vel[i]
            sp = np.hypot(vx, vy) + 1e-6
            # forward/back points
            nx, ny = vx/sp, vy/sp
            # triangle
            p1 = (int(x + nx*10), int(y + ny*10))
            p2 = (int(x - ny*6), int(y + nx*6))
            p3 = (int(x + ny*6), int(y - nx*6))
            a = int(60 + 160 * gamma_power * np.clip(life[i], 0, 1))
            col = (*color, a)
            pygame.draw.polygon(self.layer_gamma, col, [p1, p2, p3])
        self.screen.blit(self.layer_gamma, (0, 0))

    # --------------------
    # Run loop
    # --------------------
    def run(self, synth):
        # audio (unchanged)
        running = True
        try:
            self.audio_stream = sd.OutputStream(
                channels=2, callback=synth.callback,
                samplerate=FS_AUDIO, blocksize=AUDIO_BLOCK, latency='low'
            )
            self.audio_stream.start()
            print("Audio stream started")
        except Exception as e:
            print(f"Audio could not start: {e}")
            self.audio_stream = None

        print("Visualization running - Close window to exit")
        prev_t = time.time()
        while running:
            now = time.time()
            dt = max(1/240, min(1/24, now - prev_t))
            prev_t = now
            self.time += dt

            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    running = False

            with state_lock:
                bands = shared_state.band_rel.copy()
                arousal = shared_state.arousal
                valence = shared_state.valence

            # smooth
            self.smooth_arousal += (arousal - self.smooth_arousal) * 0.08
            self.smooth_valence += (valence - self.smooth_valence) * 0.08
            arousal = self.smooth_arousal; valence = self.smooth_valence

            # global bg
            bg = int(6 + arousal * 16)
            self.screen.fill((bg, bg, bg + 6))

            # global color driven by affect
            target_color = self.get_state_color(bands, arousal, valence)
            self.smooth_color = self.lerp_color(self.smooth_color, target_color, 0.06)
            color = self.smooth_color

            # ---- Per-band shapes & speeds ----
            self.draw_delta_blob(color, bands["delta"], dt)                # slow & smooth
            self.draw_theta_ribbons(color, bands["theta"], dt)             # gentle flow
            self.draw_alpha_mandala(color, bands["alpha"], arousal, dt)    # calm symmetric
            self.draw_beta_geometry(color, bands["beta"], arousal, dt)     # edgy & faster
            self.draw_gamma_shards(color, bands["gamma"], dt)              # very fast shards

            pygame.display.flip()
            self.clock.tick(60)

        if self.audio_stream:
            try:
                self.audio_stream.stop(); self.audio_stream.close()
            except Exception:
                pass
        pygame.quit()
        print("Visualization closed")

# ---------- MAIN ----------
def main():
    print("=" * 60)
    print("EEG Enhanced Generative Visualization + Audio (Unicorn merged)")
    print("=" * 60)
    print("Mode:", "SIMULATION" if SIMULATE else "LSL STREAMING")
    if not SIMULATE and not LSL_AVAILABLE:
        print("pylsl not installed. Install with: pip install pylsl")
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
        print("App stopped")

if __name__ == "__main__":
    main()