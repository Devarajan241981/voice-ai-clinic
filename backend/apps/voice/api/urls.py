from django.urls import path

from apps.voice.api.views import CallLifecycleWebhookView, ToolCallWebhookView

urlpatterns = [
    path(
        "webhooks/tools/<str:tool_name>/", ToolCallWebhookView.as_view(), name="voice-tool-webhook"
    ),
    path(
        "webhooks/call-events/",
        CallLifecycleWebhookView.as_view(),
        name="voice-call-events-webhook",
    ),
]
