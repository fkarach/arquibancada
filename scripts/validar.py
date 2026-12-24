"""Confere a agenda antes de publicar. Uso: python3 scripts/validar.py [pasta-dados]

ERRO  = não publicar: o app recusa o arquivo inteiro, quebra a tela ou mostra informação falsa.
AVISO = pode publicar, mas vale olhar.
Sai com código 1 se houver pelo menos um ERRO.
"""
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict

TIPOS = {"tv_aberta", "youtube", "streaming", "tv_fechada", "ppv"}
STATUS = {"confirmado", "previsto", "desconhecido"}
SITUACOES = {"agendado", "alterado", "adiado"}
ESPORTES_COM_BOLINHA = {"futebol", "nfl", "nba", "f1", "mma", "esqui"}
PAGOS = {"espn_disney", "hbo_max", "league_pass", "nfl_game_pass", "netflix", "prime_video",
         "paramount_plus", "globoplay", "onefootball", "tnt", "premiere"}
# Campos que o app não aceita vazios (null): um só derruba a agenda inteira.
NAO_NULOS = {"id": str, "esporte": str, "titulo": str, "inicio": str, "competicao": str, "monogramas": list,
             "horario_definido": bool, "situacao": str, "onde_assistir": list, "status_canal": str,
             "meu_time": bool, "pontos": int, "motivos": list, "por_que_vale": list, "times": list,
             "interesses": list}
OBRIGATORIOS = {"id", "esporte", "titulo", "inicio", "interesses", "status_canal"}
BRT = dt.timezone(dt.timedelta(hours=-3))
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}-03:00")


def _tipo_ok(valor, tipo):
    if tipo is int:
        return isinstance(valor, int) and not isinstance(valor, bool)
    return isinstance(valor, tipo)


