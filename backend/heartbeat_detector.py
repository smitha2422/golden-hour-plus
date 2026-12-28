"""
backend/heartbeat_detector.py
AC-Coupled Adaptive Photoplethysmogram (PPG) Heartbeat Detection Engine.

Why AC-coupled beats the old P/T midpoint tracker:
  - Placing a finger onto an optical sensor causes an instant DC baseline jump
    (e.g. 567 -> 512 or 512 -> 630). An old fixed P/T threshold freezes for 10+
    seconds stuck on [ACQUIRING SIGNAL] with zero beats detected.
  - Subtracting a time-based DC baseline EMA (`ac = raw - baseline_ema`) removes
    any resting voltage offset immediately, works at any sample rate (10Hz-200Hz),
    detects finger contact cleanly (ac_amp >= 6.0 counts), and locks BPM by Beat #2.
  - Enforces physiological range (40-185 BPM, 315ms-1500ms IBI) and 300ms refractory
    period so noise/motion artifacts cannot double-count or spike out of range.
"""

import time
from collections import deque


class HeartbeatDetector:
    def __init__(self, sample_rate_hz=20.0):
        self.sample_rate_hz = sample_rate_hz
        self.baseline_ema = None
        self.ac_filt = 0.0
        self.ac_peak = 0.0
        self.ac_trough = 0.0
        self.last_raw = None
        self.last_sample_time = None
        self.initialized = False

        self.amp = 0.0
        self.pulse_active = False
        self.first_beat = True
        self.second_beat = False

        self.last_beat_time = 0.0
        self.last_active_wave_time = 0.0
        self.last_ibi = 0.0
        self.consecutive_valid_beats = 0
        self.total_beats = 0
        self.current_bpm = 0
        self.stable_bpm = 0
        self.is_contact = False
        self.is_valid = False

        self.rate_history = deque(maxlen=6)
        self.beat_timestamps = deque(maxlen=200)

    def reset(self):
        self.baseline_ema = None
        self.ac_filt = 0.0
        self.ac_peak = 0.0
        self.ac_trough = 0.0
        self.last_raw = None
        self.last_sample_time = None
        self.initialized = False

        self.amp = 0.0
        self.pulse_active = False
        self.first_beat = True
        self.second_beat = False

        self.last_beat_time = 0.0
        self.last_active_wave_time = 0.0
        self.last_ibi = 0.0
        self.consecutive_valid_beats = 0
        self.total_beats = 0
        self.current_bpm = 0
        self.stable_bpm = 0
        self.is_contact = False
        self.is_valid = False

        self.rate_history.clear()
        self.beat_timestamps.clear()

    def process(self, raw, now=None):
        """
        Processes a raw ADC sample (0-1023) from the optical pulse sensor.
        Returns:
          is_beat (bool): True on the exact frame a systolic peak is registered
          bpm (int): Live smoothed heart rate (0 if not validated)
          has_contact (bool): True when optical range + real pulsatile wave exist
          is_valid (bool): True when consistent physiological beats (40-185 BPM) are locked
          amp (float): Dynamic peak-to-trough AC pulse amplitude (ADC counts)
        """
        if now is None:
            now = time.time()

        raw_val = float(raw)

        # Initialize directly from the first live sample
        if not self.initialized:
            self.initialized = True
            self.baseline_ema = raw_val
            self.last_raw = raw_val
            self.last_sample_time = now
            return False, 0, False, False, 0.0

        dt = now - self.last_sample_time if self.last_sample_time is not None else 0.05
        dt = max(0.002, min(0.5, dt))
        self.last_sample_time = now

        # Reject saturated 0V / 5V rails (sensor unplugged or shorted)
        if not (40.0 <= raw_val <= 990.0):
            self.pulse_active = False
            self.stable_bpm = 0
            self.consecutive_valid_beats = 0
            self.is_contact = False
            self.is_valid = False
            self.last_beat_time = 0.0
            self.first_beat = True
            self.second_beat = False
            self.ac_peak = 0.0
            self.ac_trough = 0.0
            self.ac_filt = 0.0
            self.amp = 0.0
            self.last_raw = raw_val
            return False, 0, False, False, 0.0

        # Handle large finger-placement DC step (>140 counts): re-center baseline cleanly
        step = abs(raw_val - self.last_raw) if self.last_raw is not None else 0.0
        self.last_raw = raw_val
        if step > 140.0:
            self.baseline_ema = (self.baseline_ema * 0.5) + (raw_val * 0.5)
            self.ac_filt = 0.0
            self.ac_peak *= 0.3
            self.ac_trough *= 0.3
            self.pulse_active = False
            return False, (self.stable_bpm if self.is_valid else 0), self.is_contact, self.is_valid, self.amp

        # Time-based slow DC baseline EMA (~1.4s time constant; works at 10Hz-200Hz)
        base_alpha = min(0.30, dt / 1.4)
        self.baseline_ema = self.baseline_ema * (1.0 - base_alpha) + raw_val * base_alpha

        # AC component with light low-pass smoothing (~0.08s) to suppress electrical jitter
        ac_raw = raw_val - self.baseline_ema
        lp_alpha = min(1.0, dt / 0.08)
        self.ac_filt = self.ac_filt * (1.0 - lp_alpha) + ac_raw * lp_alpha

        # Decay peak/trough envelope gently over ~2.2s so shifting finger pressure recovers fast
        env_decay = max(0.0, 1.0 - dt * 0.45)
        self.ac_peak *= env_decay
        self.ac_trough *= env_decay

        if self.ac_filt > self.ac_peak:
            self.ac_peak = min(180.0, self.ac_filt)
        if self.ac_filt < self.ac_trough:
            self.ac_trough = max(-180.0, self.ac_filt)

        self.amp = min(220.0, max(0.0, self.ac_peak - self.ac_trough))
        time_since_last_beat = (now - self.last_beat_time) if self.last_beat_time > 0 else 999.0

        # Real contact requires optical range AND pulsatile AC modulation (>= 6 counts)
        if self.amp >= 6.0:
            self.last_active_wave_time = now
        self.is_contact = (self.amp >= 6.0) or (
            self.last_beat_time > 0 and (now - self.last_beat_time <= 3.0)
        )

        # Hysteresis thresholds centered strictly on the live AC wave (immune to DC offset)
        trigger_level = max(2.5, 0.35 * self.ac_peak)
        reset_level = min(1.0, 0.10 * self.ac_peak)

        is_beat = False

        # 1. Rising edge crossing -> Systolic Beat Detected (300ms refractory = max 200 BPM)
        if (
            self.is_contact
            and not self.pulse_active
            and (self.ac_filt >= trigger_level)
            and (self.ac_peak >= 3.0)
            and (time_since_last_beat >= 0.30)
        ):
            self.pulse_active = True
            is_beat = True

            if self.last_beat_time > 0:
                ibi_ms = (now - self.last_beat_time) * 1000.0
                # Human physiological range: 40 - 190 BPM (315ms - 1500ms)
                if 315.0 <= ibi_ms <= 1500.0:
                    self.last_ibi = ibi_ms
                    self.consecutive_valid_beats += 1
                    self.total_beats += 1
                    self.beat_timestamps.append(now)

                    if self.first_beat or self.second_beat:
                        self.first_beat = False
                        self.second_beat = False
                        self.rate_history.clear()
                        self.rate_history.append(ibi_ms)
                        self.stable_bpm = int(round(60000.0 / ibi_ms))
                    else:
                        self.rate_history.append(ibi_ms)
                        avg_ibi = sum(self.rate_history) / len(self.rate_history)
                        inst_bpm = int(round(60000.0 / avg_ibi))
                        # Clamp single-beat noise spikes after lock
                        if self.stable_bpm > 0 and self.consecutive_valid_beats >= 3 and abs(inst_bpm - self.stable_bpm) > 35:
                            inst_bpm = self.stable_bpm + (35 if inst_bpm > self.stable_bpm else -35)
                        self.stable_bpm = int(round(0.40 * self.stable_bpm + 0.60 * inst_bpm))
            else:
                self.first_beat = False
                self.second_beat = True

            self.last_beat_time = now

        # 2. Falling edge crossing -> Re-arm for next heartbeat
        if self.pulse_active and (self.ac_filt <= reset_level):
            self.pulse_active = False

        # 3. Stuck-state guard (baseline shifted sharply upward)
        if self.pulse_active and self.last_beat_time > 0 and (now - self.last_beat_time > 1.8):
            self.pulse_active = False

        # 4. Finger-removal timeout (>3.0s without a beat)
        if self.last_beat_time > 0 and (now - self.last_beat_time > 3.0):
            self.last_beat_time = 0.0
            self.first_beat = True
            self.second_beat = False
            self.stable_bpm = 0
            self.consecutive_valid_beats = 0
            self.pulse_active = False
            self.is_contact = False
            self.rate_history.clear()

        self.is_valid = self.is_contact and (40 <= self.stable_bpm <= 185)
        output_bpm = self.stable_bpm if self.is_valid else 0

        return is_beat, output_bpm, self.is_contact, self.is_valid, self.amp
