"""Versões de prompt guardadas em arquivo (técnica de system_prompts_leaks e claude-code-system-prompts): o prompt de
cada agente é comparado, por seção, com o de `prompts_golden/`, que é o do PR anterior."""

import json

from circulo import prompts_golden


def test_secao_obrigatoria_removida_reprova_com_o_nome_da_secao():
    golden = prompts_golden.renderizados()
    sem_regras = {**golden, "developer": golden["developer"].replace("\nRegras:\n", "\n")}
    erros, _ = prompts_golden.comparar(golden, sem_regras, {prompts_golden.ROTULO})
    assert erros == ["developer: seção obrigatória sumiu: Regras"]


def test_tamanho_que_varia_alem_do_limite_sem_o_rotulo_reprova():
    golden = {"validador": "Você é o Validador.\n\nResponda só com JSON."}
    erros, _ = prompts_golden.comparar(golden, {"validador": golden["validador"] + "\n- regra nova bem comprida"}, set())
    assert len(erros) == 1 and "validador: tamanho variou" in erros[0] and "prompt-mudou" in erros[0]


def test_mudanca_com_o_rotulo_passa_e_o_diff_sai_por_secao_em_linhas():
    golden = {"validador": "Você é o Validador.\n\nResponda só com JSON:\n- curto"}
    atual = {"validador": "Você é o Validador.\n\nResponda só com JSON:\n- curto\n- regra nova bem comprida"}
    erros, diff = prompts_golden.comparar(golden, atual, {"prompt-mudou"})
    assert erros == []
    assert diff == ["validador · Responda só com JSON", "+- regra nova bem comprida"]


def test_rotulos_vem_do_evento_do_pr_e_o_push_nao_tem_pr_para_rotular(tmp_path, monkeypatch):
    evento = tmp_path / "evento.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(evento))
    evento.write_text(json.dumps({"pull_request": {"labels": [{"name": "prompt-mudou"}]}}), encoding="utf-8")
    assert prompts_golden.rotulos_do_pr() == {"prompt-mudou"}
    evento.write_text(json.dumps({"ref": "refs/heads/main"}), encoding="utf-8")
    assert prompts_golden.rotulos_do_pr() is None
    monkeypatch.delenv("GITHUB_EVENT_PATH")
    assert prompts_golden.rotulos_do_pr() == set()


def test_os_prompts_do_repositorio_batem_com_o_golden_e_o_diff_vai_para_o_console(capsys):
    erros, diff = prompts_golden.comparar(prompts_golden.guardados(), prompts_golden.renderizados(), prompts_golden.rotulos_do_pr())
    with capsys.disabled():
        print("\n".join(diff), end="\n" if diff else "")
    assert erros == [], "\n".join(erros)
