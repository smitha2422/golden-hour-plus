import React, { useEffect, useRef, useState } from "react";
import { View, Text, StyleSheet, Animated, Easing } from "react-native";

function getBpmTraceColor(bpm) {
  if (bpm < 40 || bpm > 140) return "#dc2626";
  if (bpm < 50 || bpm > 120) return "#ea580c";
  if (bpm < 60 || bpm > 100) return "#f59e0b";
  if (bpm >= 90) return "#eab308";
  return "#10b981";
}

function LineSegment({ x1, y1, x2, y2, color, thickness = 2.5 }) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const length = Math.sqrt(dx * dx + dy * dy);
  const angle = Math.atan2(dy, dx) * (180 / Math.PI);
  const midX = (x1 + x2) / 2;
  const midY = (y1 + y2) / 2;

  return (
    <View
      style={{
        position: "absolute",
        left: midX - length / 2,
        top: midY - thickness / 2,
        width: Math.max(length, 1),
        height: thickness,
        borderRadius: thickness / 2,
        backgroundColor: color,
        transform: [{ rotate: `${angle}deg` }],
      }}
    />
  );
}

// Normalized single-beat PQRST-inspired waveform cycle (0..1 -> -0.3..1.0)
const BEAT_TEMPLATE = [
  [0.0, 0.0],
  [0.14, 0.0],
  [0.2, 0.14], // P wave
  [0.26, 0.0],
  [0.34, 0.0],
  [0.38, -0.18], // Q dip
  [0.43, 0.98], // R spike
  [0.48, -0.28], // S dip
  [0.54, 0.0],
  [0.64, 0.0],
  [0.73, 0.28], // T wave
  [0.84, 0.0],
  [1.0, 0.0],
];

/**
 * Live scrolling ECG-style rhythm strip (visualized from real-time BPM).
 * Uses pure React Native Views — no SVG native dependency required.
 */
export function EcgLiveStrip({ bpm = 0, color = "#10b981", height = 74 }) {
  const [width, setWidth] = useState(280);
  const sweepAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    sweepAnim.setValue(0);
    if (!bpm || bpm <= 0) return;

    const cycleMs = Math.max(1100, Math.min(3400, (60000 / Math.max(40, Math.min(180, bpm))) * 2.5));
    const loop = Animated.loop(
      Animated.timing(sweepAnim, {
        toValue: 1,
        duration: cycleMs,
        easing: Easing.linear,
        useNativeDriver: true,
      })
    );
    loop.start();
    return () => loop.stop();
  }, [bpm > 0, Math.round((bpm || 0) / 8)]);

  const activeColor = bpm > 0 ? color || getBpmTraceColor(bpm) : "#475569";
  const baselineY = height * 0.66;
  const ampY = height * 0.48;
  const cycles = bpm >= 120 ? 4 : bpm >= 85 ? 3 : 2;

  const points = [];
  if (bpm > 0) {
    const cycleW = width / cycles;
    for (let c = 0; c < cycles; c++) {
      for (let i = 0; i < BEAT_TEMPLATE.length; i++) {
        const [tx, ty] = BEAT_TEMPLATE[i];
        if (c > 0 && i === 0) continue;
        points.push({ x: c * cycleW + tx * cycleW, y: baselineY - ty * ampY });
      }
    }
  } else {
    points.push({ x: 0, y: baselineY }, { x: width, y: baselineY });
  }

  const translateX = sweepAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [-18, width + 18],
  });

  const vLines = Math.max(6, Math.floor(width / 22));
  const hLines = 4;

  return (
    <View
      style={[styles.liveBox, { height }]}
      onLayout={(e) => {
        const w = e.nativeEvent.layout.width;
        if (w > 40) setWidth(w);
      }}
    >
      {/* Subtle ECG Grid */}
      {Array.from({ length: hLines + 1 }).map((_, idx) => (
        <View
          key={`lh-${idx}`}
          style={[
            styles.gridH,
            { top: (idx / hLines) * height, opacity: idx === 2 ? 0.25 : 0.12 },
          ]}
        />
      ))}
      {Array.from({ length: vLines + 1 }).map((_, idx) => (
        <View
          key={`lv-${idx}`}
          style={[
            styles.gridV,
            { left: (idx / vLines) * width, opacity: idx % 4 === 0 ? 0.22 : 0.1 },
          ]}
        />
      ))}

      {/* Connected Glowing Trace */}
      {points.slice(0, -1).map((p, idx) => {
        const next = points[idx + 1];
        return (
          <LineSegment
            key={`ls-${idx}`}
            x1={p.x}
            y1={p.y}
            x2={next.x}
            y2={next.y}
            color={activeColor}
            thickness={bpm > 0 ? 2.4 : 1.6}
          />
        );
      })}

      {/* Live Sweep Cursor */}
      {bpm > 0 && (
        <Animated.View
          style={[
            styles.sweepBar,
            {
              height,
              backgroundColor: activeColor,
              transform: [{ translateX }],
            },
          ]}
        />
      )}

      <View style={styles.liveLabelRow}>
        <Text style={[styles.liveLabel, { color: activeColor }]}>
          {bpm > 0 ? `LIVE PPG RHYTHM • ${bpm} BPM` : "STANDBY • FLATLINE"}
        </Text>
      </View>
    </View>
  );
}

