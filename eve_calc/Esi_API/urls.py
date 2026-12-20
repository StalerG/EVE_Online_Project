from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.login_skills, name="esi_login_skills"),
    path("skills/", views.character_skills, name="esi_character_skills"),
    path("blueprint/", views.character_blueprint, name="esi_character_blueprint"),
]