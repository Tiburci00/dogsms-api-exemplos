#!/usr/bin/env node
/**
 * Compra um número na DogSMS e espera o código do SMS chegar.
 *
 *   node comprar-e-receber.mjs whatsapp BR            # só mostra saldo e preço
 *   node comprar-e-receber.mjs whatsapp BR --comprar  # compra de verdade
 *
 * Requer Node 18+ (fetch nativo). Sem dependências.
 * A chave vem da variável DOGSMS_API_KEY (crie em dogsms.app → Painel → API).
 */
import { randomUUID } from 'node:crypto'

const BASE = process.env.DOGSMS_BASE_URL ?? 'https://dogsms.app/api/v1'
const CHAVE = process.env.DOGSMS_API_KEY
const [servico = 'whatsapp', pais = 'BR', ...flags] = process.argv.slice(2)
const COMPRAR = flags.includes('--comprar')
const INTERVALO_MS = 5_000

if (!CHAVE) {
  console.error('Defina DOGSMS_API_KEY com a sua chave (dogsms.app → Painel → API).')
  process.exit(1)
}

class ErroDogSMS extends Error {
  constructor(status, code, message) {
    super(message)
    this.status = status
    this.code = code
  }
}

/** Chamada à API. Erros saem sempre como { error: { code, message } }. */
async function api(metodo, caminho, { corpo, cabecalhos } = {}) {
  const resposta = await fetch(BASE + caminho, {
    method: metodo,
    headers: {
      Authorization: `Bearer ${CHAVE}`,
      ...(corpo ? { 'Content-Type': 'application/json' } : {}),
      ...cabecalhos,
    },
    body: corpo ? JSON.stringify(corpo) : undefined,
  })
  const json = await resposta.json().catch(() => null)
  if (!resposta.ok) {
    // Compare o `code`, nunca a mensagem: a redação pode mudar.
    throw new ErroDogSMS(
      resposta.status,
      json?.error?.code ?? `http_${resposta.status}`,
      json?.error?.message ?? resposta.statusText,
    )
  }
  return json
}

const reais = (centavos) => (centavos / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms))

/**
 * Compra com repetição segura.
 *
 * A mesma Idempotency-Key vai em TODA tentativa: se a resposta se perdeu na
 * rede, repetir devolve o mesmo pedido (HTTP 200, `repeated: true`) em vez de
 * comprar outro. Só se repete o que pode ser falha passageira (rede ou 5xx).
 */
async function comprar(maxPrecoCents) {
  const chaveIdempotencia = randomUUID()
  for (let tentativa = 1; ; tentativa++) {
    try {
      return await api('POST', '/activations', {
        corpo: { service: servico, country: pais, max_price_cents: maxPrecoCents },
        cabecalhos: { 'Idempotency-Key': chaveIdempotencia },
      })
    } catch (erro) {
      const passageiro = !(erro instanceof ErroDogSMS) || erro.status >= 500
      if (!passageiro || tentativa === 3) throw erro
      await esperar(1_000 * tentativa)
    }
  }
}

async function principal() {
  const { balance_cents } = await api('GET', '/balance')
  const consulta = new URLSearchParams({ service: servico, country: pais })
  const { data } = await api('GET', `/prices?${consulta}`)
  const oferta = data[0]

  console.log(`Saldo: ${reais(balance_cents)}`)
  if (!oferta || oferta.available === 0) {
    console.log(`Sem números de ${servico} em ${pais} agora. Tente outro país.`)
    return 0
  }
  console.log(`${servico} / ${pais}: ${reais(oferta.price_cents)} (${oferta.available} disponíveis)`)

  if (!COMPRAR) {
    console.log('Nada foi comprado. Rode de novo com --comprar para comprar de verdade.')
    return 0
  }

  // max_price_cents = o preço que acabamos de ver: se subir, a compra é
  // recusada (`price_above_max`) e nada é cobrado.
  let ativacao = await comprar(oferta.price_cents)
  console.log(`Número: +${ativacao.phone}  (pedido ${ativacao.id})`)
  console.log('Use o número no app e peça o código por SMS. Aguardando...')

  const prazo = ativacao.expires_at ? Date.parse(ativacao.expires_at) : Date.now() + 20 * 60_000
  while (Date.now() < prazo) {
    await esperar(INTERVALO_MS)
    ativacao = await api('GET', `/activations/${ativacao.id}`)

    const codigo = ativacao.messages.find((m) => m.code)?.code
    if (codigo) {
      console.log(`Código: ${codigo}`)
      // Encerrar avisa que você terminou e libera o número.
      await api('POST', `/activations/${ativacao.id}/finish`)
      return 0
    }
    if (['CANCELED', 'EXPIRED', 'FAILED'].includes(ativacao.status)) {
      console.log(`O pedido terminou como ${ativacao.status}. O valor volta para o seu saldo.`)
      return 1
    }
  }

  // O prazo acabou sem SMS: cancelar devolve o valor integral.
  // Repetir o cancelamento é inofensivo (`repeated: true`).
  try {
    const r = await api('POST', `/activations/${ativacao.id}/cancel`)
    console.log(`Nenhum SMS chegou. ${reais(r.refunded_cents ?? 0)} voltaram para o seu saldo.`)
  } catch (erro) {
    console.log(`Nenhum SMS chegou. O pedido será reembolsado automaticamente (${erro.code}).`)
  }
  return 1
}

// `process.exitCode` em vez de `process.exit()`: sair à força com conexões do
// fetch ainda abertas derruba o Node no Windows com um "Assertion failed".
principal()
  .then((codigoSaida) => {
    process.exitCode = codigoSaida
  })
  .catch((erro) => {
    if (erro instanceof ErroDogSMS) {
      console.error(`Erro ${erro.status} ${erro.code}: ${erro.message}`)
    } else {
      console.error(erro)
    }
    process.exitCode = 1
  })