def validar(agenda, seguindo, times, agora=None):
    """Devolve (erros, avisos), cada um uma lista de textos."""
    erros, avisos = [], []
    agora = agora or dt.datetime.now(BRT)
    if agenda.get("versao") != 2:
        erros.append("versao do arquivo deveria ser 2")
    eventos = agenda.get("eventos")
    if not isinstance(eventos, list) or not eventos:
        return erros + ["agenda sem eventos"], avisos
    interesses = {i["id"]: i for i in seguindo.get("seguindo", [])}

    for chave in ("atualizado_em", "proxima_atualizacao"):
        try:
            dt.datetime.fromisoformat(agenda[chave])
        except (KeyError, TypeError, ValueError):
            erros.append(f"{chave} ausente ou com data inválida")
    if not agenda.get("fontes"):
        avisos.append("arquivo sem fontes")

    for ident, n in Counter(e.get("id") for e in eventos).items():
        if n > 1:
            erros.append(f"{ident}: id repetido {n} vezes")

    jogos = defaultdict(list)
    for e in eventos:
        quem = e.get("id") or e.get("titulo") or "evento sem id"
        ruim = False
        for campo in OBRIGATORIOS:
            if campo not in e:
                erros.append(f"{quem}: falta o campo {campo}")
                ruim = True
        for campo, tipo in NAO_NULOS.items():
            if campo in e and not _tipo_ok(e[campo], tipo):
                erros.append(f"{quem}: {campo} está vazio ou com tipo errado (o app recusaria a agenda inteira)")
                ruim = True
        if ruim:
            continue

        # Data e horário
        definido = e.get("horario_definido", True)
        try:
            dia = dt.date.fromisoformat(e["inicio"][:10])
            if definido:
                if not ISO.fullmatch(e["inicio"]):
                    raise ValueError
                inicio = dt.datetime.fromisoformat(e["inicio"])
            else:
                inicio = dt.datetime.combine(dia, dt.time(23, 59), BRT)
        except ValueError:
            erros.append(f"{quem}: início '{e['inicio']}' fora do formato de Brasília (o app quebraria)")
            continue
        if definido and inicio < agora - dt.timedelta(hours=36):
            avisos.append(f"{quem}: já terminou e continua no arquivo")
        janela = agenda.get("janela") or {}
        if janela.get("ate") and e["inicio"][:10] > janela["ate"]:
            avisos.append(f"{quem}: depois do fim da janela ({janela['ate']})")
        if e.get("situacao", "agendado") not in SITUACOES:
            erros.append(f"{quem}: situacao '{e['situacao']}' não existe")
        if e.get("situacao") == "alterado" and not e.get("inicio_anterior"):
            erros.append(f"{quem}: marcado como alterado sem o horário anterior")

        # Canal
        onde, status = e.get("onde_assistir", []), e["status_canal"]
        if status not in STATUS:
            erros.append(f"{quem}: status_canal '{status}' não existe")
        if status == "confirmado" and not (onde and e.get("origem_canal")):
            erros.append(f"{quem}: canal confirmado sem canal ou sem a origem da confirmação")
        if status == "previsto" and not e.get("origem_canal"):
            avisos.append(f"{quem}: canal previsto sem dizer de onde veio")
        if status == "confirmado" and any("previsto" in m for m in e.get("motivos", [])):
            avisos.append(f"{quem}: canal confirmado, mas os motivos ainda dizem 'previsto'")
        viu_pago = False
        for o in onde:
            if not isinstance(o, dict) or not isinstance(o.get("canal"), str) or not o["canal"].strip():
                erros.append(f"{quem}: opção de onde assistir sem nome de canal")
                continue
            if o.get("tipo") not in TIPOS:
                erros.append(f"{quem}: tipo de canal '{o.get('tipo')}' não existe")
            if not isinstance(o.get("gratis"), bool):
                erros.append(f"{quem}: {o['canal']} sem dizer se é grátis")
            elif o["gratis"] and (o.get("servico") in PAGOS or o.get("tipo") in {"ppv", "tv_fechada"}):
                erros.append(f"{quem}: {o['canal']} é pago e está com selo de grátis")
            elif not o["gratis"] and o.get("tipo") == "tv_aberta":
                erros.append(f"{quem}: {o['canal']} é TV aberta e está como pago")
            if o.get("gratis") and viu_pago:
                avisos.append(f"{quem}: opção grátis deveria vir antes das pagas")
            viu_pago = viu_pago or not o.get("gratis")

        # Interesses
        if not e["interesses"]:
            erros.append(f"{quem}: sem nenhum interesse")
        for i in e["interesses"]:
            if i not in interesses:
                erros.append(f"{quem}: interesse '{i}' não está na lista do Felipe")
        niveis = {interesses[i]["nivel"] for i in e["interesses"] if i in interesses}
        if niveis and e.get("meu_time", False) != ("meu_time" in niveis):
            erros.append(f"{quem}: meu_time não bate com os interesses")
        if niveis == {"silenciar"}:
            erros.append(f"{quem}: só tem interesse silenciado")
        if niveis == {"normal"} and e.get("pontos", 0) < 2:
            avisos.append(f"{quem}: abaixo da régua ({e.get('pontos', 0)} pontos)")

        # Categoria e times
        if e["esporte"] not in ESPORTES_COM_BOLINHA:
            cat = e.get("categoria")
            if not isinstance(cat, dict) or not all(isinstance(cat.get(k), str) and cat[k] for k in ("chave", "sigla", "rotulo")):
                erros.append(f"{quem}: esporte '{e['esporte']}' precisa de categoria completa")
        elif e.get("categoria") is not None and not all(k in e["categoria"] for k in ("chave", "sigla", "rotulo")):
            erros.append(f"{quem}: categoria incompleta")
        for t in e.get("times", []):
            if t not in times:
                erros.append(f"{quem}: time '{t}' não está em times.json (sem logo)")
            if t not in e["titulo"]:
                avisos.append(f"{quem}: time '{t}' não aparece no título")
        if len(e.get("times", [])) == 2:
            jogos[(frozenset(e["times"]), e["inicio"][:10], e["esporte"])].append(quem)
        if not e.get("por_que_vale"):
            avisos.append(f"{quem}: sem 'por que vale'")

    for (par, dia, _), ids in jogos.items():
        if len(ids) > 1:
            erros.append(f"{' x '.join(sorted(par))} em {dia}: mesmo jogo cadastrado {len(ids)} vezes ({', '.join(ids)})")
    return erros, avisos


def main():
    pasta = sys.argv[1] if len(sys.argv) > 1 else "dados"
    try:
        agenda, seguindo, times = (json.load(open(f"{pasta}/{n}.json", encoding="utf-8"))
                                   for n in ("agenda", "seguindo", "times"))
    except (OSError, ValueError) as falha:
        sys.exit(f"ERRO: não consegui abrir os dados: {falha}")
    erros, avisos = validar(agenda, seguindo, times.get("times", times))
    for t in erros:
        print("ERRO ", t)
    for t in avisos:
        print("AVISO", t)
    c = Counter(e.get("status_canal") for e in agenda.get("eventos", []))
    print(f"\n{len(agenda.get('eventos', []))} eventos | canais: {c['confirmado']} confirmados, "
          f"{c['previsto']} previstos, {c['desconhecido']} desconhecidos | {len(erros)} erros, {len(avisos)} avisos")
    sys.exit(1 if erros else 0)


if __name__ == "__main__":
    main()
