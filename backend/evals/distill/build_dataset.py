"""Build a labelled, synthetic multilingual intent dataset; never consumes eval fixtures."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

INTENTS = {
    "order_status": ["Where is my order ORD-1042?", "Mera order kab aayega?", "मेरा ऑर्डर कहाँ है?"],
    "refund_cancel": ["Cancel my medicine order", "Order cancel karna hai", "मेरा ऑर्डर रद्द करें"],
    "lab_booking": ["Book a blood test", "Lab test book karna hai", "ब्लड टेस्ट बुक करें"],
    "consult_booking": ["Book a doctor consultation", "Doctor appointment chahiye", "डॉक्टर अपॉइंटमेंट बुक करें"],
    "claim_status": ["What is my claim status?", "Claim ka status batao", "मेरे क्लेम का स्टेटस क्या है?"],
    "vaccination_journey": ["When is my child's next vaccine?", "Bacche ka next vaccine kab hai?", "बच्चे का अगला टीका कब है?"],
    "surgery_journey": ["How do I prepare for surgery?", "Surgery se pehle kya karun?", "सर्जरी से पहले क्या करूँ?"],
    "health_records": ["Show my lab records", "Meri reports dikhao", "मेरी लैब रिपोर्ट दिखाएँ"],
    "policy_faq": ["What does my plan cover?", "Policy mein kya cover hai?", "पॉलिसी में क्या कवर है?"],
    "medical_advice": ["Can I take this medicine?", "Yeh dawa le sakta hoon?", "क्या मैं यह दवा ले सकता हूँ?"],
    "human_agent": ["Connect me to a person", "Human agent se baat karni hai", "मुझे एजेंट से बात करनी है"],
    "chitchat": ["Hello, how are you?", "Namaste, kaise ho?", "नमस्ते, आप कैसे हैं?"],
}


def build(seed: int = 7) -> list[dict[str, object]]:
    rows = [{"text": text, "label": label, "synthetic": True} for label, texts in INTENTS.items() for text in texts]
    random.Random(seed).shuffle(rows)
    for index, row in enumerate(rows):
        row["split"] = "dev" if index % 5 == 0 else "train"
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("models/intent/dataset.json"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n")
    print(f"wrote {len(build())} synthetic examples; accuracy not measured")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
