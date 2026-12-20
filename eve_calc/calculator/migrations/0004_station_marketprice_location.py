from django.db import migrations, models
import django.db.models.deletion


def migrate_station_names(apps, schema_editor):
    """Переносит названия станций из MarketPrice в отдельную таблицу Station."""
    MarketPrice = apps.get_model("calculator", "MarketPrice")
    Station = apps.get_model("calculator", "Station")

    names = {}
    rows = (
        MarketPrice.objects.filter(location_id__isnull=False)
        .order_by("id")
        .values_list("location_id", "station_name")
    )
    for location_id, station_name in rows:
        if location_id not in names:
            names[location_id] = station_name or ""
        elif not names[location_id] and station_name:
            names[location_id] = station_name

    for location_id, name in names.items():
        Station.objects.create(location_id=location_id, name=name)


class Migration(migrations.Migration):

    dependencies = [
        ("calculator", "0003_marketprice_station_name"),
    ]

    operations = [
        migrations.CreateModel(
            name="Station",
            fields=[
                (
                    "location_id",
                    models.BigIntegerField(primary_key=True, serialize=False),
                ),
                ("name", models.CharField(blank=True, default="", max_length=255)),
                ("updated", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["location_id"],
            },
        ),
        migrations.RunPython(migrate_station_names, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="marketprice",
            name="station_name",
        ),
        migrations.AlterUniqueTogether(
            name="marketprice",
            unique_together=set(),
        ),
        migrations.RenameField(
            model_name="marketprice",
            old_name="location_id",
            new_name="location",
        ),
        migrations.AlterField(
            model_name="marketprice",
            name="location",
            field=models.ForeignKey(
                blank=True,
                db_column="location_id",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="prices",
                to="calculator.station",
            ),
        ),
        migrations.AlterUniqueTogether(
            name="marketprice",
            unique_together={("region_id", "type_id", "location")},
        ),
    ]
