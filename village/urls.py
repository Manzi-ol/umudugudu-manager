from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("villages/", views.village_list, name="village_list"),
    path("villages/add/", views.village_create, name="village_create"),
    path("villages/<int:pk>/", views.village_detail, name="village_detail"),
    path("villages/<int:pk>/edit/", views.village_edit, name="village_edit"),
    path("households/", views.household_list, name="household_list"),
    path("households/add/", views.household_create, name="household_create"),
    path("households/<int:pk>/", views.household_detail, name="household_detail"),
    path("households/<int:pk>/edit/", views.household_edit, name="household_edit"),
    path("residents/", views.resident_list, name="resident_list"),
    path("residents/add/", views.resident_create, name="resident_create"),
    path("residents/<int:pk>/", views.resident_detail, name="resident_detail"),
    path("residents/<int:pk>/edit/", views.resident_edit, name="resident_edit"),
    path("umuganda/", views.session_list, name="session_list"),
    path("umuganda/add/", views.session_create, name="session_create"),
    path("umuganda/<int:pk>/", views.session_detail, name="session_detail"),
    path("umuganda/<int:pk>/register/", views.session_register, name="session_register"),
    path("ikimina/", views.ikimina_list, name="ikimina_list"),
    path("ikimina/add/", views.ikimina_create, name="ikimina_create"),
    path("ikimina/<int:pk>/", views.ikimina_detail, name="ikimina_detail"),
    path("ikimina/<int:pk>/members/add/", views.membership_create, name="membership_create"),
    path("ikimina/<int:pk>/transactions/add/", views.transaction_create, name="transaction_create"),
    path("ikimina/<int:pk>/statement/", views.ikimina_statement, name="ikimina_statement"),
    path("announcements/", views.announcement_list, name="announcement_list"),
    path("announcements/add/", views.announcement_create, name="announcement_create"),
    path("sms/", views.sms_outbox, name="sms_outbox"),
    path("sms/compose/", views.sms_compose, name="sms_compose"),
    path("reports/", views.report_overview, name="report_overview"),
]
