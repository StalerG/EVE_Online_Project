from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
    path('', include('main.urls')),
    path('calc/', include('calculator.urls')),
    path('sso/', include('esi.urls', namespace='esi')),
    path('esi/', include('Esi_API.urls')),
]
