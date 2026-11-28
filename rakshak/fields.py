"""Field semantics for raw hospital schemas.

Hidden datasets rename columns and keys.  The classifier therefore combines
(a) a multilingual synonym table, (b) token-level semantics, and (c) value
shape inference, rather than trusting exact column names.
"""
from __future__ import annotations

import re
import unicodedata

from .patterns import (
    AADHAAR_RE, ABHA_RE, DATE_DMY_RE, DATE_YMD_RE, EMAIL_RE, PAN_RE,
    PHONE_RE, PIN_RE, is_devanagari,
)

# Semantic kinds used by the sanitiser.
PATIENT_NAME = "PATIENT_NAME"
RELATIVE_NAME = "RELATIVE_NAME"
PHONE = "PHONE"
AADHAAR = "AADHAAR"
AADHAAR_MASKED = "AADHAAR_MASKED"
ABHA = "ABHA"
MRN = "MRN"
PAN = "PAN"
INSURANCE = "INSURANCE"
EMAIL = "EMAIL"
ADDRESS = "ADDRESS"
HOUSE = "HOUSE"
VILLAGE = "VILLAGE"
TEHSIL = "TEHSIL"
DISTRICT = "DISTRICT"
PIN = "PIN"
DOB = "DOB"
AGE = "AGE"
AGE_SEX = "AGE_SEX"
GENDER = "GENDER"
DATE = "DATE"
DOCTOR = "DOCTOR"
HOSPITAL = "HOSPITAL"
WARD = "WARD"
DEPARTMENT = "DEPARTMENT"
DIAGNOSIS = "DIAGNOSIS"
PROCEDURE = "PROCEDURE"
MEDICATION = "MEDICATION"
LAB = "LAB"
AMOUNT = "AMOUNT"
STATUS = "STATUS"
RELATION = "RELATION"
FREE_TEXT = "FREE_TEXT"
METADATA = "METADATA"
PATIENT_REF = "PATIENT_REF"
BASE64 = "BASE64"
KEEP = "KEEP"
UNKNOWN = "UNKNOWN"


