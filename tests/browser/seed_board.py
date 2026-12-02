from datetime import timedelta

from django.utils import timezone

from contractors.models import Contractor, Label, Status

labels = [
    Label.objects.create(name=name, name_key=name.casefold(), color=color)
    for name, color in [
        ("Prioridade", "amber"),
        ("Estrutura", "blue"),
        ("Visita técnica", "green"),
        ("Reabilitação e ampliação", "plum"),
        ("Orçamento discriminado", "slate"),
    ]
]
rows = [
    ("Alicerce Norte", Status.TO_CONTACT, None, "Inês Ferreira", 0, (0, 1)),
    (
        "Linha de Pedra · Construção e Reabilitação de Edifícios",
        Status.TO_CONTACT,
        789456123,
        "Miguel Santos",
        5,
        (1, 2, 3, 4),
    ),
    ("Vértice Obras", Status.TO_CONTACT, 0, "", None, ()),
    ("Oficina do Betão", Status.NO_REPLY, None, "Rita Almeida", -2, (0,)),
    ("Pátio Construções", Status.QUOTE_REQUESTED, None, "Catarina Lima", None, (2,)),
    ("Estaleiro Sete", Status.QUOTE_REQUESTED, None, "", 3, ()),
    ("Traço e Cal", Status.QUOTE_RECEIVED, 14275000, "André Matos", None, (4,)),
    ("Casa em Prumo", Status.QUOTE_RECEIVED, 15620050, "", None, (1,)),
    ("Madeira & Junta", Status.DISCARDED, 9223372036854775807, "", None, ()),
]
for index, (name, status, price, contact, days, tags) in enumerate(rows):
    row = Contractor.objects.create(
        name=name,
        status=status,
        price_cents=price,
        contact=contact,
        phone="+351 210 000 000" if index == 0 else "",
        email="alicerce@example.test" if index == 0 else "",
        follow_up_on=timezone.localdate() + timedelta(days=days)
        if days is not None
        else None,
    )
    row.labels.set(labels[tag] for tag in tags)
