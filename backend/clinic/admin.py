from django.contrib import admin

from .models import Appointment, MedicalRecord, Patient, StaffProfile


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_number", "last_visit_at", "created_at")
    search_fields = ("first_name", "last_name", "phone_number", "national_id")
    list_filter = ("gender",)


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "phone_number")
    search_fields = ("user__username", "user__first_name", "user__last_name")
    list_filter = ("role",)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "doctor", "scheduled_at", "status")
    search_fields = ("patient__first_name", "patient__last_name", "doctor__username")
    list_filter = ("status", "scheduled_at")


@admin.register(MedicalRecord)
class MedicalRecordAdmin(admin.ModelAdmin):
    list_display = ("patient", "diagnosis", "created_at")
    search_fields = ("patient__first_name", "patient__last_name", "diagnosis", "treatment")
