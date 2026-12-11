from django import forms
from django.utils import timezone

from .models import Patient


class PatientForm(forms.ModelForm):

    class Meta:
        model = Patient

        fields = [
            "first_name",
            "last_name",
            "date_of_birth",
            "gender",
            "phone_number",
            "national_id",
            "address",
        ]

        widgets = {
            "first_name": forms.TextInput(
                attrs={"placeholder": "Enter first name"}
            ),
            "last_name": forms.TextInput(
                attrs={"placeholder": "Enter last name"}
            ),
            "date_of_birth": forms.DateInput(
                attrs={"type": "date"}
            ),
            "gender": forms.Select(),
            "phone_number": forms.TextInput(
                attrs={
                    "type": "tel",
                    "placeholder": "Enter phone number",
                }
            ),
            "national_id": forms.TextInput(
                attrs={"placeholder": "Enter national ID"}
            ),
            "address": forms.Textarea(
                attrs={
                    "placeholder": "Enter address",
                    "rows": 3,
                }
            ),
        }

    def clean_date_of_birth(self):
        date_of_birth = self.cleaned_data.get("date_of_birth")

        if date_of_birth and date_of_birth > timezone.localdate():
            raise forms.ValidationError(
                "Date of birth cannot be in the future."
            )

        return date_of_birth