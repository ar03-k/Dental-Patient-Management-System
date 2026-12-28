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

WATERMARK_DIV = '<div class="global-watermark">'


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

    def make_doc(self, patient, name, category="other", visit=None, content=b"x"):
        return PatientDocument.objects.create(
            patient=patient, visit=visit, category=category, original_name=name,
            file=SimpleUploadedFile(name, content),
        )

    # --- access control -------------------------------------------------
    def test_every_patient_page_requires_login(self):
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="x")
        for name, args in [
            ("view_patients", []), ("add_patient", []), ("addpatient_success", [p.pk]),
            ("patient_detail", [p.pk]), ("edit_patient", [p.pk]), ("delete_patient", [p.pk]),
            ("add_visit", [p.pk]), ("edit_visit", [v.pk]), ("delete_visit", [v.pk]),
        ]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn("/login/", r["Location"], name)
        # and nothing was deleted by an anonymous POST
        self.client.post(reverse("delete_patient", args=[p.pk]))
        self.client.post(reverse("delete_visit", args=[v.pk]))
        self.assertTrue(Patient.objects.filter(pk=p.pk).exists())
        self.assertTrue(Visit.objects.filter(pk=v.pk).exists())

    def test_home_is_visible_before_login_but_shows_only_a_login_link(self):
        r = self.client.get(reverse("home"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "PATIENT MANAGEMENT SYSTEM")
        self.assertContains(r, reverse("login"))
        self.assertNotContains(r, "Log out")
        self.assertNotContains(r, "Asha")  # no patient data

    def test_nav_when_logged_in(self):
        self.login()
        r = self.client.get(reverse("home"))
        self.assertContains(r, "Log out")
        self.assertContains(r, reverse("add_patient"))
        self.assertContains(r, reverse("view_patients"))
        self.assertNotContains(r, ">Log in<")

    def test_buttons_on_home_lead_through_login(self):
        r = self.client.get(reverse("add_patient"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("next=/patients/add/", r["Location"])

    def test_documents_not_public(self):
        self.login()
        p = Patient.objects.create(**VALID)
        doc = self.make_doc(p, "xray.pdf", "diagnosis", content=b"%PDF-1.4 test")
        self.client.logout()
        r = self.client.get(reverse("document_file", args=[doc.pk]))
        self.assertEqual(r.status_code, 302)
        self.login()
        r = self.client.get(reverse("document_file", args=[doc.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 test")

    # --- add patient + success page -------------------------------------
    def test_add_patient_with_documents_then_success_page(self):
        self.login()
        data = dict(VALID)
        data["diagnosis_files"] = [
            SimpleUploadedFile("scan1.pdf", b"a"), SimpleUploadedFile("scan2.png", b"b"),
        ]
        data["other_files"] = SimpleUploadedFile("id.jpg", b"c")
        r = self.client.post(reverse("add_patient"), data)
        p = Patient.objects.get()
        self.assertRedirects(r, reverse("addpatient_success", args=[p.pk]))
        self.assertEqual(p.documents.filter(category="diagnosis").count(), 2)
        self.assertEqual(p.documents.filter(category="other").count(), 1)

        page = self.client.get(reverse("addpatient_success", args=[p.pk]))
        self.assertContains(page, "Success!")
        self.assertContains(page, "Patient added successfully!")
        self.assertContains(page, "Return to Home")
        self.assertContains(page, reverse("patient_detail", args=[p.pk]))
        self.assertContains(page, reverse("add_patient"))
        self.assertContains(self.client.get(p.get_absolute_url()), "scan1.pdf")

    def test_same_upload_sent_twice_is_stored_once(self):
        self.login()
        p = Patient.objects.create(**VALID)
        for _ in range(2):
            self.client.post(reverse("edit_patient", args=[p.pk]), {
                **VALID, "diagnosis_files": SimpleUploadedFile("scan.pdf", b"same")})
        self.assertEqual(p.documents.count(), 1)
        # a different file with the same name is still kept
        self.client.post(reverse("edit_patient", args=[p.pk]), {
            **VALID, "diagnosis_files": SimpleUploadedFile("scan.pdf", b"different-size")})
        self.assertEqual(p.documents.count(), 2)

    def test_success_messages_hide_themselves(self):
        self.login()
        p = Patient.objects.create(**VALID)
        page = self.client.get(reverse("addpatient_success", args=[p.pk]))
        self.assertContains(page, "data-autohide")
        self.assertContains(page, "10000")

    def test_rejects_bad_file_type_and_saves_nothing(self):
        self.login()
        data = dict(VALID)
        data["diagnosis_files"] = SimpleUploadedFile("evil.exe", b"MZ")
        r = self.client.post(reverse("add_patient"), data)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "file type not allowed")
        self.assertEqual(Patient.objects.count(), 0)

    def test_validation_errors_are_shown_next_to_the_fields(self):
        self.login()
        bad = {**VALID, "phone": "12", "age": 200, "date_of_diagnosis": "2999-01-01"}
        r = self.client.post(reverse("add_patient"), bad)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Patient.objects.count(), 0)
        form = r.context["form"]
        for f in ("phone", "age", "date_of_diagnosis"):
            self.assertIn(f, form.errors)
        self.assertContains(r, "Enter a valid phone number.")
        self.assertContains(r, "field-error")

    def test_add_form_labels_match_the_original(self):
        self.login()
        r = self.client.get(reverse("add_patient"))
        for label in ("Name:", "Age:", "Gender:", "Phone:", "Email:", "Date of diagnosis:",
                      "Diagnosis:", "Treatment:", "Medication:", "Notes:",
                      "Diagnosis Documents", "Treatment Documents", "Medication Documents", "Other Documents"):
            self.assertContains(r, label)
        self.assertContains(r, 'name="diagnosis_files"')
        self.assertContains(r, "Save Patient")

    # --- search ---------------------------------------------------------
    def test_search(self):
        self.login()
        Patient.objects.create(**VALID)
        Patient.objects.create(**{**VALID, "name": "Rohit Das", "phone": "9000000001", "diagnosis": "Gingivitis"})
        r = self.client.get(reverse("view_patients"), {"q": "rohit"})
        self.assertContains(r, "Rohit Das")
        self.assertNotContains(r, "Asha Verma")
        r = self.client.get(reverse("view_patients"), {"q": "gingivitis"})
        self.assertContains(r, "Rohit Das")
        r = self.client.get(reverse("view_patients"), {"q": "nobody"})
        self.assertContains(r, "No patients found")

    def test_list_links_to_the_confirmation_page_not_straight_to_delete(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.get(reverse("view_patients"))
        self.assertContains(r, f'href="{reverse("delete_patient", args=[p.pk])}"')
        self.assertContains(r, 'data-label="Date of Diagnosis"')

    # --- edit -----------------------------------------------------------
    def test_edit_patient_changes_every_field(self):
        self.login()
        p = Patient.objects.create(**VALID)
        new = {**VALID, "name": "Asha V", "age": 35, "gender": "O", "phone": "9999999999",
               "email": "new@example.com", "date_of_diagnosis": "2026-10-02", "diagnosis": "d2",
               "treatment": "t2", "medication": "m2", "notes": "n2"}
        r = self.client.post(reverse("edit_patient", args=[p.pk]), new)
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        p.refresh_from_db()
        for field, value in new.items():
            self.assertEqual(str(getattr(p, field)), str(value), field)

    def test_edit_page_content(self):
        self.login()
        p = Patient.objects.create(**VALID)
        self.make_doc(p, "first.pdf", "diagnosis")
        r = self.client.get(reverse("edit_patient", args=[p.pk]))
        self.assertContains(r, "Edit Patient")
        self.assertContains(r, "Update Patient")
        self.assertContains(r, "first.pdf")
        self.assertContains(r, 'name="remove_docs"')

    def test_edit_patient_can_remove_and_add_documents(self):
        self.login()
        p = Patient.objects.create(**VALID)
        old = self.make_doc(p, "old.pdf", "diagnosis", content=b"o")
        old_path = Path(old.file.path)
        r = self.client.post(reverse("edit_patient", args=[p.pk]), {
            **VALID, "remove_docs": [str(old.pk)], "treatment_files": SimpleUploadedFile("new.pdf", b"n")})
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        self.assertFalse(old_path.exists())
        self.assertEqual([d.original_name for d in p.documents.all()], ["new.pdf"])

    def test_cannot_remove_documents_of_other_patients(self):
        self.login()
        a = Patient.objects.create(**VALID)
        b = Patient.objects.create(**{**VALID, "name": "Other Person"})
        doc = self.make_doc(b, "b.pdf")
        self.client.post(reverse("edit_patient", args=[a.pk]), {**VALID, "remove_docs": [str(doc.pk)]})
        self.assertTrue(PatientDocument.objects.filter(pk=doc.pk).exists())

    # --- delete patient: confirmation page ------------------------------
    def test_delete_patient_asks_first(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.get(reverse("delete_patient", args=[p.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Are you sure you want to delete")
        self.assertContains(r, "Asha Verma")
        self.assertContains(r, "Confirm")
        self.assertTrue(Patient.objects.filter(pk=p.pk).exists())  # opening the page deletes nothing

    def test_confirming_deletes_patient_visits_and_files(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        d1 = self.make_doc(p, "a.pdf")
        d2 = self.make_doc(p, "v.pdf", visit=v)
        paths = [Path(d1.file.path), Path(d2.file.path)]
        r = self.client.post(reverse("delete_patient", args=[p.pk]))
        self.assertRedirects(r, reverse("view_patients"))
        self.assertFalse(Patient.objects.exists())
        self.assertFalse(Visit.objects.exists())
        self.assertFalse(PatientDocument.objects.exists())
        self.assertTrue(all(not path.exists() for path in paths))

    # --- visits ---------------------------------------------------------
    def test_add_visit_with_text_and_documents(self):
        self.login()
        p = Patient.objects.create(**VALID)
        data = {
            "visit_date": "2026-10-28",
            "medication": "Amoxicillin 500mg for 5 days",
            "notes": "Healing well",
            "medication_files": SimpleUploadedFile("rx.pdf", b"rx"),
            "other_files": [SimpleUploadedFile("photo.jpg", b"p1"), SimpleUploadedFile("photo2.png", b"p2")],
        }
        r = self.client.post(reverse("add_visit", args=[p.pk]), data, follow=True)
        self.assertContains(r, "Visit added successfully!")
        v = p.visits.get()
        self.assertEqual(v.medication, "Amoxicillin 500mg for 5 days")
        self.assertEqual(v.documents.count(), 3)
        page = self.client.get(reverse("patient_detail", args=[p.pk]))
        self.assertContains(page, "Sitting 2")
        self.assertContains(page, "28 Oct 2026")
        self.assertContains(page, "Amoxicillin")
        self.assertContains(page, "rx.pdf")
        p.refresh_from_db()
        self.assertEqual(p.medication, VALID["medication"])  # registration data untouched

    def test_add_visit_page_layout(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.get(reverse("add_visit", args=[p.pk]))
        self.assertContains(r, "Add New Visit for Asha Verma")
        self.assertContains(r, "empty-row")
        self.assertContains(r, 'name="medication_files"')
        self.assertContains(r, "Date:")

    def test_visit_documents_not_mixed_into_registration_documents_on_edit_page(self):
        self.login()
        p = Patient.objects.create(**VALID)
        self.make_doc(p, "first.pdf", "diagnosis")
        self.client.post(reverse("add_visit", args=[p.pk]), {
            "visit_date": "2026-10-28", "diagnosis_files": SimpleUploadedFile("followup.pdf", b"2")})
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
            "visit_date": "2026-10-28", "medication": "x", "other_files": SimpleUploadedFile("a.exe", b"MZ")})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "file type not allowed")
        self.assertEqual(p.visits.count(), 0)

    def test_edit_visit_and_remove_document(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="old")
        doc = self.make_doc(p, "old.pdf", visit=v, content=b"o")
        path = Path(doc.file.path)
        page = self.client.get(reverse("edit_visit", args=[v.pk]))
        self.assertContains(page, "Edit Visit for Asha Verma")
        self.assertContains(page, "old.pdf")
        self.assertContains(page, "Update Visit")
        r = self.client.post(reverse("edit_visit", args=[v.pk]), {
            "visit_date": "2026-10-29", "medication": "new", "remove_docs": [str(doc.pk)]})
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        v.refresh_from_db()
        self.assertEqual(v.medication, "new")
        self.assertFalse(PatientDocument.objects.filter(pk=doc.pk).exists())
        self.assertFalse(path.exists())

    def test_delete_visit_asks_first_then_removes_only_its_files(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        vdoc = self.make_doc(p, "v.pdf", visit=v)
        keep = self.make_doc(p, "k.pdf")
        vpath, kpath = Path(vdoc.file.path), Path(keep.file.path)

        page = self.client.get(reverse("delete_visit", args=[v.pk]))
        self.assertContains(page, "Are you sure you want to delete the visit")
        self.assertTrue(Visit.objects.filter(pk=v.pk).exists())

        r = self.client.post(reverse("delete_visit", args=[v.pk]))
        self.assertRedirects(r, reverse("patient_detail", args=[p.pk]))
        self.assertFalse(Visit.objects.exists())
        self.assertFalse(vpath.exists())
        self.assertTrue(kpath.exists())
        self.assertTrue(PatientDocument.objects.filter(pk=keep.pk).exists())

    # --- patient page ---------------------------------------------------
    def test_detail_page_buttons_and_sections(self):
        self.login()
        p = Patient.objects.create(**VALID)
        r = self.client.get(reverse("patient_detail", args=[p.pk]))
        for text in ("Patient Information", "Basic Information", "Patient Documents",
                     "Back to List", "Edit Patient", "Add Visit", "Delete Patient"):
            self.assertContains(r, text)
        self.assertContains(r, reverse("edit_patient", args=[p.pk]))
        self.assertContains(r, reverse("add_visit", args=[p.pk]))
        self.assertContains(r, reverse("delete_patient", args=[p.pk]))
        self.assertContains(r, "No documents uploaded yet.")

    def test_sittings_are_numbered_from_2_in_date_order(self):
        self.login()
        p = Patient.objects.create(**VALID)
        late = Visit.objects.create(patient=p, visit_date="2026-11-10", medication="LATEMED")
        early = Visit.objects.create(patient=p, visit_date="2026-10-20", medication="EARLYMED")
        self.make_doc(p, "reg.pdf", "diagnosis")
        self.make_doc(p, "early.pdf", "diagnosis", visit=early)
        self.make_doc(p, "late.jpg", "other", visit=late)
        r = self.client.get(reverse("patient_detail", args=[p.pk]))
        body = r.content.decode()
        self.assertLess(body.index("EARLYMED"), body.index("LATEMED"))
        self.assertRegex(body, r"Sitting 2</h3>\s*<p><strong>Date:</strong> 20 Oct 2026")
        self.assertRegex(body, r"Sitting 3</h3>\s*<p><strong>Date:</strong> 10 Nov 2026")
        self.assertRegex(body, r"reg\.pdf\s*</a>\s*<span class=\"document-meta\">[^<]*- Visit 1")
        self.assertRegex(body, r"early\.pdf\s*</a>\s*<span class=\"document-meta\">[^<]*- Visit 2")
        self.assertRegex(body, r"late\.jpg\s*</a>\s*<span class=\"document-meta\">[^<]*- Visit 3")

    def test_documents_are_grouped_by_category_with_type_badges(self):
        self.login()
        p = Patient.objects.create(**VALID)
        self.make_doc(p, "a.pdf", "diagnosis")
        self.make_doc(p, "b.docx", "treatment")
        self.make_doc(p, "c.jpg", "other")
        body = self.client.get(reverse("patient_detail", args=[p.pk])).content.decode()
        for badge, name in (("PDF", "a.pdf"), ("DOC", "b.docx"), ("IMG", "c.jpg")):
            self.assertRegex(body, rf'document-type-badge">\s*{badge}\s*</span>\s*{name}')
        self.assertLess(body.index("<h4>Diagnosis</h4>"), body.index("<h4>Treatment</h4>"))
        self.assertLess(body.index("<h4>Treatment</h4>"), body.index("<h4>Other</h4>"))
        self.assertNotIn("<h4>Medication</h4>", body)  # empty categories are not shown

    def test_detail_page_survives_a_missing_file(self):
        self.login()
        p = Patient.objects.create(**VALID)
        doc = self.make_doc(p, "gone.pdf", "diagnosis")
        Path(doc.file.path).unlink()
        r = self.client.get(reverse("patient_detail", args=[p.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "gone.pdf")

    def test_file_type_helper(self):
        for name, kind in (("a.PDF", "pdf"), ("a.jpg", "image"), ("a.webp", "image"), ("a.docx", "word"),
                           ("a.xlsx", "excel"), ("a.bin", "file")):
            self.assertEqual(PatientDocument(original_name=name).file_type, kind, name)

    # --- look & feel: pages, watermark ----------------------------------
    def test_watermark_on_inner_pages_but_not_home_or_login(self):
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        self.assertNotContains(self.client.get(reverse("login")), WATERMARK_DIV)
        self.login()
        self.assertNotContains(self.client.get(reverse("home")), WATERMARK_DIV)
        for name, args in [("view_patients", []), ("add_patient", []), ("addpatient_success", [p.pk]),
                           ("patient_detail", [p.pk]), ("edit_patient", [p.pk]), ("delete_patient", [p.pk]),
                           ("add_visit", [p.pk]), ("edit_visit", [v.pk]), ("delete_visit", [v.pk])]:
            self.assertContains(self.client.get(reverse(name, args=args)), WATERMARK_DIV, msg_prefix=name)

    def test_login_page(self):
        r = self.client.get(reverse("login"))
        self.assertContains(r, "Staff log in")
        self.assertContains(r, 'name="username"')
        self.assertContains(r, 'name="password"')
        r = self.client.post(reverse("login"), {"username": "doctor", "password": "wrong"})
        self.assertContains(r, "The username or password was not recognized.")
        r = self.client.post(reverse("login"), {"username": "doctor", "password": "s3cret-pass-1"})
        self.assertRedirects(r, reverse("home"))

    def test_every_page_has_the_header_nav_and_theme_colours(self):
        self.login()
        p = Patient.objects.create(**VALID)
        for name, args in [("home", []), ("view_patients", []), ("add_patient", []), ("patient_detail", [p.pk])]:
            body = self.client.get(reverse(name, args=args)).content.decode()
            self.assertIn("Dr. Rath's", body, name)
            self.assertIn("DENTAL CARE", body, name)
            self.assertIn("--brown: #6b4c3a", body, name)
            self.assertIn("--tan: #a98467", body, name)
            self.assertIn("--cream: #fefae0", body, name)

    def test_pages_render_without_raw_template_tags(self):
        self.login()
        p = Patient.objects.create(**VALID)
        v = Visit.objects.create(patient=p, medication="m")
        self.make_doc(p, "a.pdf")
        for name, args in [("home", []), ("login", []), ("add_patient", []), ("view_patients", []),
                           ("addpatient_success", [p.pk]), ("patient_detail", [p.pk]), ("edit_patient", [p.pk]),
                           ("delete_patient", [p.pk]), ("add_visit", [p.pk]), ("edit_visit", [v.pk]),
                           ("delete_visit", [v.pk])]:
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
