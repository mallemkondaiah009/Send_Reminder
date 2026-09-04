from rest_framework import serializers
from reminders.models import CustomUser, AppReminder, ReminderNotificationLog


class UserSerializer(serializers.ModelSerializer):
    """
    Serializer for listing, creating, and updating CustomUser instances (pure models.Model).
    """
    class Meta:
        model = CustomUser
        fields = ['id', 'username', 'email', 'whatsapp_number', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class AppReminderSerializer(serializers.ModelSerializer):
    """
    Serializer for AppReminder with calculated helper fields.
    """
    user_username = serializers.ReadOnlyField(source='user.username')
    user_email = serializers.ReadOnlyField(source='user.email')
    user_whatsapp = serializers.ReadOnlyField(source='user.whatsapp_number')
    days_until_expiry = serializers.ReadOnlyField()
    is_expired = serializers.ReadOnlyField()

    class Meta:
        model = AppReminder
        fields = [
            'id',
            'user',
            'user_username',
            'user_email',
            'user_whatsapp',
            'app_name',
            'expiry_date',
            'notes',
            'is_active',
            'days_until_expiry',
            'is_expired',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ReminderNotificationLogSerializer(serializers.ModelSerializer):
    """
    Serializer for viewing reminder alert logs.
    """
    app_name = serializers.ReadOnlyField(source='app_reminder.app_name')
    milestone_display = serializers.CharField(source='get_milestone_display', read_only=True)

    class Meta:
        model = ReminderNotificationLog
        fields = [
            'id',
            'app_reminder',
            'app_name',
            'reminder_expiry_date',
            'milestone',
            'milestone_display',
            'channel',
            'recipient',
            'status',
            'response_details',
            'sent_at'
        ]
        read_only_fields = fields
