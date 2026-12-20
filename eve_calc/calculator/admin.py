import logging
import threading

from django.contrib import admin, messages
from django.core.management import call_command
from django.db import close_old_connections

from .models import MarketPrice, Station, StockItem, FactoryQueueItem, CalculationPreset

logger = logging.getLogger(__name__)

# Защита от параллельного запуска долгого обновления цен.
_refresh_lock = threading.Lock()
_refresh_running = False


def _run_prices_update():
    global _refresh_running
    try:
        close_old_connections()
        call_command("update_prices")
    except Exception:
        logger.exception("Фоновое обновление цен упало")
    finally:
        close_old_connections()
        with _refresh_lock:
            _refresh_running = False


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ("location_id", "name", "updated")
    search_fields = ("name", "location_id")


@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    list_display = ("region_id", "type_id", "station", "sell", "buy", "updated")
    list_select_related = ("location",)
    list_filter = ("region_id",)
    search_fields = ("type_id",)
    actions = ["update_prices_action"]

    @admin.display(description="Станция", ordering="location__name")
    def station(self, obj):
        return obj.station_name

    @admin.action(description="🔄 Обновить ВСЕ цены из ESI (в фоне)")
    def update_prices_action(self, request, queryset):
        global _refresh_running
        with _refresh_lock:
            if _refresh_running:
                self.message_user(
                    request,
                    "Обновление цен уже выполняется — дождитесь завершения.",
                    messages.WARNING,
                )
                return
            _refresh_running = True

        # Полное обновление идёт минутами и не должно блокировать HTTP-запрос.
        threading.Thread(target=_run_prices_update, name="update-prices", daemon=True).start()
        self.message_user(
            request,
            "Обновление цен запущено в фоне. Прогресс и ошибки — в консоли сервера "
            "и в price_errors.json.",
            messages.SUCCESS,
        )


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ("type_id", "quantity", "updated")
    search_fields = ("type_id",)


@admin.register(FactoryQueueItem)
class FactoryQueueItemAdmin(admin.ModelAdmin):
    list_display = ("type_id", "mode", "lines", "runs", "me", "enabled", "created")
    list_filter = ("mode", "enabled")
    search_fields = ("type_id",)


@admin.register(CalculationPreset)
class CalculationPresetAdmin(admin.ModelAdmin):
    list_display = ("name", "structure", "tax_rate", "min_profit_pct", "created")
