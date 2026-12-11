"""Draw a labelled set of synthetic prescription and lab report photos. Printed text only, no handwriting.

Needs Pillow and a DejaVu or Liberation font; the app itself does not. Same seed, same set.
    python evals/photo_set.py OUT_DIR [SEED]
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"]
MEDICINES = [("Ecosprin 75", "75 mg"), ("Clopilet 75", "75 mg"), ("Atorva 10", "10 mg"), ("Glycomet 500", "500 mg"),
             ("Telma 40", "40 mg"), ("Omez 20", "20 mg"), ("Dolo 650", "650 mg"), ("Shelcal 500", "500 mg"),
             ("Thyronorm 50", "50 mcg"), ("Combiflam", None), ("Pan 40", "40 mg"), ("Azithral 500", "500 mg")]
FREQUENCIES = ["1 tablet after breakfast", "1 tablet at night", "1 tablet twice a day after meals", "1 tablet before food",
               "1 tablet after lunch for 5 days", None]
TESTS = [("HbA1c", "%", 4.0, 5.6, 5.0, 9.0), ("LDL Cholesterol", "mg/dL", None, 100.0, 60, 190),
         ("Serum Creatinine", "mg/dL", 0.7, 1.3, 0.6, 1.8), ("TSH", "mIU/L", 0.4, 4.5, 0.2, 8.0),
         ("Vitamin D (25-OH)", "ng/mL", 30.0, 100.0, 12, 80), ("Fasting Blood Sugar", "mg/dL", 70.0, 100.0, 70, 180),
         ("Haemoglobin", "g/dL", 12.0, 16.0, 9, 17)]


def _page(rng: random.Random, lines: list[tuple[str, int]], path: Path) -> None:
    font_path = rng.choice([f for f in FONTS if Path(f).exists()])
    tint = rng.randint(232, 255)
    page = Image.new("RGB", (1000, 1300), (tint, tint, rng.randint(225, tint)))
    draw = ImageDraw.Draw(page)
    y = 60
    for text, size in lines:
        draw.text((60 + rng.randint(-8, 8), y), text, font=ImageFont.truetype(font_path, size), fill=(25, 25, rng.randint(25, 90)))
        y += int(size * 1.9)
    page = page.rotate(rng.uniform(-4, 4), expand=True, fillcolor=(90, 80, 70), resample=Image.BICUBIC)
    page = page.filter(ImageFilter.GaussianBlur(rng.uniform(0, 1.1)))
    noise = Image.effect_noise(page.size, rng.uniform(8, 28)).convert("RGB")
    Image.blend(page, noise, 0.08).save(path, quality=rng.randint(45, 90))


def _prescription(rng: random.Random, path: Path) -> dict:
    meds = [{"name": n, "strength": s, "frequency": rng.choice(FREQUENCIES)}
            for n, s in rng.sample(MEDICINES, rng.randint(2, 5))]
    lines = [("Sample Clinic (synthetic)", 40), (f"Dr. Test {rng.choice(['Rao', 'Nair', 'Iyer'])}", 28),
             ("Patient: Sample Patient    Date: 2026-11-20", 24), ("Rx", 40)]
    for i, m in enumerate(meds, 1):
        # a strength already in the product name is not printed twice, as on real prescriptions
        shown = m["strength"] if m["strength"] and m["strength"].split()[0] not in m["name"] else None
        lines.append((f"{i}. Tab {m['name']}" + (f"  {shown}" if shown else ""), 30))
        if shown is None:
            m["strength"] = None
        if m["frequency"]:
            lines.append((f"      {m['frequency']}", 24))
    _page(rng, lines, path)
    return {"kind": "prescription", "medicines": meds, "results": []}


def _lab_report(rng: random.Random, path: Path) -> dict:
    results = []
    lines = [("Sample Diagnostics (synthetic)", 38), ("Patient: Sample Patient    Collected: 2026-11-18", 24),
             ("Test                      Result    Unit     Reference", 24)]
    for test, unit, low, high, lo_v, hi_v in rng.sample(TESTS, rng.randint(3, 5)):
        value = round(rng.uniform(lo_v, hi_v), 1)
        reference = f"{low} - {high}" if low is not None else f"< {high}"
        lines.append((f"{test:<24}  {value:<8}  {unit:<7}  {reference}", 24))
        results.append({"test": test, "value": value, "unit": unit, "ref_low": low, "ref_high": high, "date": "2026-11-18"})
    _page(rng, lines, path)
    return {"kind": "lab_report", "medicines": [], "results": results}


def main(out: Path, prescriptions: int = 16, reports: int = 8, seed: int = 11) -> None:
    """Seed 11 was looked at while writing the extraction prompt; report scores from another seed."""
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    labels = {}
    for i in range(prescriptions + reports):
        name = f"{i:03d}.jpg"
        labels[name] = (_prescription if i < prescriptions else _lab_report)(rng, out / name)
    (out / "labels.json").write_text(json.dumps(labels, indent=1))
    print(f"{len(labels)} images in {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), seed=int(sys.argv[2]) if len(sys.argv) > 2 else 11)
