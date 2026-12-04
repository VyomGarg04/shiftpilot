import csv
import math
from pathlib import Path
import struct
import wave

from PIL import Image, ImageDraw


def generate_sample_dataset(output_dir: Path | None = None) -> list[str]:
    """Generate realistic synthetic factory shift data in sample_data/."""
    target_dir = output_dir or (Path(__file__).resolve().parents[3] / "sample_data")
    target_dir.mkdir(parents=True, exist_ok=True)
    created_files: list[str] = []

    # 1. Equipment Alert CSV
    csv_path = target_dir / "night_shift_alerts.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["equipment_id", "timestamp", "alert_code", "machine_status", "severity", "message"]
        )
        writer.writerow(
            [
                "CNC-12",
                "2026-12-03T01:42:00Z",
                "E-404",
                "Fault",
                "High",
                "Spindle thermal overload trip during roughing cycle",
            ]
        )
        writer.writerow(
            [
                "CONV-03",
                "2026-12-03T03:10:00Z",
                "W-210",
                "Warning",
                "Medium",
                "Conveyor belt tension drift above nominal threshold",
            ]
        )
    created_files.append(str(csv_path))

    # 2. Handwritten-style Logbook Photo: Pump P-04 hydraulic leakage
    p04_img_path = target_dir / "logbook_pump_p04.png"
    img = Image.new("RGB", (820, 420), color=(248, 244, 232))
    draw = ImageDraw.Draw(img)
    for y in range(60, 400, 36):
        draw.line([(30, y), (790, y)], fill=(195, 210, 225), width=2)
    draw.line([(85, 20), (85, 400)], fill=(220, 150, 150), width=2)
    lines = [
        "NIGHT SHIFT LOGBOOK - PLANT ALPHA (LINE 1)",
        "Date: 2026-12-03   Supervisor: M. Vance",
        "",
        "02:15 - Hydraulic leakage observed near pump P-04.",
        "       Oil pooling under manifold seal. Needs urgent check.",
        "02:40 - Safety cones placed around P-04 floor area.",
    ]
    for idx, line in enumerate(lines):
        draw.text((100, 36 + idx * 36), line, fill=(32, 42, 68))
    img.save(p04_img_path)
    created_files.append(str(p04_img_path))

    # 3. Handwritten-style Logbook Photo: Batch 77 Quality Hold
    b77_img_path = target_dir / "logbook_batch_77.png"
    img2 = Image.new("RGB", (820, 380), color=(248, 244, 232))
    draw2 = ImageDraw.Draw(img2)
    for y in range(60, 360, 36):
        draw2.line([(30, y), (790, y)], fill=(195, 210, 225), width=2)
    draw2.line([(85, 20), (85, 400)], fill=(220, 150, 150), width=2)
    lines2 = [
        "QUALITY & LINE 2 LOG - NIGHT SHIFT",
        "03:25 - Quality Hold placed on Batch 77 (PACK-02).",
        "       Seal thickness variance 0.4mm out of spec.",
        "       Samples sent to QA Lab; do NOT release pallet.",
    ]
    for idx, line in enumerate(lines2):
        draw2.text((100, 36 + idx * 36), line, fill=(32, 42, 68))
    img2.save(b77_img_path)
    created_files.append(str(b77_img_path))

    # 4. Machine-screen Photo: CNC-12 HMI Alarm Screen
    hmi_path = target_dir / "machine_screen_fault.png"
    hmi = Image.new("RGB", (800, 450), color=(18, 24, 38))
    hd = ImageDraw.Draw(hmi)
    hd.rectangle([(20, 20), (780, 80)], fill=(185, 28, 28))
    hd.text((40, 42), "ALARM ACTIVE  |  ASSET: CNC-12  |  CODE: E-404", fill=(255, 255, 255))
    hd.rectangle([(20, 100), (780, 410)], outline=(71, 85, 105), width=2)
    hd.text((45, 130), "STATUS: FAULT - SPINDLE THERMAL OVERLOAD", fill=(251, 191, 36))
    hd.text((45, 175), "SPINDLE TEMP: 94.2 C (LIMIT: 80.0 C)", fill=(226, 232, 240))
    hd.text((45, 215), "TIMESTAMP: 2026-12-03 01:42:00 UTC", fill=(226, 232, 240))
    hd.text((45, 255), "ACTION: LOCKOUT & COOLANT FLOW INSPECTION REQUIRED", fill=(248, 113, 113))
    hmi.save(hmi_path)
    created_files.append(str(hmi_path))

    # 5. Synthetic Supervisor Voice Note WAV (1.5s 440Hz tone, valid PCM WAV)
    wav_path = target_dir / "supervisor_voice_note.wav"
    sample_rate = 16000
    duration_sec = 1.5
    n_frames = int(sample_rate * duration_sec)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            val = int(8000 * math.sin(2 * math.pi * 440 * (i / sample_rate)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    created_files.append(str(wav_path))

    return created_files


if __name__ == "__main__":
    files = generate_sample_dataset()
    print(f"Generated {len(files)} sample files:")
    for f in files:
        print(f" - {f}")
