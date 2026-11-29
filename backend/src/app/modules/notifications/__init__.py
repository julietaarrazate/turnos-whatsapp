"""Notificaciones salientes (email)."""

from app.modules.notifications.email import Email, console_backend, queue_email, send_email

__all__ = ["Email", "console_backend", "queue_email", "send_email"]
