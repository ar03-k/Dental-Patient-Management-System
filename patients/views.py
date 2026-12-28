import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from .forms import (
    DOCUMENT_GROUPS,
    PatientForm,
    VisitForm,
    group_documents,
    validated_uploads,
)
from .models import Patient, PatientDocument, Visit


def home(request):
    """Welcome page. It shows no patient data, so it is visible before logging in."""
    return render(request, "patients/home.html")


# --- helpers -------------------------------------------------------------

def _already_saved(patient, visit, category, f):
    """True if an identical file (same name and size) is already stored in this slot.

    Protects against the same upload arriving twice (double-tap on Save, slow
    connection, browser re-sending the form)."""
    for doc in PatientDocument.objects.filter(
        patient=patient, visit=visit, category=category, original_name=f.name[:255]
    ):
        try:
            if doc.file.size == f.size:
                return True
        except (OSError, ValueError):
            continue
    return False


def _save_documents(patient, files, visit=None):
    for category, f in files:
        if _already_saved(patient, visit, category, f):
            continue
        PatientDocument.objects.create(
            patient=patient, visit=visit, category=category, file=f, original_name=f.name[:255]
        )


def _remove_selected(request, documents):
    """Delete the documents whose 'Remove' box was ticked (only from the given queryset)."""
    ids = [int(i) for i in request.POST.getlist("remove_docs") if i.isdigit()]
    if ids:
        for doc in documents.filter(pk__in=ids):
            doc.delete()


def _existing_by_category(documents):
    return {g["items"][0].category: g["items"] for g in group_documents(documents, only_with_files=True)}


# --- patients ------------------------------------------------------------

@never_cache
@login_required
def add_patient(request):
    if request.method == "POST":
        form = PatientForm(request.POST)
        files, upload_errors = validated_uploads(request)
        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                patient = form.save()
                _save_documents(patient, files)
            return redirect("addpatient_success", pk=patient.pk)
        for err in upload_errors:
            messages.error(request, err)
    else:
        form = PatientForm()
    return render(request, "patients/add_patient.html", {"form": form, "existing": {}})


@never_cache
@login_required
def addpatient_success(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, "patients/addpatient_success.html", {"patient": patient})


@never_cache
@login_required
def view_patients(request):
    q = request.GET.get("q", "").strip()
    patients = Patient.objects.all()
    if q:
        patients = patients.filter(
            Q(name__icontains=q)
            | Q(phone__icontains=q)
            | Q(email__icontains=q)
            | Q(diagnosis__icontains=q)
        )
    return render(request, "patients/view_patients.html", {"patients": patients, "q": q})


@never_cache
@login_required
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)

    # Sitting 1 is the registration (shown as "Basic Information"); follow-up visits are
    # numbered from 2 in date order, so the numbers stay right if a visit date is edited.
    visits = list(patient.visits.order_by("visit_date", "created_at", "pk"))
    sitting_of_visit = {}
    for number, visit in enumerate(visits, start=2):
        visit.sitting = number
        sitting_of_visit[visit.pk] = number

    documents = list(patient.documents.order_by("uploaded_at", "pk"))
    for doc in documents:
        doc.sitting = sitting_of_visit.get(doc.visit_id, 1)

    category_names = dict(PatientDocument.CATEGORY_CHOICES)
    document_categories = []
    for _field, category, _label in DOCUMENT_GROUPS:
        items = [d for d in documents if d.category == category]
        if items:
            document_categories.append({"label": category_names[category], "docs": items})

    return render(
        request,
        "patients/patient_detail.html",
        {"patient": patient, "visits": visits, "document_categories": document_categories},
    )


@never_cache
@login_required
def edit_patient(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    # The files attached when the patient was registered. Files added during a visit are
    # managed on that visit's own edit page.
    registration_docs = patient.documents.filter(visit__isnull=True)
    if request.method == "POST":
        form = PatientForm(request.POST, instance=patient)
        files, upload_errors = validated_uploads(request)
        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                form.save()
                _remove_selected(request, registration_docs)
                _save_documents(patient, files)
            messages.success(request, "Patient updated successfully!")
            return redirect(patient)
        for err in upload_errors:
            messages.error(request, err)
    else:
        form = PatientForm(instance=patient)
    return render(
        request,
        "patients/edit_patient.html",
        {"form": form, "patient": patient, "existing": _existing_by_category(registration_docs)},
    )


@never_cache
@login_required
def delete_patient(request, pk):
    """GET asks "are you sure?"; only the Confirm button (POST) deletes."""
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        name = patient.name
        patient.delete()
        messages.success(request, f"Deleted {name}.")
        return redirect("view_patients")
    return render(request, "patients/delete_patient.html", {"patient": patient})


# --- visits --------------------------------------------------------------

@never_cache
@login_required
def add_visit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = VisitForm(request.POST)
        files, upload_errors = validated_uploads(request)
        for err in upload_errors:
            messages.error(request, err)
        if form.is_valid() and not upload_errors:
            if not files and not form.has_text():
                form.add_error(None, "Add at least one detail or one document for this visit.")
            else:
                with transaction.atomic():
                    visit = form.save(commit=False)
                    visit.patient = patient
                    visit.save()
                    _save_documents(patient, files, visit=visit)
                messages.success(request, "Visit added successfully!")
                return redirect(patient)
    else:
        form = VisitForm()
    return render(
        request,
        "patients/add_visit.html",
        {"form": form, "patient": patient, "existing": {}},
    )


@never_cache
@login_required
def edit_visit(request, pk):
    visit = get_object_or_404(Visit.objects.select_related("patient"), pk=pk)
    patient = visit.patient
    visit_docs = visit.documents.all()
    if request.method == "POST":
        form = VisitForm(request.POST, instance=visit)
        files, upload_errors = validated_uploads(request)
        for err in upload_errors:
            messages.error(request, err)
        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                form.save()
                _remove_selected(request, visit_docs)
                _save_documents(patient, files, visit=visit)
            messages.success(request, "Visit updated successfully!")
            return redirect(patient)
    else:
        form = VisitForm(instance=visit)
    return render(
        request,
        "patients/edit_visit.html",
        {"form": form, "patient": patient, "visit": visit, "existing": _existing_by_category(visit_docs)},
    )


@never_cache
@login_required
def delete_visit(request, pk):
    """Same pattern as deleting a patient: GET asks first, POST deletes."""
    visit = get_object_or_404(Visit.objects.select_related("patient"), pk=pk)
    patient = visit.patient
    if request.method == "POST":
        visit.delete()
        messages.success(request, "Visit deleted.")
        return redirect(patient)
    return render(request, "patients/delete_visit.html", {"patient": patient, "visit": visit})


# --- documents -----------------------------------------------------------

@never_cache
@login_required
def document_file(request, pk):
    """Serve a patient document only to a signed-in user."""
    doc = get_object_or_404(PatientDocument, pk=pk)
    try:
        handle = doc.file.open("rb")
    except FileNotFoundError:
        raise Http404("File is missing on the server.")
    content_type = mimetypes.guess_type(doc.original_name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type, filename=doc.original_name)
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, noarchive"
    return response
