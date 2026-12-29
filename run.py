"""Demo offline da sincronização com ERP (transporte simulado).

Uso::

    python run.py
"""

from __future__ import annotations

import json

from erp_sync import ClienteERP, Sincronizador

_REMOTOS: list[dict[str, object]] = [{"id": "2", "status": "aberto", "valor": 100}]


def transport_simulado(
    url: str, method: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, str]:
    """Simula um ERP em memória."""
    if method == "GET" and url.endswith("/pedidos"):
        return 200, json.dumps({"result": _REMOTOS})
    if method == "POST" and url.endswith("/pedidos"):
        pedido = json.loads(body or b"{}")
        _REMOTOS.append(pedido)
        return 200, json.dumps({"result": pedido})
    if method == "PUT" and "/pedidos/" in url:
        pedido = json.loads(body or b"{}")
        for i, atual in enumerate(_REMOTOS):
            if str(atual.get("id")) == str(pedido.get("id")):
                _REMOTOS[i] = pedido
        return 200, json.dumps({"result": pedido})
    return 404, json.dumps({"erro": "rota"})


def main() -> int:
    """Executa a demo e imprime o relatório de sincronização.

    Returns:
        ``0`` em sucesso.
    """
    cliente = ClienteERP("https://erp.exemplo.local", "token-demo", transport_simulado)
    sincronizador = Sincronizador(cliente)
    locais = [
        {"id": "1", "status": "aberto", "valor": 50},
        {"id": "2", "status": "pago", "valor": 100},
    ]
    print("local→ERP:", sincronizador.sincronizar(locais))
    print("repetindo:", sincronizador.sincronizar(locais))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
