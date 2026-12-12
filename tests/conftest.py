from datetime import datetime

import pytest

from circulo.budget import TZ
from circulo.decision import LocalJev
from circulo.loop import Circle

NOON = datetime.now(TZ).replace(hour=12, minute=0, second=0, microsecond=0)


class Clock:
    def __init__(self, t: datetime):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    # testes são herméticos: nada de chave, repositório ou GitHub de verdade, mesmo rodando na máquina do loop
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_WORKSPACE_ID", "TYPESAFE_API_KEY", "JEV_API_KEY", "GITHUB_TOKEN",
              "CIRCULO_REPO", "CIRCULO_REPO_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CIRCULO_CONTA", "CIRCULO_LLM_PROVEDOR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CIRCULO_SEM_DEVELOPER", "1")
    monkeypatch.setenv("CIRCULO_GRAFT", "0")          # nunca o Graft real (quem testa o Graft usa o `graft_falso`)
    # nunca o revisor externo real (2/11: com o `codex` no PATH do Mac, cada revisar_pr levava 2,7 s e a suíte 20 min)
    monkeypatch.setenv("CIRCULO_REVISOR_EXTERNO", "0")


@pytest.fixture(autouse=True)
def env_file_isolado(monkeypatch, tmp_path):
    # o arquivo de configuração real muda com o loop rodando: o descanso dos testes acordava no 1º pedaço (5 s)
    from circulo import configuracao
    monkeypatch.setattr(configuracao, "ENV_FILE", tmp_path / "circulo-env")


@pytest.fixture(autouse=True)
def sem_espera_do_retry(monkeypatch):
    # a única nova tentativa do Planejador espera segundos com jitter; nos testes, a espera é instantânea
    from circulo import planejador, reparo
    monkeypatch.setattr(planejador, "dormir", lambda s: None, raising=False)
    monkeypatch.setattr(reparo, "dormir", lambda s: None, raising=False)


@pytest.fixture(autouse=True)
def sem_limite_de_chamadas(monkeypatch):
    # o limitador do modelo é global ao processo: a suíte inteira passaria do teto e dormiria de verdade
    from circulo import limite
    monkeypatch.setattr(limite, "MODELO", limite.Limitador(limite.Limites(10**9, 1)))


@pytest.fixture(autouse=True)
def sem_listagem_do_github(monkeypatch):
    # o item de instalar skill lista o diretório no upstream pela API do GitHub: nos testes, nunca a rede (lição #19)
    from circulo import skills
    real = skills.arquivos_upstream
    monkeypatch.setattr(skills, "arquivos_upstream", lambda repo, caminho: ["LICENSE.txt", "SKILL.md"])
    return real


@pytest.fixture
def clock():
    return Clock(NOON)


@pytest.fixture
def circle(tmp_path, clock):
    return Circle(tmp_path, jev=LocalJev(), now=clock)


def say(c: Circle, text: str, ticks: int = 1):
    c.submit(text, at=NOON.timestamp())
    results = [c.tick() for _ in range(ticks)]
    reply = c.store.one("SELECT message FROM alerts WHERE kind='resposta' ORDER BY id DESC LIMIT 1")
    return reply["message"] if reply else None, results
