import hashlib
import os
import time

import pytest

from lara_search.nucleo import indice, registro
from lara_search.nucleo.indexador import Indexador, processar, varrer
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.nucleo.leitor import Leitor

from .conftest import indexar
from .gerar_ficticios import gerar, word


@pytest.fixture
def con(tmp_path):
    c = indice.abrir(tmp_path / "i.db")
    yield c
    c.close()


def pendentes(con):
    return con.execute("SELECT count(*) FROM arquivos WHERE pendente").fetchone()[0]


def test_so_processa_o_que_mudou(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    word(docs / "b.docx", ["Bernardino"])
    indexar(con, docs)
    varrer(con, [str(docs)])
    assert pendentes(con) == 0
    word(docs / "a.docx", ["Adalberto mudou"])
    (docs / "b.docx").unlink()
    varrer(con, [str(docs)])
    assert pendentes(con) == 1
    indexar(con, docs)
    assert buscar(con, "adalberto")[0] == 1
    assert buscar(con, "anacleto")[0] == 0 and buscar(con, "bernardino")[0] == 0


def test_retoma_de_onde_parou(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for i in range(6):
        word(docs / f"{i}.docx", ["Retomada"])
    varrer(con, [str(docs)])
    l = Leitor()
    vezes = iter(range(100))
    processar(con, [l], lambda: next(vezes) >= 3)
    l.encerrar()
    assert 0 < pendentes(con) < 6
    indexar(con, docs)
    assert buscar(con, "retomada")[0] == 6


def test_pasta_fora_do_ar_nao_apaga_o_indice(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    indexar(con, docs)
    docs.rename(tmp_path / "outra")
    assert not varrer(con, [str(docs)])
    assert buscar(con, "anacleto")[0] == 1


@pytest.mark.skipif(os.name == "nt", reason="permissões do Mac")
def test_subpasta_sem_acesso_preserva_o_indice(con, tmp_path):
    sub = tmp_path / "docs" / "sub"
    sub.mkdir(parents=True)
    word(sub / "a.docx", ["Anacleto"])
    indexar(con, tmp_path / "docs")
    sub.chmod(0)
    try:
        varrer(con, [str(tmp_path / "docs")])
    finally:
        sub.chmod(0o700)
    assert buscar(con, "anacleto")[0] == 1


def _servir_com_defeito(canal):
    while True:
        caminho = os.path.basename(canal.recv()[1])
        if "trava" in caminho:
            time.sleep(60)
        if "cai" in caminho:
            os._exit(1)
        canal.send(("erro", "vazio"))


def test_leitor_que_trava_ou_cai_nao_para_a_fila(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for n in ("trava", "cai", "normal"):
        (docs / f"{n}.pdf").write_bytes(b"x")
    varrer(con, [str(docs)])
    l = Leitor(tempo_limite=3, servir=_servir_com_defeito)
    processar(con, [l])
    l.encerrar()
    assert dict(map(tuple, con.execute("SELECT nome, motivo FROM arquivos"))) == {"trava.pdf": "tempo", "cai.pdf": "travou", "normal.pdf": "vazio"}


def test_nunca_altera_os_arquivos(con, tmp_path):
    docs = tmp_path / "docs"
    gerar(docs)

    def foto():
        return {p: (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns) for p in docs.rglob("*") if p.is_file()}

    antes = foto()
    indexar(con, docs)
    assert foto() == antes


def test_registro_sem_dados_pessoais(tmp_path):
    registro.configurar(tmp_path)
    try:
        raise ValueError("João Silva 123.456.789-09")
    except ValueError as e:
        registro.excecao("teste", e)
    texto = (tmp_path / "registro.txt").read_text("utf-8")
    registro._arquivo = None
    assert "ValueError" in texto and "João" not in texto and "123" not in texto


def test_processo_completo(tmp_path):
    docs, dados = tmp_path / "docs", tmp_path / "dados"
    dados.mkdir()
    gerar(docs)
    indice.abrir(dados / "indice.db").close()
    ix = Indexador(dados, str(docs))
    try:
        fim = time.time() + 60
        while time.time() < fim and not (ix.conferir()["fase"] == "pronto" and ix.andamento["total"]):
            time.sleep(0.1)
        assert ix.andamento["fase"] == "pronto" and ix.andamento["pendentes"] == 0 and ix.andamento["erros"] == 7
        con = indice.abrir(dados / "indice.db", leitura=True)
        assert buscar(con, "12345678909")[0] == 8
        con.close()
    finally:
        ix.encerrar()
    log = (dados / "registro.txt").read_text("utf-8")
    assert "motivo=senha" in log and "docx" not in log and "João" not in log


def _discos(tmp_path):
    raizes = [tmp_path / "c", tmp_path / "d"]
    for r, nome in zip(raizes, ("Anacleto", "Bernardino")):
        (r / "sub").mkdir(parents=True)
        word(r / "sub" / "a.docx", [nome])
    return [str(r) for r in raizes]


def _ler_pendentes(con, avisar=lambda onde: None):
    l = Leitor()
    try:
        processar(con, [l], avisar=avisar)
    finally:
        l.encerrar()


def test_le_todos_os_discos_e_diz_onde_esta(con, tmp_path, monkeypatch):
    monkeypatch.setattr("lara_search.nucleo.indexador.INTERVALO", -1)  # avisa em toda pasta
    raizes = _discos(tmp_path)
    onde = []
    assert varrer(con, raizes, avisar=onde.append)
    assert onde == [raizes[0], os.path.join(raizes[0], "sub"), raizes[1], os.path.join(raizes[1], "sub")]
    assert buscar(con, "", Filtro(nome="a.docx"))[0] == 2  # já dá para achar pelo nome
    assert buscar(con, "anacleto")[0] == 0
    onde.clear()
    _ler_pendentes(con, onde.append)
    assert set(onde) == {os.path.join(r, "sub") for r in raizes}
    assert buscar(con, "anacleto")[0] == 1 and buscar(con, "bernardino")[0] == 1


def test_disco_desligado_continua_no_indice(con, tmp_path):
    c, d = _discos(tmp_path)
    varrer(con, [c, d])
    _ler_pendentes(con)
    os.rename(d, d + "_fora")
    assert varrer(con, [c, d])  # não respondeu
    assert varrer(con, [c], ausentes=[d])  # nem aparece mais na lista
    assert buscar(con, "bernardino")[0] == 1
    assert varrer(con, [c])  # escolheu procurar só em um lugar
    assert buscar(con, "bernardino")[0] == 0


def test_pastas_do_sistema_ficam_de_fora(con, tmp_path):
    for n in ("Windows", "AppData", "Contratos/AppData", "Contratos/Windows"):
        (tmp_path / "c" / n).mkdir(parents=True)
        word(tmp_path / "c" / n / "a.docx", ["x"])
    c = str(tmp_path / "c")
    varrer(con, [c], ignoradas=({os.path.normcase(os.path.join(c, "Windows"))}, {"appdata"}))
    assert [r[0] for r in con.execute("SELECT pasta FROM arquivos")] == [os.path.join(c, "Contratos", "Windows")]


def test_arquivo_que_foi_para_a_nuvem_nao_perde_o_texto(con, tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    indexar(con, docs)
    con.execute("UPDATE arquivos SET versao_leitor = -1")
    monkeypatch.setattr("lara_search.nucleo.indexador.so_na_nuvem", lambda st: True)
    varrer(con, [str(docs)])
    assert pendentes(con) == 0 and buscar(con, "anacleto")[0] == 1
    # E quem estava só na nuvem é lido quando volta para o computador.
    con.execute("UPDATE arquivos SET estado = 'erro', motivo = 'nuvem'")
    monkeypatch.setattr("lara_search.nucleo.indexador.so_na_nuvem", lambda st: False)
    varrer(con, [str(docs)])
    assert pendentes(con) == 1


def test_leitor_nao_abre_arquivo_da_nuvem(tmp_path, monkeypatch):
    from lara_search.nucleo import leitor

    word(tmp_path / "a.docx", ["Anacleto"])
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr("lara_search.plataforma.so_na_nuvem", lambda st: True)
    monkeypatch.setattr("lara_search.nucleo.leitores.ler", lambda c: pytest.fail("abriu o arquivo"))
    respostas = []

    class Canal:
        pedidos = [("ler", str(tmp_path / "a.docx"), {})]
        send = staticmethod(respostas.append)

        def recv(self):
            if not self.pedidos:
                raise EOFError
            return self.pedidos.pop()

    leitor._servir(Canal())
    assert respostas == [("erro", "nuvem")]


def test_sem_pasta_escolhida_le_o_computador_inteiro(tmp_path, monkeypatch):
    """O processo de verdade, mas com dois discos de mentira no lugar dos do computador."""
    from types import SimpleNamespace

    from lara_search.nucleo import indexador

    c, d = _discos(tmp_path)
    lista = [{"id": "1", "raiz": c, "nome": "C"}, {"id": "2", "raiz": d, "nome": "D"}]
    monkeypatch.setattr(indexador, "discos", lambda: lista)
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr(indexador.mp, "parent_process", lambda: SimpleNamespace(is_alive=lambda: True))
    dados = tmp_path / "dados"
    dados.mkdir()
    avisos = []

    class Canal:
        saiu = False
        send = staticmethod(avisos.append)

        def poll(self, tempo=0):
            return not self.saiu and bool(avisos) and avisos[-1]["fase"] == "pronto"

        def recv(self):
            self.saiu = True
            return ("sair",)

    indexador._rodar(str(dados), Canal(), None)
    registro._arquivo = None
    assert avisos[-1]["total"] == 2 and avisos[-1]["pasta"] is None and avisos[-1]["discos"] == lista
    assert {a["onde"] for a in avisos if a["fase"] == "lendo" and a["onde"]} <= {os.path.join(r, "sub") for r in (c, d)}
    lista = lista[:1]  # o segundo disco foi desligado
    os.rename(d, d + "_fora")
    avisos.clear()
    indexador._rodar(str(dados), Canal(), None)
    registro._arquivo = None
    assert avisos[-1]["total"] == 2


def _servir_em_uso(canal):
    while True:
        canal.recv()
        canal.send(("erro", "em_uso"))




def _com_leitor(con, servir):
    l = Leitor(servir=servir)
    try:
        processar(con, [l])
    finally:
        l.encerrar()


@pytest.mark.parametrize("motivo", ["em_uso", "sumiu", "nuvem"])
def test_erro_temporario_preserva_texto_e_ocr(con, tmp_path, motivo):
    docs = tmp_path / "docs"
    gerar(docs)
    indexar(con, docs)
    id_, nome, escaneado = con.execute("SELECT id, nome, paginas_ocr FROM arquivos WHERE nome = 'Documento escaneado.pdf'").fetchone()
    vencem = con.execute("SELECT count(*) FROM vencimentos").fetchone()[0]
    ocr = con.execute("SELECT count(*) FROM ocr WHERE id = ? AND texto <> ''", (id_,)).fetchone()[0]
    assert escaneado and ocr
    for i, n in con.execute("SELECT id, nome FROM arquivos WHERE estado = 'ok'").fetchall():
        indice.gravar_erro(con, i, n, motivo)
    assert buscar(con, "12345678909")[0] == 8
    assert con.execute("SELECT count(*) FROM ocr WHERE id = ? AND texto <> ''", (id_,)).fetchone()[0] == ocr
    assert con.execute("SELECT count(*) FROM vencimentos").fetchone()[0] == vencem
    r = next(r for r in buscar(con, "12345678909")[1] if r.id == id_)
    assert r.trecho and r.escaneado and r.motivo == motivo
    # Continua marcado para tentar de novo, e a leitura boa tira o aviso.
    varrer(con, [str(docs)])
    assert con.execute("SELECT pendente FROM arquivos WHERE id = ?", (id_,)).fetchone()[0] == 1
    indexar(con, docs)
    assert next(r for r in buscar(con, "12345678909")[1] if r.id == id_).motivo is None


def test_erro_definitivo_continua_apagando(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    indexar(con, docs)
    indice.gravar_erro(con, 1, "a.docx", "senha")
    assert buscar(con, "anacleto")[0] == 0 and buscar(con, "a.docx")[0] == 1


def test_arquivo_novo_em_uso_aparece_pelo_nome(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    varrer(con, [str(docs)])
    _com_leitor(con, _servir_em_uso)
    r = buscar(con, "a.docx")[1][0]
    assert (r.estado, r.motivo) == ("erro", "em_uso")


def test_tenta_de_novo_sozinho(con, tmp_path, monkeypatch):
    from lara_search.nucleo.indexador import repetir_temporarios

    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    word(docs / "b.docx", ["Bernardino"])
    indexar(con, docs)
    assert repetir_temporarios(con) == 0
    word(docs / "a.docx", ["Adalberto mudou"])
    varrer(con, [str(docs)])
    _com_leitor(con, _servir_em_uso)
    assert buscar(con, "anacleto")[0] == 1 and pendentes(con) == 0
    monkeypatch.setattr("lara_search.nucleo.indexador.so_na_nuvem", lambda st: True)
    assert repetir_temporarios(con) == 0  # abrir forçaria o download
    monkeypatch.setattr("lara_search.nucleo.indexador.so_na_nuvem", lambda st: False)
    assert repetir_temporarios(con) == 1  # só o que falhou
    _ler_pendentes(con)
    assert buscar(con, "adalberto")[0] == 1 and buscar(con, "anacleto")[0] == 0
    assert repetir_temporarios(con) == 0


@pytest.mark.skipif(os.name == "nt", reason="permissões do Mac")
def test_processo_tenta_de_novo_sem_ninguem_pedir(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from lara_search.nucleo import indexador

    docs, dados = tmp_path / "docs", tmp_path / "dados"
    docs.mkdir()
    dados.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    (docs / "a.docx").chmod(0)
    monkeypatch.setattr(indexador, "REPETIR", 0)
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr(indexador.mp, "parent_process", lambda: SimpleNamespace(is_alive=lambda: True))
    prontos = []

    class Canal:
        saiu = False
        fim = time.time() + 30

        def send(self, a):
            if a["fase"] == "pronto":
                prontos.append(a["erros"])
                (docs / "a.docx").chmod(0o600)

        def poll(self, tempo=0):
            return not self.saiu and (0 in prontos or time.time() > self.fim)

        def recv(self):
            self.saiu = True
            return ("sair",)

    indexador._rodar(str(dados), Canal(), str(docs))
    registro._arquivo = None
    assert prontos[0] == 1 and prontos[-1] == 0


def test_intervalo_acompanha_o_computador():
    from lara_search.nucleo.indexador import intervalo

    assert intervalo(0.3, False) == 300  # computador rápido: a cada 5 minutos
    assert intervalo(60, False) == 1200  # conferir leva 1 minuto: a cada 20
    assert intervalo(3600, False) == 7200  # nunca mais que 2 horas
    assert intervalo(0.3, True) == 1200 and intervalo(60, True) == 4800 and intervalo(3600, True) == 7200


def test_na_bateria_le_um_por_vez(con, tmp_path):
    from lara_search.nucleo.indexador import processar

    class Falso:
        tarefa = None
        pedidos = 0

        def pedir(self, *a):
            raise AssertionError("este leitor deveria descansar")

    for i in range(3):
        word(tmp_path / f"{i}.docx", ["Anacleto"])
    varrer(con, [str(tmp_path)])
    leitor = Leitor()
    try:
        processar(con, [leitor, Falso()], bateria=lambda: True)
    finally:
        leitor.encerrar()
    assert buscar(con, "anacleto")[0] == 3


@pytest.mark.parametrize("poucas, com_barra", [(50, False), (0, True)])
def test_confere_sozinho(tmp_path, monkeypatch, poucas, com_barra):
    from types import SimpleNamespace

    from lara_search.nucleo import indexador

    docs, dados = tmp_path / "docs", tmp_path / "dados"
    docs.mkdir()
    dados.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    monkeypatch.setattr(indexador, "intervalo", lambda duracao, bateria: 0)
    monkeypatch.setattr(indexador, "POUCAS", poucas)
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr(indexador.mp, "parent_process", lambda: SimpleNamespace(is_alive=lambda: True))
    vistos = []

    class Canal:
        saiu = False
        fim = time.time() + 30

        def send(self, a):
            if a["fase"] == "pronto" and a["total"] == 1 and not (docs / "b.docx").exists():
                vistos.clear()
                word(docs / "b.docx", ["Bernardino"])
            vistos.append((a["fase"], a["total"]))

        def poll(self, tempo=0):
            return not self.saiu and (("pronto", 2) in vistos or time.time() > self.fim)

        def recv(self):
            self.saiu = True
            return ("sair",)

    indexador._rodar(str(dados), Canal(), str(docs))
    registro._arquivo = None
    assert vistos[-1] == ("pronto", 2)
    assert "procurando" not in {f for f, _ in vistos}
    assert ("lendo" in {f for f, _ in vistos}) == com_barra


def test_muitas_fotos_nao_atrasam_um_arquivo_novo(tmp_path, monkeypatch):
    """A leitura das fotos para um pouco, confere os discos e continua, sem recomeçar nem dizer "pronto" antes da hora."""
    from types import SimpleNamespace

    from lara_search.nucleo import indexador

    from .gerar_ficticios import foto

    docs, dados = tmp_path / "docs", tmp_path / "dados"
    docs.mkdir()
    dados.mkdir()
    foto(docs / "0.jpg", [], tamanho=(640, 480))
    for i in range(1, 14):
        (docs / f"{i}.jpg").write_bytes((docs / "0.jpg").read_bytes())
    for nome, valor in (("CONFERIR_MIN", 0.5), ("INTERVALO", 0.1), ("LEITORES", 1), ("intervalo", lambda d, b: 0.5)):
        monkeypatch.setattr(indexador, nome, valor)
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr(indexador.mp, "parent_process", lambda: SimpleNamespace(is_alive=lambda: True))
    vistos = []

    class Canal:
        saiu = False
        fim = time.time() + 40

        def send(self, a):
            if a["fase"] == "lendo" and a["paginas_faltam"] and not (docs / "novo.docx").exists():
                word(docs / "novo.docx", ["Bernardino"])
            vistos.append((a["fase"], a["total"] - a["pendentes"], a["paginas_faltam"]))

        def poll(self, tempo=0):
            return not self.saiu and ("pronto" in {v[0] for v in vistos} or time.time() > self.fim)

        def recv(self):
            self.saiu = True
            return ("sair",)

    indexador._rodar(str(dados), Canal(), str(docs))
    registro._arquivo = None
    assert vistos[-1] == ("pronto", 1, 0)
    assert any(lidos == 1 and faltam > 0 for _, lidos, faltam in vistos)
    faltas = [f for _, _, f in vistos if f]
    assert faltas == sorted(faltas, reverse=True)
