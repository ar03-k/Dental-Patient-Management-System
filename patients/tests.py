import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Patient, PatientDocument, Visit

TEMP_MEDIA = tempfile.mkdtemp()

VALID = {
    "name": "Asha Verma",
    "age": 34,
    "gender": "F",
    "phone": "+91 98765 43210",
    "email": "asha@example.com",
    "date_of_diagnosis": "2026-10-01",
    "diagnosis": "Dental caries, tooth 36",
    "treatment": "Composite filling",
    "medication": "Paracetamol 500mg as needed",
    "notes": "Allergic to penicillin",
}


@override_settings(
    MEDIA_ROOT=TEMP_MEDIA,
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class PatientTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.user = get_user_model().objects.create_user("doctor", password="s3cret-pass-1")

    def login(self):
        self.client.login(username="doctor", password="s3cret-pass-1")

    # --- access control -------------------------------------------------
    def test_every_page_requires_login(self):
        p = Patient.objects.create(**{**VALID, "date_of_diagnosis": "2026-10-01"})
        for name, args in [
            ("home", []), ("patient_list", []), ("add_patient", []),
            ("patient_detail", [p.pk]), ("edit_patient", [p.pk]),
        ]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn("/login/", r["Location"], name)

    def test_documents_not_public(self):
        self.login()
        p = Patient.objects.create(**VALID)
        doc = PatientDocument.objects.create(
            patient=p, category="diagnosis", original_name="xray.pdf",
            file=SimpleUploadedFile("xray.pdf", b"%PDF-1.4 test"),
        )
        self.client.logout()
        r = self.client.get(reverse("document_file", args=[doc.pk]))
        self.assertEqual(r.status_code, 302)
        self.login()
        r = self.client.get(reverse("document_file", args=[doc.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 test")

    def test_delete_requires_post(self):
        self.login()
        p = Patient.objects.create(**VALID)
        self.assertEqual(self.client.get(reverse("delete_patient", args=[p.pk])).status_code, 405)
        self.assertTrue(Patient.objects.filter(pk=p.pk).exists())

    # --- create / read --------------------------------------------------
    def test_add_patient_with_documents(self):
        self.login()
        data = dict(VALID)
        data["diagnosis_docs"] = [
            SimpleUploadedFile("scan1.pdf", b"a"), SimpleUploadedFile("scan2.png", b"b"),
        ]
        data["other_docs"] = SimpleUploadedFile("id.jpg", b"c")
        r = self.client.post(reverse("add_patient"), data)
        p = Patient.objects.get()
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        self.assertEqual(p.documents.filter(category="diagnosis").count(), 2)
        self.assertEqual(p.documents.filter(category="other").count(), 1)
        self.assertContains(self.client.get(p.get_absolute_url()), "scan1.pdf")

    def test_rejects_bad_file_type_and_saves_nothing(self):
        self.login()
        data = dict(VALID)
        data["diagnosis_docs"] = SimpleUploadedFile("evil.exe", b"MZ")
        r = self.client.post(reverse("add_patient"), data)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "file type not allowed")
        self.assertEqual(Patient.objects.count(), 0)

    def test_validation_errors(self):
        self.login()
        bad = {**VALID, "phone": "12", "age": 200, "date_of_diagnosis": "2999-01-01"}
        r = self.client.post(reverse("add_patient"), bad)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Patient.objects.count(), 0)
        form = r.context["form"]
        for f in ("phone", "age", "date_of_diagnosis"):
            self.assertIn(f, form.errors)

    # --- search ---------------------------------------------------------
    def test_search(self):
        self.login()
        Patient.objects.create(**VALID)
        Patient.objects.create(**{**VALID, "name": "Rohit Das", "phone": "9000000001", "diagnosis": "Gingivitis"})
        r = self.client.get(reverse("patient_list"), {"q": "rohit"})
        self.assertContains(r, "Rohit Das")
        self.assertNotContains(r, "Asha Verma")
        r = self.client.get(reverse("patient_list"), {"q": "gingivitis"})
        self.assertContains(r, "Rohit Das")
        r = self.client.get(reverse("patient_list"), {"q": "nobody"})
        self.assertContains(r, "No patients found")

    # --- edit / delete --------------------------------------------------
    def test_edit_patient(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.post(reverse("edit_patient", args=[p.pk]), {**VALID, "age": 35})
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        p.refresh_from_db()
        self.assertEqual(p.age, 35)

    def test_delete_patient_removes_files_from_disk(self):
        self.login()
        p = Patient.objects.create(**VALID)
        doc = PatientDocument.objects.create(
            patient=p, category="other", original_name="a.pdf",
            file=SimpleUploadedFile("a.pdf", b"data"),
        )
        path = Path(doc.file.path)
        self.assertTrue(path.exists())
        self.client.post(reverse("delete_patient", args=[p.pk]))
        self.assertFalse(Patient.objects.exists())
        self.assertFalse(PatientDocument.objects.exists())
        self.assertFalse(path.exists())

    # --- visits ---------------------------------------------------------
    def test_visit_pages_require_login(self):
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="x")
        for name, args in [("add_visit", [p.pk]), ("edit_visit", [v.pk])]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn("/login/", r["Location"], name)
        r = self.client.post(reverse("delete_visit", args=[v.pk]))
        self.assertIn("/login/", r["Location"])
        self.assertTrue(Visit.objects.filter(pk=v.pk).exists())

    def test_add_visit_with_text_and_documents(self):
        self.login()
        p = Patient.objects.create(**VALID)
        data = {
            "visit_date": "2026-10-28",
            "medication": "Amoxicillin 500mg for 5 days",
            "notes": "Healing well",
            "medication_docs": SimpleUploadedFile("rx.pdf", b"rx"),
            "other_docs": [SimpleUploadedFile("photo.jpg", b"p1"), SimpleUploadedFile("photo2.png", b"p2")],
        }
        r = self.client.post(reverse("add_visit", args=[p.pk]), data)
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        v = p.visits.get()
        self.assertEqual(v.medication, "Amoxicillin 500mg for 5 days")
        self.assertEqual(v.documents.count(), 3)
        page = self.client.get(reverse("patient_detail", args=[p.pk]))
        self.assertContains(page, "Visit on 28 Oct 2026")
        self.assertContains(page, "Amoxicillin")
        self.assertContains(page, "rx.pdf")
        # patient's registration data is untouched
        p.refresh_from_db()
        self.assertEqual(p.medication, VALID["medication"])

    def test_visit_documents_not_mixed_into_registration_documents(self):
        self.login()
        p = Patient.objects.create(**VALID)
        PatientDocument.objects.create(patient=p, category="diagnosis", original_name="first.pdf",
                                       file=SimpleUploadedFile("first.pdf", b"1"))
        self.client.post(reverse("add_visit", args=[p.pk]), {
            "visit_date": "2026-10-28", "diagnosis_docs": SimpleUploadedFile("followup.pdf", b"2")})
        r = self.client.get(reverse("edit_patient", args=[p.pk]))
        self.assertContains(r, "first.pdf")
        self.assertNotContains(r, "followup.pdf")

    def test_empty_visit_is_rejected(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.post(reverse("add_visit", args=[p.pk]), {"visit_date": "2026-10-28"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "at least one detail")
        self.assertEqual(p.visits.count(), 0)

    def test_visit_bad_file_saves_nothing(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.post(reverse("add_visit", args=[p.pk]), {
            "visit_date": "2026-10-28", "medication": "x", "other_docs": SimpleUploadedFile("a.exe", b"MZ")})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "file type not allowed")
        self.assertEqual(p.visits.count(), 0)

    def test_edit_visit_and_remove_document(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="old")
        doc = PatientDocument.objects.create(patient=p, visit=v, category="other", original_name="old.pdf",
                                             file=SimpleUploadedFile("old.pdf", b"o"))
        path = Path(doc.file.path)
        r = self.client.post(reverse("edit_visit", args=[v.pk]), {
            "visit_date": "2026-10-29", "medication": "new", "remove_docs": [str(doc.pk)]})
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        v.refresh_from_db()
        self.assertEqual(v.medication, "new")
        self.assertFalse(PatientDocument.objects.filter(pk=doc.pk).exists())
        self.assertFalse(path.exists())

    def test_delete_visit_removes_its_files_only(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        vdoc = PatientDocument.objects.create(patient=p, visit=v, category="other", original_name="v.pdf",
                                              file=SimpleUploadedFile("v.pdf", b"v"))
        keep = PatientDocument.objects.create(patient=p, category="other", original_name="k.pdf",
                                              file=SimpleUploadedFile("k.pdf", b"k"))
        vpath, kpath = Path(vdoc.file.path), Path(keep.file.path)
        self.client.post(reverse("delete_visit", args=[v.pk]))
        self.assertFalse(Visit.objects.exists())
        self.assertFalse(vpath.exists())
        self.assertTrue(kpath.exists())
        self.assertTrue(PatientDocument.objects.filter(pk=keep.pk).exists())

    def test_deleting_patient_removes_visits_and_visit_files(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        d = PatientDocument.objects.create(patient=p, visit=v, category="other", original_name="v.pdf",
                                           file=SimpleUploadedFile("v.pdf", b"v"))
        path = Path(d.file.path)
        self.client.post(reverse("delete_patient", args=[p.pk]))
        self.assertFalse(Visit.objects.exists())
        self.assertFalse(path.exists())

    # --- edit patient: documents ----------------------------------------
    def test_edit_patient_can_remove_and_add_documents(self):
        self.login()
        p = Patient.objects.create(**VALID)
        old = PatientDocument.objects.create(patient=p, category="diagnosis", original_name="old.pdf",
                                             file=SimpleUploadedFile("old.pdf", b"o"))
        old_path = Path(old.file.path)
        r = self.client.post(reverse("edit_patient", args=[p.pk]), {
            **VALID, "remove_docs": [str(old.pk)], "treatment_docs": SimpleUploadedFile("new.pdf", b"n")})
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        self.assertFalse(old_path.exists())
        self.assertEqual([d.original_name for d in p.documents.all()], ["new.pdf"])

    def test_cannot_remove_documents_of_other_patients(self):
        self.login()
        a = Patient.objects.create(**VALID)
        b = Patient.objects.create(**{**VALID, "name": "Other Person"})
        doc = PatientDocument.objects.create(patient=b, category="other", original_name="b.pdf",
                                             file=SimpleUploadedFile("b.pdf", b"b"))
        self.client.post(reverse("edit_patient", args=[a.pk]), {**VALID, "remove_docs": [str(doc.pk)]})
        self.assertTrue(PatientDocument.objects.filter(pk=doc.pk).exists())

    # --- pages ----------------------------------------------------------
    def test_detail_page_has_edit_and_add_visit_buttons(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.get(reverse("patient_detail", args=[p.pk]))
        self.assertContains(r, reverse("edit_patient", args=[p.pk]))
        self.assertContains(r, reverse("add_visit", args=[p.pk]))
        self.assertContains(r, "Edit Patient")
        self.assertContains(r, "Add Visit")

    def test_pages_render_without_raw_template_tags(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        for name, args in [("home", []), ("add_patient", []), ("patient_list", []),
                           ("patient_detail", [p.pk]), ("edit_patient", [p.pk]),
                           ("add_visit", [p.pk]), ("edit_visit", [v.pk])]:
            body = self.client.get(reverse(name, args=args)).content.decode()
            self.assertNotIn("{%", body, name)
            self.assertNotIn("{{", body, name)

    # --- PWA ------------------------------------------------------------
    def test_pwa_assets_are_public(self):
        m = self.client.get(reverse("manifest"))
        self.assertEqual(m.status_code, 200)
        self.assertIn("manifest+json", m["Content-Type"])
        s = self.client.get(reverse("service_worker"))
        self.assertEqual(s.status_code, 200)
        self.assertIn("javascript", s["Content-Type"])
