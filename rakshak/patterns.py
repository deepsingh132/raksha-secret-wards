"""Regexes and normalisation helpers for Indian identifiers and clinical text."""
from __future__ import annotations

import re
import unicodedata

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def ascii_digits(value: str) -> str:
    return value.translate(DEVANAGARI_DIGITS)


def only_digits(value: str) -> str:
    return re.sub(r"\D", "", ascii_digits(value))


def normalise_space(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


# ---------------------------------------------------------------------------
# Identifier patterns.  All use digit boundaries so Aadhaar numbers and dates
# cannot be mistaken for phone numbers or PINs.
# ---------------------------------------------------------------------------
PHONE_RE = re.compile(
    r"(?<![\d.])(?:\+\s?91[\s-]?|91[\s-]?|0)?"
    r"([6-9]\d{4}[\s-]?\d{5})(?![\d]|\.\d)"
)
PHONE_COMPACT_RE = re.compile(r"(?<![\d.])(?:\+\s?91)?([6-9]\d{9})(?![\d]|\.\d)")

AADHAAR_RE = re.compile(r"(?<![\d.])(?:\d{4}[\s-]?){2}\d{4}(?![\d]|\.\d)")
AADHAAR_MASKED_RE = re.compile(
    r"(?i)(?:x{4}[\s-]?){2}\d{4}|(?:x{4}[\s-]?){3}\d{2,4}"
)
ABHA_RE = re.compile(r"(?<![\d.])\d{2}[\s-]\d{4}[\s-]\d{4}[\s-]\d{4}(?![\d]|\.\d)")
ABHA_COMPACT_RE = re.compile(r"(?<![\d.])\d{14}(?![\d]|\.\d)")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
MRN_RE = re.compile(
    r"(?i)(?<![A-Z0-9])(?:SNJ|JJH|DHH|UHID|MRN|IPD|OPD|ADM|HOSP|HSP|PAT|PID|HN|MR|CR|IP)"
    r"(?=[\/\-]?\d)[\/\-]?[A-Z0-9][A-Z0-9\/\-]{3,}(?![A-Z0-9])"
)
INSURANCE_RE = re.compile(
    r"(?i)\b(?:PMJAY-[A-Z]{2}-\d+|POL\/[\d\/]+|INS-[A-Z0-9\/-]+)\b"
)
PIN_RE = re.compile(r"(?<![\d.])\d{6}(?![\d]|\.\d)")
DATE_DMY_RE = re.compile(r"(?<![\d])(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})(?![\d])")
DATE_YMD_RE = re.compile(r"(?<![\d])(\d{4})[\/\-.](\d{1,2})[\/\-.](\d{1,2})(?![\d])")
DATE_DMY2_RE = re.compile(r"(?<![\d])(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2})(?![\d])")
DATE_TEXT_DMY_RE = re.compile(
    r"(?i)(?<![\d])(\d{1,2})[\s/-](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[\s/-](\d{4})(?![\d])"
)
DATE_TEXT_MDY_RE = re.compile(
    r"(?i)(?<![\d])(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[\s]+(\d{1,2}),?[\s]+(\d{4})(?![\d])"
)
ISO_DATETIME_RE = re.compile(
    r"(?<![\d])(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?"
    r"(Z|[+-]\d{2}:?\d{2})?"
)

# Clinical context: these must never be treated as phone numbers or names.
DOSE_RE = re.compile(
    r"(?i)\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|g|ml|l|iu|units?|%)\b"
    r"|\b\d-\d-\d\b"
    r"|\b(?:OD|BD|TDS|QID|SOS|HS|PRN|STAT)\b"
)
ICD_RE = re.compile(r"\b[A-TV-Z]\d{2}(?:\.[0-9A-Z]{1,4})?\b")
DOCTOR_RE = re.compile(
    r"(?i)\b(?:Dr|Doctor)\.?[ \t]+[A-Z][A-Za-z.'-]*(?:[ \t]+[A-Z][A-Za-z.'-]*){0,3}"
)
HOSPITAL_RE = re.compile(
    r"(?i)\b[A-Z][A-Za-z&.'-]*(?:[ \t]+[A-Z][A-Za-z&.'-]*){0,5}[ \t]+"
    r"(?:Hospital|Clinic|Medical College|Institute|Centre|Center|Nursing Home)\b"
)
WARD_RE = re.compile(r"(?i)\b(?:Ward|Bed|Department|Dept)\s*[#:]?\s*[A-Za-z0-9()/ -]{1,40}")
EPONYM_RE = re.compile(r"(?i)\b[A-Z][a-z]+(?:'s|s')\s+(?:disease|syndrome|palsy|phenomenon)\b")
URL_RE = re.compile(r"https?://[^\s\"'<>]+|www\.[^\s\"'<>]+")

# Base64 blobs that may hide an attachment.
B64_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/])")

