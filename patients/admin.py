from django.contrib import admin

from .models import Patient, PatientDocument, Visit


class DocumentInline(admin.TabularInline):
    model = PatientDocument
    extra = 0
    fields = ("category", "visit", "original_name", "uploaded_at")
    readonly_fields = ("original_name", "uploaded_at")


class VisitInline(admin.TabularInline):
    model = Visit
    extra = 0
    fields = ("visit_date", "medication", "treatment")
    show_change_link = True


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("name", "age", "gender", "phone", "date_of_diagnosis")
    search_fields = ("name", "phone", "email", "diagnosis")
    list_filter = ("gender", "date_of_diagnosis")
    inlines = [VisitInline, DocumentInline]


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("patient", "visit_date")
    search_fields = ("patient__name", "medication", "treatment")
    date_hierarchy = "visit_date"
