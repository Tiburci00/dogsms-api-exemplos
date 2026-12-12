#!/usr/bin/env python3
"""
Compra um número na DogSMS e espera o código do SMS chegar.

    python comprar_e_receber.py whatsapp BR            # só mostra saldo e preço
    python comprar_e_receber.py whatsapp BR --comprar  # compra de verdade

Requer Python 3.8+. Só biblioteca padrão, sem dependências.
A chave vem da variável DOGSMS_API_KEY (crie em dogsms.app → Painel → API).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime

BASE = os.environ.get("DOGSMS_BASE_URL", "https://dogsms.app/api/v1")
CHAVE = os.environ.get("DOGSMS_API_KEY")
INTERVALO_S = 5


class ErroDogSMS(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def api(metodo, caminho, corpo=None, cabecalhos=None):
    """Chamada à API. Erros saem sempre como {"error": {"code", "message"}}."""
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(BASE + caminho, data=dados, method=metodo)
    req.add_header("Authorization", f"Bearer {CHAVE}")
    # Identifique o seu cliente: o User-Agent padrão do urllib ("Python-urllib")
    # é barrado pela proteção contra robôs da Cloudflare (erro 1010).
    req.add_header("User-Agent", "dogsms-exemplos-python/1.0")
    if dados is not None:
        req.add_header("Content-Type", "application/json")
    for nome, valor in (cabecalhos or {}).items():
        req.add_header(nome, valor)
    try:
        with urllib.request.urlopen(req, timeout=30) as resposta:
            return json.loads(resposta.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            erro = json.loads(e.read()).get("error", {})
        except ValueError:
            erro = {}
        # Compare o `code`, nunca a mensagem: a redação pode mudar.
        raise ErroDogSMS(e.code, erro.get("code", f"http_{e.code}"), erro.get("message", e.reason))


def reais(centavos):
    return f"R$ {centavos / 100:.2f}".replace(".", ",")


def comprar(servico, pais, max_preco_cents):
    """
    Compra com repetição segura.

    A mesma Idempotency-Key vai em TODA tentativa: se a resposta se perdeu na
    rede, repetir devolve o mesmo pedido (HTTP 200, "repeated": true) em vez de
    comprar outro. Só se repete o que pode ser falha passageira (rede ou 5xx).
    """
    chave_idempotencia = str(uuid.uuid4())
    for tentativa in range(1, 4):
        try:
            return api(
                "POST",
                "/activations",
                corpo={"service": servico, "country": pais, "max_price_cents": max_preco_cents},
                cabecalhos={"Idempotency-Key": chave_idempotencia},
            )
        except ErroDogSMS as e:
            if e.status < 500 or tentativa == 3:
                raise
        except urllib.error.URLError:
            if tentativa == 3:
                raise
        time.sleep(tentativa)


def principal():
    if not CHAVE:
        print("Defina DOGSMS_API_KEY com a sua chave (dogsms.app → Painel → API).", file=sys.stderr)
        return 1

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    servico = args[0] if len(args) > 0 else "whatsapp"
    pais = args[1] if len(args) > 1 else "BR"
    comprar_de_verdade = "--comprar" in sys.argv

    saldo = api("GET", "/balance")["balance_cents"]
    consulta = urllib.parse.urlencode({"service": servico, "country": pais})
    ofertas = api("GET", f"/prices?{consulta}")["data"]

    print(f"Saldo: {reais(saldo)}")
    if not ofertas or ofertas[0]["available"] == 0:
        print(f"Sem números de {servico} em {pais} agora. Tente outro país.")
        return 0
    oferta = ofertas[0]
    print(f"{servico} / {pais}: {reais(oferta['price_cents'])} ({oferta['available']} disponíveis)")

    if not comprar_de_verdade:
        print("Nada foi comprado. Rode de novo com --comprar para comprar de verdade.")
        return 0

    # max_price_cents = o preço que acabamos de ver: se subir, a compra é
    # recusada ("price_above_max") e nada é cobrado.
    ativacao = comprar(servico, pais, oferta["price_cents"])
    print(f"Número: +{ativacao['phone']}  (pedido {ativacao['id']})")
    print("Use o número no app e peça o código por SMS. Aguardando...")

    if ativacao.get("expires_at"):
        prazo = datetime.fromisoformat(ativacao["expires_at"].replace("Z", "+00:00")).timestamp()
    else:
        prazo = time.time() + 20 * 60

    while time.time() < prazo:
        time.sleep(INTERVALO_S)
        ativacao = api("GET", f"/activations/{ativacao['id']}")

        codigo = next((m["code"] for m in ativacao["messages"] if m.get("code")), None)
        if codigo:
            print(f"Código: {codigo}")
            # Encerrar avisa que você terminou e libera o número.
            api("POST", f"/activations/{ativacao['id']}/finish")
            return 0
        if ativacao["status"] in ("CANCELED", "EXPIRED", "FAILED"):
            print(f"O pedido terminou como {ativacao['status']}. O valor volta para o seu saldo.")
            return 1

    # O prazo acabou sem SMS: cancelar devolve o valor integral.
    # Repetir o cancelamento é inofensivo ("repeated": true).
    try:
        r = api("POST", f"/activations/{ativacao['id']}/cancel")
        print(f"Nenhum SMS chegou. {reais(r.get('refunded_cents', 0))} voltaram para o seu saldo.")
    except ErroDogSMS as e:
        print(f"Nenhum SMS chegou. O pedido será reembolsado automaticamente ({e.code}).")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except ErroDogSMS as e:
        print(f"Erro {e.status} {e.code}: {e}", file=sys.stderr)
        sys.exit(1)
