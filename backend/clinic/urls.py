from django.urls import path

from . import views


urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("patients/", views.patients, name="patients"),
    path("patients/directory/", views.patient_directory, name="patient_directory"),
    path("doctors/", views.doctors, name="doctors"),
    path("appointments/", views.appointments, name="appointments"),
    path("records/", views.records, name="records"),
    path("records/visit-summary/", views.visit_summary, name="visit_summary"),
    path("reports/", views.reports, name="reports"),
    path("portal-login/", views.portal_login, name="portal_login"),
    path("portal-logout/", views.portal_logout, name="portal_logout"),
]
