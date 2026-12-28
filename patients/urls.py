from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import TemplateView

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("patients/", views.view_patients, name="view_patients"),
    path("patients/add/", views.add_patient, name="add_patient"),
    path("patients/<int:pk>/added/", views.addpatient_success, name="addpatient_success"),
    path("patients/<int:pk>/", views.patient_detail, name="patient_detail"),
    path("patients/<int:pk>/edit/", views.edit_patient, name="edit_patient"),
    path("patients/<int:pk>/delete/", views.delete_patient, name="delete_patient"),
    path("patients/<int:pk>/visits/add/", views.add_visit, name="add_visit"),
    path("visits/<int:pk>/edit/", views.edit_visit, name="edit_visit"),
    path("visits/<int:pk>/delete/", views.delete_visit, name="delete_visit"),
    path("documents/<int:pk>/", views.document_file, name="document_file"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # PWA: lets the site be installed like an app on Android / iOS / desktop
    path(
        "manifest.webmanifest",
        TemplateView.as_view(template_name="patients/manifest.webmanifest", content_type="application/manifest+json"),
        name="manifest",
    ),
    path(
        "sw.js",
        TemplateView.as_view(template_name="patients/sw.js", content_type="application/javascript"),
        name="service_worker",
    ),
]
