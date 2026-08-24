from django import forms
from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import path
from django.shortcuts import redirect
from reminders.models import CustomUser, AppReminder, ReminderNotificationLog
from reminders.services.reminder_engine import ReminderEngine

# Custom Admin Site Branding
admin.site.site_header = "Reminder Service Admin Portal"
admin.site.site_title = "Reminder Admin"
admin.site.index_title = "App Expiry & User Reminder Dashboard"


class AppReminderAdminForm(forms.ModelForm):
    send_notification_now = forms.BooleanField(
        required=False,
        initial=True,
        label="⚡ Send Reminder Notification Now (Email + WhatsApp)",
        help_text="Check this to automatically dispatch both Email and WhatsApp notifications to the user upon saving."
    )

    class Meta:
        model = AppReminder
        fields = '__all__'


@admin.register(CustomUser)
class CustomUserAdmin(admin.ModelAdmin):
    """
    Django Admin for managing Custom Users (models.Model).
    Admins can create/manage users with username, email, whatsapp_number.
    """
    list_display = ('username', 'email', 'whatsapp_number', 'reminders_count', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('username', 'email', 'whatsapp_number')
    ordering = ('-created_at',)
    fields = ('username', 'email', 'whatsapp_number', 'is_active')

    def reminders_count(self, obj):
        count = obj.app_reminders.count()
        return format_html('<b>{}</b> reminder(s)', count)
    reminders_count.short_description = "Active Apps"


@admin.register(AppReminder)
class AppReminderAdmin(admin.ModelAdmin):
    """
    Django Admin for creating and managing App Reminders.
    Directly triggers Email & WhatsApp alerts upon creation/editing.
    """
    form = AppReminderAdminForm
    list_display = (
        'app_name',
        'user_info',
        'expiry_date',
        'expiry_badge',
        'is_active',
        'logs_summary',
        'quick_send_button',
        'created_at'
    )
    list_filter = ('is_active', 'expiry_date')
    search_fields = ('app_name', 'user__username', 'user__email', 'user__whatsapp_number')
    ordering = ('expiry_date',)
    actions = ['trigger_reminder_check', 'mark_active', 'mark_inactive']

    fieldsets = (
        ('App Details', {
            'fields': ('user', 'app_name', 'expiry_date', 'notes', 'is_active', 'send_notification_now')
        }),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('<int:reminder_id>/send-now/', self.admin_site.admin_view(self.send_single_reminder_view), name='reminders_appreminder_send_now'),
        ]
        return custom_urls + urls

    def send_single_reminder_view(self, request, reminder_id):
        reminder = self.get_object(request, reminder_id)
        if reminder:
            engine = ReminderEngine()
            result = engine.process_single_reminder(reminder, force_send=True)
            msg = (
                f"Dispatched reminder for '{reminder.app_name}'! "
                f"Email: {result['email_status']} | "
                f"WhatsApp: {result['whatsapp_status']}"
            )
            if result.get('errors'):
                self.message_user(request, msg, level=messages.WARNING)
            else:
                self.message_user(request, msg, level=messages.SUCCESS)
        return redirect('/admin/reminders/appreminder/')

    def quick_send_button(self, obj):
        return format_html(
            '<a class="button" style="background-color:#27ae60; color:white; font-size:11px; padding:3px 8px; border-radius:4px; text-decoration:none;" href="/admin/reminders/appreminder/{}/send-now/">⚡ Send Now</a>',
            obj.id
        )
    quick_send_button.short_description = "Instant Action"

    def user_info(self, obj):
        return format_html(
            '<b>{}</b><br><small style="color:#666;">✉ {} | 📱 {}</small>',
            obj.user.username,
            obj.user.email,
            obj.user.whatsapp_number
        )
    user_info.short_description = "Assigned User"

    def expiry_badge(self, obj):
        days = obj.days_until_expiry
        if days < 0:
            return format_html('<span style="background-color:#e74c3c; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">Expired ({}d ago)</span>', abs(days))
        elif days == 0:
            return format_html('<span style="background-color:#c0392b; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">Expires Today!</span>')
        elif days == 1:
            return format_html('<span style="background-color:#e67e22; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">1 Day Left</span>')
        elif days <= 7:
            return format_html('<span style="background-color:#f39c12; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">{} Days Left</span>', days)
        elif days <= 15:
            return format_html('<span style="background-color:#3498db; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">{} Days Left</span>', days)
        elif days <= 30:
            return format_html('<span style="background-color:#9b59b6; color:white; padding:3px 8px; border-radius:4px; font-weight:bold;">{} Days Left</span>', days)
        else:
            return format_html('<span style="background-color:#27ae60; color:white; padding:3px 8px; border-radius:4px;">{} Days Left</span>', days)
    expiry_badge.short_description = "Status / Days Left"

    def logs_summary(self, obj):
        count = obj.notification_logs.count()
        return format_html('<a href="/admin/reminders/remindernotificationlog/?app_reminder__id__exact={}">{} alert(s) sent</a>', obj.id, count)
    logs_summary.short_description = "Sent Alerts"

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        
        # Check if the "Send Notification Now" option was checked
        send_now = form.cleaned_data.get('send_notification_now', True)
        if send_now and obj.is_active:
            engine = ReminderEngine()
            result = engine.process_single_reminder(obj, force_send=True)
            msg = (
                f"Reminder for '{obj.app_name}' saved! "
                f"Email: {result['email_status']} | "
                f"WhatsApp: {result['whatsapp_status']}"
            )
            if result.get('errors'):
                self.message_user(request, msg, level=messages.WARNING)
            else:
                self.message_user(request, msg, level=messages.SUCCESS)

    @admin.action(description="⚡ Trigger Full Scan & Dispatch Alerts for All Milestones")
    def trigger_reminder_check(self, request, queryset=None):
        engine = ReminderEngine()
        summary = engine.process_all_reminders()
        msg = (
            f"Reminder Run Complete: {summary['total_active_checked']} checked, "
            f"{summary['milestones_triggered']} milestone(s) triggered. "
            f"Sent: {summary['emails_sent']} Emails, {summary['whatsapp_sent']} WhatsApp messages."
        )
        if summary['errors']:
            msg += f" (Errors: {len(summary['errors'])})"
            self.message_user(request, msg, level=messages.WARNING)
        else:
            self.message_user(request, msg, level=messages.SUCCESS)

    @admin.action(description="Activate selected reminders")
    def mark_active(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"{updated} reminder(s) marked active.", level=messages.SUCCESS)

    @admin.action(description="Deactivate selected reminders")
    def mark_inactive(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"{updated} reminder(s) marked inactive.", level=messages.SUCCESS)


@admin.register(ReminderNotificationLog)
class ReminderNotificationLogAdmin(admin.ModelAdmin):
    """
    Django Admin for inspecting dispatched Email and WhatsApp reminder logs.
    """
    list_display = ('app_reminder', 'milestone_tag', 'channel_tag', 'recipient', 'status_badge', 'sent_at')
    list_filter = ('channel', 'milestone', 'status', 'sent_at')
    search_fields = ('app_reminder__app_name', 'recipient', 'app_reminder__user__username')
    readonly_fields = ('app_reminder', 'milestone', 'channel', 'recipient', 'status', 'response_details', 'sent_at')
    ordering = ('-sent_at',)

    def milestone_tag(self, obj):
        return format_html('<b>{}</b>', obj.get_milestone_display())
    milestone_tag.short_description = "Milestone"

    def channel_tag(self, obj):
        if obj.channel == ReminderNotificationLog.CHANNEL_WHATSAPP:
            return format_html('<span style="color:#25D366; font-weight:bold;">💬 WhatsApp</span>')
        return format_html('<span style="color:#2980b9; font-weight:bold;">✉ Email</span>')
    channel_tag.short_description = "Channel"

    def status_badge(self, obj):
        if obj.status == ReminderNotificationLog.STATUS_SUCCESS:
            return format_html('<span style="color:#27ae60; font-weight:bold;">✔ SUCCESS</span>')
        return format_html('<span style="color:#e74c3c; font-weight:bold;">✖ FAILED</span>')
    status_badge.short_description = "Status"
