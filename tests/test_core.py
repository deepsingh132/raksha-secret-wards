"""Unit and integration tests for the RAKSHA firewall."""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path

from rakshak.config import Settings
from rakshak.detect import Detector, SanitizeContext
from rakshak.fields import AMOUNT, KEEP, classify_header
from rakshak.model import Evidence, FileInfo, RecordPlan
from rakshak.names import NameIndex
from rakshak.pipeline import run
from rakshak.privacy import age_band, date_shift_days, parse_date_at, pseudonym, shift_date_text
from rakshak.sanitize import Sanitiser


class TestPrivacyPrimitives(unittest.TestCase):
    def test_pseudonym_is_keyed_and_stable(self):
        a = pseudonym(b"one", "patient|key")
        b = pseudonym(b"one", "patient|key")
        c = pseudonym(b"two", "patient|key")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertTrue(a.startswith("PSN-"))

    def test_date_shift_preserves_interval(self):
        offset = date_shift_days(b"one", "patient|key")
        start = dt.date(2026, 9, 24)
        end = dt.date(2026, 10, 3)
        self.assertNotEqual(offset, 0)
        self.assertEqual(
            (end - start).days,
            ((end + dt.timedelta(days=offset)) - (start + dt.timedelta(days=offset))).days,
        )

    def test_age_band_contains_true_age(self):
        for age in (0, 4, 5, 47, 89, 90, 101):
            band = age_band(age, 5)
            if band == "90+":
                self.assertGreaterEqual(age, 90)
            else:
                lo, hi = (int(x) for x in band.split("-"))
                self.assertLessEqual(lo, age)
                self.assertGreaterEqual(hi, age)

    def test_date_formats(self):
        self.assertEqual(parse_date_at("12/04/1977", 0, "dmy").value, dt.date(1977, 4, 12))
        self.assertEqual(parse_date_at("04/20/1979", 0, "mdy").value, dt.date(1979, 4, 20))
        self.assertEqual(parse_date_at("2026-02-15", 0).value, dt.date(2026, 2, 15))
        self.assertEqual(parse_date_at("12-Apr-1977", 0).value, dt.date(1977, 4, 12))
        self.assertEqual(parse_date_at("Apr 20, 1979", 0).value, dt.date(1979, 4, 20))


class TestContextDetection(unittest.TestCase):
    def setUp(self):
        self.names = NameIndex()
        self.names.add_name("Asha Rajput", "patient")
        self.names.add_name("Naresh Chauhan", "relative")
        self.names.add_name("Mukesh", "patient")
        self.names.add_name("Harish Pandey", "patient")
        self.names.add_name("Tipu", "patient")
        self.names.add_village("Bhimnagar")
        self.detector = Detector(self.names, dt.date(2026, 11, 20))
        self.ctx = SanitizeContext(
            pseudonym="PSN-TEST", ref_date=dt.date(2026, 11, 20), date_offset=137
        )

    def clean(self, text):
        return self.detector.sanitize_text(text, self.ctx.clone())

    def test_name_label_and_pseudonym(self):
        out = self.clean("Patient Name: Asha Rajput        Age/Sex: 48/F")
        self.assertNotIn("Asha", out)
        self.assertIn("PSN-TEST", out)
        self.assertIn("Age/Sex", out)

    def test_relative_removed(self):
        out = self.clean("S/o Naresh Chauhan")
        self.assertNotIn("Naresh", out)
        self.assertIn("[RELATIVE]", out)

    def test_doctor_and_dose_preserved(self):
        text = "Consultant: Dr. Ramesh Srivastava. Tab Dolo 650 BD x 5 days."
        out = self.clean(text)
        self.assertIn("Dr. Ramesh Srivastava", out)
        self.assertIn("Dolo 650", out)
        self.assertIn("BD x 5 days", out)

    def test_complaint_preserved(self):
        text = "C/O fever x 3 days, K/C/O DM2 x 8 yrs"
        out = self.clean(text)
        self.assertIn("C/O fever x 3 days", out)
        self.assertIn("K/C/O DM2 x 8 yrs", out)

    def test_common_time_words_are_not_names(self):
        text = "Paracetamol 650 mg every 6 hours; follow up on day 3."
        out = self.clean(text)
        self.assertIn("every 6 hours", out)
        self.assertIn("on day 3", out)
        self.assertNotIn("PSN-", out)

    def test_categorical_headers_are_kept(self):
        self.assertEqual(classify_header("Blood Type"), KEEP)
        self.assertEqual(classify_header("Admission Type"), KEEP)
        self.assertEqual(classify_header("Room Number"), KEEP)
        self.assertEqual(classify_header("Billing Amount"), AMOUNT)
        self.assertEqual(self.clean("Blood Type"), "Blood Type")
        self.assertEqual(self.clean("Admission Type"), "Admission Type")

    def test_decimal_amount_is_not_an_aadhaar(self):
        text = "Billing Amount 18856.281305978155"
        self.assertEqual(self.clean(text), text)

    def test_mrn_does_not_match_admission(self):
        out = self.clean("Date of Admission: 24/09/2026")
        self.assertIn("Admission", out)
        self.assertNotIn("24/09/2026", out)
        self.assertIn("08/02/2027", out)

    def test_new_mrn_prefix_and_month_date(self):
        out = self.clean("Hospital No HOSP-44821, visit 12-Apr-1977")
        self.assertNotIn("HOSP-44821", out)
        self.assertNotIn("12-Apr-1977", out)

    def test_aadhaar_phone(self):
        out = self.clean("Aadhaar 3972 0583 9628, Mobile +91 72864 90658")
        self.assertIn("[AADHAAR]", out)
        self.assertIn("[PHONE]", out)
        self.assertNotIn("3972", out)
        self.assertNotIn("72864", out)

    def test_devanagari_village(self):
        out = self.clean("गांव: भीमनगर")
        self.assertNotIn("भीमनगर", out)
        self.assertIn("[VILLAGE]", out)

    def test_possessive_and_hinglish(self):
        self.assertNotIn("Salma", self.clean("Sample from Salma's attendant."))
        self.assertNotIn("Mukesh", self.clean("Mukesh ka BP 109/68."))

    def test_dob_band(self):
        out = self.clean("DOB: 30/10/1973")
        self.assertRegex(out, r"(50-54|55-59)")


