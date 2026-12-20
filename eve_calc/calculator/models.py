from django.db import models


class Station(models.Model):
    """Станция или структура, где выставляются ордера."""

    location_id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=255, blank=True, default="")
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["location_id"]

    def __str__(self):
        return self.name or str(self.location_id)


class MarketPrice(models.Model):

    region_id = models.IntegerField()
    type_id = models.IntegerField()
    location = models.ForeignKey(
        Station,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="prices",
        db_column="location_id",
    )
    location_type = models.CharField(max_length=20, default="station")
    system_id = models.IntegerField(null=True, blank=True)
    system_name = models.CharField(max_length=255, blank=True, default="")
    region_name = models.CharField(max_length=255, blank=True, default="")
    sell = models.FloatField(null=True, blank=True)
    buy = models.FloatField(null=True, blank=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("region_id", "type_id", "location")
        indexes = [
            models.Index(fields=["type_id", "sell"], name="mp_type_sell_idx"),
        ]

    def __str__(self):
        return f"{self.region_id}/{self.type_id}/{self.location_id}"

    @property
    def station_name(self):
        """Название станции для обратной совместимости (хранится в Station)."""
        return self.location.name if self.location_id else ""


class StockItem(models.Model):
    """Складские остатки."""
    type_id = models.IntegerField(unique=True)
    quantity = models.BigIntegerField(default=0)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"type {self.type_id}: {self.quantity}"


class FactoryQueueItem(models.Model):
    """Очередь производства (Завод)."""
    MODE_CHOICES = [
        ("buy", "Купить"),
        ("craft", "Крафтить"),
    ]
    type_id = models.IntegerField()
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default="buy")
    lines = models.IntegerField(default=1)
    runs = models.IntegerField(default=1)
    me = models.IntegerField(default=0)
    enabled = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.type_id} ({self.mode})"


class CalculationPreset(models.Model):
    """Сохранённые настройки расчёта."""
    name = models.CharField(max_length=100)
    structure = models.CharField(max_length=50, default="azabella")
    rig_mfg = models.FloatField(default=4.2)
    rig_rxn = models.FloatField(default=2.2)
    sys_mfg_idx = models.FloatField(default=0.0)
    sys_rxn_idx = models.FloatField(default=0.0)
    fac_tax = models.FloatField(default=0.0)
    tax_rate = models.FloatField(default=4.5)
    gas_decomp_lvl = models.IntegerField(default=5)
    min_profit_pct = models.FloatField(default=5.0)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
