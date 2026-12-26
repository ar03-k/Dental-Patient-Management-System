import os

from django import forms
from django.conf import settings

from .models import Patient, Visit

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".doc", ".docx"}

# (form field name, PatientDocument.category, heading shown on the page)
DOCUMENT_GROUPS = [
    ("diagnosis_docs", "diagnosis", "Diagnosis Documents"),
    ("treatment_docs", "treatment", "Treatment Documents"),
    ("medication_docs", "medication", "Medication Documents"),
    ("other_docs", "other", "Other Documents"),
]


def validate_upload(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise forms.ValidationError(
            f"'{f.name}': file type not allowed. Use PDF, JPG, PNG, WEBP, DOC or DOCX."
        )
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise forms.ValidationError(f"'{f.name}' is larger than {settings.MAX_UPLOAD_MB} MB.")


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = [
            "name", "age", "gender", "phone", "email",
            "date_of_diagnosis", "diagnosis", "treatment", "medication", "notes",
        ]
        labels = {
            "name": "Full name",
            "date_of_diagnosis": "Date of diagnosis",
        }
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "off"}),
            "age": forms.NumberInput(attrs={"min": 0, "max": 120, "inputmode": "numeric"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
            "date_of_diagnosis": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "diagnosis": forms.Textarea(attrs={"rows": 3}),
            "treatment": forms.Textarea(attrs={"rows": 3}),
            "medication": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = [c for c in phone if c.isdigit()]
        if len(digits) < 7:
            raise forms.ValidationError("Enter a valid phone number.")
        return phone

    def clean_age(self):
        age = self.cleaned_data["age"]
        if age > 120:
            raise forms.ValidationError("Enter a realistic age.")
        return age

    def clean_date_of_diagnosis(self):
        from django.utils import timezone

        d = self.cleaned_data["date_of_diagnosis"]
        if d > timezone.localdate():
            raise forms.ValidationError("Date of diagnosis cannot be in the future.")
        return d


class VisitForm(forms.ModelForm):
    class Meta:
        model = Visit
        fields = ["visit_date", "diagnosis", "treatment", "medication", "notes"]
        labels = {"visit_date": "Visit date"}
        widgets = {
            "visit_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "diagnosis": forms.Textarea(attrs={"rows": 3}),
            "treatment": forms.Textarea(attrs={"rows": 3}),
            "medication": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    TEXT_FIELDS = ("diagnosis", "treatment", "medication", "notes")

    def has_text(self):
        return any(self.cleaned_data.get(f, "").strip() for f in self.TEXT_FIELDS)


def group_documents(documents, only_with_files=False):
    """Group documents by category, in the same order as the upload boxes."""
    groups = {category: {"label": label, "items": []} for _f, category, label in DOCUMENT_GROUPS}
    for d in documents:
        groups[d.category]["items"].append(d)
    result = list(groups.values())
    return [g for g in result if g["items"]] if only_with_files else result


def validated_uploads(request):
    """Collect and validate uploaded files, grouped by category.

    Returns (list of (category, file), list of error strings).
    """
    files, errors = [], []
    for field, category, _label in DOCUMENT_GROUPS:
        for f in request.FILES.getlist(field):
            try:
                validate_upload(f)
            except forms.ValidationError as exc:
                errors.extend(exc.messages)
            else:
                files.append((category, f))
    return files, errors
