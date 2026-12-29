"""Testes offline da sincronização ERP."""

from __future__ import annotations

import json

import pytest

from erp_sync import ClienteERP, ErroERP, Sincronizador, reconciliar

REMOTOS = [
    {"id": "1", "status": "aberto", "valor": 50},
    {"id": "2", "status": "aberto", "valor": 100},
]


def test_reconciliar_identifica_criar_atualizar_iguais() -> None:
    """Classifica pedidos em criar/atualizar/iguais."""
    locais = [
        {"id": "1", "status": "aberto", "valor": 50},
        {"id": "2", "status": "pago", "valor": 100},
        {"id": "3", "status": "aberto", "valor": 10},
    ]
    plano = reconciliar(locais, REMOTOS)
    assert [p["id"] for p in plano["iguais"]] == ["1"]
    assert [p["id"] for p in plano["atualizar"]] == ["2"]
    assert [p["id"] for p in plano["criar"]] == ["3"]


def test_campos_nao_comparados_sao_ignorados() -> None:
    """Diferença em campo fora de CAMPOS_COMPARADOS não gera update."""
    locais = [{"id": "1", "status": "aberto", "valor": 50, "observacao": "nova"}]
    assert reconciliar(locais, REMOTOS)["iguais"] == locais


def test_listar_pedidos_usa_get_e_token() -> None:
    """GET com Authorization Bearer e parse de result."""
    chamadas: list[tuple[str, str, dict[str, str]]] = []

    def transport(url: str, method: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        chamadas.append((url, method, headers))
        return 200, json.dumps({"result": REMOTOS})

    cliente = ClienteERP("https://erp.local", "tok", transport)
    assert cliente.listar_pedidos() == REMOTOS
    assert chamadas[0][0] == "https://erp.local/pedidos"
    assert chamadas[0][1] == "GET"
    assert chamadas[0][2]["Authorization"] == "Bearer tok"


def test_criar_pedido_envia_post() -> None:
    """Criação envia POST com payload JSON."""
    capturado: dict[str, object] = {}

    def transport(url: str, method: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        capturado["method"] = method
        capturado["body"] = json.loads(body or b"{}")
        return 200, json.dumps({"result": {"id": "9"}})

    cliente = ClienteERP("https://erp.local", "tok", transport)
    cliente.criar_pedido({"id": "9", "status": "aberto"})
    assert capturado["method"] == "POST"
    assert capturado["body"] == {"id": "9", "status": "aberto"}


def test_erro_http_levanta_erro_erp() -> None:
    """Status >= 400 vira ErroERP com status."""
    cliente = ClienteERP(
        "https://erp.local", "tok", lambda *_: (500, "falhou")
    )
    with pytest.raises(ErroERP) as exc:
        cliente.listar_pedidos()
    assert exc.value.status == 500


def test_resposta_nao_json_vira_erro() -> None:
    """Corpo inválido vira ErroERP."""
    cliente = ClienteERP("https://erp.local", "tok", lambda *_: (200, "<html>"))
    with pytest.raises(ErroERP, match="não é JSON"):
        cliente.listar_pedidos()


def test_sincronizacao_e_idempotente() -> None:
    """Rodar duas vezes sobre o mesmo estado é no-op na segunda."""
    estado: list[dict[str, object]] = [{"id": "2", "status": "aberto", "valor": 100}]

    def transport(url: str, method: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
        if method == "GET":
            return 200, json.dumps({"result": estado})
        if method == "POST":
            pedido = json.loads(body or b"{}")
            estado.append(pedido)
            return 200, json.dumps({"result": pedido})
        if method == "PUT":
            pedido = json.loads(body or b"{}")
            for i, atual in enumerate(estado):
                if str(atual.get("id")) == str(pedido.get("id")):
                    estado[i] = pedido
            return 200, json.dumps({"result": pedido})
        return 404, "{}"

    sincronizador = Sincronizador(ClienteERP("https://erp.local", "tok", transport))
    locais = [
        {"id": "1", "status": "aberto", "valor": 50},
        {"id": "2", "status": "pago", "valor": 100},
    ]
    assert sincronizador.sincronizar(locais) == {
        "criados": 1,
        "atualizados": 1,
        "iguais": 0,
    }
    assert sincronizador.sincronizar(locais) == {
        "criados": 0,
        "atualizados": 0,
        "iguais": 2,
    }
