"""circulo doctor | run [--painel] | painel | demo | tick [-n N] | add "38,90 ifood almoço" | pedir "<frase>" | caminho [ref] | latencia | status | resumo | respostas"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .configuracao import carregar_env


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="circulo")
    from . import __version__
    ap.add_argument("--version", action="version", version=f"circulo {__version__}")
    ap.add_argument("--data", default=os.environ.get("CIRCULO_DATA", "data"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="loop infinito (pausa só por orçamento ou por você)")
    r.add_argument("--painel", action="store_true", help="serve o painel local junto com o loop")
    r.add_argument("--porta", type=int, default=8765)
    r.add_argument("--metricas-porta", type=int, default=None,
                   help="expõe /metrics (prometheus_client) nesta porta; desligado por padrão (ou CIRCULO_METRICS_PORT)")
    pn =sub.add_parser("painel", help="só o painel local (o loop roda em outro processo)")
    pn.add_argument("--porta", type=int, default=8765)
    d = sub.add_parser("demo", help="loop acelerado com pedidos simulados + painel, em dados separados")
    d.add_argument("--porta", type=int, default=8765)
    t = sub.add_parser("tick", help="roda N giros e sai")
    t.add_argument("-n", type=int, default=1)
    a = sub.add_parser("add", help="enfileira uma mensagem")
    a.add_argument("texto", nargs="+")
    pd = sub.add_parser("pedir", help="pede uma feature em uma frase (vai pela caixa de entrada; o loop lê no próximo giro)")
    pd.add_argument("texto", nargs="+")
    lc = sub.add_parser("lancar", help="um lançamento em uma linha: 'mercado 45,90 ontem' (ambígua vira pergunta); "
                                               "'-' lê várias linhas coladas da entrada padrão")
    lc.add_argument("texto", nargs="+")
    cm = sub.add_parser("caminho", help="o caminho de um pedido até o merge, com o tempo de cada etapa e o que espera agora")
    cm.add_argument("ref", nargs="?", default=None, help="arquivo do pedido ou ev<N> (padrão: o último pedido do console)")
    cm.add_argument("--json", action="store_true")
    sub.add_parser("latencia", help="mediana do lead time por etapa (fila, developer, CI/gate) e os 5 PRs mais lentos da semana até o merge")
    sub.add_parser("orcamento", help="tokens gastos por etapa e o que está reservado (estimar → reservar → reconciliar)")
    sub.add_parser("status", help="o estado do loop em JSON, com a trava que o segura (se houver)")
    sub.add_parser("uso", help="custo estimado de cada pedido: tokens e US$ por papel, do banco de uso (uso.db)")
    sub.add_parser("tecnicas", help="prova que as técnicas absorvidas (plano/teste antes, cirúrgica, simplicidade, resposta direta, revisão cruzada) estão ativas: medições por entrega")
    sub.add_parser("resumo", help="grava o resumo do loop e o mostra")
    sub.add_parser("respostas", help="mostra respostas ainda não lidas")
    sub.add_parser("snapshot", help="faz um backup consistente do banco agora")
    sub.add_parser("doctor", help="confere Python, git, Claude Code, Jev e GitHub e diz exatamente o que falta")
    sub.add_parser("configurar", help="cria o arquivo de configuração única (chaves) com permissão 600")
    ini = sub.add_parser("init", help="prepara QUALQUER repositório para o loop cuidar dele (kit: constituição, testes, CI, pedido)")
    ini.add_argument("pasta", help="clone local do repositório (com remoto no GitHub)")
    ini.add_argument("--pedido", default=None, help="o pedido inicial do loop para esse repositório")
    ini.add_argument("--nome", default=None)
    ini.add_argument("--sem-ci", action="store_true", help="não escreve o workflow de CI no repositório")
    ini.add_argument("--cliente", action="store_true",
                     help="registra como repositório cliente (kit 'repo'): pedido na caixa com `projeto: <id>` vira branch circulo/<pedido> nele")
    ini.add_argument("--json", action="store_true")
    dg = sub.add_parser("diagnostico", help="mostra o que está ligado, o que está parado e por quê")
    dg.add_argument("--testar", action="store_true", help="chama as APIs de verdade (gasta um pouquinho)")
    dg.add_argument("--json", action="store_true")
    ins = sub.add_parser("instalar", help="registra o loop para rodar 24/7 (launchd/systemd) com o painel")
    ins.add_argument("--porta", type=int, default=8765)
    ins.add_argument("--so-arquivo", action="store_true", help="só escreve o arquivo do serviço, sem ligar")
    sub.add_parser("desinstalar", help="desliga o serviço 24/7 (o arquivo fica guardado, não é apagado)")
    dv = sub.add_parser("dev", help="pede ao Developer para corrigir um item do roteiro agora")
    dv.add_argument("--item", type=int, default=None)
    rd = sub.add_parser("redrive", help="reabre um item descartado pelo portão de reincidência (os PRs fechados até aqui não contam)")
    rd.add_argument("--item", type=int, required=True)
    em = sub.add_parser("emendar", help="muda o critério de aceite congelado de um item; o texto antigo e o motivo ficam no ledger de emendas")
    em.add_argument("--item", type=int, required=True)
    em.add_argument("--texto", required=True)
    em.add_argument("--motivo", required=True)
    sub.add_parser("digest", help="o que o time ganhou na semana: PRs de produto com o pedido de origem e a métrica")
    sub.add_parser("relatorio", help="relatório semanal de entrega: produto/infra com o pedido de origem e a fração de produto")
    sub.add_parser("verificar", help="verificação de ponta a ponta do painel pelo mapa de funcionalidades")
    rs = sub.add_parser("restaurar", help="restaura um snapshot (o banco atual é guardado antes)")
    rs.add_argument("arquivo")
    ex = sub.add_parser("exemplo", help="dados de exemplo da tela Meu trabalho: semear | apagar")
    ex.add_argument("acao", choices=("semear", "apagar"))
    asu = sub.add_parser("assunto", help="espaço por assunto: novo NOME | anotar FRASE | perguntar PERGUNTA | ver NOME")
    asu.add_argument("acao", choices=("novo", "anotar", "perguntar", "ver"))
    asu.add_argument("texto", nargs="+")
    asu.add_argument("--descricao", default="")
    asu.add_argument("--link", action="append", default=[])
    mem = sub.add_parser("memoria", help="lições em JSON versionado: exportar ARQUIVO | importar ARQUIVO (mescla pela mais recente)")
    mem.add_argument("acao", choices=("exportar", "importar"))
    mem.add_argument("arquivo")
    pn = sub.add_parser("produto", help="produto novo de um modelo, com o pedido na fila dele (--github: token CIRCULO_TOKEN_PRODUTOS)")
    pn.add_argument("pedido", nargs="+")
    pn.add_argument("--nome")
    pn.add_argument("--tipo", help="sem isso o Jev escolhe")
    pn.add_argument("--pasta", default=".")
    pn.add_argument("--github", action="store_true")
    args = ap.parse_args(argv)
    carregar_env()                        # configuração única: o loop lê as chaves sozinho
    from .graft import PASTAS_PADRAO      # serviço com PATH antigo: ferramentas instaladas depois (graft, claude) ficam visíveis
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", "")] + [p for p in PASTAS_PADRAO if os.path.isdir(p) and p not in os.environ.get("PATH", "").split(os.pathsep)])
    from . import configuracao as cfg
    try:                                  # e as que você cadastrou no painel, do cofre do sistema (Keychain)
        from .cofre import Cadastro
        from .state import Store
        Cadastro(Store(os.path.join(args.data, "circulo.db")), cfg.ENV_FILE).carregar_no_ambiente()
    except Exception:  # noqa: BLE001 — sem cofre, segue com o arquivo
        pass
    from .loop import Circle

    if args.cmd == "doctor":
        from . import doctor
        vs = doctor.verificar(doctor.Ambiente())
        print(doctor.texto(vs))
        raise SystemExit(doctor.codigo_saida(vs))
    if args.cmd == "verificar":
        from .verificacao import main as verificar_main
        raise SystemExit(verificar_main())
    if args.cmd == "configurar":
        path = cfg.configurar()
        print(f"Arquivo criado: {path}\nAbra, preencha as chaves e salve. Depois: circulo diagnostico && circulo instalar")
        return
    if args.cmd == "init" and args.cliente:
        from . import kit, repo_cliente
        r = repo_cliente.registrar(Store(os.path.join(args.data, "circulo.db")), args.pasta, nome=args.nome)
        print(kit.resumo_json(r) if args.json else
              f"Repositório cliente #{r['id']} ({r['nome']}): {r['remoto']}, base {r['base']}\n"
              f"  Pedido: um arquivo em {os.path.join(args.data, 'caixa')}/ com o cabeçalho `projeto: {r['id']}`")
        return
    if args.cmd == "init":
        from . import kit
        r = kit.init(args.pasta, pedido=args.pedido, nome=args.nome, escrever_ci=not args.sem_ci)
        if args.json:
            print(kit.resumo_json(r))
        else:
            k = r["kit"]
            print(f"Kit: {k['nome']} ({k['repo'] or 'sem remoto'}) em {k['pasta']}")
            print(f"  constituição: {', '.join(k['protegidos'])}\n  testes: {k['testes']}\n  checks do gate: {', '.join(k['checks'])}")
            for a in r["arquivos"]:
                print(f"  escrito no repositório: {a}")
            for a in k["avisos"]:
                print(f"  aviso: {a}")
            print("Próximos passos:\n  " + "\n  ".join(r["proximos"]))
        return
    if args.cmd == "diagnostico":
        pecas = cfg.diagnostico(testar_conexoes=args.testar)
        print(cfg.resumo_json(pecas) if args.json else cfg.imprimir(pecas))
        return
    if args.cmd == "instalar":
        dest, feitos = cfg.instalar(os.path.abspath(args.data), args.porta, aplicar=not args.so_arquivo)
        print(f"Serviço: {dest}")
        for c in feitos:
            print(f"  $ {c}")
        print(f"O loop sobe sozinho com o computador e se reinicia se cair. Painel: http://127.0.0.1:{args.porta}")
        return
    if args.cmd == "desinstalar":
        arq = cfg.desinstalar()
        print(f"Serviço desligado. Arquivo guardado em {arq}" if arq else "Nenhum serviço instalado.")
        return

    if args.cmd == "painel":
        from .painel import serve
        print(f"painel em http://127.0.0.1:{args.porta}")
        serve(os.path.join(args.data, "circulo.db"), args.porta)
        return
    if args.cmd == "demo":
        from .demo import run_demo
        run_demo(args.data + "-demo", args.porta)
        return

    if args.cmd == "pedir":
        from . import caminho
        try:
            arq = caminho.pedir(args.data, " ".join(args.texto))
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(f"Pedido deixado na caixa: {arq.name}\nO loop lê no próximo giro. Acompanhe: circulo caminho {arq.name}")
        return
    if args.cmd == "caminho":
        from . import caminho
        from .state import Store
        c = caminho.caminho(Store(os.path.join(args.data, "circulo.db")), args.ref, args.data)
        if c is None:
            raise SystemExit("pedido não encontrado (use o nome do arquivo que o `circulo pedir` mostrou ou ev<N>)")
        print(json.dumps(c, ensure_ascii=False, indent=2) if args.json else caminho.texto(c))
        return
    if args.cmd == "orcamento":
        from pathlib import Path

        from . import reserva
        print(reserva.Orcamento(Path(args.data) / reserva.ARQUIVO, reserva.ler(os.environ)).texto())
        return
    if args.cmd == "latencia":
        from . import latencia
        from .state import Store
        store = Store(os.path.join(args.data, "circulo.db"))
        print(latencia.texto_lead_time(latencia.etapas_lead_time(store)))
        print(latencia.texto(latencia.mais_lentos(store)))
        return
    if args.cmd == "digest":
        from . import digest_semanal
        from .state import Store
        print(digest_semanal.ler(Store(os.path.join(args.data, "circulo.db"))))
        return
    if args.cmd == "uso":
        from . import uso
        from .state import Store
        print(uso.texto(uso.por_pedido(uso.do(Store(os.path.join(args.data, "circulo.db"))))))
        return
    if args.cmd == "relatorio":
        from . import resumo_semanal
        from .state import Store
        print(resumo_semanal.semana(Store(os.path.join(args.data, "circulo.db"))))
        return
    if args.cmd == "lancar":
        from datetime import datetime

        from .budget import TZ
        from .lancamento_manual import registrar_linha_manual, registrar_lote
        from .state import Store
        store, hoje = Store(os.path.join(args.data, "circulo.db")), datetime.now(TZ).date()
        if args.texto == ["-"]:
            print(registrar_lote(store, sys.stdin.read(), hoje).resumo())
            return
        novos, pergunta = registrar_linha_manual(store, " ".join(args.texto), hoje)
        print(pergunta or f"{novos} lançamento gravado.")
        return
    if args.cmd == "redrive":
        from .portao_previo import redrive
        from .state import Store
        print(redrive(Store(os.path.join(args.data, "circulo.db")), args.item))
        return
    if args.cmd == "emendar":
        from .criterio_aceite import emendar_criterio, linha_pr
        from .state import Store
        store = Store(os.path.join(args.data, "circulo.db"))
        emendar_criterio(store, args.item, args.texto, args.motivo)
        print(linha_pr(store, args.item))
        return
    if args.cmd == "restaurar":
        from .guardrails import restore
        safety = restore(os.path.join(args.data, "circulo.db"), args.arquivo)
        print(f"restaurado. O banco anterior ficou guardado em {safety}")
        return

    c = Circle(args.data, dono=args.cmd == "run")
    if args.cmd == "dev":
        if c.self_dev is None:
            print("Developer indisponível: defina CIRCULO_REPO_DIR (clone do repo) e instale o Claude Code (comando `claude`).")
            return
        print(c.self_dev.run_once(args.item))
        return
    if args.cmd == "snapshot":
        from .guardrails import snapshot
        print(snapshot(c.store, c.data_dir, "manual"))
        return
    if args.cmd == "run":
        # Ao subir (inclusive depois de você salvar as chaves), o loop testa as conexões de verdade e registra
        # o resultado: chave errada aparece no painel na hora, não no primeiro ciclo que precisar dela.
        testar = os.environ.get("CIRCULO_TESTAR_AO_SUBIR", "1") == "1"
        cfg.registrar(c.store, cfg.diagnostico(testar_conexoes=testar))
        if args.painel:
            from . import controle
            if controle.separado():
                c.controle = controle.Supervisor(c.data_dir, args.porta, c.store, c.ctx.reply)
                c.controle.iniciar()
                print(f"plano de controle (painel + SRE) em processo próprio: http://127.0.0.1:{args.porta}")
            else:
                from .painel import serve
                serve(c.store.path, args.porta, background=True)
                print(f"painel em http://127.0.0.1:{args.porta}")
        from . import metrics
        porta = metrics.porta_configurada(args.metricas_porta)
        if porta:
            endereco = os.environ.get("CIRCULO_METRICS_ADDR", "127.0.0.1")
            try:
                c.metricas.servir(porta, endereco)
                print(f"métricas em http://{endereco}:{porta}/metrics")
            except (RuntimeError, OSError) as exc:   # sem o pacote ou porta ocupada: o loop roda sem /metrics
                print(f"métricas desligadas: {exc}")
        print(f"círculo rodando (decisor: {c.ctx.dl.jev.source}). Ctrl+C para parar; o estado fica salvo.")
        c.run_forever()
    elif args.cmd == "tick":
        for _ in range(args.n):
            r = c.tick()
            print(json.dumps({"tick": r.tick, "pausado": r.paused, "evento": r.handled_event, "idle": r.idle_task,
                              "evolucoes": r.evolutions, "shadow": r.shadow, "erros": r.errors}, ensure_ascii=False))
    elif args.cmd == "exemplo":
        from . import trabalho
        r = trabalho.semear(c.store, c.ctx.data_dir) if args.acao == "semear" else trabalho.apagar(c.store, c.ctx.data_dir)
        print(json.dumps(r, ensure_ascii=False))
    elif args.cmd == "assunto":
        from . import assuntos
        texto = " ".join(args.texto)
        try:
            if args.acao == "novo":
                print(f"assunto #{assuntos.criar(c.store, texto, args.descricao, args.link)}: {texto}")
            elif args.acao == "anotar":
                n = assuntos.anotar(c.store, c.ctx.dl, texto)
                print(f"nota #{n['id']} ({n['tipo']}) arquivada em {n['assunto']}")
            elif args.acao == "perguntar":
                print(assuntos.responder(assuntos.perguntar(c.store, texto)))
            else:
                print(json.dumps(assuntos.ver(c.store, texto), ensure_ascii=False, indent=2))
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
    elif args.cmd == "memoria":
        from pathlib import Path

        from . import memoria_sync
        if args.acao == "exportar":
            Path(args.arquivo).write_text(json.dumps(memoria_sync.exportar(c.store), ensure_ascii=False, indent=2))
        else:
            print(f"{memoria_sync.importar(c.store, json.loads(Path(args.arquivo).read_text()))} lições mudaram")
    elif args.cmd == "produto":
        from . import produto_novo
        token = os.environ.get("CIRCULO_TOKEN_PRODUTOS") if args.github else None
        if args.github and not token:
            raise SystemExit("--github precisa de CIRCULO_TOKEN_PRODUTOS")
        try:
            r = produto_novo.criar(c.store, " ".join(args.pedido), args.pasta, c.data_dir, nome=args.nome,
                                   tipo=args.tipo, dl=c.ctx.dl, token=token)
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif args.cmd == "add":
        print(f"enfileirado #{c.submit(' '.join(args.texto))}")
    elif args.cmd == "status":
        from .status import trava
        print(json.dumps({**c.status(), "trava": trava(c.store)}, ensure_ascii=False, indent=2))
    elif args.cmd == "resumo":
        print(c.write_summary().read_text(encoding="utf-8"))
    elif args.cmd == "tecnicas":
        from pathlib import Path

        from .skills import recusas
        from .tecnicas import escada, texto_relatorio
        print(texto_relatorio(c.store))
        print(f"- skills malformadas recusadas antes do PR (portão 'skill válida'): {recusas(c.store)}")
        print(f"- escada (não escreva o que já existe): {escada(c.store, Path.cwd())['motivo']}")
    elif args.cmd == "respostas":
        rows = c.store.q("SELECT id, message FROM alerts WHERE kind='resposta' AND delivered=0 ORDER BY id")
        for r in rows:
            print(r["message"])
        c.store.x("UPDATE alerts SET delivered=1 WHERE kind='resposta' AND delivered=0")


if __name__ == "__main__":
    main()
