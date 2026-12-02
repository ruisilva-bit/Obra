import re
import unicodedata

from django import forms

from .models import Label, LabelColor, Status
from .racius import NIF, RaciusError, canonical_url

MAX_SQLITE_INT = 2**63 - 1
PRICE = re.compile(r"([0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,([0-9]{1,2}))?")


def parse_price(value):
    if not value:
        return None
    match = PRICE.fullmatch(value)
    if match:
        whole, fraction = match.groups(default="")
        digits = (whole.replace(".", "") + fraction.ljust(2, "0")).lstrip("0")
        if len(digits) <= 19:
            cents = int(digits or "0")
            if cents <= MAX_SQLITE_INT:
                return cents
    raise forms.ValidationError(
        "Introduza um valor positivo ou zero, com até duas casas decimais. Exemplo: 1.234,56."
    )


def price_input(cents):
    if cents is None:
        return ""
    whole, fraction = divmod(cents, 100)
    return f"{whole:,}".replace(",", ".") + f",{fraction:02d}"


class ContractorForm(forms.Form):
    name = forms.CharField(label="Nome / empresa", max_length=180)
    contact = forms.CharField(
        label="Pessoa de contacto", max_length=180, required=False
    )
    phone = forms.CharField(
        label="Telefone",
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"type": "tel"}),
    )
    email = forms.EmailField(label="Email", max_length=254, required=False)
    locality = forms.CharField(label="Localidade", max_length=180, required=False)
    nif = forms.RegexField(
        NIF,
        label="NIF",
        max_length=9,
        required=False,
        error_messages={"invalid": "Introduza um NIF de nove algarismos."},
        widget=forms.TextInput(attrs={"inputmode": "numeric"}),
    )
    address = forms.CharField(label="Morada", max_length=300, required=False)
    source_url = forms.CharField(
        label="URL de origem (Racius)",
        max_length=256,
        required=False,
        widget=forms.URLInput,
    )
    notes = forms.CharField(
        label="Observações",
        max_length=8000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    price_cents = forms.CharField(
        label="Preço global sem IVA (€)",
        max_length=32,
        required=False,
        widget=forms.TextInput(
            attrs={"inputmode": "decimal", "placeholder": "Ex.: 1.234,56"}
        ),
    )
    follow_up_on = forms.DateField(
        label="Voltar a contactar",
        input_formats=["%Y-%m-%d"],
        required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    version = forms.IntegerField(
        min_value=1, max_value=MAX_SQLITE_INT, widget=forms.HiddenInput
    )

    def __init__(self, *args, creating=False, **kwargs):
        super().__init__(*args, **kwargs)
        if creating:
            del self.fields["version"]

    def clean_price_cents(self):
        return parse_price(self.cleaned_data["price_cents"])

    def clean_source_url(self):
        value = self.cleaned_data["source_url"]
        return clean_racius_url(value) if value else ""


def clean_racius_url(value):
    try:
        return canonical_url(value)
    except RaciusError as error:
        raise forms.ValidationError(str(error)) from error


class RaciusForm(forms.Form):
    url = forms.CharField(
        label="Link da ficha Racius",
        max_length=256,
        widget=forms.URLInput(attrs={"placeholder": "https://www.racius.com/…"}),
    )

    def clean_url(self):
        return clean_racius_url(self.cleaned_data["url"])


class ContractorEditForm(ContractorForm):
    labels = forms.ModelMultipleChoiceField(
        label="Labels",
        queryset=Label.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    label_name = forms.CharField(
        label="Nome da nova label", max_length=32, required=False
    )
    label_color = forms.ChoiceField(
        label="Cor da nova label",
        choices=LabelColor.choices,
        initial=LabelColor.GREEN,
        required=False,
        widget=forms.RadioSelect,
    )

    def clean_label_name(self):
        name = " ".join(
            unicodedata.normalize("NFC", self.cleaned_data["label_name"]).split()
        )
        if len(name) > 32:
            raise forms.ValidationError("Use até 32 caracteres.")
        return name

    def clean(self):
        values = super().clean()
        if (
            values.get("label_name")
            and not values.get("label_color")
            and "label_color" not in self.errors
        ):
            self.add_error("label_color", "Escolha a cor da nova label.")
        return values


class MoveForm(forms.Form):
    status = forms.ChoiceField(choices=Status.choices)
    version = forms.IntegerField(min_value=1, max_value=MAX_SQLITE_INT)


class CommentForm(forms.Form):
    text = forms.CharField(
        label="Novo comentário",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
