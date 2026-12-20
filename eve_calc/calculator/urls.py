from django.urls import path

from . import views
urlpatterns = [

    path("", views.calculate, name="calculate"),
    path("ships/", views.ships_json, name="ships_json"),

]