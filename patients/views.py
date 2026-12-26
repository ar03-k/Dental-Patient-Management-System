import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    DOCUMENT_GROUPS,
    PatientForm,
    VisitForm,
    group_documents,
    validated_uploads,
)
from .models import Patient, PatientDocument, Visit


@login_required
def home(request):
    return render(request, "patients/home.html")


# --- helpers -------------------------------------------------------------

def _save_documents(patient, files, visit=None):
    for category, f in files:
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

@login_required
def add_patient(request):
    if request.method == "POST":
        form = PatientForm(request.POST)
        files, upload_errors = validated_uploads(request)
        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                patient = form.save()
                _save_documents(patient, files)
            messages.success(request, f"Saved {patient.name}.")
            return redirect(patient)
        for err in upload_errors:
            messages.error(request, err)
    else:
        form = PatientForm()
    return render(
        request,
        "patients/patient_form.html",
        {"form": form, "editing": False, "existing": {}},
    )


@login_required
def patient_list(request):
    q = request.GET.get("q", "").strip()
    patients = Patient.objects.all()
    if q:
        patients = patients.filter(
            Q(name__icontains=q)
            | Q(phone__icontains=q)
            | Q(email__icontains=q)
            | Q(diagnosis__icontains=q)
        )
    return render(request, "patients/patient_list.html", {"patients": patients, "q": q})


@login_required
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    registration_docs = patient.documents.filter(visit__isnull=True)
    visits = list(patient.visits.prefetch_related("documents"))
    for v in visits:
        v.doc_groups = group_documents(v.documents.all(), only_with_files=True)
    return render(
        request,
        "patients/patient_detail.html",
        {
            "patient": patient,
            "doc_groups": group_documents(registration_docs),
            "visits": visits,
        },
    )


@login_required
def edit_patient(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    registration_docs = patient.documents.filter(visit__isnull=True)
    if request.method == "POST":
        form = PatientForm(request.POST, instance=patient)
        files, upload_errors = validated_uploads(request)
        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                form.save()
                _remove_selected(request, registration_docs)
                _save_documents(patient, files)
            messages.success(request, "Changes saved.")
            return redirect(patient)
        for err in upload_errors:
            messages.error(request, err)
    else:
        form = PatientForm(instance=patient)
    return render(
        request,
        "patients/patient_form.html",
        {
            "form": form,
            "editing": True,
            "patient": patient,
            "existing": _existing_by_category(registration_docs),
        },
    )


@login_required
@require_POST
def delete_patient(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    name = patient.name
    patient.delete()
    messages.success(request, f"Deleted {name}.")
    return redirect("patient_list")


# --- visits --------------------------------------------------------------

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
                messages.success(request, "Visit added.")
                return redirect(patient)
    else:
        form = VisitForm()
    return render(
        request,
        "patients/visit_form.html",
        {"form": form, "patient": patient, "editing": False, "existing": {}},
    )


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
            messages.success(request, "Visit updated.")
            return redirect(patient)
    else:
        form = VisitForm(instance=visit)
    return render(
        request,
        "patients/visit_form.html",
        {
            "form": form,
            "patient": patient,
            "visit": visit,
            "editing": True,
            "existing": _existing_by_category(visit_docs),
        },
    )


@login_required
@require_POST
def delete_visit(request, pk):
    visit = get_object_or_404(Visit.objects.select_related("patient"), pk=pk)
    patient = visit.patient
    visit.delete()
    messages.success(request, "Visit deleted.")
    return redirect(patient)


# --- documents -----------------------------------------------------------

@login_required
def document_file(request, pk):
    """Serve a patient document only to a signed-in user."""
    doc = get_object_or_404(PatientDocument, pk=pk)
    try:
        handle = doc.file.open("rb")
    except FileNotFoundError:
        raise Http404("File is missing on the server.")
    content_type = mimetypes.guess_type(doc.original_name)[0] or "application/octet-stream"
    return FileResponse(handle, content_type=content_type, filename=doc.original_name)


@login_required
@require_POST
def delete_document(request, pk):
    doc = get_object_or_404(PatientDocument, pk=pk)
    patient = doc.patient
    doc.delete()
    messages.success(request, "Document removed.")
    return redirect(patient)
