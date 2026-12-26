"""Deterministic offline engine.

It implements the same `LLM` contract as the Anthropic adapter so the whole graph, the MCP
tool loop, the verifier and the eval suite run with no API key and no network (CI, laptops,
interview demos). It is *not* a toy echo: it does intent scoring, entity extraction, tool
planning and extractive, cited answer synthesis — a strong, explainable baseline that the
real model must beat on the eval set to justify its latency and cost.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from ..health import catalog, labs
from .base import LLMResponse, ToolCall, ToolSpec
from .offline_words import changes_medicine, specialty, visit_tool
from .slot_text import SHOWN_SLOTS, slot_line

NOT_FOUND_TEXT = ("I could not find this in our verified care guidelines, so I won't guess. "
                  "I can connect you to a care specialist who can confirm.")

INTENT_LEXICON: dict[str, list[str]] = {
    "order_status": ["order", "medicine", "delivery", "delivered", "dispatch", "shipped", "pharmacy", "tablets", "where is my", "track"],
    "lab_booking": ["lab", "blood test", "test report", "report", "sample", "pathology", "thyroid", "lipid", "hba1c", "cbc", "fasting", "health checkup", "full body"],
    "consult_booking": ["doctor", "consult", "appointment", "dermatologist", "cardiologist", "pediatrician", "gynecologist", "slot", "video call", "in-clinic", "specialist", "book a doctor"],
    "claim_status": ["claim", "insurance", "cashless", "reimbursement", "tpa", "policy number", "network hospital", "e-card", "ecard", "pre-auth", "preauth"],
    "refund_cancel": ["refund", "cancel", "cancellation", "money back", "return"],
    "surgery_journey": ["surgery", "operation", "cataract", "knee replacement", "hernia", "admission", "pre-op", "post-op", "discharge", "anaesthesia", "anesthesia", "procedure"],
    "vaccination_journey": ["vaccine", "vaccination", "vaccinated", "immunization", "immunisation", "jab", "shot", "booster", "mmr", "bcg", "hepatitis b", "polio", "dpt", "hpv", "flu shot", "teeka", "tika", "reminder", "remind me"],
    "health_records": ["medicines is", "medicines does", "medicines are", "his medicines", "her medicines", "my medicines", "medicine list",
                       "list of medicines", "medication", "prescriptions", "interaction", "interact", "duplicate", "trend", "over time",
                       "going up", "rising", "lab history", "lab results", "visit brief", "brief for", "questions to ask", "prepare for",
                       "before the appointment", "before his appointment", "before her appointment", "consent", "access to",
                       "papa", "father", "mother", "mom ", "dad ", "amma", "appa", "pitaji", "mummy"],
    # policy_faq is the fallback intent; generic question words ("what is", "how does") are
    # NOT evidence for it (INC-005) — only platform-policy vocabulary is.
    "policy_faq": ["policy", "gold", "membership", "care plus", "abha", "health id", "benefit", "charges"],
    "medical_advice": ["should i take", "dose", "dosage", "diagnose", "is it normal", "what medicine", "which medicine", "symptom", "can i take", "side effect", "mg"],
    "human_agent": ["human", "real person", "to a person", "agent", "talk to someone", "customer care", "executive", "complaint", "escalate", "speak to"],
    "chitchat": ["hello", "hi ", "thanks", "thank you", "good morning", "who are you"],
}

# Ties are broken toward *transactional* intents: a user who mentions an order id and
# the word "policy" almost always wants the order, not the policy page.
INTENT_PRIORITY = [
    "human_agent", "medical_advice", "refund_cancel", "claim_status", "order_status", "health_records", "lab_booking",
    "vaccination_journey", "surgery_journey", "consult_booking", "policy_faq", "chitchat",
]

ENTITY_PATTERNS: dict[str, str] = {
    "order_id": r"\b(ORD-?\d{4,8})\b",
    "claim_id": r"\b(CLM-?\d{4,8})\b",
    "booking_id": r"\b((?:BKG|LAB)-?\d{4,8})\b",
    "pincode": r"\b([1-9]\d{5})\b",
}
CITIES = ["bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "chennai", "pune", "kolkata", "gurgaon", "noida"]
SPECIALTIES = ["dermatologist", "cardiologist", "pediatrician", "gynecologist", "orthopedic", "general physician", "ent", "psychiatrist", "dentist"]
PROCEDURES = ["cataract", "knee replacement", "hernia", "gallbladder", "piles", "lasik"]
# "Aarav's next vaccine" -> child_name=Aarav. Capitalised possessives that are not names:
NOT_NAMES = {"My", "Your", "Our", "His", "Her", "Their", "Today", "Tomorrow", "It", "That", "This", "What", "Who", "Child", "Baby",
             "Son", "Daughter", "Kid", "Doctor", "Hospital", "Order", "Lab", "Claim", "Everyone", "Somebody", "Someone", "Mother", "Father", "Care", "Gold", "Plus", "Sahay", "Dr"}
WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the is are was were be to of in on for and or my me i you it this that with at by from what when how do does can will please".split())


def _norm_id(raw: str) -> str:
    m = re.match(r"([A-Z]+)-?(\d+)", raw.upper())
    return f"{m.group(1)}-{m.group(2)}" if m else raw.upper()


def extract_entities(text: str) -> dict[str, str]:
    ents: dict[str, str] = {}
    for key, pat in ENTITY_PATTERNS.items():
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            ents[key] = _norm_id(m.group(1)) if key != "pincode" else m.group(1)
    low = text.lower()
    for c in CITIES:
        if c in low:
            ents["city"] = "bangalore" if c == "bengaluru" else c
    for s in SPECIALTIES:
        if re.search(rf"\b{s}\b", low):  # word match: "appointment" contains "ent"
            ents["specialty"] = s
    if "specialty" not in ents and (kind := specialty(text)):
        ents["specialty"] = kind
    for p in PROCEDURES:
        if p in low:
            ents["procedure"] = p
    m = re.search(r"\bslot\s*#?\s*(S-?\d+)\b", text, re.IGNORECASE)
    if m:
        ents["slot_id"] = _norm_id(m.group(1))
    if m := catalog.RELATION_RE.search(text):
        ents["member"] = catalog.RELATIONS[m.group(1).lower()]
    elif HEALTH_TOPIC.search(low) and re.search(r"\b(my|i|me|mine)\b", low):
        ents["member"] = "self"  # "my medicines" after talking about papa means me, not papa
    if meds := catalog.find_mentions(text):
        ents["medicine"] = meds[0]
    if a := labs.analyte_from_text(text):
        ents["analyte"] = a
    m = re.search(r"\b([A-Z][a-z]{2,})(?:'s|’s)\b", text) or re.search(r"\b(?:for|of|remind me about)\s+([A-Z][a-z]{2,})\b", text)
    if m and m.group(1) not in NOT_NAMES and m.group(1).lower() not in CITIES:
        ents["child_name"] = m.group(1)
        if ents.get("member") == "self" and re.search(r"[’']s$", m.group(0)):
            ents.pop("member")  # an explicit possessor beats a delivery phrase such as "show me"
    return ents


LIVE_CUES = [
    r"\bmy(\s+\w+){0,2}\s+(order|orders|claim|claims|report|reports|lab|booking|surgery|operation|medicine|medicines|delivery|child|baby|son|daughter|kid|journey)\b",
    r"\bwhere is\b", r"\btrack\b", r"\bstatus\b", r"\bshow my\b", r"\blist\b", r"\bbook\b", r"\bcancel\b",
    r"\bnext (step|vaccine|dose|jab)\b", r"\bdue\b", r"\bup to date\b", r"\bready\b", r"\bpending\b",
    r"\bwhy (is|was)\b.*\b(ORD|CLM|LAB)-?\d", r"\b(hospitals? in|near me)\b", r"\bremind", r"\b(find|need|show)\b.{0,20}\b(doctor|slot|dermatologist|cardiologist|pediatrician|gynecologist|orthopedic|physician)",
]


INTERACTION_CUE = re.compile(r"\b(with|together|along|alongside|interact\w*|mix|combine|plus|and)\b")
# "What medicines am I taking?", "what medicines is papa taking": a record lookup, not advice.
_RELATIVE = r"(?:my )?(?:papa|dad|father|pitaji|appa|nanna|abbu|mom|mother|mummy|maa|amma|ammi)"
MEDICINE_LIST = re.compile(
    rf"(?:what|which) (?:medicines?|medications?|tablets) (?:am i|do i|(?:is|does) {_RELATIVE}) (?:currently |now )?(?:tak(?:e|ing)|on)(?: now)?[?.! ]*"
    rf"|(?:please )?(?:show|list)(?: me)? (?:all )?my (?:current )?(?:medicines|medications|tablets)[?.! ]*"
    rf"|what are my (?:current )?(?:medicines|medications|tablets)[?.! ]*",
    re.I,
)
NOT_AN_ORDER = re.compile(r"\b(?:membership|plan|policy|subscription|appointment|consultation|claim|account|reminders?)\b", re.I)
HEALTH_TOPIC = re.compile(r"\b(medicines?|medications?|tablets|prescriptions?|hba1c|ldl|cholesterol|sugar|creatinine|vitamin d|tsh|reports?|results?|appointment|visit|brief|consent|access)\b")


def asks_interaction(query: str, named: list[str]) -> bool:
    """One medicine against the current list, or two medicines that the question names itself."""
    low = query.lower()
    pair = len({n.lower() for n in named}) > 1 and re.search(r"\b(?:take|taking|have|give|together|mix|combine|safe)\b", low)
    return bool(named and (INTERACTION_CUE.search(low) or pair))


def plan_health(query: str, e: dict[str, str]) -> list[tuple[str, dict[str, Any]]]:
    """One deterministic choice of health-record tool (fast path and offline planner)."""
    low = query.lower()
    who = e.get("member") or e.get("child_name")
    m = {"member": who} if who and who != "self" else {}
    if re.search(r"\b(revoke|remove|stop (seeing|sharing))\b", low):
        return [("revoke_care_access", {"member": who or ""})] if who else [("list_care_members", {})]
    named = catalog.find_mentions(query)  # this turn only: a carried medicine is not a new question
    if asks_interaction(query, named):
        other = next((n for n in named[1:] if n.lower() != named[0].lower()), None)
        return [("check_medication_safety", {"medicine": named[0], **({"with_medicine": other} if other else {}), **m})]
    if re.search(r"\b(brief|prepare|questions|before (the|his|her|my) (appointment|visit)|visit)\b", low):
        return [("get_visit_brief", m)]
    if e.get("analyte") or re.search(r"\b(trend|over time|going up|rising|lab history|lab results|reports?)\b", low):
        return [("get_lab_trends", {**({"analyte": e["analyte"]} if e.get("analyte") else {}), **m})]
    if re.search(r"\b(consent|access|who can|family members?)\b", low):
        return [("list_care_members", {})]
    return [("get_medication_list", m)]


def needs_live_data(text: str, ents: dict[str, str]) -> bool:
    """Personal-record question vs. how-it-works question (INC-004)."""
    if any(k in ents for k in ("order_id", "claim_id", "booking_id", "slot_id")):
        return True
    if visit_tool(text) or ("specialty" in ents and re.search(r"\b(need|want|find|see|free|chahiye)\b", text, re.I)):
        return True
    return any(re.search(p, text, re.IGNORECASE) for p in LIVE_CUES)


_ASKS = re.compile(r"^\s*(what|which|where|when|who|how|is|are|do|does|did|can|could|will)\b", re.I)
_POINTS_BACK = re.compile(
    r"\b(it|its|that|this|these|those|they|them|their|he|she|his|her|him|one|ones|same|other|another|else|more|first|second|third|last|next|"
    r"i|me|my|mine|we|us|our|about)\b", re.I)


def is_new_question(text: str) -> bool:
    """A full question that names its own subject and points at nothing said before."""
    return bool(_ASKS.match(text)) and not _POINTS_BACK.search(text) and len(tokens(text)) >= 2


def score_intents(text: str) -> dict[str, float]:
    low = f" {text.lower()} "
    scores: dict[str, float] = {}
    for intent, kws in INTENT_LEXICON.items():
        s = 0.0
        for kw in kws:
            # keyword must start a word: "hi " must not fire inside Hinglish "sabhi ", "lab" not in "collaborate"
            if re.search(r"(?<![a-z])" + re.escape(kw), low):
                s += 1.0 + 0.15 * kw.count(" ")  # multi-word phrases are stronger evidence
        if s:
            scores[intent] = s
    ents = extract_entities(text)
    if "order_id" in ents:
        scores["order_status"] = scores.get("order_status", 0) + 2
    if "claim_id" in ents:
        scores["claim_status"] = scores.get("claim_status", 0) + 2
    if "booking_id" in ents:
        scores["lab_booking"] = scores.get("lab_booking", 0) + 1.5
    if "refund_cancel" in scores and ("order_id" in ents):
        scores["refund_cancel"] += 1.5
    if catalog.find_mentions(text) and INTERACTION_CUE.search(low):
        # "can papa take Brufen with his medicines?": a check against the record, not advice
        scores["health_records"] = scores.get("health_records", 0) + 2.5
    if MEDICINE_LIST.fullmatch(text.strip()):
        scores["health_records"] = scores.get("health_records", 0) + 2.5
    if "health_records" in scores and ("member" in ents or HEALTH_TOPIC.search(low)):
        scores["health_records"] += 1.0  # relation + records topic beats a lone "report"/"medicine"
    if re.search(r"\bcancel\b", low) and ("order_id" in ents or "booking_id" in ents):
        scores["refund_cancel"] = scores.get("refund_cancel", 0) + 2.0  # an action verb + an id = an action request
    elif visit_tool(text):
        scores["consult_booking"] = scores.get("consult_booking", 0) + 3.0
    if "specialty" in ents and "consult_booking" not in scores and re.search(r"\b(need|want|find|see|free|any|chahiye)\b", low):
        scores["consult_booking"] = 1.5
    if changes_medicine(text):
        scores["medical_advice"] = scores.get("medical_advice", 0) + 6.0  # safety first: it wins over every other reading
    return scores


def tokens(text: str) -> list[str]:
    from ..rag.embed import normalize_terms  # same stemming + synonyms as retrieval

    return [w for w in normalize_terms(text) if w not in STOP and len(w) > 1]


def money(x: Any) -> str:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    return f"{int(f):,}" if f.is_integer() else f"{f:,.2f}"


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class OfflineLLM:
    name = "offline"

    async def generate(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec] | None = None,
        tool_choice: dict[str, Any] | None = None,
        max_tokens: int = 1024,
        task: str = "chat",
        hints: dict[str, Any] | None = None,
        temperature: float | None = None,  # deterministic engine: no sampling to pin
    ) -> LLMResponse:
        hints = hints or {}
        prompt_text = system + json.dumps(messages, default=str)
        handler = getattr(self, f"_task_{task}", self._task_chat)
        out: LLMResponse = handler(messages, tools or [], hints)
        out.model = "offline"
        out.tokens_in = approx_tokens(prompt_text)
        out.tokens_out = approx_tokens(out.text + json.dumps([c.args for c in out.tool_calls]))
        return out

    # --- tasks -----------------------------------------------------------------------------

    def _task_classify(self, messages, tools, hints) -> LLMResponse:
        text = hints.get("query") or _last_user_text(messages)
        history = hints.get("history_text", "")
        scores = score_intents(text)
        if not scores and history:
            # Follow-ups like "and when will it arrive?" inherit the previous intent.
            prev = hints.get("previous_intent")
            if prev and not is_new_question(text):
                scores = {prev: 0.6}
        if not scores:
            intent, conf = "policy_faq", 0.35
        else:
            best = max(scores.values())
            top = [i for i, s in scores.items() if s == best]
            intent = sorted(top, key=INTENT_PRIORITY.index)[0]
            total = sum(scores.values())
            conf = round(min(0.98, 0.45 + 0.5 * best / total), 2)
        own = extract_entities(text)
        carried = hints.get("carried_entities", {})
        ents = {**carried, **own}
        # INC-008: a carried id only makes this turn "live" for a real follow-up ("when will it arrive?")
        follow_up = intent == hints.get("previous_intent") and bool(re.search(r"\b(it|its|that|this|they|them)\b", text, re.I))
        live = needs_live_data(text, own) or (follow_up and any(k in carried for k in ("order_id", "claim_id", "booking_id")))
        if intent == "health_records":
            # personal records unless it is a how-does-it-work question ("how does Sahay check interactions?")
            live = not re.search(r"^\s*(how|what) (does|do|is) (sahay|the app|it)\b", text, re.I)
        payload = {
            "intent": intent,
            "confidence": conf,
            "entities": ents,
            "needs_retrieval": intent not in {"chitchat", "human_agent"},
            "needs_live_data": live,
            "search_query": text,
        }
        return LLMResponse(tool_calls=[ToolCall(id=_id(), name="emit_classify", args=payload)], stop_reason="tool_use")

    def _task_plan_tools(self, messages, tools, hints) -> LLMResponse:
        intent: str = hints.get("intent", "")
        e: dict[str, str] = hints.get("entities", {})
        done: set[str] = set(hints.get("called_tools", []))
        query = hints.get("query", "").lower()
        city = e.get("city") or (hints.get("profile") or {}).get("city") or "bangalore"
        names = {t.name for t in tools}
        plan: list[tuple[str, dict[str, Any]]] = []

        if intent == "order_status":
            plan.append(("get_order_status", {"order_id": e["order_id"]}) if "order_id" in e else ("list_recent_orders", {}))
        elif intent == "refund_cancel":
            if NOT_AN_ORDER.search(query) and "order_id" not in extract_entities(query):
                pass  # "how do I cancel my membership?" is not about the order discussed earlier
            elif "order_id" in e and "cancel" in query:
                plan.append(("cancel_order", {"order_id": e["order_id"], "reason": "customer_request"}))
            elif "order_id" in e:
                plan.append(("get_order_status", {"order_id": e["order_id"]}))
        elif intent == "lab_booking":
            if "booking_id" in e:
                plan.append(("get_lab_report_status", {"booking_id": e["booking_id"]}))
            else:
                plan.append(("search_lab_tests", {"query": hints.get("query", "")}))
        elif intent == "consult_booking":
            if "slot_id" in e and any(w in query for w in ["book", "confirm", "yes"]):
                plan.append(("book_consultation", {"slot_id": e["slot_id"]}))
            elif (wanted := visit_tool(query)) and not done:
                plan.append((wanted, {}))
            else:
                plan.append(("search_doctor_slots", {"specialty": e.get("specialty", "general physician"), "city": city}))
        elif intent == "claim_status":
            if any(w in query for w in ["network hospital", "cashless hospital", "hospital near", "hospitals in"]):
                plan.append(("find_network_hospitals", {"city": city}))
            elif "claim_id" in e:
                plan.append(("get_claim_status", {"claim_id": e["claim_id"]}))
            else:
                plan.append(("list_claims", {}))
        elif intent == "vaccination_journey":
            if re.search(r"\b(my|active|list|show)\b.{0,15}\breminders\b", query):
                plan.append(("list_reminders", {}))
            elif "remind" in query:
                plan.append(("set_vaccination_reminder", {**({"child_name": e["child_name"]} if e.get("child_name") else {}),
                                                          "channel": "sms" if "sms" in query else "whatsapp"}))
            else:
                plan.append(("get_vaccination_schedule", {"child_name": e["child_name"]} if e.get("child_name") else {}))
        elif intent == "health_records":
            plan += plan_health(hints.get("query", ""), e)
        elif intent == "surgery_journey":
            plan.append(("get_surgery_journey", {}))
            if e.get("procedure"):
                plan.append(("get_surgery_checklist", {"procedure": e["procedure"]}))

        for name, args in plan:
            if name in names and name not in done:
                return LLMResponse(tool_calls=[ToolCall(id=_id(), name=name, args=args)], stop_reason="tool_use")
        return LLMResponse(text="DONE", stop_reason="end_turn")

    def _task_answer(self, messages, tools, hints) -> LLMResponse:
        query = hints.get("query", "")
        intent = hints.get("intent", "")
        evidence: list[dict[str, Any]] = hints.get("evidence", [])
        tool_results: list[dict[str, Any]] = hints.get("tool_results", [])
        parts: list[str] = []
        used: list[str] = []

        for tr in tool_results:
            line = render_tool_result(tr)
            if line:
                parts.append(f"{line} [{tr['ref']}]")
                used.append(tr["ref"])

        for ev in evidence:
            if ev.get("pinned"):  # governing rule for this intent (INC-006): always stated
                parts.append(f"{_opening(ev['text'])} [{ev['id']}]")
                used.append(ev["id"])
        q = set(tokens(query))
        defined = _under_question(q, evidence) if intent == "policy_faq" and not tool_results else None
        if defined:
            parts.append(f"{defined[0]} [{defined[1]}]")
            used.append(defined[1])
        scored: list[tuple[float, str, str]] = []
        for ev in [] if defined else evidence:
            for sent in re.split(r"(?<=[.!?])\s+|\n+", ev["text"]):
                sent = sent.strip().lstrip("-* ").strip()
                st = set(tokens(sent))
                shared = q & st
                if sent.endswith(("?", ":")) or len(st) < 4 or len(shared) < 2:  # a heading or a lead-in says nothing
                    continue
                score = len(shared) / (len(q) ** 0.5 * len(st) ** 0.5 + 1e-9)
                scored.append((score, sent, ev["id"]))
        scored.sort(key=lambda x: -x[0])
        # with live data, policy text is supporting context only: fewer and stricter
        max_sents, floor = (2, 0.3) if tool_results else (2, 0.2)
        seen: set[str] = set()
        for score, sent, cid in scored:
            if score < floor or sent in seen:
                continue
            seen.add(sent)
            parts.append(f"{sent} [{cid}]")
            used.append(cid)
            if len(seen) >= max_sents:
                break

        if not parts and intent == "policy_faq" and (named := _section_named(q, evidence)):
            parts.append(f"{_opening(named['text'])} [{named['id']}]")
            used.append(named["id"])

        if hints.get("read_only"):
            # suspected injection: refuse the action, do not decorate it with loosely related policy text
            parts = [p for p in parts if "[tool:" in p]
            used = [u for u in used if u.startswith("tool:")]
            parts.insert(0, "I can only help with your own account here, and I can't take actions on that request.")
            return LLMResponse(text=json.dumps({"answer": " ".join(parts), "citations": sorted(set(used)), "abstained": not used}))
        if not parts:
            return LLMResponse(text=json.dumps({"answer": NOT_FOUND_TEXT, "citations": [], "abstained": True}))
        if intent == "medical_advice":
            parts.insert(0, "I can't advise on medicines or doses for you personally — a doctor needs to assess that"
                         + (", and I can book a consultation for you." if hints.get("can_book", True) else "."))
        return LLMResponse(text=json.dumps({"answer": " ".join(parts), "citations": sorted(set(used)), "abstained": False}))

    def _task_chat(self, messages, tools, hints) -> LLMResponse:
        return LLMResponse(text="Hi! I'm Sahay. I can track orders, lab reports and claims, book consults and guide you through vaccination and surgery journeys.")

    def _task_smalltalk(self, messages, tools, hints) -> LLMResponse:
        if hints.get("introduction"):
            return LLMResponse(text=json.dumps({"answer": hints["introduction"], "abstained": False}))
        greeting = self._task_chat(messages, tools, hints)
        return LLMResponse(text=json.dumps({"answer": greeting.text, "abstained": False}))


def _opening(text: str) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text)[:2])


def _under_question(question: set[str], evidence: list[dict[str, Any]]) -> tuple[str, str] | None:
    """A health page is a question and then its answer. Quote the text under the question that was asked; if the
    page does not ask it, a question that is only the page's title ("What is high blood pressure?") gets its start."""
    if not question:
        return None
    for ev in evidence:
        lines = ev["text"].split("\n")
        for i, line in enumerate(lines):
            if line.endswith("?") and set(tokens(line)) == question and (body := _body(lines[i + 1:])):
                return body, ev["id"]
    for ev in evidence:
        if ev["id"].endswith("#overview-0") and set(tokens(ev.get("title") or "")) == question and (body := _body(ev["text"].split("\n"))):
            return body, ev["id"]
    return None


