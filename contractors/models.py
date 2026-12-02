import re
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Length, Trim
from django.db.models.lookups import Exact, GreaterThan


class Status(models.TextChoices):
    TO_CONTACT = "to_contact", "Por contactar"
    NO_REPLY = "no_reply", "Sem resposta"
    QUOTE_REQUESTED = "quote_requested", "Orçamento pedido"
    QUOTE_RECEIVED = "quote_received", "Orçamento recebido"
    DISCARDED = "discarded", "Descartado"


class LabelColor(models.TextChoices):
    GREEN = "green", "Verde"
    BLUE = "blue", "Azul"
    AMBER = "amber", "Âmbar"
    PLUM = "plum", "Roxo"
    SLATE = "slate", "Cinza"


class Label(models.Model):
    name = models.CharField(max_length=32)
    name_key = models.CharField(max_length=128, unique=True, editable=False)
    color = models.CharField(max_length=5, choices=LabelColor)

    class Meta:
        ordering = ["name_key"]
        constraints = [
            models.CheckConstraint(
                condition=Q(color__in=LabelColor.values), name="label_color_valid"
            ),
        ]

    def __str__(self):
        return self.name


def dial_number(value):
    number = re.sub(r"[ .()\-]", "", value)
    return number if re.fullmatch(r"\+?[0-9]{3,15}", number) else ""


class Contractor(models.Model):
    name = models.CharField(max_length=180)
    contact = models.CharField(max_length=180, blank=True)
    phone = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)
    locality = models.CharField(max_length=180, blank=True)
    nif = models.CharField(max_length=9, blank=True)
    address = models.CharField(max_length=300, blank=True)
    source_url = models.URLField(max_length=256, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status, default=Status.TO_CONTACT)
    price_cents = models.BigIntegerField(null=True, blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
    version = models.PositiveBigIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    labels = models.ManyToManyField(Label, blank=True)

    @property
    def tel_uri(self):
        number = dial_number(self.phone)
        return f"tel:{number}" if number else ""

    @property
    def mailto_uri(self):
        try:
            validate_email(self.email)
        except ValidationError:
            return ""
        return f"mailto:{quote(self.email, safe='@')}"

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=GreaterThan(Length(Trim(F("name"))), 0),
                name="contractor_name_not_blank",
            ),
            models.CheckConstraint(
                condition=Q(status__in=Status.values), name="contractor_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1), name="contractor_version_positive"
            ),
            models.CheckConstraint(
                condition=Q(price_cents__isnull=True)
                | (
                    Q(price_cents__gte=0)
                    & Exact(
                        models.Func(
                            F("price_cents"),
                            function="typeof",
                            output_field=models.CharField(),
                        ),
                        "integer",
                    )
                ),
                name="contractor_price_integer",
            ),
        ]


class Comment(models.Model):
    contractor = models.ForeignKey(Contractor, on_delete=models.CASCADE)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=GreaterThan(Length(Trim(F("text"))), 0),
                name="comment_not_blank",
            )
        ]


class ChangeEvent(models.Model):
    contractor = models.ForeignKey(Contractor, on_delete=models.CASCADE)
    kind = models.CharField(
        max_length=6, choices=[("status", "Estado"), ("price", "Preço sem IVA")]
    )
    previous = models.JSONField(null=True)
    current = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