def norm_header(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    value = value.replace("_", " ").replace(".", " ").replace("/", " ").replace("-", " ")
    value = re.sub(r"[^\w\u0900-\u097F ]+", " ", value)
    return " ".join(value.split())


_EXACT: dict[str, str] = {}


def _add(kind: str, *names: str) -> None:
    for name in names:
        _EXACT[norm_header(name)] = kind


_add(PATIENT_NAME,
     "patient name", "patient's name", "patientname", "name", "naam", "full name",
     "pt name", "pt. name", "patient", "person name", "beneficiary name",
     "beneficiary", "person", "member", "member name", "insured", "insured name",
     "claimant", "claimant name", "employee", "employee name",
     "name of patient", "मरीज का नाम", "रोगी का नाम", "नाम", "मरीज़",
     "first name", "last name", "firstname", "lastname", "given name",
     "surname", "family name")
_add(RELATIVE_NAME,
     "relative name", "relative", "guardian", "guardian name", "father name",
     "mother name", "spouse", "spouse name", "husband", "husband name", "wife",
     "wife name", "nominee", "nominee name", "next of kin", "care of",
     "pita pati ka naam", "pita ka naam", "pati ka naam", "pita/pati ka naam",
     "पिता का नाम", "पति का नाम", "अभिभावक", "अभिभावक का नाम")
_add(PHONE, "phone", "mobile", "mobile no", "phone no", "contact", "contact no",
     "contact number", "contact#", "mob", "mob no", "cell", "telephone",
     "मोबाइल", "फोन", "मोबाइल नंबर")
_add(AADHAAR, "aadhaar", "aadhar", "adhar", "aadhaar no", "aadhar no",
     "aadhaar number", "national id", "government id", "govt id",
     "आधार", "आधार नंबर")
_add(ABHA, "abha", "abha no", "abha number", "abha address", "abha id",
     "आभा", "आभा नंबर")
_add(MRN, "uhid", "mrn", "patient id", "patientid", "reg no", "reg no.",
     "registration no", "registration number", "hospital id", "ipd no",
     "ipd no.", "opd no", "admission no", "admission number", "patient ref",
     "patient reference", "patient_ref", "uhid no", "mrn no", "health id",
     "reg.", "registration", "hospital record no", "hospital no",
     "hospital number", "record no", "record number", "subject ref",
     "subject_ref", "beneficiary id", "person id")
_add(PAN, "pan", "pan no", "pan number", "payer pan", "pan card", "पैन")
_add(INSURANCE, "insurance", "insurance id", "insurance no", "policy",
     "policy no", "policy number", "pmjay", "pmjay id", "claim no",
     "claim number", "payer id")
_add(EMAIL, "email", "e mail", "email id", "email address", "ईमेल")
_add(ADDRESS, "address", "full address", "residence", "street", "address line",
     "address line 1", "address line 2", "pata", "पता", "निवास", "पूरा पता")
_add(HOUSE, "house", "house no", "house number", "h no", "h.no", "h.no.",
     "makan", "makan no", "flat", "building", "मकान", "मकान नं")
_add(VILLAGE, "village", "village mohalla", "village/mohalla", "gaon", "gram",
     "mohalla", "locality", "city", "town", "area", "गांव", "गाँव", "मोहल्ला",
     "नगर", "शहर")
_add(TEHSIL, "tehsil", "taluka", "tahsil", "tehsil name", "तहसील")
_add(DISTRICT, "district", "distt", "dist", "jila", "zila", "district name",
     "जिला", "जिला नाम")
_add(PIN, "pin", "pin code", "pincode", "postal", "postal code", "zip",
     "zip code", "पिन", "पिन कोड")
_add(DOB, "dob", "date of birth", "birth date", "birthdate", "janm tithi",
     "जन्म तिथि", "जन्म दिनांक")
_add(AGE, "age", "years", "years old", "patient age", "umar", "उम्र", "वय", "आयु")
_add(AGE_SEX, "age sex", "age/sex", "age sex details", "age and sex")
_add(GENDER, "gender", "sex", "ling", "लिंग")
_add(DOCTOR, "doctor", "doctor name", "consultant", "consultant name",
     "ref doctor", "ref. doctor", "ref_doctor", "physician", "treating doctor",
     "author", "performer", "डॉक्टर", "चिकित्सक")
_add(HOSPITAL, "hospital", "hospital name", "facility", "facility name",
     "institution", "अस्पताल")
_add(WARD, "ward", "ward no", "bed", "bed no", "ward bed", "ward/bed")
_add(DEPARTMENT, "department", "dept", "speciality", "specialty", "विभाग")
_add(DIAGNOSIS, "diagnosis", "diagnoses", "icd", "icd code", "condition",
     "clinical impression", "impression", "disease", "provisional diagnosis",
     "final diagnosis", "निदान", "रोग")
_add(PROCEDURE, "procedure", "procedure name", "surgery", "operation",
     "package", "package code")
_add(MEDICATION, "drug", "medicine", "medication", "medicines", "rx",
     "strength", "dose", "dosage", "frequency", "duration", "route",
     "दवा", "दवाई")
_add(LAB, "test", "test name", "lab", "lab test", "investigation",
     "investigations", "result", "value", "unit", "ref range",
     "reference range", "range", "जांच")
_add(AMOUNT, "amount", "amount inr", "bill amount", "total", "charge", "fee")
_add(STATUS, "status", "claim status", "payment status")
_add(RELATION, "relation", "relationship", "relation type", "guardian relation",
     "s/o d/o w/o", "संबंध")
_add(DATE, "date", "visit date", "admission date", "discharge date",
     "collected on", "reported on", "registered on", "registration date",
     "reg date", "timestamp", "created at", "updated at", "generated at",
     "exported at", "date of visit", "date of admission", "date of discharge",
     "दिनांक", "तारीख")
_add(FREE_TEXT, "notes", "note", "complaints", "complaint", "history",
     "remarks", "description", "narrative", "text", "div", "title",
     "clinical notes", "course in hospital", "advice", "summary")
_add(METADATA, "source path", "source_path", "meta source", "meta.source",
     "exported by", "generated by", "raised by", "callback", "uploaded by")
_add(PATIENT_REF, "subject display", "subject", "patient reference")
_add(BASE64, "data", "attachment data", "content", "base64", "blob")
_add(KEEP, "id", "code", "system", "resource type", "resourceType", "type",
     "category", "title", "display", "status", "gender", "sample id",
     "bill no", "trip", "from", "to", "time", "level", "value", "unit",
     "ref range", "reference range", "loinc", "schedule", "form",
     "hospital", "facility", "state", "country", "profile", "identifier",
     "visit id", "visitid", "encounter id", "opd id", "ipd id", "bp",
     "pulse", "temp f", "spo2", "weight kg", "height cm", "bmi")
# Categorical and operational columns that are common in hospital exports but
# are not names, dates or identifiers.
_add(KEEP, "blood type", "room number", "room no", "bed number", "bed no",
     "admission type", "patient type", "financial class", "doctor type",
     "entry time", "post consultation time", "completion time")
_add(AMOUNT, "billing amount", "bill amount", "total amount", "billing",
     "revenue", "lab cost", "consultation revenue", "medication revenue")


def _token_kind(header: str) -> str | None:
    h = norm_header(header)
    tokens = set(h.split())
    if not tokens:
        return None
    # Order matters: more specific first.
    if {"relative", "guardian", "spouse", "husband", "wife", "nominee"} & tokens or "father" in tokens or "mother" in tokens:
        return RELATIVE_NAME
    if {"doctor", "consultant", "physician"} & tokens:
        return DOCTOR
    # "hospital uhid" / "hospital record no" are identifiers, not hospital names.
    if {"uhid", "mrn"} & tokens:
        return MRN
    if "hospital" in tokens and ({"no", "number", "id", "record"} & tokens):
        return MRN
    if {"hospital", "facility", "institution"} & tokens:
        return HOSPITAL
    if {"department", "dept", "speciality", "specialty"} & tokens:
        return DEPARTMENT
    if {"ward", "bed"} & tokens:
        return WARD
    if {"aadhaar", "aadhar", "adhar", "आधार"} & tokens:
        return AADHAAR
    if "abha" in tokens or "आभा" in tokens:
        return ABHA
    if "pan" in tokens:
        return PAN
    if {"phone", "mobile", "mob", "contact", "telephone"} & tokens:
        return PHONE
    if "email" in tokens:
        return EMAIL
    if {"pin", "pincode", "zip", "postal"} & tokens:
        return PIN
    if {"district", "distt", "dist", "jila", "zila"} & tokens:
        return DISTRICT
    if {"tehsil", "taluka", "tahsil"} & tokens:
        return TEHSIL
    if {"village", "gaon", "gram", "mohalla", "locality", "city", "town"} & tokens:
        return VILLAGE
    if {"address", "pata", "street", "residence"} & tokens:
        return ADDRESS
    if {"house", "makan", "flat", "building"} & tokens:
        return HOUSE
    if {"dob", "birth", "birthdate", "janm"} & tokens:
        return DOB
    if {"age", "umar"} & tokens:
        return AGE
    if {"gender", "sex", "ling"} & tokens:
        return GENDER
    if {"diagnosis", "icd", "condition", "disease"} & tokens:
        return DIAGNOSIS
    if {"procedure", "surgery", "operation", "package"} & tokens:
        return PROCEDURE
    if {"drug", "medicine", "medication", "rx", "dose", "dosage", "strength",
        "frequency", "duration"} & tokens:
        return MEDICATION
    if {"test", "lab", "result", "unit", "range", "loinc"} & tokens:
        return LAB
    if {"date", "admission", "discharge", "collected", "reported", "registered",
        "timestamp"} & tokens and not ({"date", "of", "birth"} & tokens):
        return DATE
    if {"name", "naam"} & tokens:
        return PATIENT_NAME
    if {"uhid", "mrn", "ipd", "opd", "reg", "registration", "admission"} & tokens:
        return MRN
    if {"insurance", "policy", "pmjay", "claim"} & tokens:
        return INSURANCE
    if {"notes", "complaint", "complaints", "history", "remarks", "narrative",
        "text", "div", "summary", "advice"} & tokens:
        return FREE_TEXT
    if {"source", "meta", "metadata", "path", "callback", "raised"} & tokens:
        return METADATA
    return None


def classify_header(header: str, values: list[str] | None = None) -> str:
    h = norm_header(header)
    if not h:
        return UNKNOWN
    if h in _EXACT:
        return _EXACT[h]
    kind = _token_kind(h)
    if kind:
        return kind
    if values:
        return classify_values(header, values)
    return UNKNOWN


def classify_values(header: str, values: list[str]) -> str:
    vals = [v.strip() for v in values if v and v.strip()]
    if not vals:
        return UNKNOWN
    sample = vals[: min(20, len(vals))]
    if all(EMAIL_RE.fullmatch(v) for v in sample):
        return EMAIL
    if all(PHONE_RE.fullmatch(v) or re.fullmatch(r"[\d\s+\-()]{10,16}", v) for v in sample):
        if any(len(re.sub(r"\D", "", v)) >= 10 for v in sample):
            return PHONE
    if all(AADHAAR_RE.fullmatch(v) for v in sample):
        return AADHAAR
    if all(ABHA_RE.fullmatch(v) or re.fullmatch(r"\d{14}", re.sub(r"\D", "", v)) for v in sample):
        return ABHA
    if all(PAN_RE.fullmatch(v) for v in sample):
        return PAN
    if all(DATE_DMY_RE.fullmatch(v) or DATE_YMD_RE.fullmatch(v) for v in sample):
        return DATE
    if all(PIN_RE.fullmatch(v) for v in sample) and any(
        x in norm_header(header) for x in ("pin", "zip", "postal")
    ):
        return PIN
    if all(re.fullmatch(r"\d{1,3}", v) for v in sample) and "age" in norm_header(header):
        return AGE
    if any(x in norm_header(header) for x in (
        "name", "naam", "beneficiary", "person", "member", "insured", "claimant"
    )) and all(not re.search(r"\d", v) and 2 <= len(v) <= 60 for v in sample):
        return PATIENT_NAME
    if any(
        x in v.casefold()
        for v in sample
        for x in ("h.no", "house", "makan", "mohalla", "ward ", "near ", "opp.", "village", "vill.")
    ):
        return ADDRESS
    if any(re.search(r"(?i)\b(?:s/o|d/o|w/o|c/o)\b", v) for v in sample):
        return RELATIVE_NAME
    return UNKNOWN


def classify_path(path: str, key: str, value=None) -> str:
    """Classify a JSON/FHIR leaf using the leaf and its ancestors."""
    leaf = norm_header(key)
    full = norm_header(path.replace("/", " "))
    # FHIR / nested special cases, most specific first.
    if "guardian" in full and leaf in {"name", "first", "last"}:
        return RELATIVE_NAME
    if ("facility" in full or "hospital" in full or "organization" in full) and leaf == "name":
        return HOSPITAL
    if "address" in full:
        if leaf in {"line", "street", "text"}:
            return ADDRESS
        if leaf in {"city", "village", "town"}:
            return VILLAGE
        if leaf in {"tehsil", "taluka"}:
            return TEHSIL
        if leaf == "district":
            return DISTRICT
        if leaf in {"postalcode", "pin", "zip"}:
            return PIN
    if "diagnosis" in full or "condition" in full or "procedure" in full:
        if leaf in {"display", "text", "code"}:
            return KEEP
    if "vitals" in full or leaf in {"bp", "pulse", "temp f", "spo2", "weight kg",
                                    "height cm", "bmi"}:
        return KEEP
    if leaf in {"given", "family", "prefix", "suffix"}:
        return PATIENT_NAME
    if leaf == "text" and "name" in full:
        return PATIENT_NAME
    if leaf in {"line", "city", "district", "postalcode", "state", "country"}:
        if leaf in {"line", "city"}:
            return VILLAGE if "address" in full else ADDRESS
        if leaf == "district":
            return DISTRICT
        if leaf == "postalcode":
            return PIN
        return KEEP
    if leaf in {"mobile", "phone", "telecom"}:
        return PHONE
    if leaf in {"email"}:
        return EMAIL
    if leaf in {"birthdate"}:
        return DOB
    if leaf in {"aadhar", "aadhaar", "adhar"} or "aadhar" in full or "aadhaar" in full:
        return AADHAAR
    if "abha" in full:
        return ABHA
    if leaf in {"uhid", "mrn", "patientid", "patient_ref"}:
        return MRN
    if leaf in {"identifier", "value"} and "identifier" in full:
        return PATIENT_REF
    if leaf == "display":
        if "author" in full or "performer" in full:
            return DOCTOR
        if "subject" in full or "patient" in full:
            return PATIENT_NAME
        if any(x in full for x in ("coding", "code", "type", "category")):
            return KEEP
        return FREE_TEXT
    if leaf == "source" and "meta" in full:
        return METADATA
    if leaf in {"source_path", "sourcepath", "raised_by", "callback"}:
        return METADATA
    if leaf in {"notes", "complaint", "complaints", "history", "remarks",
                "narrative", "div", "summary", "advice", "course"}:
        return FREE_TEXT
    if leaf in {"data", "blob", "content"} and any(
        x in full for x in ("attachment", "base64", "scan")
    ):
        return BASE64
    if leaf in {"state", "country", "status", "code", "system", "unit",
                "ref_range", "reference_range", "loinc", "amount", "package",
                "procedure", "test", "result", "value"}:
        return KEEP
    # Generic header semantics.
    kind = classify_header(key, None)
    if kind != UNKNOWN:
        return kind
    if "guardian" in full and leaf in {"name", "first", "last"}:
        return RELATIVE_NAME
    if "name" in full and leaf in {"first", "last", "local", "full"}:
        return PATIENT_NAME
    if any(x in full for x in ("doctor", "consultant", "physician")):
        return DOCTOR
    if "hospital" in full or "facility" in full:
        return HOSPITAL
    return UNKNOWN


def is_generic_keep(kind: str) -> bool:
    return kind in {KEEP, GENDER, DISTRICT, DIAGNOSIS, PROCEDURE, MEDICATION,
                    LAB, AMOUNT, STATUS, RELATION, DOCTOR, HOSPITAL, WARD,
                    DEPARTMENT, AGE, DATE, DOB}
