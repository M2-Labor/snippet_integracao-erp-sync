"""Sincronização idempotente com ERP/CRM via HTTP e reconciliação.

Cobre "integração entre sistemas / ERP / CRM": compara pedidos locais com os
remotos por ``id``, cria o que falta, atualiza o que mudou e não toca no que
está igual. O transporte HTTP é injetável para testes offline. Stdlib only.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

CAMPOS_COMPARADOS = ("status", "valor")
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, str]]


class ErroERP(RuntimeError):
    """Erro retornado pela API do ERP."""

    def __init__(self, status: int, mensagem: str) -> None:
        """Inicializa o erro com status HTTP e mensagem.

        Args:
            status: Código HTTP retornado.
            mensagem: Mensagem/corpo de erro.
        """
        super().__init__(f"ERP HTTP {status}: {mensagem}")
        self.status = status


def transport_http(
    url: str, method: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, str]:
    """Transporte real via ``urllib``.

    Args:
        url: URL completa.
        method: Verbo HTTP.
        headers: Headers da requisição.
        body: Corpo em bytes ou ``None``.

    Returns:
        Par ``(status, texto)``; erros HTTP não levantam exceção.
    """
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310 - base https
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


class ClienteERP:
    """Cliente mínimo de pedidos no ERP/CRM."""

    def __init__(
        self,
        base_url: str,
        token: str,
        transport: Transport = transport_http,
    ) -> None:
        """Configura o cliente.

        Args:
            base_url: URL base da API.
            token: Token Bearer.
            transport: Transporte injetável.
        """
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.transport = transport

    def _requisitar(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Executa a chamada e devolve o JSON da resposta.

        Args:
            method: Verbo HTTP.
            path: Caminho relativo à base.
            payload: Corpo JSON opcional.

        Returns:
            Resposta JSON.

        Raises:
            ErroERP: Em status >= 400 ou resposta sem JSON.
        """
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        status, texto = self.transport(f"{self.base_url}{path}", method, headers, body)
        if status >= 400:
            raise ErroERP(status, texto)
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErroERP(status, f"resposta não é JSON: {e}") from e
        if not isinstance(dados, dict):
            raise ErroERP(status, "resposta JSON inesperada")
        return dados

    def listar_pedidos(self) -> list[dict[str, Any]]:
        """Lista os pedidos existentes no ERP."""
        resultado = self._requisitar("GET", "/pedidos").get("result", [])
        return resultado if isinstance(resultado, list) else []

    def criar_pedido(self, pedido: dict[str, Any]) -> dict[str, Any]:
        """Cria um pedido no ERP."""
        resultado = self._requisitar("POST", "/pedidos", pedido).get("result", {})
        return resultado if isinstance(resultado, dict) else {}

    def atualizar_pedido(self, pedido_id: str, pedido: dict[str, Any]) -> dict[str, Any]:
        """Atualiza um pedido existente no ERP."""
        resultado = self._requisitar("PUT", f"/pedidos/{pedido_id}", pedido).get("result", {})
        return resultado if isinstance(resultado, dict) else {}


def reconciliar(
    locais: list[dict[str, Any]], remotos: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    """Compara pedidos locais e remotos por id.

    Args:
        locais: Pedidos do sistema local.
        remotos: Pedidos já existentes no ERP.

    Returns:
        Dicionário com listas ``criar``, ``atualizar`` e ``iguais``.
    """
    por_id = {str(p.get("id")): p for p in remotos}
    criar: list[dict[str, Any]] = []
    atualizar: list[dict[str, Any]] = []
    iguais: list[dict[str, Any]] = []

    for pedido in locais:
        pid = str(pedido.get("id"))
        remoto = por_id.get(pid)
        if remoto is None:
            criar.append(pedido)
        elif any(pedido.get(campo) != remoto.get(campo) for campo in CAMPOS_COMPARADOS):
            atualizar.append(pedido)
        else:
            iguais.append(pedido)
    return {"criar": criar, "atualizar": atualizar, "iguais": iguais}


class Sincronizador:
    """Aplica a reconciliação no ERP; reexecutar sobre os mesmos dados é no-op."""

    def __init__(self, cliente: ClienteERP) -> None:
        """Recebe o cliente ERP.

        Args:
            cliente: Cliente configurado.
        """
        self.cliente = cliente

    def sincronizar(self, locais: list[dict[str, Any]]) -> dict[str, int]:
        """Sincroniza locais → ERP.

        Args:
            locais: Pedidos do sistema local.

        Returns:
            Contagem de criados, atualizados e iguais.
        """
        plano = reconciliar(locais, self.cliente.listar_pedidos())
        for pedido in plano["criar"]:
            self.cliente.criar_pedido(pedido)
        for pedido in plano["atualizar"]:
            self.cliente.atualizar_pedido(str(pedido["id"]), pedido)
        return {
            "criados": len(plano["criar"]),
            "atualizados": len(plano["atualizar"]),
            "iguais": len(plano["iguais"]),
        }
