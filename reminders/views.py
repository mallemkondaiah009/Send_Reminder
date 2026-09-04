from datetime import datetime
from django.utils import timezone
from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from reminders.models import CustomUser, AppReminder, ReminderNotificationLog
from reminders.serializers import (
    UserSerializer,
    AppReminderSerializer,
    ReminderNotificationLogSerializer
)
from reminders.services.reminder_engine import ReminderEngine


class UserViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing users (username, email, whatsapp_number).
    """
    queryset = CustomUser.objects.all().order_by('-created_at')
    serializer_class = UserSerializer
    permission_classes = [permissions.AllowAny]


class AppReminderViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing Application Reminders.
    """
    queryset = AppReminder.objects.select_related('user').all()
    serializer_class = AppReminderSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = AppReminder.objects.select_related('user').all()

        user_id = self.request.query_params.get('user_id')
        if user_id:
            try:
                queryset = queryset.filter(user_id=int(user_id))
            except (ValueError, TypeError):
                queryset = queryset.none()

        app_name = self.request.query_params.get('app_name')
        if app_name:
            queryset = queryset.filter(app_name__icontains=app_name)

        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')

        return queryset

    @action(detail=False, methods=['get'], url_path='upcoming')
    def upcoming(self, request):
        """
        Returns reminders expiring within the next 30 days.
        """
        today = timezone.localdate()
        future_30_days = today + timezone.timedelta(days=30)
        qs = self.get_queryset().filter(
            is_active=True,
            expiry_date__gte=today,
            expiry_date__lte=future_30_days
        ).order_by('expiry_date')
        
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='expired')
    def expired(self, request):
        """
        Returns expired reminders.
        """
        today = timezone.localdate()
        qs = self.get_queryset().filter(expiry_date__lt=today).order_by('-expiry_date')
        
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['post'], url_path='trigger-check')
    def trigger_check(self, request):
        """
        Triggers the reminder engine to evaluate milestones and send notifications (Email + WhatsApp).
        Accepts optional `date` in JSON body (e.g. {"date": "2026-09-24"}) to simulate specific dates.
        """
        date_str = request.data.get('date')
        ref_date = None
        if date_str:
            try:
                ref_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {"error": "Invalid date format. Expected YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        engine = ReminderEngine(reference_date=ref_date)
        summary = engine.process_all_reminders()
        return Response(summary, status=status.HTTP_200_OK)


class ReminderNotificationLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only view for dispatched reminder notification logs.
    """
    queryset = ReminderNotificationLog.objects.select_related('app_reminder', 'app_reminder__user').all()
    serializer_class = ReminderNotificationLogSerializer
    permission_classes = [permissions.AllowAny]
