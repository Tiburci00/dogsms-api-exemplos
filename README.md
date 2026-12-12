# DogSMS API: exemplos

Exemplos prontos para usar a [API da DogSMS](https://dogsms.app/docs): números virtuais para receber códigos de verificação por SMS, com preço em reais e reembolso automático quando o SMS não chega.

| Pasta | O que tem |
|---|---|
| [`node/`](node/comprar-e-receber.mjs) | Compra um número e espera o código (Node 18+, sem dependências) |
| [`python/`](python/comprar_e_receber.py) | O mesmo fluxo em Python 3.8+, só biblioteca padrão |
| [`curl/`](curl/exemplos.sh) | Cada chamada da API com curl |

## Começando em 1 minuto

1. Crie uma conta em [dogsms.app](https://dogsms.app) e coloque saldo por Pix.
2. Em **Painel → API**, crie uma chave (`sk_live_...`).
3. Rode:

```bash
export DOGSMS_API_KEY=sk_live_...

node node/comprar-e-receber.mjs whatsapp BR      # mostra saldo e preço, não compra nada
node node/comprar-e-receber.mjs whatsapp BR --comprar
```

```bash
python python/comprar_e_receber.py telegram BR --comprar
```

Sem `--comprar`, os exemplos só consultam: nenhum centavo sai do seu saldo.

## O fluxo

```
GET  /prices?service=whatsapp&country=BR   → preço e estoque
POST /activations                          → número comprado (Idempotency-Key obrigatória)
GET  /activations/{id}   (a cada ~5 s)     → `messages` deixa de ser vazio quando o SMS chega
POST /activations/{id}/finish              → recebeu o código: encerra
POST /activations/{id}/cancel              → não recebeu: o valor volta para o saldo
```

Documentação completa: [dogsms.app/docs](https://dogsms.app/docs) · Especificação OpenAPI: [`/api/v1/openapi.json`](https://dogsms.app/api/v1/openapi.json)

## Regras que evitam dor de cabeça

- **Autenticação:** `Authorization: Bearer sk_live_...` em toda chamada. A chave nunca vai na URL.
- **Dinheiro em centavos inteiros:** `price_cents: 16` são R$ 0,16. Não há ponto flutuante em lugar nenhum.
- **Compra idempotente:** mande a mesma `Idempotency-Key` em toda tentativa da mesma compra. Se a resposta se perdeu na rede, repetir devolve o mesmo pedido (`repeated: true`, HTTP 200) em vez de cobrar de novo. Use uma chave nova para cada compra diferente.
- **Teto de preço:** `max_price_cents` recusa a compra (`price_above_max`) se o preço subiu, sem cobrar nada.
- **Erros sempre no mesmo formato:**

  ```json
  { "error": { "code": "insufficient_balance", "message": "Saldo insuficiente... Nada foi cobrado." } }
  ```

  Compare o `code`, nunca a mensagem. A mensagem termina dizendo o que houve com o dinheiro: **"Nada foi cobrado."** ou **"O valor voltou para o seu saldo."**

| HTTP | `code` | O que fazer |
|---|---|---|
| 402 | `insufficient_balance` | Coloque saldo por Pix |
| 409 | `no_numbers` | Sem estoque agora: tente outro país |
| 409 | `price_above_max` / `price_changed` | O preço mudou: consulte `/prices` de novo |
| 409 | `idempotency_conflict` | Essa `Idempotency-Key` já pertence a outra compra: gere uma nova |
| 409 | `cancel_too_early` | Ainda dentro da espera mínima para cancelar: aguarde |
| 5xx | — | Falha passageira: repita **com a mesma** `Idempotency-Key` |

## Já tem um bot para SMS-Activate?

Aponte-o para `https://dogsms.app/stubs/handler_api.php` e ele funciona sem alteração: mesmo protocolo, mesmas respostas em texto. A única diferença é que os preços saem em reais.

## English

Ready-to-run examples for the [DogSMS API](https://dogsms.app/docs): virtual numbers to receive SMS verification codes, with automatic refunds when no SMS arrives. Balances and prices are in Brazilian reais (BRL), top-ups via Pix. Run any example without `--comprar` ("buy") to only check balance and price; nothing is charged.

## Licença

[MIT](LICENSE)