# Devanagari and Latin name tokens.
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z.'-]*|[\u0900-\u097F]+")

HONORIFICS = {
    "shri", "smt", "smt.", "mr", "mr.", "mrs", "mrs.", "ms", "ms.", "master",
    "baby", "dr", "dr.", "doctor", "prof", "prof.", "श्री", "श्रीमती", "कुमारी",
    "डॉ", "डॉ.", "सुश्री",
}
RELATION_WORDS = {
    "s/o", "d/o", "w/o", "c/o", "s.o.", "d.o.", "w.o.", "c.o.", "son of",
    "daughter of", "wife of", "care of", "father", "mother", "spouse",
    "पिता", "माता", "पति", "पत्नी", "पुत्र", "पुत्री", "पिता/पति का नाम",
}
COMPLAINT_WORDS = {
    "fever", "pain", "cough", "cold", "breathlessness", "dyspnoea", "dyspnea",
    "vomiting", "loose", "stools", "diarrhea", "diarrhoea", "injury", "bleeding",
    "weakness", "headache", "abdomen", "abdominal", "chest", "burn", "trauma",
    "swelling", "rash", "infection", "malaise", "giddiness", "dizziness",
    "burning", "micturition", "dysuria", "nausea", "motions", "fatigue",
    "lethargy", "itching", "discharge", "constipation", "bloating", "cramps",
    "बुखार", "दर्द", "खांसी", "उल्टी", "दस्त", "चक्कर", "कमजोरी", "सांस",
    "पेट", "सिर", "जलन", "खुजली", "सूजन", "उलटी", "दस्त", "कब्ज",
}

# Hindi function words and clinical nouns that must never become names even
# when a phonetic key happens to collide with an Indian surname/given name.
HINDI_STOPWORDS = {
    "दिन", "से", "का", "की", "को", "के", "में", "और", "है", "हैं", "था", "थी",
    "थे", "लिए", "बाद", "पहले", "तक", "पर", "यह", "वह", "एक", "दो", "तीन",
    "रोगी", "मरीज", "मरीज़", "आयु", "उम्र", "वर्ष", "साल", "महीना", "नाम",
    "पता", "गांव", "जिला", "तहसील", "पिन", "मोबाइल", "फोन", "ईमेल",
    "बुखार", "दर्द", "खांसी", "उल्टी", "दस्त", "चक्कर", "कमजोरी", "सांस",
    "पेट", "सिर", "जलन", "खुजली", "सूजन", "कब्ज", "इलाज", "दवा", "दवाई",
    "जांच", "रिपोर्ट", "अस्पताल", "डॉक्टर", "नर्स", "वार्ड", "बेड",
    "आज", "कल", "सुबह", "शाम", "रात", "अभी", "फिर", "बहुत", "थोड़ा",
    "नहीं", "हां", "हाँ", "कृपया", "धन्यवाद", "जी", "साहब", "दीदी",
    # Hinglish/Latin transliterations of the same function words.  Names are
    # normalised to Latin, so both scripts must be represented.
    "din", "se", "ka", "ki", "ko", "ke", "mein", "aur", "hai", "hain",
    "tha", "thi", "the", "liye", "baad", "pehle", "tak", "par", "yah",
    "vah", "ek", "do", "teen", "rogi", "mareej", "mareez", "aayu", "umar",
    "varsh", "saal", "naam", "pata", "gaon", "jila", "tehsil", "pin",
    "mobile", "phone", "email", "bukhar", "dard", "khansi", "ulti", "dast",
    "chakkar", "kamzori", "saans", "pet", "sir", "jalan", "khujli", "sujan",
    "kabz", "ilaaj", "dawa", "dawai", "janch", "aspataal", "doctor", "nurse",
    "ward", "bed", "aaj", "kal", "subah", "shaam", "raat", "abhi", "phir",
    "bahut", "thoda", "nahi", "haan", "kripya", "dhanyavaad", "babu",
    "behen", "ben", "chachu", "mama", "papa", "mummy", "nana", "nani",
    "dada", "dadi", "theek", "neend", "khana", "kam", "review", "after",
    "weeks", "days", "week", "month", "months", "year", "years", "wks",
    "o", "dd", "mm", "yyyy", "yy", "sent", "given", "started", "stopped",
    "advised", "referred", "completed", "improved", "discharged", "admitted",
    "shifted", "called", "informed", "counseled", "explained", "examined",
    "treated", "diagnosed", "known", "since", "back", "come", "came", "took",
    "taking", "taken", "continue", "stop", "start", "village",
}
GENERIC_NAME_TOKENS = {
    "devi", "kumar", "kumari", "singh", "kaur", "md", "md.", "mohd", "mohd.",
    "mohammad", "mohammed", "muhammad", "shri", "smt", "ji", "sahab", "saheb",
    "behenji", "didi", "amma", "bhaiya", "bhai", "lal", "bai", "bano", "begum",
}