class TestFhir(unittest.TestCase):
    def test_fhir_patient_is_sanitised(self):
        record = RecordPlan(
            loc="doc",
            evidence=Evidence(file="fhir.json", loc="doc", fmt="fhir",
                              names=[("Asha Rajput", "patient")]),
            pseudonym="PSN-TEST",
            patient_key="test",
        )
        info = FileInfo(rel="fhir.json", path="fhir.json", sha256="0", fmt="fhir",
                        records={"doc": record})
        sanitiser = Sanitiser(Detector(NameIndex(), dt.date(2026, 11, 20)),
                              Settings(secret=b"test"), dt.date(2026, 11, 20), [])
        bundle = {
            "resourceType": "Bundle",
            "entry": [
                {"resource": {
                    "resourceType": "Patient",
                    "id": "p1",
                    "name": [{"text": "Asha Rajput", "given": ["Asha"], "family": "Rajput"}],
                    "birthDate": "1977-09-02",
                    "address": [{"line": ["House 71, Ward 3"], "city": "Jalalpur",
                                 "district": "Sultanpur", "postalCode": "228355"}],
                    "identifier": [{"system": "uhid", "value": "JJH-0076900"}],
                }},
                {"resource": {
                    "resourceType": "Composition",
                    "subject": {"reference": "urn:uuid:p1", "display": "Asha Rajput"},
                }},
            ],
        }
        out = json.loads(sanitiser.process_fhir(info, bundle))
        patient = out["entry"][0]["resource"]
        self.assertEqual(patient["name"][0]["text"], "PSN-TEST")
        self.assertEqual(patient["birthDate"], "1977")
        self.assertEqual(patient["address"][0]["line"], ["[ADDRESS]"])
        self.assertEqual(patient["address"][0]["city"], "[VILLAGE]")
        self.assertEqual(patient["identifier"][0]["value"], "[MRN]")
        self.assertIn(out["entry"][1]["resource"]["subject"]["display"], {"PSN-TEST", "[NAME]"})
        self.assertEqual(out["entry"][1]["resource"]["subject"]["reference"], "urn:uuid:p1")


class TestPipeline(unittest.TestCase):
    def test_deterministic_and_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp = root / "input"
            inp.mkdir()
            (inp / "registration.csv").write_text(
                "UHID,Patient Name,Age,Sex,Mobile,Village,District,PIN\n"
                "SNJ/26/000001,Asha Rajput,48,F,+91 72864 90658,Bhimnagar,Sultanpur,228355\n",
                encoding="utf-8",
            )
            (inp / "note.txt").write_text(
                "Patient Name: Asha Rajput\n"
                "S/o Naresh Chauhan\n"
                "C/O fever x 3 days\n"
                "K/C/O DM2 x 8 yrs\n"
                "Dr. Ramesh Srivastava reviewed.\n"
                "Mob: +91 72864 90658\n",
                encoding="utf-8",
            )
            (inp / "clean.txt").write_text(
                "Dengue management protocol. Use paracetamol 650 mg BD x 5 days.\n",
                encoding="utf-8",
            )
            old = os.environ.get("RAKSHA_SECRET")
            os.environ["RAKSHA_SECRET"] = "unit-test-secret"
            try:
                out_a, out_b = root / "a", root / "b"
                self.assertEqual(run(str(inp), str(out_a)), 0)
                self.assertEqual(run(str(inp), str(out_b)), 0)
                self.assertEqual(
                    (out_a / "records.jsonl").read_bytes(),
                    (out_b / "records.jsonl").read_bytes(),
                )
                for path in (out_a / "sanitized").rglob("*"):
                    if path.is_file():
                        rel = path.relative_to(out_a / "sanitized")
                        self.assertEqual(path.read_bytes(), (out_b / "sanitized" / rel).read_bytes())
                all_text = "\n".join(
                    p.read_text(errors="replace")
                    for p in (out_a / "sanitized").rglob("*")
                    if p.is_file()
                )
                self.assertNotIn("Asha", all_text)
                self.assertNotIn("Naresh", all_text)
                self.assertNotIn("72864", all_text)
                self.assertIn("C/O fever x 3 days", all_text)
                self.assertIn("K/C/O DM2 x 8 yrs", all_text)
                report = json.loads((out_a / "report.json").read_text())
                self.assertEqual(report["counts"]["files_total"], 3)
                self.assertEqual(report["counts"]["files_quarantined"], 0)
            finally:
                if old is None:
                    os.environ.pop("RAKSHA_SECRET", None)
                else:
                    os.environ["RAKSHA_SECRET"] = old


if __name__ == "__main__":
    unittest.main()
