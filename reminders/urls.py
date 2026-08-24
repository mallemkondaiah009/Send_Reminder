from django.urls import path, include
from rest_framework.routers import DefaultRouter
from reminders.views import (
    UserViewSet,
    AppReminderViewSet,
    ReminderNotificationLogViewSet
)

router = DefaultRouter()
router.register(r'users', UserViewSet, basename='user')
router.register(r'reminders', AppReminderViewSet, basename='reminder')
router.register(r'logs', ReminderNotificationLogViewSet, basename='notification-log')

urlpatterns = [
    path('', include(router.urls)),
]
