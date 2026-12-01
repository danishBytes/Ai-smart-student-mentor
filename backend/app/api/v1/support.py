"""Authenticated support delivery through the existing SMTP configuration."""
import os
import smtplib  # noqa: F401  (kept so tests can patch support.smtplib)
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from app.core.security import get_current_user
from app.services.email_service import send_plain_email

router = APIRouter(prefix='/support', tags=['Support'])

class Inquiry(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    subject: str = Field(min_length=3, max_length=150, pattern=r'^[^\r\n]+$')
    message: str = Field(min_length=10, max_length=5000)

@router.post('/inquiries', status_code=202)
def contact(data: Inquiry, user=Depends(get_current_user)):
    settings = {k: os.getenv(k) for k in ('SMTP_HOST', 'SMTP_USERNAME', 'SMTP_PASSWORD', 'SMTP_FROM_EMAIL', 'CONTACT_TO_EMAIL')}
    if not all(settings.values()):
        raise HTTPException(503, 'Support delivery is not configured. Please try again later.')
    try:
        send_plain_email(settings['CONTACT_TO_EMAIL'].strip(), 'Trialshopy support: ' + data.subject,
                         f'From: {user.full_name} <{user.email}>\n\n{data.message}', reply_to=user.email)
    except RuntimeError:
        raise HTTPException(503, 'Support delivery failed. Your message was not confirmed; please retry.') from None
    return {'message': 'Your enquiry was accepted for delivery.'}
