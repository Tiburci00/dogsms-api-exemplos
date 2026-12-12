#!/usr/bin/env bash
#
# As chamadas da API DogSMS com curl, uma por bloco. Copie a que precisar.
# Antes:  export DOGSMS_API_KEY=sk_live_...
#
# Os blocos 4 em diante mexem em dinheiro de verdade: por isso o script para
# antes deles. Rode-os à mão.
set -euo pipefail

BASE="https://dogsms.app/api/v1"
AUTH="Authorization: Bearer ${DOGSMS_API_KEY:?defina DOGSMS_API_KEY}"

# 1. Saldo (centavos de real: 1050 = R$ 10,50)
curl -sS "$BASE/balance" -H "$AUTH"; echo

# 2. Serviços e países disponíveis
curl -sS "$BASE/services" -H "$AUTH" | head -c 400; echo
curl -sS "$BASE/countries" -H "$AUTH" | head -c 400; echo

# 3. Preço e estoque de um serviço num país
curl -sS "$BASE/prices?service=whatsapp&country=BR" -H "$AUTH"; echo

exit 0  # ---- daqui para baixo cobra de verdade: rode à mão ----

# 4. Comprar. A Idempotency-Key é obrigatória: repita a MESMA em toda
#    tentativa da mesma compra (nunca cobra duas vezes) e use uma NOVA para
#    cada compra diferente. max_price_cents protege contra aumento de preço.
CHAVE_COMPRA="$(uuidgen 2>/dev/null || cat /proc/sys/kernel/random/uuid)"
curl -sS -X POST "$BASE/activations" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: $CHAVE_COMPRA" \
  -d '{"service":"whatsapp","country":"BR","max_price_cents":1500}'; echo

ID="cole_aqui_o_id_do_pedido"

# 5. Consultar o pedido a cada ~5 s: `messages` deixa de ser vazio quando o SMS chega
curl -sS "$BASE/activations/$ID" -H "$AUTH"; echo

# 6. Pedir outro SMS no mesmo número (sem custo)
curl -sS -X POST "$BASE/activations/$ID/resend" -H "$AUTH"; echo

# 7a. Recebeu o código: encerrar
curl -sS -X POST "$BASE/activations/$ID/finish" -H "$AUTH"; echo

# 7b. Não recebeu: cancelar e receber o valor de volta
#     (há uma espera mínima; antes dela a resposta é `cancel_too_early`)
curl -sS -X POST "$BASE/activations/$ID/cancel" -H "$AUTH"; echo
