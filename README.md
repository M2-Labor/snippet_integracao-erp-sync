# integracao-erp-sync

![Banner](assets/banner.svg)

[![CI](https://github.com/M2-Labor/snippet_integracao-erp-sync/actions/workflows/ci.yml/badge.svg)](https://github.com/M2-Labor/snippet_integracao-erp-sync/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) ![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![Tests](https://img.shields.io/badge/tests-7%20passed-brightgreen)

Sincronização **idempotente** com ERP/CRM via HTTP + **reconciliação**: cria o
que falta, atualiza o que mudou, ignora o que está igual. Transporte injetável
para testes offline. Stdlib only.

## Em 30 segundos

- **Problema:** sync local ↔ ERP sem reconciliação duplica pedidos ou atualiza o que não mudou.
- **Decisão:** comparar por `id` (campos `status`, `valor`), aplicar só diferenças; reexecutar é no-op.
- **Prova:** demo com transporte simulado + 7 testes offline (reconciliação, auth, erro HTTP, idempotência).
- **Limitação:** modelo simplificado de pedidos; sem paginação/rate limit/ERP real.

## Como rodar

```bash
python run.py
```

Testes:

```bash
python -m pytest -q --cov=erp_sync --cov-report=term
```

## O que prova

- Reconciliação por id: `criar`, `atualizar`, `iguais`
- HTTP com Bearer token e tratamento de erro/JSON inválido
- Idempotência observável: 2ª execução retorna `criados=0, atualizados=0`
- 7 testes offline

## Output real

```text
$ python run.py
local→ERP: {'criados': 1, 'atualizados': 1, 'iguais': 0}
repetindo: {'criados': 0, 'atualizados': 0, 'iguais': 2}
```

## Limitação

Não cobre autenticação OAuth, paginação, conflitos de atualização concorrente
nem mapeamento de campos específico de cada ERP. Próximo passo: adaptar o
transporte para a API real e registrar divergências em log estruturado.