# Words that appear inside clinical documents and must never become part of a
# linkage key.  Without this guard, "Age" and "दिन से" become common tokens and
# transitively merge unrelated patients.
NON_NAME_TOKENS = {
    "age", "sex", "gender", "yrs", "yr", "year", "years", "male", "female",
    "m", "f", "routine", "report", "reports", "sample", "patient", "patients",
    "name", "attendant", "attender", "informant", "doctor", "hospital", "clinic",
    "ward", "bed", "discharge", "summary", "department", "dept", "medicine",
    "surgery", "test", "tests", "result", "results", "unit", "range",
    "collected", "reported", "date", "admission", "admitted", "mobile", "phone",
    "address", "village", "district", "tehsil", "pin", "uhid", "mrn", "ipd",
    "opd", "dm", "ht", "bp", "rbs", "cbc", "rx", "tab", "cap", "inj", "adv",
    "s/o", "d/o", "w/o", "c/o", "son", "daughter", "wife", "father", "mother",
    "wks", "dd", "mm", "yyyy", "yy", "sent",
    "hour", "hours", "day", "days", "week", "weeks", "month", "months",
    "minute", "minutes", "morning", "evening", "night", "daily", "twice",
    "once", "every", "after", "before", "during",
    "type", "amount", "number", "room", "blood", "billing", "provider",
    "condition", "entry", "completion", "class", "financial", "normal",
    "abnormal", "urgent", "elective", "emergency", "cancer", "diabetes",
    "hypertension", "asthma", "dengue", "malaria", "typhoid", "anaemia",
    "anemia", "pneumonia", "arthritis", "epilepsy", "paracetamol",
    "medication", "insurance", "time",
    "review", "consultant", "referred", "received", "from", "with", "and",
    "the", "of", "for", "to", "in", "on", "at", "by", "as", "is", "was",
    "आयु", "उम्र", "वर्ष", "दिन", "से", "का", "की", "को", "के", "में",
    "और", "है", "था", "थी", "नाम", "पता", "गांव", "जिला", "तहसील",
}
SAFE_MEDICAL_WORDS = {
    "hospital", "clinic", "medical", "college", "institute", "centre", "center",
    "ward", "bed", "department", "dept", "opd", "ipd", "medicine", "surgery",
    "orthopaedics", "orthopedics", "paediatrics", "pediatrics", "gynecology",
    "gynaecology", "cardiology", "neurology", "oncology", "dermatology",
    "patient", "doctor", "consultant", "nurse", "staff", "attendant",
    "disease", "syndrome", "disorder", "infection", "carcinoma", "cancer",
    "diabetes", "hypertension", "asthma", "tuberculosis", "dengue", "malaria",
    "typhoid", "anaemia", "anemia", "pneumonia", "arthritis", "epilepsy",
    "tablet", "capsule", "injection", "syrup", "dose", "mg", "mcg", "ml",
    "blood", "urine", "serum", "haemoglobin", "hemoglobin", "creatinine",
    "glucose", "sugar", "pressure", "pulse", "temperature", "spo2", "rbs",
    "cbc", "esr", "lft", "kft", "ecg", "usg", "mri", "ct", "xray", "x-ray",
}


def is_devanagari(value: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in value)


def has_digit(value: str) -> bool:
    return any(ch.isdigit() for ch in ascii_digits(value))


def clean_digits(value: str) -> str:
    return only_digits(value)
