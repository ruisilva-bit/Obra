import re

from django import forms

from .models import Status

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
    notes = forms.CharField(
        label="Observações",
        max_length=8000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    status = forms.ChoiceField(label="Estado", choices=Status.choices)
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
            self.fields["status"].required = False
            self.fields["status"].initial = Status.TO_CONTACT

    def clean_status(self):
        return self.cleaned_data["status"] or Status.TO_CONTACT

    def clean_price_cents(self):
        return parse_price(self.cleaned_data["price_cents"])


class MoveForm(forms.Form):
    status = forms.ChoiceField(choices=Status.choices)
    version = forms.IntegerField(min_value=1, max_value=MAX_SQLITE_INT)


class CommentForm(forms.Form):
    text = forms.CharField(
        label="Novo comentário",
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
