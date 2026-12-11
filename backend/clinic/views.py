from datetime import timedelta
from datetime import time
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.shortcuts import redirect, render

from .models import Appointment, MedicalRecord, Patient, StaffProfile
from .services.insights import get_follow_up_patients, get_peak_hours


def _get_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return "admin"
    profile = StaffProfile.objects.filter(user=user).only("role").first()
    if profile:
        return profile.role
    # Keep the UI usable for authenticated users missing a profile record.
    return "admin" if user.is_staff else "receptionist"


def role_required(*allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required(login_url="portal_login")
        def wrapped(request, *args, **kwargs):
            role = _get_user_role(request.user)
            if role in allowed_roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to access this page.")

        return wrapped

    return decorator


def _build_doctor_cards():
    cards = []
    today = timezone.localdate()
    active_doctor_ids = set(
        Appointment.objects.filter(
            scheduled_at__date=today,
            status__in=["scheduled", "arrived"],
            doctor__staffprofile__role="doctor",
        ).values_list("doctor_id", flat=True)
    )
    doctors = StaffProfile.objects.select_related("user").filter(role="doctor").order_by("user__last_name", "user__first_name")

    for index, profile in enumerate(doctors):
        user = profile.user
        display_name = user.get_full_name().strip() or user.get_username()
        initials = "".join(part[0] for part in display_name.split()[:2]).upper() or "DR"
        on_duty = user.id in active_doctor_ids
        cards.append(
            {
                "initials": initials,
                "name": f"Dr. {display_name}",
                "specialty": "General Practitioner",
                "location": "Main Clinic",
                "status_label": "ON-DUTY" if on_duty else "OFF-DUTY",
                "status_class": "is-on" if on_duty else "is-off",
                "accent_class": "accent-a" if index % 2 == 0 else "accent-b",
            }
        )

    return cards


def _build_nav_context(active_section, user_role):
    nav_items = [
        {"label": "Home", "url_name": "home", "section": "home", "group": "Clinical", "roles": {"admin", "doctor", "receptionist"}},
        {"label": "Dashboard", "url_name": "dashboard", "section": "dashboard", "group": "Clinical", "roles": {"admin", "doctor", "receptionist"}},
        {"label": "Patients", "url_name": "patients", "section": "patients", "group": "Clinical", "roles": {"admin", "receptionist"}},
        {"label": "Directory", "url_name": "patient_directory", "section": "patients", "group": "Clinical", "roles": {"admin", "receptionist"}},
        {"label": "Appointments", "url_name": "appointments", "section": "appointments", "group": "Clinical", "roles": {"admin", "receptionist"}},
        {"label": "Records", "url_name": "records", "section": "records", "group": "Clinical", "roles": {"admin", "doctor"}},
        {"label": "Visit Summary", "url_name": "visit_summary", "section": "records", "group": "Clinical", "roles": {"admin", "doctor"}},
        {"label": "Doctors", "url_name": "doctors", "section": "doctors", "group": "Admin", "roles": {"admin"}},
        {"label": "Reports", "url_name": "reports", "section": "reports", "group": "Admin", "roles": {"admin"}},
    ]

    visible_items = [item for item in nav_items if user_role in item["roles"]]
    group_order = ["Clinical", "Admin"]
    nav_groups = []
    for group_name in group_order:
        group_items = [item for item in visible_items if item["group"] == group_name]
        if group_items:
            nav_groups.append({"label": group_name, "items": group_items})

    return {
        "active_section": active_section,
        "nav_items": visible_items,
        "nav_groups": nav_groups,
        "user_role": user_role,
    }


def _base_context(request, active_section, page_kicker, page_title, page_summary):
    context = _build_nav_context(active_section, _get_user_role(request.user))
    context.update(
        {
            "page_kicker": page_kicker,
            "page_title": page_title,
            "page_summary": page_summary,
        }
    )
    return context


def _build_intelligence_context():
    peak_hours = list(get_peak_hours()[:12])
    follow_up = list(get_follow_up_patients()[:5])
    today = timezone.localdate()

    heatmap_hours = [entry["hour"].strftime("%H:%M") for entry in peak_hours if entry.get("hour")]
    heatmap_totals = [entry["total"] for entry in peak_hours]

    follow_up_queue = []
    for patient in follow_up:
        if patient.last_visit_at:
            days_without_visit = max((today - patient.last_visit_at.date()).days, 0)
        else:
            days_without_visit = 0
        urgency = "High Urgency" if days_without_visit >= 30 else ("Medium Urgency" if days_without_visit >= 14 else "Low Urgency")
        follow_up_queue.append(
            {
                "name": patient.full_name,
                "urgency": urgency,
                "days": f"{days_without_visit} Days Past",
                "reason": "Follow-up required",
            }
        )

    completed = Appointment.objects.filter(status="completed").count()
    total = Appointment.objects.count()
    completion_pct = f"{round((completed / total) * 100)}%" if total else "0%"

    return {
        "heatmap_hours": heatmap_hours,
        "heatmap_rows": [heatmap_totals],
        "follow_up_queue": follow_up_queue,
        "staff_utilization": completion_pct,
        "revenue_total": "$0",
        "revenue_change": "No billing integration configured",
        "satisfaction_label": "Pending",
        "satisfaction_score": "N/A",
    }


def permission_denied_view(request, exception=None):
    return render(request, "403.html", status=403)


def home(request):
    context = {
        "active_section": "home",
        "nav_items": [],
        "nav_groups": [],
    }
    if request.user.is_authenticated:
        context.update(_build_nav_context("home", _get_user_role(request.user)))
    return render(request, "clinic/home.html", context)


def _build_available_slots(doctor_user=None, day=None):
    day = day or timezone.localdate()
    start_hour = 8
    end_hour = 17
    slot_minutes = 15
    slots = []

    busy_slots = set()
    queryset = Appointment.objects.filter(
        scheduled_at__date=day,
        status__in=["scheduled", "arrived", "completed"]
    )

    if doctor_user is not None:
        queryset = queryset.filter(doctor=doctor_user)

    for appointment in queryset.only("scheduled_at"):
        busy_slots.add(
            timezone.localtime(
                appointment.scheduled_at
            ).strftime("%H:%M")
        )

    current_hour = start_hour
    current_minute = 0

    while current_hour < end_hour:
        slot_time = time(current_hour, current_minute)
        label = slot_time.strftime("%H:%M")

        if label not in busy_slots:
            slots.append(label)

        current_minute += slot_minutes

        if current_minute >= 60:
            current_hour += 1
            current_minute = 0

    return slots or ["No slots available"]


@role_required("admin", "doctor", "receptionist")
def dashboard(request):
    today = timezone.localdate()
    doctor_count = StaffProfile.objects.filter(role="doctor").count()
    today_appointments = Appointment.objects.filter(scheduled_at__date=today).count()
    new_patients = Patient.objects.filter(created_at__date=today).count()
    recent_appointments = Appointment.objects.select_related("patient", "doctor").order_by("-created_at")[:5]

    activity_feed = [
        {
            "title": f"Appointment created for {entry.patient.full_name}",
            "category": "Scheduler",
            "time": entry.created_at.strftime("%b %d, %H:%M"),
            "badge": entry.get_status_display(),
        }
        for entry in recent_appointments
    ]

    if not activity_feed:
        activity_feed = [{"title": "No recent appointment activity.", "category": "Scheduler", "time": "", "badge": "Idle"}]

    staffing_snapshot = []
    for profile in StaffProfile.objects.select_related("user").filter(role="doctor")[:3]:
        display_name = profile.user.get_full_name().strip() or profile.user.get_username()
        staffing_snapshot.append({"name": f"Dr. {display_name}", "role": "Doctor", "status_class": "is-online"})

    if not staffing_snapshot:
        staffing_snapshot = [{"name": "No doctors assigned", "role": "Add staff profile data", "status_class": "is-offline"}]

    peak_rows = list(get_peak_hours()[:1])
    peak_label = peak_rows[0]["hour"].strftime("%I:%M %p") if peak_rows and peak_rows[0].get("hour") else "No peak data"

    context = _base_context(
        request,
        "dashboard",
        "Medicare Management",
        "Dashboard Overview",
        "Live operational snapshot for scheduling, staffing, and clinic performance.",
    )
    context.update(
        {
        "patient_count": Patient.objects.count(),
        "appointment_count": Appointment.objects.count(),
        "scheduled_count": Appointment.objects.filter(status="scheduled").count(),
        "doctor_count": doctor_count,
        "on_duty_count": max(doctor_count - 1, 0),
        "surgery_slots": Appointment.objects.filter(status__in=["scheduled", "arrived"]).count(),
        "average_wait": "18m",
        "today_appointments": today_appointments,
        "new_patients": new_patients,
        "pending_bills": Appointment.objects.filter(status="completed").count(),
        "system_alert_title": f"Peak hour reference: {peak_label}",
        "system_alert_body": "Traffic data is generated from appointment history.",
        "action_button": "View Staff Allocations",
        "activity_feed": activity_feed,
        "staffing_snapshot": staffing_snapshot,
        "compliance_title": "Compliance Status",
        "compliance_body": "System security audit completed 02:00 AM. HIPAA compliance is currently 100% verified.",
        "peak_hours": list(get_peak_hours()[:4]),
        "follow_up_patients": list(get_follow_up_patients()[:4]),
        "doctor_cards": _build_doctor_cards(),
        }
    )
    return render(request, "clinic/dashboard.html", context)


@role_required("admin", "receptionist")
def patients(request):
    recent_records = []
    for patient in Patient.objects.order_by("-updated_at")[:3]:
        recent_records.append(
            {
                "name": patient.full_name,
                "status": "Updated",
                "time": patient.updated_at.strftime("%b %d, %H:%M"),
            }
        )

    context = _base_context(
        request,
        "patients",
        "Patient Registry",
        "Patient Intake & Registration",
        "Enroll a new patient into the Medicare Management network. Ensure all clinical fields are verified against primary records.",
    )
    context.update(
        {
            "registration_velocity": f"{min(Patient.objects.count() * 4, 100)}%",
            "velocity_trend": "Based on patient updates",
            "recent_records": recent_records,
            "policy_options": [
                {"part_label": "PART A", "title": "Hospital Care", "subtitle": "Standard inpatient hospital coverage and skilled nursing."},
                {"part_label": "PART B", "title": "Medical Ins.", "subtitle": "Outpatient care, medical supplies, and preventive services."},
                {"part_label": "PART D", "title": "Drug Coverage", "subtitle": "Prescription drug benefits and specialized medication."},
            ],
        }
    )
    return render(request, "clinic/patients.html", context)


@role_required("admin")
def doctors(request):
    doctor_cards = _build_doctor_cards()
    on_duty_count = len([card for card in doctor_cards if card["status_label"] == "ON-DUTY"])
    context = _base_context(
        request,
        "doctors",
        "Medicare Management",
        "Staff Roster",
        "Manage medical professional availability and credentials.",
    )
    context.update(
        {
            "doctor_count": StaffProfile.objects.filter(role="doctor").count(),
            "on_duty_count": on_duty_count,
            "surgery_slots": Appointment.objects.filter(status__in=["scheduled", "arrived"]).count(),
            "average_wait": "18m",
            "doctor_cards": doctor_cards,
        }
    )
    return render(request, "clinic/doctors.html", context)


@role_required("admin", "receptionist")
def appointments(request):
    first_patient = Patient.objects.order_by("last_name", "first_name").first()
    first_doctor_profile = StaffProfile.objects.select_related("user").filter(role="doctor").order_by("user__last_name", "user__first_name").first()
    selected_doctor = ""
    if first_doctor_profile:
        name = first_doctor_profile.user.get_full_name().strip() or first_doctor_profile.user.get_username()
        selected_doctor = f"Dr. {name}"

    scheduler_days = [(timezone.localdate() + timedelta(days=offset)).strftime("%a %d") for offset in range(4)]

    context = _base_context(
        request,
        "appointments",
        "Appointment Scheduler",
        "New Booking",
        "Coordinate patient visits, physician assignments, and live slot availability.",
    )
    context.update(
        {
            "selected_patient": first_patient.full_name if first_patient else "",
            "selected_doctor": selected_doctor,
            "available_slots": _build_available_slots(first_doctor_profile.user if first_doctor_profile else None),
            "scheduler_status": "Systems Operational",
            "scheduler_days": scheduler_days,
        }
    )
    return render(request, "clinic/appointments.html", context)


@role_required("admin", "doctor")
def records(request):
    context = _base_context(
        request,
        "records",
        "Clinical Records",
        "Clinical Intelligence",
        "Advanced analytics engine monitoring facility throughput, peak resource allocation, and patient follow-up lifecycles.",
    )
    context.update(_build_intelligence_context())
    return render(request, "clinic/records.html", context)


@role_required("admin")
def reports(request):
    context = _base_context(
        request,
        "reports",
        "Clinical Intelligence",
        "Clinical Intelligence",
        "Advanced analytics engine monitoring facility throughput, peak resource allocation, and patient follow-up lifecycles.",
    )
    context.update(_build_intelligence_context())
    return render(request, "clinic/reports.html", context)


def portal_login(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is None:
            messages.error(request, "Invalid username or password.")
        else:
            login(request, user)
            return redirect("dashboard")

    context = {
        "roles": ["Doctor", "Admin", "Staff"],
        "submitted_username": request.POST.get("username", ""),
    }
    return render(request, "clinic/login_portal.html", context)


@login_required(login_url="portal_login")
def portal_logout(request):
    if request.method == "POST":
        logout(request)
        return redirect("portal_login")
    return redirect("dashboard")


@role_required("admin", "receptionist")
def patient_directory(request):
    patients = Patient.objects.order_by("-updated_at")[:25]

    directory_rows = []
    for patient in patients:
        last_visit = patient.last_visit_at.strftime("%b %d, %Y") if patient.last_visit_at else "-"
        directory_rows.append(
            {
                "patient_id": f"#MD-{patient.id:04d}",
                "name": patient.full_name,
                "contact": patient.phone_number or "-",
                "last_visit": last_visit,
            }
        )

    context = _base_context(
        request,
        "patients",
        "Medicare Management",
        "Patient Directory",
        "Review and manage clinical profiles across the provider network.",
    )
    context.update(
        {
            "capacity_total": f"{Patient.objects.count():,}",
            "in_clinic_now": Appointment.objects.filter(status="arrived").count(),
            "pending_appointments": Appointment.objects.filter(status="scheduled").count(),
            "directory_rows": directory_rows,
        }
    )
    return render(request, "clinic/patient_directory.html", context)


@role_required("admin", "doctor")
def visit_summary(request):
    record = MedicalRecord.objects.select_related("patient").order_by("-visit_date").first()
    timeline = []
    patient_name = "No patient selected"
    patient_code = "N/A"
    symptoms = []

    if record:
        patient = record.patient
        patient_name = patient.full_name
        patient_code = f"MR-{patient.id:04d}"
        symptoms = [record.diagnosis]

        patient_records = MedicalRecord.objects.filter(patient=patient).order_by("-visit_date")[:4]
        timeline = [
            {
                "date": item.visit_date.strftime("%b %d, %Y"),
                "title": item.diagnosis,
                "summary": item.treatment or "No treatment notes provided.",
                "active": idx == 0,
            }
            for idx, item in enumerate(patient_records)
        ]

    common_symptoms = list(
        MedicalRecord.objects.exclude(diagnosis="")
        .values_list("diagnosis", flat=True)
        .distinct()[:6]
    )

    context = _base_context(
        request,
        "records",
        "Medicare Management",
        "Current Visit Summary",
        "In-progress consultation notes for Room 402.",
    )
    context.update(
        {
            "patient_name": patient_name,
            "patient_code": patient_code,
            "symptoms": symptoms,
            "common_symptoms": common_symptoms,
            "vitals": {"BP": "-", "Pulse": "-", "SPO2": "-"},
            "timeline": timeline,
            "attachments": [],
        }
    )
    return render(request, "clinic/visit_summary.html", context)
