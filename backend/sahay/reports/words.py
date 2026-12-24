"""The fixed words of a report in each language. Facts from a record are shown as they were recorded."""

from __future__ import annotations

from datetime import date
from typing import Literal

Language = Literal["en", "hi"]
Reader = Literal["patient", "doctor"]
LANGUAGES: dict[str, str] = {"en": "English", "hi": "हिन्दी"}
READERS: dict[str, str] = {"patient": "Patient or family", "doctor": "Doctor or care team"}

_MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "hi": ("जन.", "फ़र.", "मार्च", "अप्रैल", "मई", "जून", "जुला.", "अग.", "सित.", "अक्टू.", "नव.", "दिस."),
}

WORDS: dict[str, dict[str, str]] = {
    "en": {
        "visit_summary": "Visit summary", "family_visit": "Family visit summary",
        "lab_trends": "Lab trend report", "claim_summary": "Claim summary",
        "appointment": "Next appointment", "medicines": "Current medicines", "interactions": "Interactions on record",
        "labs": "Lab values to discuss", "results": "Results over time", "vaccines": "Child vaccines",
        "questions": "Questions to ask", "claims": "Claim status", "documents": "Missing documents", "next_steps": "Next step",
        "none_appointment": "No appointment is on record.", "none_medicines": "No current medicine is on record.",
        "none_interactions": "No interaction is recorded here. This does not mean that the medicines are safe together.",
        "none_labs": "No recorded value is out of range or rising on every report.",
        "none_results": "No lab result is on record.", "none_vaccines": "No vaccine is due on this record.",
        "none_questions": "Nothing in these records is flagged.", "none_claims": "No claim is on record.",
        "none_documents": "No missing document is recorded.", "none_next_steps": "No claim is on record.",
        "off": "This section needs an agent that is switched off.",
        "unavailable": "This record could not be read. This does not mean that it is empty.",
        "partial": "Some of these records could not be read, so this list is not complete.",
        "check_status": "Not in the current list. Ask the hospital if this medicine is still in use.",
        "more_results": "The record holds more results than this report shows.",
        "coverage": "Interaction coverage is unknown for some of these medicines. Ask a pharmacist or doctor.",
        "no_interactions_section": "This report does not list interactions between medicines.",
        "safety": "This report shows what is on record. It is not a diagnosis or medical advice. Do not start, stop or change "
                  "a medicine without the person who prescribed it. In an emergency, call 112.",
        "range": "Range", "high": "Above range", "low": "Below range", "in_range": "In range", "no_range": "No range on record", "rising": "Rising on every report",
        "since": "Since", "prescriber": "Prescribed by", "contains": "Contains", "source": "Source", "change": "Change",
        "major": "Major", "moderate": "Moderate", "minor": "Minor", "unrated": "Severity not given", "same_molecule": "Same medicine in two products",
        "overdue": "Overdue", "due": "Due", "given": "Doses given", "updated": "Updated", "claimed": "Claimed", "approved": "Approved",
        "video": "Video", "in_clinic": "In clinic", "reported_as": "Reported as",
        "documents_pending": "Waiting for documents", "under_review": "Under review", "approved_status": "Approved",
        "partially_approved": "Partly approved", "rejected": "Not approved", "settled": "Paid",
        "step_documents_pending": "Send the missing documents.", "step_under_review": "Wait for the insurer's decision.",
        "step_partially_approved": "Ask the insurer why a part was not approved.",
        "step_rejected": "Ask the insurer for the reason and how to appeal.",
        "step_approved": "Nothing to send. Wait for the payment.", "step_settled": "Nothing to do.",
        "step_other": "Ask the insurer for the next step.",
        "q_duplicate": "{molecule} is in both {products}. Should both continue?",
        "q_interaction": "An interaction between {products} is on record ({severity}). Is this combination intended?",
        "q_high": "{analyte} is above the range ({value}). What should we watch?",
        "q_low": "{analyte} is below the range ({value}). What should we watch?",
        "q_rising": "{analyte} has risen on every report ({value}). What should we watch?",
        "status": "Status", "col_when": "Date and time", "col_doctor": "Doctor", "col_specialty": "Specialty", "col_mode": "Type or place",
        "col_medicine": "Medicine", "col_medicines": "Medicines", "col_how": "How to take it", "col_recorded": "What is recorded",
        "col_test": "Test", "col_result": "Result", "col_unit": "Unit", "col_range": "Reference range", "col_date": "Sample date",
        "col_lab": "Laboratory", "col_child": "Child", "col_vaccine": "Vaccine", "col_due": "Due date", "col_claim": "Claim no.",
        "col_hospital": "Hospital", "col_document": "Document", "not_recorded": "Not recorded", "not_known": "Not known",
        "no_source": "No data source for this section can be connected yet, so nothing was read.",
        "basis_visit_summary": "A summary for a visit, made from the records. It is not a discharge summary or a prescription.",
        "basis_family_visit": "A summary for a family visit, made from the records. It is not a prescription or a vaccination certificate.",
        "basis_lab_trends": "A summary of results over time. It does not replace the signed report of each laboratory.",
        "basis_claim_summary": "A summary of claims on record. The insurer's own letter gives the decision and the amount.",
    },
    "hi": {
        "visit_summary": "विज़िट सारांश", "family_visit": "परिवार विज़िट सारांश",
        "lab_trends": "लैब रुझान रिपोर्ट", "claim_summary": "क्लेम सारांश",
        "appointment": "अगली अपॉइंटमेंट", "medicines": "मौजूदा दवाएँ", "interactions": "दर्ज दवा-परस्पर प्रभाव",
        "labs": "चर्चा के लिए लैब मान", "results": "समय के साथ परिणाम", "vaccines": "बच्चे के टीके",
        "questions": "पूछने योग्य सवाल", "claims": "क्लेम की स्थिति", "documents": "बाकी दस्तावेज़", "next_steps": "अगला कदम",
        "none_appointment": "कोई अपॉइंटमेंट दर्ज नहीं है।", "none_medicines": "कोई मौजूदा दवा दर्ज नहीं है।",
        "none_interactions": "यहाँ कोई परस्पर प्रभाव दर्ज नहीं है। इसका मतलब यह नहीं कि दवाएँ साथ में सुरक्षित हैं।",
        "none_labs": "कोई दर्ज मान सीमा से बाहर या हर रिपोर्ट में बढ़ता हुआ नहीं है।",
        "none_results": "कोई लैब परिणाम दर्ज नहीं है।", "none_vaccines": "इस रिकॉर्ड में कोई टीका बाकी नहीं है।",
        "none_questions": "इन रिकॉर्ड में कुछ चिह्नित नहीं है।", "none_claims": "कोई क्लेम दर्ज नहीं है।",
        "none_documents": "कोई बाकी दस्तावेज़ दर्ज नहीं है।", "none_next_steps": "कोई क्लेम दर्ज नहीं है।",
        "off": "इस भाग के लिए ज़रूरी एजेंट बंद है।",
        "unavailable": "यह रिकॉर्ड पढ़ा नहीं जा सका। इसका मतलब यह नहीं कि वह खाली है।",
        "partial": "इनमें से कुछ रिकॉर्ड पढ़े नहीं जा सके, इसलिए यह सूची पूरी नहीं है।",
        "check_status": "यह मौजूदा सूची में नहीं है। अस्पताल से पूछें कि यह दवा अभी चल रही है या नहीं।",
        "more_results": "रिकॉर्ड में इस रिपोर्ट से अधिक परिणाम हैं।",
        "coverage": "इनमें से कुछ दवाओं के परस्पर प्रभाव की जानकारी नहीं है। फ़ार्मासिस्ट या डॉक्टर से पूछें।",
        "no_interactions_section": "इस रिपोर्ट में दवाओं के परस्पर प्रभाव नहीं दिखाए गए हैं।",
        "safety": "यह रिपोर्ट दर्ज जानकारी दिखाती है। यह निदान या चिकित्सा सलाह नहीं है। दवा लिखने वाले डॉक्टर से पूछे बिना "
                  "कोई दवा शुरू, बंद या बदलें नहीं। आपात स्थिति में 112 पर कॉल करें।",
        "range": "सीमा", "high": "सीमा से ऊपर", "low": "सीमा से नीचे", "in_range": "सीमा में", "no_range": "सीमा दर्ज नहीं", "rising": "हर रिपोर्ट में बढ़ता हुआ",
        "since": "कब से", "prescriber": "डॉक्टर", "contains": "घटक", "source": "स्रोत", "change": "बदलाव",
        "major": "गंभीर", "moderate": "मध्यम", "minor": "हल्का", "unrated": "गंभीरता दर्ज नहीं", "same_molecule": "दो उत्पादों में एक ही दवा",
        "overdue": "समय निकल गया", "due": "लगना बाकी", "given": "दी गई खुराकें", "updated": "अपडेट", "claimed": "दावा", "approved": "स्वीकृत",
        "video": "वीडियो", "in_clinic": "क्लिनिक में", "reported_as": "रिपोर्ट में",
        "documents_pending": "दस्तावेज़ों का इंतज़ार", "under_review": "समीक्षा जारी", "approved_status": "स्वीकृत",
        "partially_approved": "आंशिक रूप से स्वीकृत", "rejected": "अस्वीकृत", "settled": "भुगतान हो गया",
        "step_documents_pending": "बाकी दस्तावेज़ भेजें।", "step_under_review": "बीमा कंपनी के निर्णय का इंतज़ार करें।",
        "step_partially_approved": "बीमा कंपनी से पूछें कि एक हिस्सा स्वीकृत क्यों नहीं हुआ।",
        "step_rejected": "बीमा कंपनी से कारण और अपील का तरीका पूछें।",
        "step_approved": "कुछ भेजना बाकी नहीं। भुगतान का इंतज़ार करें।", "step_settled": "कुछ करना बाकी नहीं।",
        "step_other": "बीमा कंपनी से अगला कदम पूछें।",
        "q_duplicate": "{molecule} दोनों में है: {products}. क्या दोनों जारी रहें?",
        "q_interaction": "{products} के बीच परस्पर प्रभाव दर्ज है ({severity}). क्या यह संयोजन जानबूझकर है?",
        "q_high": "{analyte} सीमा से ऊपर है ({value}). हमें किस पर ध्यान देना चाहिए?",
        "q_low": "{analyte} सीमा से नीचे है ({value}). हमें किस पर ध्यान देना चाहिए?",
        "q_rising": "{analyte} हर रिपोर्ट में बढ़ा है ({value}). हमें किस पर ध्यान देना चाहिए?",
        "status": "स्थिति", "col_when": "तारीख और समय", "col_doctor": "डॉक्टर", "col_specialty": "विशेषज्ञता",
        "col_mode": "प्रकार या स्थान", "col_medicine": "दवा", "col_medicines": "दवाएँ", "col_how": "कैसे लें",
        "col_recorded": "क्या दर्ज है", "col_test": "जाँच", "col_result": "परिणाम", "col_unit": "इकाई", "col_range": "संदर्भ सीमा",
        "col_date": "नमूने की तारीख", "col_lab": "प्रयोगशाला", "col_child": "बच्चा", "col_vaccine": "टीका", "col_due": "नियत तारीख",
        "col_claim": "क्लेम नं.", "col_hospital": "अस्पताल", "col_document": "दस्तावेज़", "not_recorded": "दर्ज नहीं",
        "not_known": "पता नहीं", "no_source": "इस भाग के लिए अभी कोई डेटा स्रोत जोड़ा नहीं जा सकता, इसलिए कुछ पढ़ा नहीं गया।",
        "basis_visit_summary": "विज़िट के लिए रिकॉर्ड से बना सारांश। यह डिस्चार्ज सारांश या पर्चा नहीं है।",
        "basis_family_visit": "परिवार की विज़िट के लिए रिकॉर्ड से बना सारांश। यह पर्चा या टीकाकरण प्रमाणपत्र नहीं है।",
        "basis_lab_trends": "समय के साथ परिणामों का सारांश। यह हर प्रयोगशाला की हस्ताक्षरित रिपोर्ट की जगह नहीं लेता।",
        "basis_claim_summary": "दर्ज क्लेम का सारांश। निर्णय और राशि बीमा कंपनी के अपने पत्र में होती है।",
    },
}


def day(value: object, language: str) -> str:
    """'2026-12-04 10:00' becomes '4 Dec 2026, 10:00'. A value that is not a date is shown as it is."""
    text = str(value or "")
    try:
        d = date.fromisoformat(text[:10])
    except ValueError:
        return text
    clock = f", {text[11:16]}" if len(text) >= 16 else ""
    return f"{d.day} {_MONTHS[language][d.month - 1]} {d.year}{clock}"
