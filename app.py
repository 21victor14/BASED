import os
import random
import sqlite3
from functools import wraps
from pathlib import Path

from flask import Flask, render_template_string, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# Em produção, defina a variável de ambiente PLUSSTUDY_SECRET.
app.secret_key = os.environ.get("PLUSSTUDY_SECRET", "troque-esta-chave-por-uma-chave-segura")
DB = Path(__file__).with_name("plusstudy.db")

# ----------------------------------------------------------------------------
# CONTEÚDO (exemplos iniciais)
# CONTEUDOS: (id, título, nível, explicação)
# QUESTOES : (id, enunciado, opções, correta, explicação, conteudo_id)
# ----------------------------------------------------------------------------
CONTEUDOS = [
    (1, "Porcentagem", "Básico", "Porcentagem representa uma parte de cada 100. Exemplo: 25% de 80 = 80 × 25 ÷ 100 = 20."),
    (2, "Equação do 1º grau", "Básico", "Exemplo: x + 5 = 12. Subtraindo 5 dos dois lados, temos x = 12 - 5, então x = 7."),
    (3, "Teorema de Pitágoras", "Intermediário", "Em um triângulo retângulo: a² = b² + c². Se os catetos medem 3 e 4, a hipotenusa mede 5."),
    (4, "Probabilidade", "Intermediário", "Probabilidade = resultados favoráveis ÷ resultados possíveis. Em um dado, a chance de sair 6 é 1/6."),
]
QUESTOES = [
    (1, "Quanto é 20% de 150?", ["15", "20", "30", "45"], "30", "150 × 20 ÷ 100 = 30.", 1),
    (2, "Se x + 8 = 15, qual é o valor de x?", ["5", "7", "8", "23"], "7", "x = 15 - 8 = 7.", 2),
    (3, "Um triângulo tem catetos 6 e 8. Qual é a hipotenusa?", ["9", "10", "12", "14"], "10", "6² + 8² = 36 + 64 = 100. √100 = 10.", 3),
    (4, "Ao lançar um dado, qual a chance de sair 2?", ["1/2", "1/3", "1/6", "1/4"], "1/6", "Existe 1 resultado favorável entre 6 possíveis: 1/6.", 4),
    (5, "Quanto é 35% de 200?", ["60", "70", "75", "80"], "70", "200 × 35 ÷ 100 = 70.", 1),
    (6, "Resolva: 3x - 4 = 11. Qual é o valor de x?", ["3", "4", "5", "6"], "5", "3x = 11 + 4 = 15, logo x = 15 ÷ 3 = 5.", 2),
    (7, "Em um triângulo retângulo, a hipotenusa mede 13 e um cateto mede 5. Quanto mede o outro cateto?", ["10", "11", "12", "13"], "12", "13² - 5² = 169 - 25 = 144. √144 = 12.", 3),
    (8, "Uma urna tem 3 bolas vermelhas e 2 azuis. Qual a chance de sortear uma vermelha?", ["2/5", "3/5", "1/2", "3/2"], "3/5", "3 favoráveis entre 5 possíveis: 3/5.", 4),
]
QPOR_ID = {q[0]: q for q in QUESTOES}
CPOR_ID = {c[0]: c for c in CONTEUDOS}

# Opções do questionário de perfil (mapeamento de rotina e recursos)
DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
SERIES = ["1º ano", "2º ano", "3º ano"]
PERIODOS = ["Manhã", "Tarde", "Noite"]
MINUTOS = [15, 30, 45, 60, 90]
DISPOSITIVOS = ["Celular", "Computador", "Tablet", "Compartilho aparelho com outras pessoas"]
INTERNET = ["Boa e estável", "Instável", "Só em alguns lugares", "Dados móveis limitados"]
OBSTACULOS = ["Falta de tempo", "Dificuldade para me organizar", "Não entendo as explicações",
              "Falta de motivação", "Falta de materiais ou internet", "Dificuldade de concentração"]
ACESSIBILIDADE = [("fonte", "Fonte maior"), ("contraste", "Alto contraste")]
ORIGENS = {"exercicio", "adaptativo", "diagnostico", "jogo"}


