from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinic", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="patient",
            name="national_id",
            field=models.CharField(blank=True, max_length=40, null=True),
        ),
        migrations.AddConstraint(
            model_name="patient",
            constraint=models.UniqueConstraint(
                condition=models.Q(national_id__isnull=False) & ~models.Q(national_id=""),
                fields=("national_id",),
                name="uniq_patient_national_id_non_empty",
            ),
        ),
    ]
