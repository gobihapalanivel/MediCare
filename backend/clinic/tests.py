from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from clinic.models import Appointment, MedicalRecord, Patient, StaffProfile
from clinic.views import _build_available_slots


User = get_user_model()


class ClinicAccessTests(TestCase):
    def setUp(self):
        self.admin_user = self._create_user("admin_user", "admin")
        self.doctor_user = self._create_user("doctor_user", "doctor")
        self.reception_user = self._create_user("reception_user", "receptionist")

        self.patient = Patient.objects.create(first_name="Ada", last_name="Lovelace", phone_number="555-0100")
        self.doctor_patient = Patient.objects.create(first_name="Grace", last_name="Hopper", phone_number="555-0200")

        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor_user,
            scheduled_at=timezone.make_aware(datetime.combine(timezone.localdate(), datetime.min.time())) + timedelta(hours=9),
            status="scheduled",
        )
        MedicalRecord.objects.create(
            patient=self.doctor_patient,
            doctor=self.doctor_user,
            diagnosis="Annual Review",
            treatment="Routine follow-up",
            prescription="",
            visit_date=timezone.now(),
        )

    def _create_user(self, username, role):
        user = User.objects.create_user(username=username, password="RolePass123!")
        StaffProfile.objects.create(user=user, role=role)
        return user

    def _login(self, username):
        client = Client()
        self.assertTrue(client.login(username=username, password="RolePass123!"))
        return client

    def test_role_matrix(self):
        cases = {
            "admin_user": {
                "dashboard": 200,
                "patients": 200,
                "patient_directory": 200,
                "doctors": 200,
                "appointments": 200,
                "records": 200,
                "visit_summary": 200,
                "reports": 200,
            },
            "doctor_user": {
                "dashboard": 200,
                "patients": 403,
                "patient_directory": 403,
                "doctors": 403,
                "appointments": 403,
                "records": 200,
                "visit_summary": 200,
                "reports": 403,
            },
            "reception_user": {
                "dashboard": 200,
                "patients": 200,
                "patient_directory": 200,
                "doctors": 403,
                "appointments": 200,
                "records": 403,
                "visit_summary": 403,
                "reports": 403,
            },
        }

        for username, expected in cases.items():
            client = self._login(username)
            for route_name, status_code in expected.items():
                with self.subTest(user=username, route=route_name):
                    self.assertEqual(client.get(reverse(route_name)).status_code, status_code)

    def test_login_and_logout_flow(self):
        client = Client()
        response = client.post(reverse("portal_login"), {"username": "admin_user", "password": "RolePass123!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard"))

        response = client.post(reverse("portal_logout"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("portal_login"))

    def test_password_reset_page_is_available(self):
        response = Client().get(reverse("password_reset"))
        self.assertEqual(response.status_code, 200)

    def test_available_slots_skip_booked_slot(self):
        slots = _build_available_slots(self.doctor_user, timezone.localdate())
        self.assertIn("08:00", slots)
        self.assertNotIn("09:00", slots)


class SecretKeyHardeningTests(TestCase):
    def test_non_debug_without_secret_key_fails_fast(self):
        import importlib.util
        import os
        from pathlib import Path

        settings_path = Path(__file__).resolve().parent.parent / "medicare" / "settings.py"
        original_debug = os.environ.get("DJANGO_DEBUG")
        original_secret = os.environ.get("DJANGO_SECRET_KEY")

        try:
            os.environ["DJANGO_DEBUG"] = "False"
            os.environ.pop("DJANGO_SECRET_KEY", None)
            with self.assertRaises(RuntimeError):
                spec = importlib.util.spec_from_file_location("temp_medicare_settings", settings_path)
                module = importlib.util.module_from_spec(spec)
                assert spec.loader is not None
                spec.loader.exec_module(module)
        finally:
            if original_debug is None:
                os.environ.pop("DJANGO_DEBUG", None)
            else:
                os.environ["DJANGO_DEBUG"] = original_debug

            if original_secret is None:
                os.environ.pop("DJANGO_SECRET_KEY", None)
            else:
                os.environ["DJANGO_SECRET_KEY"] = original_secret