/**
 * Hospital-style ECG grid trend trace for patient BPM history.
 * Displays real stored SQLite BPM readings as a connected glowing trace.
 */
export function EcgHistoryTrace({ history = [], height = 160 }) {
  const [containerWidth, setContainerWidth] = useState(290);
  const recent = (Array.isArray(history) ? history : [])
    .filter((item) => Number(item?.bpm || 0) > 0)
    .slice(-24);

  if (recent.length === 0) {
    return null;
  }

  const bpms = recent.map((r) => Math.round(Number(r.bpm)));
  const minVal = Math.min(...bpms);
  const maxVal = Math.max(...bpms);
  const avgVal = Math.round(bpms.reduce((a, b) => a + b, 0) / bpms.length);
  const latestBpm = bpms[bpms.length - 1];

  // Auto-fit vertical scale cleanly around real BPM values while keeping 50..145 readable
  const yMin = Math.max(30, Math.min(50, Math.floor((minVal - 12) / 10) * 10));
  const yMax = Math.min(200, Math.max(130, Math.ceil((maxVal + 12) / 10) * 10));
  const ySpan = Math.max(20, yMax - yMin);

  const axisW = 28;
  const plotW = Math.max(120, containerWidth - axisW - 8);
  const padTop = 14;
  const padBottom = 18;
  const plotH = height - padTop - padBottom;

  const toY = (val) => {
    const ratio = (val - yMin) / ySpan;
    return padTop + plotH * (1 - Math.max(0, Math.min(1, ratio)));
  };

  const stepX = bpms.length > 1 ? plotW / (bpms.length - 1) : plotW;
  const points = bpms.map((b, i) => ({
    x: axisW + (bpms.length > 1 ? i * stepX : plotW / 2),
    y: toY(b),
    bpm: b,
    color: getBpmTraceColor(b),
  }));

  const refLines = [yMax, 140, 100, 60, yMin].filter(
    (v, i, arr) => v >= yMin && v <= yMax && arr.indexOf(v) === i
  );
  const majorCols = 6;
  const minorCols = 24;

  return (
    <View>
      <View
        style={[styles.historyBox, { height }]}
        onLayout={(e) => {
          const w = e.nativeEvent.layout.width;
          if (w > 80) setContainerWidth(w);
        }}
      >
        {/* Minor ECG vertical grid lines */}
        {Array.from({ length: minorCols + 1 }).map((_, i) => (
          <View
            key={`mv-${i}`}
            style={[
              styles.histGridV,
              {
                left: axisW + (i / minorCols) * plotW,
                opacity: i % (minorCols / majorCols) === 0 ? 0.24 : 0.08,
              },
            ]}
          />
        ))}

        {/* Horizontal clinical reference lines + labels */}
        {refLines.map((val) => {
          const y = toY(val);
          const isKey = val === 60 || val === 100 || val === 140;
          return (
            <React.Fragment key={`ref-${val}`}>
              <View
                style={[
                  styles.histGridH,
                  {
                    top: y,
                    left: axisW,
                    width: plotW,
                    backgroundColor:
                      val === 140 ? "#ef4444" : val === 100 ? "#eab308" : "#10b981",
                    opacity: isKey ? 0.28 : 0.12,
                  },
                ]}
              />
              <Text style={[styles.axisLabel, { top: y - 7 }]}>{val}</Text>
            </React.Fragment>
          );
        })}

        {/* Continuous Connected ECG Line Trace */}
        {points.length > 1 &&
          points.slice(0, -1).map((p, idx) => {
            const next = points[idx + 1];
            return (
              <LineSegment
                key={`seg-${idx}`}
                x1={p.x}
                y1={p.y}
                x2={next.x}
                y2={next.y}
                color={next.color}
                thickness={2.6}
              />
            );
          })}

        {/* Data points */}
        {points.map((p, idx) => {
          const isLatest = idx === points.length - 1;
          const size = isLatest ? 8 : 4.5;
          return (
            <View
              key={`pt-${idx}`}
              style={{
                position: "absolute",
                left: p.x - size / 2,
                top: p.y - size / 2,
                width: size,
                height: size,
                borderRadius: size / 2,
                backgroundColor: p.color,
                borderWidth: isLatest ? 1.5 : 0,
                borderColor: "#ffffff",
              }}
            />
          );
        })}

        {/* Subtle label inside top-right corner */}
        <Text style={styles.traceTag}>ECG-STYLE PPG TREND (LAST {bpms.length})</Text>
      </View>

      {/* Clean Min / Avg / Max / Latest readout strip */}
      <View style={styles.summaryRow}>
        <View style={styles.summaryCell}>
          <Text style={styles.summaryLabel}>MIN</Text>
          <Text style={[styles.summaryVal, { color: getBpmTraceColor(minVal) }]}>{minVal}</Text>
        </View>
        <View style={styles.summaryCell}>
          <Text style={styles.summaryLabel}>AVG</Text>
          <Text style={[styles.summaryVal, { color: getBpmTraceColor(avgVal) }]}>{avgVal}</Text>
        </View>
        <View style={styles.summaryCell}>
          <Text style={styles.summaryLabel}>MAX</Text>
          <Text style={[styles.summaryVal, { color: getBpmTraceColor(maxVal) }]}>{maxVal}</Text>
        </View>
        <View style={styles.summaryCell}>
          <Text style={styles.summaryLabel}>LATEST</Text>
          <Text style={[styles.summaryVal, { color: getBpmTraceColor(latestBpm) }]}>
            {latestBpm} BPM
          </Text>
        </View>
      </View>

      <Text style={styles.disclaimerText}>
        Optical PPG BPM trend visualization (not a clinical 12-lead ECG).
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  liveBox: {
    width: "100%",
    backgroundColor: "#04110e",
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#10b98140",
    overflow: "hidden",
    position: "relative",
    marginVertical: 10,
  },
  gridH: {
    position: "absolute",
    left: 0,
    right: 0,
    height: 1,
    backgroundColor: "#10b981",
  },
  gridV: {
    position: "absolute",
    top: 0,
    bottom: 0,
    width: 1,
    backgroundColor: "#10b981",
  },
  sweepBar: {
    position: "absolute",
    top: 0,
    width: 14,
    opacity: 0.16,
  },
  liveLabelRow: {
    position: "absolute",
    top: 4,
    left: 8,
    right: 8,
    flexDirection: "row",
    justifyContent: "space-between",
  },
  liveLabel: {
    fontSize: 9,
    fontWeight: "bold",
    letterSpacing: 0.6,
  },
  historyBox: {
    width: "100%",
    backgroundColor: "#04110e",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#10b98145",
    overflow: "hidden",
    position: "relative",
    marginTop: 8,
  },
  histGridH: {
    position: "absolute",
    height: 1,
  },
  histGridV: {
    position: "absolute",
    top: 0,
    bottom: 0,
    width: 1,
    backgroundColor: "#10b981",
  },
  axisLabel: {
    position: "absolute",
    left: 4,
    width: 22,
    fontSize: 9,
    color: "#6ee7b7",
    textAlign: "right",
    fontWeight: "600",
  },
  traceTag: {
    position: "absolute",
    top: 4,
    right: 8,
    fontSize: 8,
    fontWeight: "bold",
    color: "#6ee7b7",
    opacity: 0.7,
    letterSpacing: 0.5,
  },
  summaryRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: 10,
    backgroundColor: "#0b1726",
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#1e293b",
    paddingVertical: 8,
    paddingHorizontal: 10,
  },
  summaryCell: {
    alignItems: "center",
    flex: 1,
  },
  summaryLabel: {
    fontSize: 9,
    color: "#64748b",
    fontWeight: "bold",
    letterSpacing: 0.5,
  },
  summaryVal: {
    fontSize: 13,
    fontWeight: "bold",
    marginTop: 2,
  },
  disclaimerText: {
    fontSize: 9,
    color: "#64748b",
    textAlign: "center",
    marginTop: 6,
  },
});
