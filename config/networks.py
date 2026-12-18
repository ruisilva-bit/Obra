from ipaddress import IPv4Network


def parse_client_nets(value):
    """Interpreta OBRA_CLIENT_NET: redes IPv4 CIDR separadas por vírgulas."""
    parts = [part.strip() for part in value.split(",")]
    if not value.strip() or any(not part for part in parts):
        raise ValueError("OBRA_CLIENT_NET tem entradas vazias")
    nets = []
    for part in parts:
        try:
            net = IPv4Network(part)  # strict: rejeita bits de host
        except ValueError as error:
            raise ValueError(f"OBRA_CLIENT_NET inválido: {part!r}") from error
        if net.prefixlen == 0:
            raise ValueError("OBRA_CLIENT_NET não pode abranger todos os endereços")
        if net not in nets:
            nets.append(net)
    return tuple(nets)
