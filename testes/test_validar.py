"""Cada teste estraga a agenda de um jeito e confere se o validador percebe.

Rodar: python3 -m unittest discover -s testes -v
"""
import copy
import datetime as dt
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from validar import BRT, validar  # noqa: E402

AGORA = dt.datetime(2026, 12, 24, 12, 0, tzinfo=BRT)
SEGUINDO = {"seguindo": [{"id": "palmeiras", "nivel": "meu_time"}, {"id": "futebol", "nivel": "normal"},
                         {"id": "tenis", "nivel": "silenciar"}]}
TIMES = {"Palmeiras": {}, "Santos": {}}
EVENTO = {
    "id": "jogo-1", "esporte": "futebol", "competicao": "Brasileirão", "titulo": "Palmeiras x Santos",
    "times": ["Palmeiras", "Santos"], "inicio": "2026-12-28T16:00:00-03:00", "horario_definido": True,
    "situacao": "agendado", "inicio_anterior": None,
    "onde_assistir": [{"canal": "TV Globo", "tipo": "tv_aberta", "gratis": True},
                      {"canal": "Prime Video", "tipo": "streaming", "gratis": False, "servico": "prime_video"}],
    "status_canal": "confirmado", "origem_canal": "ge.globo, 23/12", "meu_time": True, "pontos": 6,
    "motivos": ["meu time"], "por_que_vale": ["Clássico"], "interesses": ["palmeiras"], "monogramas": ["PAL", "SAN"],
}


class TestValidar(unittest.TestCase):
    def rodar(self, **mudancas):
        extra = mudancas.pop("extra", [])
        e = {**copy.deepcopy(EVENTO), **mudancas}
        agenda = {"versao": 2, "atualizado_em": "2026-12-24T06:00:00-03:00",
                  "proxima_atualizacao": "2026-12-27T06:00:00-03:00", "fontes": ["https://exemplo.com"],
                  "janela": {"de": "2026-12-24", "ate": "2027-01-23"}, "eventos": [e] + extra}
        return validar(agenda, SEGUINDO, TIMES, AGORA)

    def espera_erro(self, trecho, **mudancas):
        erros, _ = self.rodar(**mudancas)
        self.assertTrue(any(trecho in t for t in erros), f"esperava erro com '{trecho}', veio {erros}")

    def espera_aviso(self, trecho, **mudancas):
        erros, avisos = self.rodar(**mudancas)
        self.assertEqual(erros, [])
        self.assertTrue(any(trecho in t for t in avisos), f"esperava aviso com '{trecho}', veio {avisos}")

    def test_agenda_boa_passa_limpa(self):
        self.assertEqual(self.rodar(), ([], []))

    def test_sem_horario_definido_passa(self):
        self.assertEqual(self.rodar(inicio="2026-12-28", horario_definido=False), ([], []))

    def test_campo_vazio_que_derruba_o_app(self):
        for campo in ("titulo", "monogramas", "onde_assistir", "pontos", "situacao", "times"):
            with self.subTest(campo):
                self.espera_erro("recusaria a agenda inteira", **{campo: None})

    def test_datas(self):
        for ruim in ("2026-12-28T16:00:00Z", "2026-12-28 16:00", "2026-02-30T16:00:00-03:00", "a definir"):
            with self.subTest(ruim):
                self.espera_erro("fora do formato", inicio=ruim)

    def test_id_repetido(self):
        self.espera_erro("id repetido", extra=[copy.deepcopy(EVENTO)])

    def test_mesmo_jogo_com_ids_diferentes(self):
        self.espera_erro("mesmo jogo", extra=[{**copy.deepcopy(EVENTO), "id": "jogo-2", "titulo": "Santos x Palmeiras",
                                               "times": ["Santos", "Palmeiras"]}])

    def test_confirmado_sem_origem(self):
        self.espera_erro("sem a origem", origem_canal=None)

    def test_confirmado_sem_canal(self):
        self.espera_erro("confirmado sem canal", onde_assistir=[])

    def test_pago_com_selo_gratis(self):
        self.espera_erro("selo de grátis", onde_assistir=[
            {"canal": "Disney+", "tipo": "streaming", "gratis": True, "servico": "espn_disney"}])

    def test_tv_aberta_como_paga(self):
        self.espera_erro("está como pago", onde_assistir=[{"canal": "SBT", "tipo": "tv_aberta", "gratis": False}])

    def test_interesse_desconhecido(self):
        self.espera_erro("não está na lista", interesses=["curling"])

    def test_interesse_silenciado(self):
        self.espera_erro("silenciado", interesses=["tenis"], meu_time=False)

    def test_meu_time_incoerente(self):
        self.espera_erro("não bate com os interesses", meu_time=False)

    def test_alterado_sem_horario_anterior(self):
        self.espera_erro("sem o horário anterior", situacao="alterado")

    def test_time_sem_cadastro(self):
        self.espera_erro("times.json", times=["Palmeiras", "Santos FC"])

    def test_esporte_novo_sem_categoria(self):
        self.espera_erro("precisa de categoria", esporte="judo", times=[])

    def test_avisos(self):
        self.espera_aviso("já terminou", inicio="2026-12-20T16:00:00-03:00")
        self.espera_aviso("motivos ainda dizem", motivos=["dá pra ver (TV Globo, previsto)"])
        self.espera_aviso("abaixo da régua", interesses=["futebol"], meu_time=False, pontos=1)


if __name__ == "__main__":
    unittest.main()