# ----------------------------------------------------------------------------
# BANCO DE DADOS
# ----------------------------------------------------------------------------
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def iniciar_banco():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS usuarios(
            id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, senha TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS respostas(
            id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL,
            questao_id INTEGER NOT NULL, resposta TEXT NOT NULL, acertou INTEGER NOT NULL,
            data TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        # Migração: coluna "origem" (diagnóstico, exercício, adaptativo, jogo)
        colunas = [c["name"] for c in con.execute("PRAGMA table_info(respostas)")]
        if "origem" not in colunas:
            con.execute("ALTER TABLE respostas ADD COLUMN origem TEXT DEFAULT 'exercicio'")
        con.execute("""CREATE TABLE IF NOT EXISTS perfis(
            usuario_id INTEGER PRIMARY KEY, serie TEXT, periodo TEXT, minutos INTEGER,
            dias TEXT, dispositivo TEXT, internet TEXT, dificuldades TEXT,
            obstaculo TEXT, acess TEXT)""")


iniciar_banco()


def login_obrigatorio(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            flash("Faça login para acessar essa página.")
            return redirect(url_for("entrar"))
        return func(*args, **kwargs)
    return wrapper


# ----------------------------------------------------------------------------
# PERSONALIZAÇÃO
# ----------------------------------------------------------------------------
def obter_perfil(uid):
    with db() as con:
        p = con.execute("SELECT * FROM perfis WHERE usuario_id=?", (uid,)).fetchone()
    if not p:
        return None
    return {
        "serie": p["serie"], "periodo": p["periodo"], "minutos": p["minutos"] or 30,
        "dias": [d for d in (p["dias"] or "").split(",") if d in DIAS],
        "dispositivo": p["dispositivo"], "internet": p["internet"],
        "dificuldades": [int(x) for x in (p["dificuldades"] or "").split(",") if x.isdigit()],
        "obstaculo": p["obstaculo"], "acess": [a for a in (p["acess"] or "").split(",") if a],
    }


def aplicar_acessibilidade(uid):
    p = obter_perfil(uid)
    session["acess"] = " ".join(p["acess"]) if p else ""


def estado_por_conteudo(uid):
    """Domínio (0-100) por conteúdo, dando mais peso às respostas recentes.
    Retorna (dominio, qtd): dominio[cid] = None se o aluno ainda não foi avaliado."""
    with db() as con:
        rows = con.execute("SELECT questao_id, acertou FROM respostas WHERE usuario_id=? ORDER BY id",
                           (uid,)).fetchall()
    dominio = {c[0]: None for c in CONTEUDOS}
    qtd = {c[0]: 0 for c in CONTEUDOS}
    for r in rows:
        q = QPOR_ID.get(r["questao_id"])
        if not q:
            continue
        cid, v = q[5], 100.0 * r["acertou"]
        dominio[cid] = v if dominio[cid] is None else dominio[cid] * 0.6 + v * 0.4
        qtd[cid] += 1
    return dominio, qtd


def nivel(score):
    if score is None:
        return "Não avaliado", ""
    if score < 50:
        return "Precisa reforçar", "bad"
    if score < 80:
        return "Em desenvolvimento", ""
    return "Bem dominado", "good"


def prioridades(uid):
    """Quanto maior o valor, mais o conteúdo precisa de atenção."""
    dominio, _ = estado_por_conteudo(uid)
    perfil = obter_perfil(uid)
    auto = perfil["dificuldades"] if perfil else []
    pr = {}
    for cid, s in dominio.items():
        base = 60 if s is None else 100 - s          # sem dados: prioridade média
        pr[cid] = base + (15 if cid in auto else 0)  # dificuldade relatada pelo aluno
    return pr


def escolher_questao(uid):
    """Sorteia um conteúdo ponderado pela prioridade e evita repetir as últimas questões."""
    pr = prioridades(uid)
    cids = list(pr)
    cid = random.choices(cids, weights=[max(pr[c], 5) for c in cids])[0]
    with db() as con:
        recentes = {r["questao_id"] for r in con.execute(
            "SELECT questao_id FROM respostas WHERE usuario_id=? ORDER BY id DESC LIMIT 3", (uid,))}
    pool = [q for q in QUESTOES if q[5] == cid]
    return random.choice([q for q in pool if q[0] not in recentes] or pool)


def gerar_plano(uid):
    """Plano semanal: distribui os conteúdos pelos dias do aluno, priorizando as dificuldades."""
    perfil = obter_perfil(uid)
    dias = perfil["dias"] if perfil and perfil["dias"] else ["Seg", "Qua", "Sex"]
    minutos = perfil["minutos"] if perfil else 30
    dominio, _ = estado_por_conteudo(uid)
    pr = prioridades(uid)
    plano = []
    for dia in sorted(dias, key=DIAS.index):
        cid = max(pr, key=pr.get)
        pr[cid] -= 35                                # evita repetir o mesmo tema todo dia
        s = dominio[cid]
        if s is None:
            foco, pct_leitura = "Primeiro contato: leia a explicação e teste o que entendeu.", 0.5
        elif s < 50:
            foco, pct_leitura = "Reforço: releia o conceito e resolva exercícios com calma.", 0.4
        elif s < 80:
            foco, pct_leitura = "Prática: consolide com mais exercícios.", 0.25
        else:
            foco, pct_leitura = "Manutenção: revisão rápida para não esquecer.", 0.1
        leitura = round(minutos * pct_leitura)
        exerc = minutos - leitura
        plano.append({"dia": dia, "cid": cid, "titulo": CPOR_ID[cid][1], "foco": foco,
                      "leitura": leitura, "exercicios": exerc, "qtd_q": max(2, exerc // 5)})
    return plano, minutos, (perfil["periodo"] if perfil else None)


# ----------------------------------------------------------------------------
# LAYOUT
# ----------------------------------------------------------------------------
BASE = """
<!doctype html><html lang='pt-br'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>{{ titulo }} | +Study</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:#f5f7fc;color:#20283b}
header{background:white;padding:17px 5%;display:flex;justify-content:space-between;gap:15px;align-items:center;border-bottom:1px solid #e1e5ef}
.logo{font-size:25px;font-weight:bold;color:#243b80;text-decoration:none}nav{display:flex;gap:14px;flex-wrap:wrap}
a{color:#243b80;text-decoration:none}nav a{font-size:14px;font-weight:bold}
main{width:min(1050px,92%);margin:35px auto;min-height:70vh}footer{text-align:center;padding:24px;background:white;color:#788198}
.hero,.card{background:white;border:1px solid #e2e6ef;border-radius:15px;padding:25px;margin:16px 0}
.hero{background:linear-gradient(120deg,#e8edff,#f3eaff);padding:48px}
h1{color:#192c63}p{line-height:1.6;color:#626d84}
.btn{display:inline-block;background:#243b80;color:white;padding:11px 16px;border:0;border-radius:8px;margin:8px 8px 0 0;cursor:pointer;font-weight:bold}
input:not([type=radio]):not([type=checkbox]),select{display:block;width:100%;padding:12px;margin:7px 0 15px;border:1px solid #cbd2e0;border-radius:8px;font-size:inherit}
label{font-weight:bold;font-size:14px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}
.grid.two{grid-template-columns:repeat(2,1fr)}.option{display:block;padding:12px;border:1px solid #e1e5ef;border-radius:8px;margin:8px 0}
.notice{padding:12px;background:#fff1cc;border-radius:8px;margin:10px 0}
.good{color:green}.bad{color:#bd3344}.stat{font-size:30px;color:#243b80;font-weight:bold}
.bar{background:#e6eaf4;border-radius:8px;height:12px;overflow:hidden;margin:8px 0}
.bar span{display:block;height:100%;background:#243b80}
.chips label{display:inline-block;border:1px solid #cbd2e0;border-radius:20px;padding:8px 14px;margin:4px 6px 4px 0;font-weight:normal}
fieldset{border:0;padding:0;margin:0 0 15px}legend{font-weight:bold;font-size:14px;margin-bottom:6px}
small{color:#788198}
body.fonte{font-size:19px}body.fonte nav a,body.fonte label,body.fonte small{font-size:inherit}
body.contraste{background:#fff;color:#000}body.contraste p,body.contraste small{color:#000}
body.contraste .card,body.contraste .hero,body.contraste header{border:2px solid #000;background:#fff}
body.contraste a,body.contraste h1{color:#00007a}body.contraste .btn{background:#000;color:#fff}
body.contraste .bar span{background:#000}
@media(max-width:700px){header{align-items:flex-start;flex-direction:column}.grid,.grid.two{grid-template-columns:1fr}.hero{padding:28px}}
</style></head><body class='{{ classes }}'>
<header><a class='logo' href='{{ url_for("inicio") }}'>+Study</a><nav>
{% if session.get('uid') %}
<a href='{{ url_for("painel") }}'>Painel</a><a href='{{ url_for("plano") }}'>Meu plano</a>
<a href='{{ url_for("aprender") }}'>Aprender</a><a href='{{ url_for("exercicios") }}'>Exercícios</a>
<a href='{{ url_for("jogos") }}'>Jogos</a><a href='{{ url_for("progresso") }}'>Progresso</a>
<a href='{{ url_for("perfil") }}'>Perfil</a><a href='{{ url_for("sair") }}'>Sair</a>
{% else %}<a href='{{ url_for("entrar") }}'>Entrar</a><a href='{{ url_for("cadastro") }}'>Cadastro</a>{% endif %}
</nav></header><main>
{% for m in get_flashed_messages() %}<div class='notice'>{{ m }}</div>{% endfor %}
{{ conteudo|safe }}</main><footer>+Study • Aprenda Matemática no seu ritmo.</footer></body></html>
"""


def pagina(titulo, conteudo, **dados):
    return render_template_string(BASE, titulo=titulo, classes=session.get("acess", ""),
                                  conteudo=render_template_string(conteudo, **dados))


# ----------------------------------------------------------------------------
# ROTAS BÁSICAS
# ----------------------------------------------------------------------------
@app.route("/")
def inicio():
    return pagina("Início", """
    <section class='hero'><h1>Aprender Matemática pode ser mais simples.</h1>
    <p>Estude no seu ritmo, pratique com exercícios e receba um plano de estudos feito para você.</p>
    <a class='btn' href='{{ url_for("cadastro") }}'>Começar agora</a>
    <a class='btn' href='{{ url_for("entrar") }}'>Já tenho conta</a></section>
    <section class='grid'><div class='card'><h3>Aprender</h3><p>Conteúdos explicados de forma simples.</p></div>
    <div class='card'><h3>Praticar</h3><p>Exercícios que se adaptam às suas dificuldades.</p></div>
    <div class='card'><h3>Organizar</h3><p>Plano semanal de acordo com a sua rotina.</p></div></section>""")


@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        if not nome or not email or len(senha) < 6:
            flash("Preencha os campos. A senha precisa ter pelo menos 6 caracteres.")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO usuarios(nome,email,senha) VALUES(?,?,?)",
                                (nome, email, generate_password_hash(senha)))
                flash("Cadastro realizado. Entre na sua conta.")
                return redirect(url_for("entrar"))
            except sqlite3.IntegrityError:
                flash("Este e-mail já está cadastrado.")
    return pagina("Cadastro", """<div class='card'><h1>Criar conta</h1><form method='post'>
    <label>Nome</label><input name='nome' required><label>E-mail</label><input name='email' type='email' required>
    <label>Senha (mínimo 6 caracteres)</label><input name='senha' type='password' minlength='6' required>
    <button class='btn'>Cadastrar</button></form></div>""")


@app.route("/entrar", methods=["GET", "POST"])
def entrar():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        with db() as con:
            u = con.execute("SELECT * FROM usuarios WHERE email=?", (email,)).fetchone()
        if u and check_password_hash(u["senha"], senha):
            session.clear()
            session["uid"] = u["id"]
            session["nome"] = u["nome"]
            aplicar_acessibilidade(u["id"])
            return redirect(url_for("painel"))
        flash("E-mail ou senha incorretos.")
    return pagina("Entrar", """<div class='card'><h1>Entrar</h1><form method='post'>
    <label>E-mail</label><input name='email' type='email' required><label>Senha</label>
    <input name='senha' type='password' required><button class='btn'>Entrar</button></form></div>""")


@app.route("/sair")
def sair():
    session.clear()
    return redirect(url_for("inicio"))


# ----------------------------------------------------------------------------
# PERFIL (rotina, recursos, dificuldades, acessibilidade)
# ----------------------------------------------------------------------------
@app.route("/perfil", methods=["GET", "POST"])
@login_obrigatorio
def perfil():
    uid = session["uid"]
    if request.method == "POST":
        f = request.form
        minutos = int(f.get("minutos", 30)) if f.get("minutos", "").isdigit() else 30
        if minutos not in MINUTOS:
            minutos = 30
        dias = [d for d in f.getlist("dias") if d in DIAS]
        dific = [c for c in f.getlist("dificuldades") if c.isdigit() and int(c) in CPOR_ID]
        acess = [a for a in f.getlist("acess") if a in dict(ACESSIBILIDADE)]
        pick = lambda campo, lista: f.get(campo) if f.get(campo) in lista else None
        if not dias:
            flash("Escolha pelo menos um dia da semana para estudar.")
        else:
            with db() as con:
                con.execute("""INSERT OR REPLACE INTO perfis(usuario_id,serie,periodo,minutos,dias,dispositivo,
                    internet,dificuldades,obstaculo,acess) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                            (uid, pick("serie", SERIES), pick("periodo", PERIODOS), minutos, ",".join(dias),
                             pick("dispositivo", DISPOSITIVOS), pick("internet", INTERNET), ",".join(dific),
                             pick("obstaculo", OBSTACULOS), ",".join(acess)))
            aplicar_acessibilidade(uid)
            flash("Perfil salvo! Seu plano de estudos foi atualizado.")
            return redirect(url_for("plano"))
    p = obter_perfil(uid) or {"serie": None, "periodo": None, "minutos": 30, "dias": ["Seg", "Qua", "Sex"],
                              "dispositivo": None, "internet": None, "dificuldades": [],
                              "obstaculo": None, "acess": []}
    return pagina("Perfil", """<h1>Meu perfil de estudo</h1>
    <p>Essas respostas ajudam o +Study a montar um plano que cabe na sua rotina.</p>
    <form method='post' class='card'>
    <label>Série</label><select name='serie'>{% for s in series %}<option {{ 'selected' if s==p.serie }}>{{ s }}</option>{% endfor %}</select>
    <label>Melhor período para estudar</label><select name='periodo'>{% for s in periodos %}<option {{ 'selected' if s==p.periodo }}>{{ s }}</option>{% endfor %}</select>
    <label>Tempo disponível por dia</label><select name='minutos'>{% for m in minutos %}<option value='{{ m }}' {{ 'selected' if m==p.minutos }}>{{ m }} minutos</option>{% endfor %}</select>
    <fieldset class='chips'><legend>Dias em que posso estudar</legend>
    {% for d in dias %}<label><input type='checkbox' name='dias' value='{{ d }}' {{ 'checked' if d in p.dias }}> {{ d }}</label>{% endfor %}</fieldset>
    <label>Aparelho que mais uso</label><select name='dispositivo'>{% for s in dispositivos %}<option {{ 'selected' if s==p.dispositivo }}>{{ s }}</option>{% endfor %}</select>
    <label>Qualidade da internet</label><select name='internet'>{% for s in internet %}<option {{ 'selected' if s==p.internet }}>{{ s }}</option>{% endfor %}</select>
    <fieldset class='chips'><legend>Conteúdos em que sinto mais dificuldade</legend>
    {% for c in conteudos %}<label><input type='checkbox' name='dificuldades' value='{{ c[0] }}' {{ 'checked' if c[0] in p.dificuldades }}> {{ c[1] }}</label>{% endfor %}</fieldset>
    <label>Maior obstáculo para estudar Matemática</label><select name='obstaculo'>{% for s in obstaculos %}<option {{ 'selected' if s==p.obstaculo }}>{{ s }}</option>{% endfor %}</select>
    <fieldset class='chips'><legend>Acessibilidade</legend>
    {% for k,nome in acess %}<label><input type='checkbox' name='acess' value='{{ k }}' {{ 'checked' if k in p.acess }}> {{ nome }}</label>{% endfor %}</fieldset>
    <button class='btn'>Salvar perfil</button></form>""",
                  p=p, series=SERIES, periodos=PERIODOS, minutos=MINUTOS, dias=DIAS,
                  dispositivos=DISPOSITIVOS, internet=INTERNET, conteudos=CONTEUDOS,
                  obstaculos=OBSTACULOS, acess=ACESSIBILIDADE)


# ----------------------------------------------------------------------------
# DIAGNÓSTICO
# ----------------------------------------------------------------------------
@app.route("/diagnostico", methods=["GET", "POST"])
@login_obrigatorio
def diagnostico():
    if request.method == "POST":
        with db() as con:
            for q in QUESTOES:
                resp = request.form.get(f"q{q[0]}", "")
                con.execute("INSERT INTO respostas(usuario_id,questao_id,resposta,acertou,origem) VALUES(?,?,?,?,?)",
                            (session["uid"], q[0], resp or "não sei", int(resp == q[3]), "diagnostico"))
        flash("Diagnóstico concluído! Veja abaixo o plano montado para você.")
        return redirect(url_for("plano"))
    return pagina("Diagnóstico", """<h1>Diagnóstico inicial</h1>
    <p>Responda o que souber. Se não souber alguma questão, deixe em branco: isso também nos ajuda a entender onde reforçar.</p>
    <form method='post'>{% for q in questoes %}<div class='card'><small>{{ conteudos[q[5]][1] }}</small>
    <h3>{{ q[1] }}</h3>{% for op in q[2] %}<label class='option'>
    <input type='radio' name='q{{ q[0] }}' value='{{ op }}'> {{ op }}</label>{% endfor %}</div>{% endfor %}
    <button class='btn'>Concluir diagnóstico</button></form>""",
                  questoes=QUESTOES, conteudos=CPOR_ID)


# ----------------------------------------------------------------------------
# PAINEL E PLANO
# ----------------------------------------------------------------------------
def totais(uid):
    with db() as con:
        r = con.execute("SELECT COUNT(*) total, COALESCE(SUM(acertou),0) acertos FROM respostas WHERE usuario_id=?",
                        (uid,)).fetchone()
    pct = round(100 * r["acertos"] / r["total"]) if r["total"] else 0
    return r["total"], r["acertos"], pct


@app.route("/painel")
@login_obrigatorio
def painel():
    uid = session["uid"]
    total, acertos, pct = totais(uid)
    if not obter_perfil(uid):
        passo = ("Conte um pouco sobre sua rotina", "Preencha seu perfil para receber um plano personalizado.", url_for("perfil"))
    elif total == 0:
        passo = ("Faça o diagnóstico inicial", "Descubra onde você está para o plano acertar o foco.", url_for("diagnostico"))
    else:
        dom, _ = estado_por_conteudo(uid)
        pr = prioridades(uid)
        foco = max(pr, key=pr.get)
        passo = (f"Foco da semana: {CPOR_ID[foco][1]}", "Veja o plano completo e pratique questões escolhidas para você.", url_for("plano"))
    return pagina("Painel", """<h1>Olá, {{ nome }}!</h1><p>Continue aprendendo Matemática no seu ritmo.</p>
    <div class='card'><small>Próximo passo recomendado</small><h2>{{ passo[0] }}</h2><p>{{ passo[1] }}</p>
    <a class='btn' href='{{ passo[2] }}'>Continuar</a></div>
    <div class='grid'><div class='card'>Questões respondidas<div class='stat'>{{ total }}</div></div>
    <div class='card'>Acertos<div class='stat'>{{ acertos }}</div></div><div class='card'>Aproveitamento<div class='stat'>{{ pct }}%</div></div></div>
    <div class='grid'><a class='card' href='{{ url_for("aprender") }}'><h3>Aprender</h3><p>Aulas e conteúdos.</p></a>
    <a class='card' href='{{ url_for("praticar") }}'><h3>Prática adaptativa</h3><p>Questões nos pontos que você mais precisa.</p></a>
    <a class='card' href='{{ url_for("jogos") }}'><h3>+Study Games</h3><p>Desafios matemáticos.</p></a></div>""",
                  nome=session["nome"], total=total, acertos=acertos, pct=pct, passo=passo)


@app.route("/plano")
@login_obrigatorio
def plano():
    uid = session["uid"]
    sessoes, minutos, periodo = gerar_plano(uid)
    dom, qtd = estado_por_conteudo(uid)
    itens = []
    for c in CONTEUDOS:
        txt, cls = nivel(dom[c[0]])
        itens.append({"id": c[0], "titulo": c[1], "pct": round(dom[c[0]] or 0), "txt": txt, "cls": cls, "n": qtd[c[0]]})
    return pagina("Meu plano", """<h1>Meu plano de estudos</h1>
    {% if not tem_perfil %}<div class='notice'>Preencha seu <a href='{{ url_for("perfil") }}'><b>perfil</b></a>
    para o plano usar seus dias e horários. Por enquanto, usamos um plano padrão.</div>{% endif %}
    {% if sem_dados %}<div class='card'><h3>Ainda não conhecemos seu nível</h3>
    <p>Faça o diagnóstico para o plano priorizar o que você mais precisa.</p>
    <a class='btn' href='{{ url_for("diagnostico") }}'>Fazer diagnóstico</a></div>{% endif %}
    <div class='card'><h2>Onde você está</h2>{% for i in itens %}
    <p><b>{{ i.titulo }}</b> — <span class='{{ i.cls }}'>{{ i.txt }}</span> <small>({{ i.n }} respostas)</small></p>
    <div class='bar'><span style='width:{{ i.pct }}%'></span></div>{% endfor %}</div>
    <h2>Sua semana ({{ minutos }} min por dia{% if periodo %}, de preferência {{ periodo|lower }}{% endif %})</h2>
    <div class='grid two'>{% for s in sessoes %}<div class='card'><small>{{ s.dia }}</small><h3>{{ s.titulo }}</h3>
    <p>{{ s.foco }}</p><p>📖 {{ s.leitura }} min de leitura<br>✏️ {{ s.exercicios }} min (cerca de {{ s.qtd_q }} questões)</p>
    <a class='btn' href='{{ url_for("conteudo", cid=s.cid) }}'>Estudar</a></div>{% endfor %}</div>
    <a class='btn' href='{{ url_for("praticar") }}'>Praticar agora</a>
    <a class='btn' href='{{ url_for("perfil") }}'>Ajustar rotina</a>""",
                  sessoes=sessoes, minutos=minutos, periodo=periodo, itens=itens,
                  tem_perfil=obter_perfil(uid) is not None, sem_dados=all(v == 0 for v in qtd.values()))


# ----------------------------------------------------------------------------
# APRENDER / EXERCÍCIOS / JOGOS
# ----------------------------------------------------------------------------
@app.route("/aprender")
@login_obrigatorio
def aprender():
    return pagina("Aprender", """<h1>Aprender Matemática</h1><div class='grid two'>
    {% for c in conteudos %}<div class='card'><small>{{ c[2] }}</small><h2>{{ c[1] }}</h2>
    <p>{{ c[3] }}</p><a class='btn' href='{{ url_for("conteudo", cid=c[0]) }}'>Estudar</a></div>{% endfor %}
    </div>""", conteudos=CONTEUDOS)


@app.route("/conteudo/<int:cid>")
@login_obrigatorio
def conteudo(cid):
    c = CPOR_ID.get(cid)
    if not c:
        return redirect(url_for("aprender"))
    return pagina(c[1], """<div class='card'><small>{{ c[2] }}</small><h1>{{ c[1] }}</h1>
    <p>{{ c[3] }}</p><a class='btn' href='{{ url_for("exercicios") }}'>Praticar exercícios</a>
    <a class='btn' href='{{ url_for("aprender") }}'>Voltar</a></div>""", c=c)


def mostrar_questao(q, origem):
    return pagina("Questão", """<div class='card'><small>{{ tema }}</small><h1>{{ q[1] }}</h1>
    <form method='post' action='{{ url_for("responder", qid=q[0]) }}'>
    <input type='hidden' name='origem' value='{{ origem }}'>
    {% for op in q[2] %}<label class='option'><input type='radio' name='resposta' value='{{ op }}' required> {{ op }}</label>{% endfor %}
    <button class='btn'>Verificar resposta</button></form></div>""",
                  q=q, origem=origem, tema=CPOR_ID[q[5]][1])


@app.route("/exercicios")
@login_obrigatorio
def exercicios():
    return pagina("Exercícios", """<h1>Exercícios de Matemática</h1>
    <div class='card'><h3>Prática adaptativa</h3><p>Questões escolhidas de acordo com as suas dificuldades.</p>
    <a class='btn' href='{{ url_for("praticar") }}'>Começar</a></div>
    {% for q in questoes %}<div class='card'><small>{{ conteudos[q[5]][1] }}</small><h3>{{ q[1] }}</h3>
    <a class='btn' href='{{ url_for("questao", qid=q[0]) }}'>Responder</a></div>{% endfor %}""",
                  questoes=QUESTOES, conteudos=CPOR_ID)


@app.route("/questao/<int:qid>")
@login_obrigatorio
def questao(qid):
    q = QPOR_ID.get(qid)
    return mostrar_questao(q, "exercicio") if q else redirect(url_for("exercicios"))


@app.route("/praticar")
@login_obrigatorio
def praticar():
    return mostrar_questao(escolher_questao(session["uid"]), "adaptativo")


@app.route("/responder/<int:qid>", methods=["POST"])
@login_obrigatorio
def responder(qid):
    q = QPOR_ID.get(qid)
    if not q:
        return redirect(url_for("exercicios"))
    resposta = request.form.get("resposta", "")
    origem = request.form.get("origem", "exercicio")
    origem = origem if origem in ORIGENS else "exercicio"
    acertou = resposta == q[3]
    with db() as con:
        con.execute("INSERT INTO respostas(usuario_id,questao_id,resposta,acertou,origem) VALUES(?,?,?,?,?)",
                    (session["uid"], qid, resposta, int(acertou), origem))
    return pagina("Resultado", """<div class='card'><h1 class='{{ classe }}'>{{ msg }}</h1>
    <p>Resposta correta: <b>{{ correta }}</b></p><p>{{ explicacao }}</p>
    {% if not acertou %}<p>Quer rever o conceito? <a href='{{ url_for("conteudo", cid=cid) }}'><b>Abrir explicação de {{ tema }}</b></a></p>{% endif %}
    {% if origem == 'adaptativo' %}<a class='btn' href='{{ url_for("praticar") }}'>Próxima questão</a>{% endif %}
    <a class='btn' href='{{ url_for("exercicios") }}'>Voltar aos exercícios</a>
    <a class='btn' href='{{ url_for("plano") }}'>Ver meu plano</a></div>""",
                  classe="good" if acertou else "bad", acertou=acertou, origem=origem,
                  msg="Muito bem! Resposta correta." if acertou else "Não foi dessa vez. Continue praticando.",
                  correta=q[3], explicacao=q[4], cid=q[5], tema=CPOR_ID[q[5]][1])


@app.route("/jogos")
@login_obrigatorio
def jogos():
    return pagina("Jogos", """<div class='hero'><h1>+Study Games</h1><p>Responda a um desafio matemático aleatório.</p>
    <a class='btn' href='{{ url_for("jogar") }}'>Começar desafio</a></div>""")


@app.route("/jogar")
@login_obrigatorio
def jogar():
    return mostrar_questao(random.choice(QUESTOES), "jogo")


@app.route("/progresso")
@login_obrigatorio
def progresso():
    uid = session["uid"]
    total, acertos, pct = totais(uid)
    with db() as con:
        hist = con.execute("SELECT questao_id,acertou,data FROM respostas WHERE usuario_id=? ORDER BY id DESC LIMIT 10",
                           (uid,)).fetchall()
    return pagina("Progresso", """<h1>Meu progresso</h1><div class='grid'>
    <div class='card'>Respondidas<div class='stat'>{{ total }}</div></div>
    <div class='card'>Acertos<div class='stat'>{{ acertos }}</div></div>
    <div class='card'>Aproveitamento<div class='stat'>{{ pct }}%</div></div></div>
    <div class='card'><h2>Histórico recente</h2>{% for h in hist %}
    <p>Questão {{ h[0] }} — {% if h[1] %}<span class='good'>Correta{% else %}<span class='bad'>Incorreta{% endif %}</span> — {{ h[2] }}</p>
    {% else %}<p>Você ainda não respondeu questões.</p>{% endfor %}</div>""",
                  total=total, acertos=acertos, pct=pct, hist=hist)


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")