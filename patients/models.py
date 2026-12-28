import os
import uuid

from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone


class Patient(models.Model):
    GENDER_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
        ("O", "Other"),
    ]

    name = models.CharField(max_length=150)
    age = models.PositiveSmallIntegerField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    date_of_diagnosis = models.DateField(default=timezone.localdate)
    diagnosis = models.TextField(blank=True)
    treatment = models.TextField(blank=True)
    medication = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["name"]), models.Index(fields=["phone"])]

    def __str__(self):
        return f"{self.name} ({self.phone})"

    def get_absolute_url(self):
        return reverse("patient_detail", args=[self.pk])


class Visit(models.Model):
    """A follow-up visit. Holds only what changes between visits."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="visits")
    visit_date = models.DateField(default=timezone.localdate)
    diagnosis = models.TextField(blank=True)
    treatment = models.TextField(blank=True)
    medication = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-visit_date", "-created_at"]

    def __str__(self):
        return f"{self.patient.name} visit {self.visit_date}"


def document_path(instance, filename):
    """Store files as <patient id>/<random>.<ext> so names never clash or leak."""
    ext = os.path.splitext(filename)[1].lower()
    return f"patients/{instance.patient_id}/{uuid.uuid4().hex}{ext}"


class PatientDocument(models.Model):
    DIAGNOSIS = "diagnosis"
    TREATMENT = "treatment"
    MEDICATION = "medication"
    OTHER = "other"
    CATEGORY_CHOICES = [
        (DIAGNOSIS, "Diagnosis"),
        (TREATMENT, "Treatment"),
        (MEDICATION, "Medication"),
        (OTHER, "Other"),
    ]

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="documents")
    # Empty for the original registration documents; set for documents added during a visit.
    visit = models.ForeignKey(Visit, null=True, blank=True, on_delete=models.CASCADE, related_name="documents")
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES)
    file = models.FileField(upload_to=document_path)
    original_name = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "-uploaded_at"]

    def __str__(self):
        return self.original_name

    @property
    def file_type(self):
        """Short type used for the PDF / DOC / IMG badge on the patient page."""
        ext = os.path.splitext(self.original_name)[1].lower().lstrip(".")
        if ext in ("jpg", "jpeg", "png", "gif", "webp"):
            return "image"
        if ext == "pdf":
            return "pdf"
        if ext in ("doc", "docx"):
            return "word"
        if ext in ("xls", "xlsx"):
            return "excel"
        return "file"

    @property
    def file_size(self):
        """Size in bytes, or None if the file is missing on disk (never raises)."""
        try:
            return self.file.size
        except (OSError, ValueError):
            return None


@receiver(post_delete, sender=PatientDocument)
def remove_file_from_disk(sender, instance, **kwargs):
    """Also fires when a patient is deleted and its documents cascade."""
    if instance.file:
        instance.file.storage.delete(instance.file.name)