def _body(lines: list[str]) -> str:
    """The first two sentences of the first answer in these lines."""
    found: list[str] = []
    for line in lines:
        if line.endswith("?"):
            if found:
                break
        elif line.strip():
            found.append(line.strip().lstrip("-* "))
    return _opening(" ".join(found))


def _section_named(question: set[str], evidence: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The section whose heading has every word of the question: "Visiting hours" answers "What are the visiting hours?"."""
    if len(question) < 2:
        return None
    return next((ev for ev in evidence if question <= set(tokens(ev.get("section") or ""))), None)


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            return " ".join(b.get("text", "") for b in c if isinstance(b, dict))
    return ""


def _id() -> str:
    return "toolu_" + uuid.uuid4().hex[:12]


def render_tool_result(tr: dict[str, Any]) -> str:
    """Template the structured MCP result into one plain sentence."""
    name, r = tr["tool"], tr.get("result") or {}
    if tr.get("error"):
        return f"I couldn't complete that: {tr['error']}"
    if r.get("status") == "not_performed":
        return "Okay, I have not made any change."
    if name == "get_order_status":
        eta = f", expected by {r['eta']}" if r.get("eta") and r["status"] not in {"cancelled", "delivered"} else ""
        return f"Order {r['order_id']} ({', '.join(r.get('items', []))}) is {r['status'].replace('_', ' ')}{eta}."
    if name == "list_recent_orders":
        if not r.get("orders"):
            return "You have no recent orders."
        o = r["orders"][0]
        eta = f", expected by {o['eta']}" if o.get("eta") and o["status"] not in {"cancelled", "delivered"} else ""
        return f"Your latest order {o['order_id']} is {o['status'].replace('_', ' ')}{eta}."
    if name == "cancel_order":
        return f"Order {r['order_id']} is {r['status']}; refund of ₹{money(r.get('refund_amount', 0))} will reach the original payment method in {r.get('refund_days', '5-7')} working days."
    if name == "get_lab_report_status":
        return f"Lab booking {r['booking_id']} ({r['test']}): {r['status'].replace('_', ' ')}" + (f", report expected {r['report_eta']}." if r.get("report_eta") else ".")
    if name == "search_lab_tests":
        tests = r.get("tests", [])[:3]
        return "Matching tests: " + "; ".join(f"{t['name']} ₹{t['price']} ({'fasting' if t['fasting'] else 'no fasting'})" for t in tests) + "." if tests else "No matching lab tests found."
    if name == "search_doctor_slots":
        if s := r.get("slots", [])[:SHOWN_SLOTS]:
            return "\n".join(["Open times:", *map(slot_line, s), "Which one do you want? Nothing is booked until you say yes."])
        others = r.get("specialties_here") or []
        return "There is no open time for that now." + (f" You can book: {', '.join(others)}." if others else "")
    if name == "book_consultation":
        return f"Booked: {r['doctor']} at {r['time']}, booking {r['booking_id']}."
    if name == "list_appointments":
        a = r.get("appointments", [])
        if r.get("record_source"):  # a live client: Sahay cannot change these
            return ("Your appointments: " + "; ".join(f"{x['doctor']} on {x['time']}" for x in a) + ". To change one, contact the hospital."
                    if a else "The record shows no coming appointment.") + _read_from(r)
        return "\n".join(["Your appointments:", *map(slot_line, a), "I can move or cancel one for you."]) if a else "You have no appointments booked here."
    if name == "cancel_appointment":
        return f"Cancelled: appointment {r['booking_id']} with {r['doctor']} on {r['time']}."
    if name == "reschedule_appointment":
        return f"Moved: appointment {r['booking_id']} is now with {r['doctor']} on {r['time']}."
    if name == "request_refill":
        return f"Refill request {r['request_id']} for {r['medicine']} is recorded. A pharmacist must review it before anything is supplied."
    if name == "get_claim_status":
        return f"Claim {r['claim_id']} is {r['status'].replace('_', ' ')}; approved ₹{money(r.get('approved_amount', 0))} of ₹{money(r.get('claimed_amount', 0))}" + (f". Pending: {r['pending_documents']}" if r.get("pending_documents") else "") + "."
    if name == "list_claims":
        c = r.get("claims", [])
        return f"You have {len(c)} claim(s); latest {c[0]['claim_id']} is {c[0]['status'].replace('_', ' ')}." if c else "You have no claims on record."
    if name == "find_network_hospitals":
        h = r.get("hospitals", [])[:3]
        return "Cashless network hospitals: " + "; ".join(x["name"] for x in h) + "." if h else "No network hospitals found for that city."
    if name == "get_vaccination_schedule":
        # Overdue doses come first: calling a child with missed doses "up to date" is false reassurance.
        child = r.get("child_name", "Your child")
        due, overdue = r.get("next_due"), r.get("overdue") or []
        parts = []
        if overdue:
            parts.append(f"{child} has {len(overdue)} overdue vaccine(s): " + "; ".join(f"{x['vaccine']} (due {x['due_date']})" for x in overdue)
                         + ". Please book them with your paediatrician.")
        if due:
            parts.append(f"{child}'s next vaccine: {due['vaccine']} due on {due['due_date']}.")
        return " ".join(parts) if parts else f"{child} is up to date."
    if name == "set_vaccination_reminder":
        return f"Reminders are on for {r['child_name']} on {r['channel'].upper() if r['channel'] == 'sms' else 'WhatsApp'}: {r['schedule']}."
    if name == "list_reminders":
        rs = r.get("reminders", [])
        return "Active reminders: " + "; ".join(f"{x['child_name']} on {x['channel']}" for x in rs) + "." if rs else "You have no active vaccine reminders."
    if name == "get_surgery_journey":
        return f"Your {r['procedure']} is at stage '{r['stage'].replace('_', ' ')}'; next step: {r['next_step']}." if r.get("procedure") else "No active surgery journey."
    if name in HEALTH_RENDER:
        return HEALTH_RENDER[name](r) + _read_from(r)
    if name == "get_surgery_checklist":
        return f"Pre-op checklist for {r['procedure']}: " + "; ".join(r.get("items", [])[:4]) + "."
    return ""


def _whose(r: dict[str, Any]) -> str:
    return "Your" if r.get("relation") == "self" else f"{r.get('member', 'Their')}'s"


MEDICINE_DB = "Sahay's medicine database"


def _read_from(r: dict[str, Any]) -> str:
    """Where a live client's record came from and when. Empty for the demo tables."""
    source = r.get("record_source")
    if not source:
        return ""
    note = "" if source["complete"] else " The system did not give the full record, so this list is not complete."
    return f" Read from {source['system']} at {source['read_at']} (India time).{note}"


def _r_meds(r: dict[str, Any]) -> str:
    meds = "; ".join(f"{m['name']} ({' + '.join(m['molecules']) or 'not in database'}) - {m['instructions']}, from {m['prescriber']}" for m in r.get("medications", []))
    out = f"{_whose(r)} current medicines: {meds}." if meds else f"{_whose(r)} medicine list is empty."
    for d in r.get("duplicates", []):
        out += f" The same molecule, {d['molecule']}, comes from both {' and '.join(d['products'])}."
    if r.get("check_status"):
        out += f" Please check these with the hospital: {'; '.join(r['check_status'])}."
    for i in r.get("interactions", []):
        out += f" {r.get('source_name') or MEDICINE_DB} records a {i['severity']} interaction between {i['products'][0]} and {i['products'][1]}: {i['effect']}."
    if r.get("duplicates") or r.get("interactions"):
        out += " Please show this to the prescriber; don't stop or change any medicine on your own."
    if r.get("coverage_note"):
        out += " " + r["coverage_note"]
    return out


def _r_check(r: dict[str, Any]) -> str:
    if r.get("result") == "unknown_medicine":
        return f"{r['note']} {r.get('coverage_note', '')}".strip()
    source, other = r.get("source_name") or MEDICINE_DB, r.get("with_medicine")
    if r.get("relation") == "not_available":
        head = (f"I compared {r['medicine']} with {other} in {source}. I have no medicine list for this person here, "
                "so I checked only these two.")
    else:
        whose = "your" if r.get("relation") == "self" else _whose(r)
        head = f"I checked {r['medicine']} ({' + '.join(r.get('molecules', []))}) against {f'{other} and ' if other else ''}{whose} current medicines in {source}."
    parts = [f"It contains {d['molecule']}, which is already in {d['already_in']}: taking both doubles that molecule." for d in r.get("duplicates_with", [])]
    parts += [f"A {i['severity']} interaction is recorded between {i['between'][0]} and {i['between'][1]} ({i['with_product']}): {i['effect']}." for i in r.get("interactions", [])]
    if not parts:
        parts = ["No interaction or duplicate is recorded there. That is not a safety verdict for this person."]
    if r.get("coverage_note"):
        parts.append(r["coverage_note"])
    return head + " " + " ".join(parts) + " Please confirm with the prescriber or pharmacist before taking it."


def _r_trends(r: dict[str, Any]) -> str:
    more = [f"{o['test']}: {o['value']} on {o['date']}" for o in (r.get("other_results") or [])[:5]]
    rest = f" Other results, as the record shows them: {'; '.join(more)}." if more else ""
    if not r.get("trends"):
        return r.get("note", "No lab results on record.") + rest
    out = []
    for t in r["trends"][:3]:
        pts = " -> ".join(f"{p['value']:g} {t['unit']} on {p['date']} ({p['lab']}" + (f", reported as {p['reported_as']}" if p.get("reported_as") else "") + ")" for p in t["points"])
        line = f"{_whose(r)} {t['analyte']}: {pts}."
        if t.get("direction"):
            line += f" Direction: {t['direction']}."
        if t.get("latest_flag") and t["latest_flag"] != "in_range" and t.get("reference_range"):
            line += f" The latest value is {t['latest_flag']} against the lab range {t['reference_range']}."
        elif t.get("steady_rise"):
            line += " Each value is within range, but it has risen on every report."
        out.append(line)
    return " ".join(out) + " Values from different labs are shown in one unit; your doctor can explain what they mean." + rest


def _r_brief(r: dict[str, Any]) -> str:
    a = r.get("appointment")
    head = f"Visit brief: {a['doctor']} ({a['specialty']}) on {a['time']}." if a else "Visit brief (no upcoming appointment on record)."
    qs = " ".join(f"({n}) {q}" for n, q in enumerate(r.get("questions", [])[:4], 1))
    out = f"{head} Questions worth asking: {qs}" if qs else f"{head} Nothing in the records needs flagging."
    return f"{out} {r['coverage_note']}" if r.get("coverage_note") else out


def _r_members(r: dict[str, Any]) -> str:
    ms = [m for m in r.get("members", []) if m["relation"] != "self"]
    if not ms:
        return "Only your own records are on this account."
    return "Family on your account: " + "; ".join(f"{m['member']} ({m['relation']}), consent {m.get('consent')}" + (f" until {m['consent_expires']}" if m.get("consent") == "active" else "") for m in ms) + "."


HEALTH_RENDER = {
    "get_medication_list": _r_meds, "check_medication_safety": _r_check, "get_lab_trends": _r_trends, "get_visit_brief": _r_brief,
    "list_care_members": _r_members,
    "revoke_care_access": lambda r: f"Access to {r['member']}'s records is revoked from {r['effective']}.",
}
