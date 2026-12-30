# -*- coding: utf-8 -*-
"""
Alerta Urbano v3.0 — Backend Oficial (Flask + SQLite)
Arquitetura: 3 Pilares Exclusivos (Pets | Segurança Imprensa | Utilidade Pública Oficial)
Blindagem Anti-Fake News: Público cadastra EXCLUSIVAMENTE Pets.
Segurança e Utilidade Pública são alimentadas exclusivamente pelo Robô Coletor Oficial.
"""
import os
import re
import json
import gzip
import shutil
import sqlite3
import time
import hmac
import hashlib
import urllib.request
import urllib.parse
import html
from datetime import datetime, timedelta
import uuid
from flask import Flask, request, jsonify, send_from_directory, make_response, send_file
from werkzeug.utils import secure_filename

app = Flask(__name__, static_folder="static", template_folder="static")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
REPO_DB_PATH = os.path.join(BASE_DIR, "alertas_cascavel.db")
os.makedirs(REPO_UPLOAD_FOLDER, exist_ok=True)

# Persistência automática para Render Persistent Disk (/var/data ou ALERTA_DATA_DIR)
PERSISTENT_DATA_DIR = os.environ.get("ALERTA_DATA_DIR", "/var/data").strip()
USE_PERSISTENT_DISK = bool(
    PERSISTENT_DATA_DIR
    and os.path.isdir(PERSISTENT_DATA_DIR)
    and os.access(PERSISTENT_DATA_DIR, os.W_OK)
)

if USE_PERSISTENT_DISK:
    DB_PATH = os.path.join(PERSISTENT_DATA_DIR, "alertas_cascavel.db")
    if not os.path.exists(DB_PATH) and os.path.exists(REPO_DB_PATH):
        try:
            shutil.copy2(REPO_DB_PATH, DB_PATH)
        except Exception as _e:
            print(f"[STORAGE] Aviso ao copiar banco inicial para {DB_PATH}: {_e}")
    UPLOAD_FOLDER = os.path.join(PERSISTENT_DATA_DIR, "uploads")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    # Garante disponibilidade das imagens iniciais que já estavam em static/uploads
    try:
        for _fname in os.listdir(REPO_UPLOAD_FOLDER):
            _src = os.path.join(REPO_UPLOAD_FOLDER, _fname)
            _dst = os.path.join(UPLOAD_FOLDER, _fname)
            if os.path.isfile(_src) and not os.path.exists(_dst):
                shutil.copy2(_src, _dst)
    except Exception:
        pass
else:
    UPLOAD_FOLDER = REPO_UPLOAD_FOLDER
    DB_PATH = REPO_DB_PATH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB máx por foto
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

ROBO_API_TOKEN = os.environ.get("ALERTA_ROBO_TOKEN", "vortice_robo_oficial_2026")
ADMIN_TOKEN = os.environ.get("ALERTA_ADMIN_TOKEN", "admin_cascavel")

# =====================================================================
# BLINDAGEM DE SEGURANÇA & LGPD — AUTENTICAÇÃO EM 2 CAMADAS DA MESA
# Camada 1: Portão Principal com Logo oficial (Login + Senha)
# Camada 2: Senha individual por Setor (Diretoria tem passe livre total)
# Cookie HttpOnly assinado com HMAC-SHA256 + Anti-Força-Bruta por IP
# Senhas 100% amigáveis para celular (apenas letras e números)
# =====================================================================
MESA_PORTAL_USER_DEFAULT = os.environ.get("MESA_PORTAL_USER", "alertapet").strip().lower()
MESA_PORTAL_PASSWORD_DEFAULT = os.environ.get("MESA_PORTAL_PASSWORD", "alerta2026")
MESA_ADMIN_USER = os.environ.get("MESA_ADMIN_USER", "diretoria").strip().lower()
MESA_ADMIN_PASSWORD = os.environ.get("MESA_DIRETORIA_PASSWORD", "diretoria2026")
MESA_SECRET_KEY = os.environ.get(
    "MESA_SECRET_KEY",
    hashlib.sha256((MESA_ADMIN_PASSWORD + "_vortice_mesa_hmac_2026").encode("utf-8")).hexdigest()
)
MESA_SESSION_COOKIE = "apb_mesa_session"
MESA_SESSION_TTL_SECONDS = 12 * 3600  # 12 horas
_MESA_LOGIN_TENTATIVAS = {}  # ip -> [timestamps_falha]

MESA_SETORES_SEED = [
    ("portal", "Entrada da Mesa (Portão Geral)", MESA_PORTAL_USER_DEFAULT, MESA_PORTAL_PASSWORD_DEFAULT, 0),
    ("diretoria", "Diretoria", "diretoria", MESA_ADMIN_PASSWORD, 1),
    ("comercial", "Comercial", "comercial", "comercial2026", 2),
    ("financeiro", "Financeiro", "financeiro", "financeiro2026", 3),
    ("operacao", "Operação", "operacao", "operacao2026", 4),
    ("ti", "TI", "ti", "tialerta2026", 5),
    ("expansao", "Expansão", "expansao", "expansao2026", 6),
    ("denuncias", "Denúncias", "denuncias", "denuncias2026", 7),
]
MESA_SETORES_VALIDOS = {item[0] for item in MESA_SETORES_SEED if item[0] != "portal"}

MESA_LOGIN_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>Mesa Operacional — Voz dos Pets Brasil</title>
  <link rel="icon" type="image/png" href="/static/brand/voz_dos_pets_brasil/icone_c2_mesa.png">
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800;900&display=swap" rel="stylesheet">
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background: radial-gradient(circle at top, #FBF8F2 0%, #EDE4D4 55%, #DFCEB7 100%);
      font-family: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
      color: #2E2417;
      padding: 20px 16px;
    }
    .login-shell {
      width: 100%;
      max-width: 420px;
      background: #FFFFFF;
      border: 1.5px solid #DECDB6;
      border-radius: 22px;
      overflow: hidden;
      box-shadow: 0 24px 60px rgba(46, 36, 23, 0.16);
    }
    .login-hero {
      background: linear-gradient(135deg, #EDE4D4 0%, #DFCEB7 100%);
      padding: 28px 24px 22px;
      text-align: center;
      border-bottom: 1px solid #DECDB6;
    }
    .logo-ring {
      width: 88px;
      height: 88px;
      margin: 0 auto 12px;
      border-radius: 50%;
      background: #FFFFFF;
      border: 3px solid #BFA782;
      box-shadow: 0 10px 24px rgba(158, 133, 96, 0.25);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 10px;
    }
    .logo-ring img {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }
    .badge {
      display: inline-block;
      font-size: 10px;
      font-weight: 900;
      letter-spacing: 1px;
      text-transform: uppercase;
      background: rgba(255, 255, 255, 0.85);
      color: #7A6343;
      border: 1px solid #D3BC9A;
      padding: 4px 10px;
      border-radius: 999px;
      margin-bottom: 8px;
    }
    .login-hero h1 {
      margin: 0;
      font-size: 22px;
      font-weight: 900;
      color: #2E2417;
      letter-spacing: -0.3px;
    }
    .login-hero p {
      margin: 5px 0 0;
      font-size: 12.5px;
      font-weight: 600;
      color: #6B5B45;
      line-height: 1.45;
    }
    .login-body {
      padding: 24px 24px 22px;
    }
    label {
      display: block;
      font-size: 11px;
      font-weight: 800;
      color: #5C4D38;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      margin-bottom: 6px;
    }
    .field-wrap {
      position: relative;
      margin-bottom: 16px;
    }
    input {
      width: 100%;
      height: 46px;
      border: 1.5px solid #D9CCB8;
      border-radius: 12px;
      padding: 0 14px;
      font-size: 15px;
      font-weight: 700;
      color: #1E293B;
      background: #FCFBF9;
      font-family: inherit;
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    input:focus {
      border-color: #9E8560;
      background: #FFFFFF;
      box-shadow: 0 0 0 3px rgba(191, 167, 130, 0.22);
    }
    .input-pass {
      padding-right: 84px;
    }
    .btn-ver-senha {
      position: absolute;
      right: 8px;
      top: 50%;
      transform: translateY(-50%);
      height: 32px;
      padding: 0 10px;
      border-radius: 8px;
      border: 1px solid #D9CCB8;
      background: #F4EFE6;
      color: #5C4D38;
      font-size: 11px;
      font-weight: 800;
      cursor: pointer;
      font-family: inherit;
      width: auto;
    }
    .btn-entrar {
      width: 100%;
      height: 48px;
      border: none;
      border-radius: 12px;
      background: linear-gradient(135deg, #BFA782 0%, #9E8560 100%);
      color: #FFFFFF;
      font-size: 15px;
      font-weight: 900;
      cursor: pointer;
      font-family: inherit;
      box-shadow: 0 8px 20px rgba(158, 133, 96, 0.3);
      transition: transform 0.12s ease, opacity 0.15s ease;
    }
    .btn-entrar:active { transform: scale(0.99); }
    .btn-entrar:disabled { opacity: 0.65; cursor: not-allowed; }
    .erro {
      display: none;
      background: #FEF2F2;
      border: 1px solid #FECACA;
      color: #B91C1C;
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 12.5px;
      font-weight: 700;
      margin-bottom: 14px;
    }
    .rodape {
      margin-top: 16px;
      padding-top: 14px;
      border-top: 1px solid #EFE7DA;
      text-align: center;
      font-size: 11px;
      color: #7A6B57;
      font-weight: 600;
      line-height: 1.5;
    }
  </style>
</head>
<body>
  <div class="login-shell">
    <div class="login-hero">
      <div class="logo-ring">
        <img src="/static/brand/voz_dos_pets_brasil/icone_c2_mesa.png" alt="Logo Voz dos Pets Brasil">
      </div>
      <h1>Voz dos Pets Brasil</h1>
    </div>

    <div class="login-body">
      <div id="msg-erro" class="erro"></div>
      <form id="form-login-mesa">
        <label for="mesa-user">Login de Acesso</label>
        <div class="field-wrap">
          <input type="text" id="mesa-user" value="alertapet" autocomplete="username" autocapitalize="none" required>
        </div>

        <label for="mesa-pass">Senha de Acesso</label>
        <div class="field-wrap">
          <input type="password" id="mesa-pass" class="input-pass" placeholder="Digite a senha de entrada" autocomplete="current-password" required autofocus>
          <button type="button" class="btn-ver-senha" id="btn-toggle-pass" onclick="alternarVisibilidadeSenha()">Mostrar</button>
        </div>

        <button type="submit" id="btn-entrar-mesa" class="btn-entrar">Entrar na Mesa Operacional</button>
      </form>
    </div>
  </div>
  <script>
    function alternarVisibilidadeSenha() {
      const inp = document.getElementById('mesa-pass');
      const btn = document.getElementById('btn-toggle-pass');
      if (!inp || !btn) return;
      if (inp.type === 'password') {
        inp.type = 'text';
        btn.textContent = 'Ocultar';
      } else {
        inp.type = 'password';
        btn.textContent = 'Mostrar';
      }
    }

    document.getElementById('form-login-mesa').addEventListener('submit', async function(e) {
      e.preventDefault();
      const err = document.getElementById('msg-erro');
      const btn = document.getElementById('btn-entrar-mesa');
      err.style.display = 'none';
      btn.disabled = true;
      btn.textContent = 'Validando acesso...';
      try {
        const r = await fetch('/api/mesa/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            usuario: document.getElementById('mesa-user').value.trim(),
            senha: document.getElementById('mesa-pass').value.trim()
          })
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) {
          err.textContent = j.error || 'Login ou senha incorretos.';
          err.style.display = 'block';
          btn.disabled = false;
          btn.textContent = 'Entrar na Mesa Operacional';
          return;
        }
        window.location.href = '/mesa';
      } catch (_) {
        err.textContent = 'Falha de conexão com o servidor.';
        err.style.display = 'block';
        btn.disabled = false;
        btn.textContent = 'Entrar na Mesa Operacional';
      }
    });
  </script>
</body>
</html>"""


def _obter_ip_cliente():
    xff = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return xff or (request.remote_addr or "local")


def _buscar_credenciais_setores():
    """Retorna dict setor -> {nome_exibicao, login_usuario, senha, ordem} direto do SQLite."""
    out = {}
    for setor, nome, login_u, senha, ordem in MESA_SETORES_SEED:
        out[setor] = {
            "setor": setor,
            "nome_exibicao": nome,
            "login_usuario": login_u,
            "senha": senha,
            "ordem": ordem,
        }
    try:
        conn = sqlite3.connect(DB_PATH, timeout=15)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT setor, nome_exibicao, login_usuario, senha, ordem FROM mesa_setores_senhas ORDER BY ordem ASC")
        for row in cur.fetchall():
            out[row["setor"]] = {
                "setor": row["setor"],
                "nome_exibicao": row["nome_exibicao"],
                "login_usuario": (row["login_usuario"] or "").strip().lower(),
                "senha": row["senha"] or "",
                "ordem": row["ordem"],
            }
        conn.close()
    except Exception:
        pass
    return out


def _gerar_cookie_sessao_mesa(portal_ok=True, setores=None):
    exp = int(time.time()) + MESA_SESSION_TTL_SECONDS
    setores_limpos = sorted({s.strip().lower() for s in (setores or []) if s and s.strip().lower() in MESA_SETORES_VALIDOS})
    portal_flag = "1" if portal_ok else "0"
    setores_csv = ",".join(setores_limpos)
    payload = f"{portal_flag}|{setores_csv}|{exp}"
    sig = hmac.new(MESA_SECRET_KEY.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def _ler_sessao_mesa():
    """Retorna {'portal_ok': bool, 'setores': set[str], 'eh_diretoria': bool}."""
    vazio = {"portal_ok": False, "setores": set(), "eh_diretoria": False}
    raw = (request.cookies.get(MESA_SESSION_COOKIE) or "").strip()
    if not raw or raw.count("|") != 3:
        return vazio
    portal_flag, setores_csv, exp_str, sig = raw.split("|", 3)
    try:
        exp = int(exp_str)
    except Exception:
        return vazio
    if exp < int(time.time()):
        return vazio
    payload = f"{portal_flag}|{setores_csv}|{exp_str}"
    esperado = hmac.new(MESA_SECRET_KEY.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, esperado):
        return vazio
    setores = {s for s in setores_csv.split(",") if s in MESA_SETORES_VALIDOS}
    portal_ok = (portal_flag == "1") or bool(setores)
    return {
        "portal_ok": portal_ok,
        "setores": setores,
        "eh_diretoria": "diretoria" in setores,
    }


def _sessao_mesa_valida():
    return _ler_sessao_mesa()["portal_ok"]


def _setores_permitidos_para_rota(path):
    """Mapeia cada rota privada da Mesa para os setores autorizados (diretoria sempre tem acesso total)."""
    if path == "/api/mesa/auth/senhas":
        return {"diretoria"}
    if path.startswith("/api/mesa/diretoria/"):
        return {"diretoria"}
    if path.startswith("/api/mesa/denuncias") or path.startswith("/api/mesa/anti-clonagem"):
        return {"diretoria", "denuncias"}
    if path.startswith("/api/mesa/cidades/"):
        return {"diretoria", "expansao"}
    if path.startswith("/api/mesa/ti/"):
        return {"diretoria", "ti"}
    if path in ("/api/mesa/salvar-catalogo", "/api/mesa/salvar-perfis"):
        return {"diretoria", "comercial", "financeiro", "operacao"}
    if path.startswith("/api/mesa/comercial/"):
        return {"diretoria", "comercial"}
    if path.startswith("/api/admin/ongs/") or path.startswith("/api/admin/esteticas/") or path.startswith("/api/admin/alertas/") or path.startswith("/api/mesa/carrosseis/") or path in ("/api/ongs/pendentes", "/api/ong/intervencao-presidencia"):
        return {"diretoria", "operacao"}
    if path.startswith("/api/cockpit/"):
        return {"diretoria", "operacao"}
    if path.startswith("/api/mesa/patrocinadores"):
        return {"diretoria", "comercial"}
    return {"diretoria"}


def _setar_cookie_mesa(resp, portal_ok=True, setores=None):
    cookie_val = _gerar_cookie_sessao_mesa(portal_ok=portal_ok, setores=setores)
    eh_https = request.is_secure or (request.headers.get("X-Forwarded-Proto", "").lower() == "https")
    resp.set_cookie(
        MESA_SESSION_COOKIE,
        cookie_val,
        max_age=MESA_SESSION_TTL_SECONDS,
        httponly=True,
        samesite="Lax",
        secure=eh_https,
        path="/",
    )
    return resp


def _verificar_rate_limit_mesa(ip):
    agora = time.time()
    janela = 15 * 60
    falhas = [ts for ts in _MESA_LOGIN_TENTATIVAS.get(ip, []) if agora - ts < janela]
    _MESA_LOGIN_TENTATIVAS[ip] = falhas
    return falhas, agora


_RATE_LIMIT_BUCKETS = {}
_RATE_LIMIT_LOCK = None
try:
    import threading
    _RATE_LIMIT_LOCK = threading.Lock()
except Exception:
    _RATE_LIMIT_LOCK = None


def _verificar_rate_limit_geral(escopo, chave, janela_seg, limite, registrar=True):
    """Retorna (permitido, restantes). Limita rajadas de bot/flood em uploads, posts e perfis."""
    agora = time.time()
    bucket_key = f"{escopo}:{chave}"

    def _op():
        arr = [ts for ts in _RATE_LIMIT_BUCKETS.get(bucket_key, []) if agora - ts < janela_seg]
        if len(arr) >= limite:
            _RATE_LIMIT_BUCKETS[bucket_key] = arr
            return False, 0
        if registrar:
            arr.append(agora)
        _RATE_LIMIT_BUCKETS[bucket_key] = arr
        return True, max(0, limite - len(arr))

    if _RATE_LIMIT_LOCK:
        with _RATE_LIMIT_LOCK:
            return _op()
    return _op()


def _resolver_precisao_local(tipo, status_pet="", subtipo_evento="", solicitado=""):
    """Regra oficial de privacidade 200 m (Rigo):
    - Apenas Avistei (via pública) e Alerta Urbano: precisão exata.
    - Perdido (Ponto 0): padrão aproximada_200m; exata apenas se o tutor marcar explicitamente.
    - Adoção, Doação, Resgatado, Pet Resgatado e Animal Comunitário: SEMPRE aproximada_200m."""
    tp = str(tipo or "").strip().lower()
    st = str(status_pet or "").strip().lower()
    sub = str(subtipo_evento or "").strip().lower()
    sol = str(solicitado or "").strip().lower()
    if tp == "pet_avistado" or st == "avistado":
        return "aproximada_200m" if sub == "resgatado" else "exata"
    if tp in ("pet_adocao", "doacao_equipamento", "pet_resgatado", "animal_comunitario") or st in ("adocao", "doacao", "doado", "resgatado", "comunitario"):
        return "aproximada_200m"
    if tp == "pet_perdido" or st in ("perdido", "desaparecido"):
        return "exata" if sol == "exata" else "aproximada_200m"
    return "exata"


def _aplicar_mascara_area_200m(item_id, lat, lng):
    """Deslocamento determinístico (60m–135m) dentro do círculo de 200m — nunca expõe coordenada residencial no JSON."""
    if lat is None or lng is None:
        return lat, lng
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return lat, lng
    if not lat_f or not lng_f:
        return lat_f, lng_f
    import math as _m
    digest = hashlib.sha256(f"apb_area200_{item_id}".encode("utf-8")).digest()
    ang = (int.from_bytes(digest[:4], "big") / 0xFFFFFFFF) * (2.0 * _m.pi)
    dist_m = 60.0 + (int.from_bytes(digest[4:8], "big") / 0xFFFFFFFF) * 75.0
    dlat = (dist_m * _m.cos(ang)) / 111320.0
    dlng = (dist_m * _m.sin(ang)) / (111320.0 * max(0.2, _m.cos(_m.radians(lat_f))))
    return round(lat_f + dlat, 6), round(lng_f + dlng, 6)


def _limpar_uploads_orfaos_se_necessario(min_idade_seg=86400, forcar=False):
    """Remove uploads órfãos (>24h e sem vínculo em NENHUMA tabela/carrossel) quando o disco passa de 75%.
    Nunca apaga fotos de carrosséis ativos, Meus Pets, capas ou marcações de estética."""
    upload_dir = app.config.get("UPLOAD_FOLDER")
    if not upload_dir or not os.path.isdir(upload_dir):
        return 0
    if not forcar:
        try:
            uso = shutil.disk_usage(upload_dir)
            pct = (uso.used / max(uso.total, 1)) * 100.0
            if uso.free > 200 * 1024 * 1024 and not (uso.total <= 5 * 1024 * 1024 * 1024 and pct >= 75.0):
                return 0
        except Exception:
            return 0

    referencias = set()
    _re_up = re.compile(r"/static/uploads/([A-Za-z0-9._\-]+)")
    try:
        conn = get_db()
        cur = conn.cursor()
        # Primeiro expira referências de carrossel de Estética Animal (>30d), nunca tocando em ONGs
        try:
            cur.execute("""
                UPDATE alertas
                SET ativo = 0, foto_url = '', carrossel_fotos_json = ''
                WHERE tipo = 'carrossel_passeio'
                  AND LOWER(COALESCE(entidade_tipo, '')) = 'estetica'
                  AND COALESCE(expira_em, '') != ''
                  AND datetime(expira_em) <= datetime('now')
            """)
            if cur.rowcount > 0:
                conn.commit()
        except Exception:
            pass

        for q in (
            "SELECT foto_url, COALESCE(carrossel_fotos_json, '') FROM alertas WHERE COALESCE(foto_url, '') != '' OR COALESCE(carrossel_fotos_json, '') != ''",
            "SELECT foto_url, COALESCE(fotos_json, '') FROM meus_pets WHERE COALESCE(foto_url, '') != '' OR COALESCE(fotos_json, '') != ''",
            "SELECT foto_url, COALESCE(capa_url, '') FROM usuarios WHERE COALESCE(foto_url, '') != '' OR COALESCE(capa_url, '') != ''",
            "SELECT COALESCE(logo_url, ''), COALESCE(foto_url, '') FROM ongs WHERE COALESCE(logo_url, '') != '' OR COALESCE(foto_url, '') != ''",
            "SELECT COALESCE(foto_url, ''), COALESCE(capa_url, '') FROM esteticas_pet WHERE COALESCE(foto_url, '') != '' OR COALESCE(capa_url, '') != ''",
            "SELECT foto_url FROM estetica_pet_marcacoes WHERE COALESCE(foto_url, '') != ''",
            "SELECT logo_url FROM parceiros WHERE COALESCE(logo_url, '') != ''",
            "SELECT imagem_url FROM parceiro_produtos WHERE COALESCE(imagem_url, '') != ''",
            "SELECT autor_foto FROM alertas_comunidade WHERE COALESCE(autor_foto, '') != ''",
            "SELECT autor_foto FROM comentarios_pets WHERE COALESCE(autor_foto, '') != ''",
            "SELECT COALESCE(logo_data, ''), COALESCE(banner_data, '') FROM patrocinadores_campanhas WHERE COALESCE(logo_data, '') != '' OR COALESCE(banner_data, '') != ''",
        ):
            try:
                for row in cur.execute(q).fetchall():
                    for cell in row:
                        val = str(cell or "")
                        if "/static/uploads/" in val:
                            for fname in _re_up.findall(val):
                                referencias.add(fname)
            except Exception:
                pass
        conn.close()
    except Exception:
        return 0

    agora = time.time()
    removidos = 0
    for nome in os.listdir(upload_dir):
        if not nome.startswith("upload_") or nome in referencias:
            continue
        p = os.path.join(upload_dir, nome)
        try:
            if os.path.isfile(p) and (agora - os.path.getmtime(p)) >= min_idade_seg:
                os.remove(p)
                removidos += 1
        except Exception:
            pass
    return removidos


def _converter_data_image_para_upload_webp(valor, prefixo="img", max_dim=1080, quality=78):
    """Converte imagens Base64 (data:image/...) para arquivo WebP leve em UPLOAD_FOLDER, evitando inchaço do SQLite."""
    import base64 as _b64
    import io as _io
    s = str(valor or "").strip()
    if not s.startswith("data:image/"):
        return s
    upload_dir = app.config.get("UPLOAD_FOLDER")
    if not upload_dir:
        return s
    try:
        os.makedirs(upload_dir, exist_ok=True)
        uso_disco = shutil.disk_usage(upload_dir)
        pct_uso = (uso_disco.used / max(uso_disco.total, 1)) * 100.0
        if (uso_disco.total <= 5 * 1024 * 1024 * 1024 and pct_uso >= 92.0) or uso_disco.free < 50 * 1024 * 1024:
            return s
    except Exception:
        pass
    try:
        if "," not in s:
            return ""
        _hdr, b64_part = s.split(",", 1)
        raw_bytes = _b64.b64decode(b64_part, validate=False)
        if not raw_bytes or len(raw_bytes) > 4 * 1024 * 1024:
            return ""
        from PIL import Image
        im = Image.open(_io.BytesIO(raw_bytes))
        w, h = im.size
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
        pref = re.sub(r"[^a-zA-Z0-9_]", "", str(prefixo or "img"))[:16] or "img"
        filename = f"upload_{pref}_{digest}.webp"
        filepath = os.path.join(upload_dir, filename)
        if not os.path.exists(filepath):
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            im.save(filepath, "WEBP", quality=quality, method=4)
        return f"/static/uploads/{filename}"
    except Exception:
        return s


@app.before_request
def proteger_rotas_mesa_operacional():
    """Bloqueia no servidor qualquer acesso sem senha ou fora do setor autorizado na Mesa Operacional."""
    path = request.path or ""
    if path in ("/api/mesa/auth/login", "/api/mesa/auth/logout", "/api/mesa/auth/status"):
        return None

    eh_static_mesa = (path == "/static/mesa_operacional.html")
    eh_api_privada = (
        path.startswith("/api/mesa/")
        or path.startswith("/api/admin/")
        or path.startswith("/api/cockpit/")
        or path == "/api/ongs/pendentes"
        or path == "/api/ong/intervencao-presidencia"
    )
    if not eh_static_mesa and not eh_api_privada:
        return None

    if eh_static_mesa:
        resp = make_response("", 302)
        resp.headers["Location"] = "/mesa"
        return resp

    # Permite automação interna autenticada com cabeçalho X-Admin-Token igual ao ADMIN_TOKEN
    hdr_tok = (request.headers.get("X-Admin-Token") or "").strip()
    if hdr_tok and hmac.compare_digest(hdr_tok, ADMIN_TOKEN):
        return None

    sessao = _ler_sessao_mesa()
    if not sessao["portal_ok"]:
        return jsonify({"error": "Acesso restrito. Faça login na Mesa Operacional."}), 401

    if path == "/api/mesa/auth/setor" or path.startswith("/api/mesa/plano-rebranding") or path.startswith("/api/mesa/agenda"):
        return None

    if sessao["eh_diretoria"]:
        return None

    permitidos = _setores_permitidos_para_rota(path)
    if sessao["setores"].intersection(permitidos):
        return None

    return jsonify({"error": "Acesso negado: este recurso pertence a outro setor da Mesa Operacional."}), 403


@app.route("/api/mesa/auth/login", methods=["POST"])
def api_mesa_auth_login():
    """Camada 1: Login do Portão Principal da Mesa Operacional."""
    ip = _obter_ip_cliente()
    falhas, agora = _verificar_rate_limit_mesa(ip)
    if len(falhas) >= 5:
        return jsonify({"error": "Muitas tentativas inválidas. Aguarde 15 minutos e tente novamente."}), 429

    data = request.get_json(silent=True) or {}
    usuario = (data.get("usuario") or "").strip().lower()
    senha = str(data.get("senha") or "").strip()

    creds = _buscar_credenciais_setores()
    portal_cred = creds.get("portal") or {"login_usuario": MESA_PORTAL_USER_DEFAULT, "senha": MESA_PORTAL_PASSWORD_DEFAULT}
    dir_cred = creds.get("diretoria") or {"login_usuario": "diretoria", "senha": MESA_ADMIN_PASSWORD}

    # Aceita login do Portão (alertapet / login configurado / mesa) + senha do Portão
    logins_portal_aceitos = {portal_cred.get("login_usuario") or "alertapet", "alertapet", "mesa"}
    ok_portal = (usuario in logins_portal_aceitos) and hmac.compare_digest(senha, portal_cred.get("senha") or "")

    # Retrocompatibilidade inteligente: se digitar diretoria + senha da diretoria direto na porta, entra já liberando portal + diretoria
    ok_diretoria_direto = (usuario == (dir_cred.get("login_usuario") or "diretoria")) and hmac.compare_digest(senha, dir_cred.get("senha") or "")

    if not (ok_portal or ok_diretoria_direto):
        falhas.append(agora)
        _MESA_LOGIN_TENTATIVAS[ip] = falhas
        restantes = max(0, 5 - len(falhas))
        return jsonify({"error": f"Login ou senha incorretos. Tentativas restantes: {restantes}."}), 401

    _MESA_LOGIN_TENTATIVAS.pop(ip, None)
    setores_iniciais = ["diretoria"] if ok_diretoria_direto else []
    resp = make_response(jsonify({
        "ok": True,
        "usuario": usuario,
        "portal_ok": True,
        "setores": setores_iniciais,
        "eh_diretoria": ok_diretoria_direto,
    }))
    return _setar_cookie_mesa(resp, portal_ok=True, setores=setores_iniciais)


@app.route("/api/mesa/auth/setor", methods=["POST"])
def api_mesa_auth_setor():
    """Camada 2: Valida a senha individual de um dos 7 setores após entrar no Portão da Mesa."""
    ip = _obter_ip_cliente()
    falhas, agora = _verificar_rate_limit_mesa(ip)
    if len(falhas) >= 5:
        return jsonify({"error": "Muitas tentativas inválidas. Aguarde 15 minutos e tente novamente."}), 429

    sessao = _ler_sessao_mesa()
    if not sessao["portal_ok"]:
        return jsonify({"error": "Faça primeiro o login de entrada na Mesa Operacional."}), 401

    data = request.get_json(silent=True) or {}
    setor = (data.get("setor") or "").strip().lower()
    senha = str(data.get("senha") or "").strip()

    if setor not in MESA_SETORES_VALIDOS:
        return jsonify({"error": "Setor inválido."}), 400

    creds = _buscar_credenciais_setores()
    cred_setor = creds.get(setor)
    cred_dir = creds.get("diretoria")

    ok_setor = bool(cred_setor) and hmac.compare_digest(senha, cred_setor.get("senha") or "")
    # Senha da Diretoria também destrava qualquer setor com passe livre
    ok_master = bool(cred_dir) and hmac.compare_digest(senha, cred_dir.get("senha") or "")

    if not (ok_setor or ok_master):
        falhas.append(agora)
        _MESA_LOGIN_TENTATIVAS[ip] = falhas
        restantes = max(0, 5 - len(falhas))
        return jsonify({"error": f"Senha do setor incorreta. Tentativas restantes: {restantes}."}), 401

    _MESA_LOGIN_TENTATIVAS.pop(ip, None)
    novos_setores = set(sessao["setores"])
    if ok_master:
        novos_setores.add("diretoria")
    novos_setores.add(setor)

    resp = make_response(jsonify({
        "ok": True,
        "setor": setor,
        "setores": sorted(novos_setores),
        "eh_diretoria": "diretoria" in novos_setores,
    }))
    return _setar_cookie_mesa(resp, portal_ok=True, setores=novos_setores)


@app.route("/api/mesa/auth/senhas", methods=["GET", "POST"])
def api_mesa_auth_senhas():
    """Exclusivo Diretoria: consulta e altera as senhas do Portão Geral e dos 7 setores (letras e números)."""
    if request.method == "GET":
        creds = _buscar_credenciais_setores()
        lista = sorted(creds.values(), key=lambda x: x.get("ordem", 99))
        return jsonify({"ok": True, "itens": lista})

    data = request.get_json(silent=True) or {}
    setor = (data.get("setor") or "").strip().lower()
    nova_senha = str(data.get("nova_senha") or "").strip()
    novo_login = (data.get("login_usuario") or "").strip().lower()

    if setor != "portal" and setor not in MESA_SETORES_VALIDOS:
        return jsonify({"error": "Setor inválido."}), 400
    if len(nova_senha) < 6:
        return jsonify({"error": "A senha precisa ter pelo menos 6 caracteres (use letras e números)."}), 400
    if not re.match(r"^[A-Za-z0-9]+$", nova_senha):
        return jsonify({"error": "Use apenas letras e números na senha (sem espaços ou símbolos)."}), 400
    if setor == "portal" and novo_login and not re.match(r"^[a-z0-9_.-]{3,32}$", novo_login):
        return jsonify({"error": "Login inválido. Use de 3 a 32 letras ou números."}), 400

    conn = get_db()
    cur = conn.cursor()
    if setor == "portal" and novo_login:
        cur.execute(
            "UPDATE mesa_setores_senhas SET login_usuario = ?, senha = ?, updated_at = CURRENT_TIMESTAMP WHERE setor = ?",
            (novo_login, nova_senha, setor),
        )
    else:
        cur.execute(
            "UPDATE mesa_setores_senhas SET senha = ?, updated_at = CURRENT_TIMESTAMP WHERE setor = ?",
            (nova_senha, setor),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "setor": setor, "mensagem": "Senha atualizada com sucesso!"})


def _ensure_plano_rebranding_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mesa_plano_rebranding (
            item_num INTEGER PRIMARY KEY,
            concluido INTEGER DEFAULT 0,
            nota TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


@app.route("/api/mesa/plano-rebranding", methods=["GET", "POST"])
def api_mesa_plano_rebranding():
    """Persistência oficial dos 13 itens do Plano de Ação Voz dos Pets Brasil na Mesa Operacional."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_plano_rebranding_table(cur)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        try:
            item_num = int(data.get("item_num") or 0)
        except (TypeError, ValueError):
            item_num = 0
        if item_num < 1 or item_num > 13:
            conn.close()
            return jsonify({"ok": False, "error": "Item inválido (1 a 13)."}), 400
        concluido = 1 if data.get("concluido") else 0
        nota = str(data.get("nota") or "").strip()[:300]
        cur.execute("""
            INSERT INTO mesa_plano_rebranding (item_num, concluido, nota, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(item_num) DO UPDATE SET
                concluido = excluded.concluido,
                nota = excluded.nota,
                updated_at = CURRENT_TIMESTAMP
        """, (item_num, concluido, nota))
        conn.commit()
    rows = cur.execute("SELECT item_num, concluido, nota, updated_at FROM mesa_plano_rebranding ORDER BY item_num ASC").fetchall()
    conn.close()
    itens = {
        str(r["item_num"]): {
            "concluido": int(r["concluido"] or 0),
            "nota": r["nota"] or "",
            "updated_at": r["updated_at"] or "",
        }
        for r in rows
    }
    return jsonify({"ok": True, "itens": itens})


def _ensure_agenda_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mesa_agenda_compromissos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chave_unica TEXT UNIQUE DEFAULT '',
            titulo TEXT NOT NULL,
            data_hora_brt TEXT NOT NULL,
            contato TEXT DEFAULT '',
            instituicao TEXT DEFAULT '',
            setor_contato TEXT DEFAULT '',
            observacoes TEXT DEFAULT '',
            prioridade TEXT DEFAULT 'critica',
            concluido INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sistema_flags (
            chave TEXT PRIMARY KEY,
            valor TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'mesa_agenda_sebrae_20270111_v1'").fetchone():
        cur.execute("""
            INSERT OR IGNORE INTO mesa_agenda_compromissos
                (chave_unica, titulo, data_hora_brt, contato, instituicao, setor_contato, observacoes, prioridade, concluido)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'critica', 0)
        """, (
            "sebrae_murilo_20270111_1000",
            "Reunião SEBRAE — Murilo (Setor de Startup)",
            "2027-01-11 10:00",
            "Murilo",
            "SEBRAE",
            "Setor de Startup",
            "Reunião agendada para segunda-feira, 11/01/2027 às 10:00 da manhã (horário de Brasília) com o Murilo do setor de Startup do SEBRAE.",
        ))
        cur.execute(
            "INSERT OR REPLACE INTO sistema_flags (chave, valor) VALUES ('mesa_agenda_sebrae_20270111_v1', '1')"
        )


def _listar_agenda_compromissos(cur):
    rows = cur.execute("""
        SELECT id, chave_unica, titulo, data_hora_brt, contato, instituicao,
               setor_contato, observacoes, prioridade, concluido, created_at, updated_at
        FROM mesa_agenda_compromissos
        ORDER BY COALESCE(concluido, 0) ASC, data_hora_brt ASC, id ASC
    """).fetchall()
    return [
        {
            "id": int(r["id"]),
            "chave_unica": r["chave_unica"] or "",
            "titulo": r["titulo"] or "",
            "data_hora_brt": r["data_hora_brt"] or "",
            "contato": r["contato"] or "",
            "instituicao": r["instituicao"] or "",
            "setor_contato": r["setor_contato"] or "",
            "observacoes": r["observacoes"] or "",
            "prioridade": (r["prioridade"] or "critica").lower(),
            "concluido": int(r["concluido"] or 0),
            "created_at": r["created_at"] or "",
            "updated_at": r["updated_at"] or "",
        }
        for r in rows
    ]


@app.route("/api/mesa/agenda", methods=["GET", "POST"])
def api_mesa_agenda():
    """Agenda persistente da Diretoria / Mesa Operacional (compromissos e reuniões com contador)."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_agenda_table(cur)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        titulo = str(data.get("titulo") or "").strip()[:160]
        data_hora_brt = str(data.get("data_hora_brt") or "").strip()[:16].replace("T", " ")
        contato = str(data.get("contato") or "").strip()[:80]
        instituicao = str(data.get("instituicao") or "").strip()[:80]
        setor_contato = str(data.get("setor_contato") or "").strip()[:80]
        observacoes = str(data.get("observacoes") or "").strip()[:500]
        prioridade = str(data.get("prioridade") or "critica").strip().lower()
        if prioridade not in ("critica", "normal"):
            prioridade = "critica"
        concluido = 1 if data.get("concluido") else 0
        if not titulo or not re.match(r"^\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}$", data_hora_brt):
            conn.close()
            return jsonify({"ok": False, "error": "Informe título e data/hora válida (AAAA-MM-DD HH:MM)."}), 400
        try:
            ag_id = int(data.get("id") or 0)
        except (TypeError, ValueError):
            ag_id = 0
        if ag_id > 0:
            cur.execute("""
                UPDATE mesa_agenda_compromissos
                SET titulo = ?, data_hora_brt = ?, contato = ?, instituicao = ?,
                    setor_contato = ?, observacoes = ?, prioridade = ?, concluido = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (titulo, data_hora_brt, contato, instituicao, setor_contato, observacoes, prioridade, concluido, ag_id))
        else:
            chave = str(data.get("chave_unica") or "").strip()[:80]
            if not chave:
                chave = f"ag_{int(datetime.utcnow().timestamp() * 1000)}"
            cur.execute("""
                INSERT INTO mesa_agenda_compromissos
                    (chave_unica, titulo, data_hora_brt, contato, instituicao, setor_contato, observacoes, prioridade, concluido)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (chave, titulo, data_hora_brt, contato, instituicao, setor_contato, observacoes, prioridade, concluido))
        conn.commit()
    itens = _listar_agenda_compromissos(cur)
    conn.close()
    return jsonify({"ok": True, "server_now_utc": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), "itens": itens})


@app.route("/api/mesa/agenda/<int:ag_id>/toggle", methods=["POST"])
def api_mesa_agenda_toggle(ag_id):
    conn = get_db()
    cur = conn.cursor()
    _ensure_agenda_table(cur)
    cur.execute("""
        UPDATE mesa_agenda_compromissos
        SET concluido = CASE WHEN COALESCE(concluido, 0) = 1 THEN 0 ELSE 1 END,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (ag_id,))
    conn.commit()
    itens = _listar_agenda_compromissos(cur)
    conn.close()
    return jsonify({"ok": True, "server_now_utc": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), "itens": itens})


@app.route("/api/mesa/agenda/<int:ag_id>", methods=["DELETE"])
def api_mesa_agenda_delete(ag_id):
    conn = get_db()
    cur = conn.cursor()
    _ensure_agenda_table(cur)
    cur.execute("DELETE FROM mesa_agenda_compromissos WHERE id = ?", (ag_id,))
    conn.commit()
    itens = _listar_agenda_compromissos(cur)
    conn.close()
    return jsonify({"ok": True, "server_now_utc": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), "itens": itens})


@app.route("/api/mesa/auth/logout", methods=["POST"])
def api_mesa_auth_logout():
    resp = make_response(jsonify({"ok": True}))
    resp.delete_cookie(MESA_SESSION_COOKIE, path="/")
    return resp


@app.route("/api/mesa/auth/status", methods=["GET"])
def api_mesa_auth_status():
    sessao = _ler_sessao_mesa()
    return jsonify({
        "autenticado": sessao["portal_ok"],
        "portal_ok": sessao["portal_ok"],
        "setores": sorted(sessao["setores"]),
        "eh_diretoria": sessao["eh_diretoria"],
    })


@app.route("/static/uploads/<path:filename>")
def servir_upload_persistente(filename):
    """Serve fotos a partir do disco persistente (/var/data/uploads) com fallback para static/uploads."""
    safe_target = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    if os.path.isfile(safe_target):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)
    return send_from_directory(REPO_UPLOAD_FOLDER, filename)

# Governança rígida de tipos por pilar (v3.0)
TIPOS_PET = {
    "pet", "pet_perdido", "pet_avistado", "pet_encontrado",
    "pet_resgatado", "pet_adocao", "pet_reencontrado", "pet_memorial", "pet_sos_rua",
    "pet_denuncia_maustratos", "animal_comunitario", "doacao_equipamento", "carrossel_passeio",
}
TIPOS_SEGURANCA = {"seguranca", "assalto", "furto", "suspeito"}
TIPOS_TRANSITO = {
    "transito", "ponto_seguro", "policia_presente", "via_bloqueada",
    "semaforo", "semaforo_defeito", "acidente", "acidente_via", "arvore_caida", "buraco"
}
TIPOS_UTILIDADE = {
    "utilidade",
    "utilidade_clima",
    "utilidade_agua",
    "utilidade_luz",
    "utilidade_interdicao",
    "utilidade_geral",
    "escuro",
}
TIPOS_BLOQUEADOS_LEGADO = {
    "radar", "radar_fixo", "radar_40", "radar_50", "radar_60",
    "camera_semaforo", "lombada", "comercio", "batalhao_pm", "delegacia",
    "guarda_municipal", "prf",
}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def normalizar_telefone(tel):
    """Normaliza telefones brasileiros (com ou sem DDI 55, DDD 55, 0 inicial, mascara ou link wa.me) para 55+DDD+numero."""
    if not tel:
        return ""
    raw = str(tel).strip()
    m_wa = re.search(r"(?:wa\.me/|phone=)(\d{10,15})", raw)
    if m_wa:
        digits = m_wa.group(1)
    else:
        raw_sem_query = raw.split("?", 1)[0]
        digits = re.sub(r"\D+", "", raw_sem_query)
    if digits.startswith("0") and len(digits) in (11, 12):
        digits = digits[1:]
    if len(digits) < 10 or len(digits) > 13:
        return ""
    if len(digits) in (10, 11):
        digits = "55" + digits
    elif not digits.startswith("55"):
        return ""
    return digits


def gerar_link_whatsapp(tel, mensagem=""):
    """Gera automaticamente link oficial https://wa.me/55... a partir do celular informado."""
    digs = normalizar_telefone(tel)
    if not digs:
        return ""
    base = f"https://wa.me/{digs}"
    msg = str(mensagem or "").strip()
    if msg:
        import urllib.parse as _up
        return f"{base}?text={_up.quote(msg)}"
    return base


def _limpar_titulo_pet_sem_raca(titulo, raca=""):
    """Remove sufixo de raca colado ao nome (ex.: Tom (SRD (Sem raca))) e manchetes antigas de jornal."""
    s = str(titulo or "").strip()
    if not s:
        return ""
    if " • " in s:
        s = s.split(" • ", 1)[0].strip()
    # Remove raca explicita se veio entre parenteses no fim
    r_clean = str(raca or "").strip()
    if r_clean and r_clean.lower() not in ("outros", "não sei informar", "nao sei informar"):
        suf = f"({r_clean})"
        if s.lower().endswith(suf.lower()):
            s = s[: -len(suf)].strip()
    # Remove sufixos conhecidos de raca (incluindo parenteses aninhados tipo "(SRD (Sem raça))")
    s = re.sub(r"\s*\(\s*SRD\s*(?:\([^)]*\))?\s*\)\s*$", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(
        r"\s*\(\s*(?:Sem\s*ra[cç]a|Vira[-\s]?lata|Mesti[cç]o|Shih\s*Tzu|Poodle|Pinscher|Yorkshire|Lhasa\s*Apso|Pitbull|Golden\s*/?\s*Labrador|Labrador|Golden|Siam[eê]s|Persa|Angor[aá]|Maine\s*Coon|Bengal|Sphynx|Ragdoll)\s*(?:\([^)]*\))?\s*\)\s*$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    # Limpa manchetes antigas importadas (ex.: "Gata Zica desapareceu no bairro Maria Luiza" -> "Zica")
    m_man = re.match(
        r"^(cachorros?|c[aã]es?|c[aã]o|cadela|gatos?|gatas?|filhotes?|animais?|pet)\b(?:\s+(.*?))?\s+(?:desapareceu|desapareceram|sumiu|sumiram|foi\s+encontrad[oa]|f[oi]+\s+achad[oa]|est[aá]\s+desaparecid[oa])\b(?:\s+(?:no|na|em|perto|pr[oó]ximo)\b.*)?$",
        s,
        flags=re.IGNORECASE,
    )
    if m_man:
        esp_raw = (m_man.group(1) or "").strip()
        nome_ext = (m_man.group(2) or "").strip(" -–—:•")
        if nome_ext and not re.match(r"^(?:que|é|foi)\b", nome_ext, flags=re.IGNORECASE):
            s = nome_ext
        else:
            s = "Gato" if esp_raw.lower().startswith("gat") else "Cachorro"
    return s or str(titulo or "").strip()


def _sincronizar_links_whatsapp_entidades(cur):
    """Algoritmo automatico: garante WhatsApp normalizado e whatsapp_url preenchido em Propagandas, Esteticas e ONGs."""
    try:
        for tbl, col_fone, msg_tpl in (
            ("ongs", "whatsapp", "Olá! Gostaria de falar com a ONG {nome} no Voz dos Pets Brasil."),
            ("esteticas_pet", "whatsapp", "Olá! Vi a Estética {nome} no Voz dos Pets Brasil."),
            ("parceiros", "telefone_whatsapp", "Olá! Vi sua empresa ({nome}) no Voz dos Pets Brasil."),
            ("patrocinadores_campanhas", "whatsapp", "Olá! Vi sua empresa ({nome}) no Voz dos Pets Brasil."),
        ):
            cols_t = {r[1] for r in cur.execute(f"PRAGMA table_info({tbl})").fetchall()}
            if "whatsapp_url" not in cols_t:
                continue
            rows_t = cur.execute(f"SELECT id, nome, {col_fone} AS fone, COALESCE(whatsapp_url, '') AS wurl FROM {tbl}").fetchall()
            for r in rows_t:
                f_raw = str(r["fone"] or "").strip()
                f_norm = normalizar_telefone(f_raw) if f_raw else ""
                w_auto = gerar_link_whatsapp(f_norm, msg_tpl.format(nome=(r["nome"] or "").strip())) if f_norm else ""
                if (f_norm and f_norm != f_raw) or (w_auto != str(r["wurl"] or "")):
                    if f_norm:
                        cur.execute(f"UPDATE {tbl} SET {col_fone} = ?, whatsapp_url = ? WHERE id = ?", (f_norm, w_auto, int(r["id"])))
                    else:
                        cur.execute(f"UPDATE {tbl} SET whatsapp_url = '' WHERE id = ?", (int(r["id"]),))
    except Exception:
        pass


def inferir_pilar(tipo):
    t = (tipo or "").strip().lower()
    if t in TIPOS_PET or t.startswith("pet"):
        return "pet"
    if t in TIPOS_SEGURANCA:
        return "seguranca"
    if t in TIPOS_TRANSITO or t.startswith("transito") or "seguro" in t or "policia" in t or "bloque" in t:
        return "transito"
    if t in TIPOS_UTILIDADE or t.startswith("utilidade"):
        return "utilidade"
    return "legado"


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=15000;")
        conn.execute("PRAGMA cache_size=-8000;")
    except Exception:
        pass
    return conn


_ALERTAS_CACHE_VER = 1
_ALERTAS_CACHE_MEM = {}


def invalidar_cache_alertas():
    global _ALERTAS_CACHE_VER
    _ALERTAS_CACHE_VER += 1
    _ALERTAS_CACHE_MEM.clear()


def normalizar_cidade_busca(texto):
    """Normaliza nome de cidade para indice/filtro SQL antes do LIMIT (sem acentos, minusculo)."""
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.split(" - ")[0].split("/")[0].strip()


_GZIP_MIME_PREFIXES = (
    "text/html",
    "application/json",
    "text/css",
    "application/javascript",
    "text/javascript",
    "text/plain",
    "image/svg+xml",
)


@app.after_request
def _after_request_gzip_compress(resp):
    """Compressão GZIP nativa (100% gratuita): reduz banda de HTML/JSON/JS/CSS em até 85%."""
    try:
        if resp.status_code != 200:
            return resp
        if "Content-Encoding" in resp.headers:
            return resp
        ae = (request.headers.get("Accept-Encoding") or "").lower()
        if "gzip" not in ae:
            return resp
        ctype = (resp.content_type or "").split(";")[0].strip().lower()
        if not any(ctype.startswith(p) for p in _GZIP_MIME_PREFIXES):
            return resp
        if resp.direct_passthrough:
            resp.direct_passthrough = False
        raw = resp.get_data()
        if not raw or len(raw) < 1024:
            return resp
        gz = gzip.compress(raw, compresslevel=5)
        if len(gz) >= len(raw):
            return resp
        resp.set_data(gz)
        resp.headers["Content-Encoding"] = "gzip"
        resp.headers["Content-Length"] = str(len(gz))
        vary = resp.headers.get("Vary", "")
        if "accept-encoding" not in vary.lower():
            resp.headers["Vary"] = (vary + ", Accept-Encoding").strip(", ")
    except Exception:
        pass
    return resp


@app.after_request
def _after_request_cache_guard(resp):
    try:
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            p = request.path or ""
            if any(p.startswith(pref) for pref in ("/api/alertas", "/api/pets", "/api/ong", "/api/perfil", "/api/mesa/")) and resp.status_code < 400:
                invalidar_cache_alertas()
    except Exception:
        pass
    return resp


def _ensure_comunidade_tables(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alertas_comunidade (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            categoria TEXT NOT NULL,
            subtipo TEXT DEFAULT '',
            titulo TEXT NOT NULL,
            descricao TEXT DEFAULT '',
            bairro TEXT DEFAULT '',
            rua TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            lat REAL DEFAULT 0,
            lng REAL DEFAULT 0,
            autor_nome TEXT DEFAULT 'Morador',
            autor_foto TEXT DEFAULT '',
            autor_token TEXT DEFAULT '',
            confirmacoes INTEGER DEFAULT 1,
            resolvidos INTEGER DEFAULT 0,
            status_gestao TEXT DEFAULT 'aberto',
            expira_em TEXT NOT NULL,
            ativo INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = {r[1] for r in cur.execute("PRAGMA table_info(alertas_comunidade)").fetchall()}
    if "subtipo" not in cols:
        cur.execute("ALTER TABLE alertas_comunidade ADD COLUMN subtipo TEXT DEFAULT ''")
    if "status_gestao" not in cols:
        cur.execute("ALTER TABLE alertas_comunidade ADD COLUMN status_gestao TEXT DEFAULT 'aberto'")
    if "autor_foto" not in cols:
        cur.execute("ALTER TABLE alertas_comunidade ADD COLUMN autor_foto TEXT DEFAULT ''")
    if "cidade_norm" not in cols:
        cur.execute("ALTER TABLE alertas_comunidade ADD COLUMN cidade_norm TEXT DEFAULT ''")
    vazios_com = cur.execute("SELECT id, cidade FROM alertas_comunidade WHERE COALESCE(cidade_norm, '') = ''").fetchall()
    for rc in vazios_com:
        cur.execute(
            "UPDATE alertas_comunidade SET cidade_norm = ? WHERE id = ?",
            (normalizar_cidade_busca(rc["cidade"] or "Cascavel"), rc["id"]),
        )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_comunidade_ativo_cidnorm ON alertas_comunidade (ativo, cidade_norm, expira_em DESC);")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alertas_comunidade_votos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alerta_id INTEGER NOT NULL,
            autor_token TEXT NOT NULL,
            acao TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(alerta_id, autor_token, acao)
        )
    """)


FOUNDER_EMAILS = {"rigobertobockhorny@gmail.com", "rigoberto.bocorni@gmail.com"}
FOUNDER_TOKENS = {"token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "alerta_pet_brasil_oficial"}
BIO_FUNDADOR_RIGOBERTO_LEGADO = (
    "Idealizador e fundador do Alerta Pet Brasil. Pai de pet e defensor da proteção animal e da convivência urbana com empatia, respeito e civilidade.\n\n"
    "Criei esta rede colaborativa para que nenhum animal perdido fique invisível e para unir tutores, protetores independentes, ONGs e motoristas atentos em uma corrente rápida de busca e reencontro.\n\n"
    "Cada avistamento marcado no mapa acende uma chance real de volta para casa. Seja bem-vindo(a) à nossa comunidade — juntos transformamos cuidado em ação todos os dias."
)
BIO_FUNDADOR_RIGOBERTO = (
    "Desde a infância vivemos cercados por bichos — cães, gatos, aves e tantos outros — e trouxemos esse amor para dentro do nosso casamento. "
    "Não tivemos filhos e nunca vimos nossos animais como substitutos: filho é filho, animal é uma criação confiada por Deus ao nosso cuidado e respeito. "
    "Nem todos entendem essa escolha, e tudo bem — dentro da nossa casa dividimos a vida hoje com 8 gatos e 3 cachorros, incluindo resgates que já nos acompanham há anos.\n\n"
    "O Alerta Pet Brasil nasceu de um incômodo real nas ruas: a Andreia sempre se apertava ao ver um animal abandonado e sonhava em ter recursos e espaço para acolher todos. "
    "Não podíamos abraçar o mundo sozinhos, então usei a tecnologia e a inteligência artificial para transformar esse desejo em ferramenta prática — "
    "para que nenhum animal perdido fique invisível e mais pessoas de bem possam agir rápido."
)


def _bio_fundador_deve_atualizar(bio_atual=""):
    b = (bio_atual or "").strip()
    return (
        (not b)
        or (len(b) < 10)
        or (b == BIO_FUNDADOR_RIGOBERTO_LEGADO.strip())
        or b.startswith("Idealizador e fundador do Alerta Pet Brasil.")
    )


def _eh_perfil_fundador(token="", email="", nome=""):
    tok = (token or "").strip()
    em = (email or "").strip().lower()
    nm = (nome or "").strip().lower()
    if tok in FOUNDER_TOKENS or em in FOUNDER_EMAILS:
        return True
    if "rigoberto" in nm and ("bockhorny" in nm or "bocorni" in nm):
        return True
    return False


def _eh_conta_protegida_admin(cur, token):
    """Impede que contas oficiais, fundadores ou tokens administrativos sejam banidos/bloqueados."""
    tok = (token or "").strip()
    if not tok:
        return False
    if tok in (ADMIN_TOKEN, ROBO_API_TOKEN, "alerta_pet_brasil_oficial", "tutor_rodrigo", "token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g"):
        return True
    if _eh_perfil_fundador(token=tok):
        return True
    try:
        u = cur.execute("SELECT email, nome, tipo_perfil FROM usuarios WHERE autor_token = ?", (tok,)).fetchone()
        if u and (_eh_perfil_fundador(token=tok, email=u["email"] or "", nome=u["nome"] or "") or (u["tipo_perfil"] or "").lower() == "institucional"):
            return True
    except Exception:
        pass
    return False


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL;")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            pilar TEXT DEFAULT 'pet',
            cidade TEXT DEFAULT 'Cascavel',
            titulo TEXT NOT NULL,
            descricao TEXT,
            rua TEXT,
            bairro TEXT,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            peso INTEGER DEFAULT 1,
            confirmacoes INTEGER DEFAULT 1,
            ativo INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            foto_url TEXT,
            contato TEXT,
            recompensa TEXT,
            link_noticia TEXT,
            autor_token TEXT,
            votos_passou INTEGER DEFAULT 0,
            fonte_tipo TEXT DEFAULT 'comunidade_pet',
            fonte_nome TEXT DEFAULT 'Comunidade',
            especie TEXT DEFAULT '',
            porte TEXT DEFAULT '',
            status_pet TEXT DEFAULT '',
            pet_pai_id INTEGER,
            severidade TEXT DEFAULT 'normal',
            consentimento_contato INTEGER DEFAULT 0
        )
    """)

    # Migração segura para bancos existentes (v2.1 -> v3.0)
    cur.execute("PRAGMA table_info(alertas)")
    cols = {r[1] for r in cur.fetchall()}

    novas_colunas = [
        ("autor_token", "TEXT"),
        ("votos_passou", "INTEGER DEFAULT 0"),
        ("link_noticia", "TEXT"),
        ("fonte_tipo", "TEXT DEFAULT 'comunidade_pet'"),
        ("cidade", "TEXT DEFAULT 'Cascavel'"),
        ("pilar", "TEXT DEFAULT 'pet'"),
        ("fonte_nome", "TEXT DEFAULT 'Comunidade'"),
        ("especie", "TEXT DEFAULT ''"),
        ("porte", "TEXT DEFAULT ''"),
        ("status_pet", "TEXT DEFAULT ''"),
        ("pet_pai_id", "INTEGER"),
        ("severidade", "TEXT DEFAULT 'normal'"),
        ("consentimento_contato", "INTEGER DEFAULT 0"),
        ("contato_avistador", "TEXT DEFAULT ''"),
        ("avistador_nome", "TEXT DEFAULT ''"),
        ("subtipo_evento", "TEXT DEFAULT 'avistamento'"),
        ("castrado", "INTEGER DEFAULT 0"),
        ("vacinado", "INTEGER DEFAULT 0"),
        ("autor_nome", "TEXT DEFAULT ''"),
        ("faixa_etaria", "TEXT DEFAULT 'adulto'"),
        ("quantidade_adocao", "INTEGER DEFAULT 1"),
        ("ninhada_itens_json", "TEXT DEFAULT ''"),
        ("origem_reencontro", "TEXT DEFAULT ''"),
        ("feedback_reencontro", "TEXT DEFAULT ''"),
        ("data_reencontro", "TEXT DEFAULT ''"),
        ("sexo", "TEXT DEFAULT 'indefinido'"),
        ("sigiloso", "INTEGER DEFAULT 0"),
        ("orgao_destino", "TEXT DEFAULT ''"),
        ("uf", "TEXT DEFAULT 'PR'"),
        ("estado", "TEXT DEFAULT 'PR'"),
        ("ultimo_avistamento_at", "TEXT DEFAULT ''"),
        ("ultimo_avistamento_lat", "REAL DEFAULT 0"),
        ("ultimo_avistamento_lng", "REAL DEFAULT 0"),
        ("ultimo_avistamento_bairro", "TEXT DEFAULT ''"),
        ("total_apoios", "INTEGER DEFAULT 0"),
        ("total_comentarios", "INTEGER DEFAULT 0"),
        ("denunciante_nome", "TEXT DEFAULT ''"),
        ("denunciante_whatsapp", "TEXT DEFAULT ''"),
        ("infrator_nome", "TEXT DEFAULT ''"),
        ("status_denuncia", "TEXT DEFAULT 'nova'"),
        ("raca", "TEXT DEFAULT ''"),
        ("cor", "TEXT DEFAULT ''"),
        ("ficha_pet_json", "TEXT DEFAULT ''"),
        ("cidade_norm", "TEXT DEFAULT ''"),
        ("carrossel_fotos_json", "TEXT DEFAULT ''"),
        ("entidade_tipo", "TEXT DEFAULT ''"),
        ("entidade_id", "INTEGER DEFAULT 0"),
        ("expira_em", "TEXT DEFAULT ''"),
        ("denuncias_qtd", "INTEGER DEFAULT 0"),
        ("status_moderacao", "TEXT DEFAULT 'ativo'"),
        ("ultima_atividade_at", "TEXT DEFAULT ''"),
        ("precisao_local", "TEXT DEFAULT 'aproximada_200m'"),
        ("pendente_validacao_rastro", "INTEGER DEFAULT 0"),
        ("resgate_origem", "TEXT DEFAULT 'rua'"),
        ("maus_tratos_bo", "TEXT DEFAULT ''"),
        ("maus_tratos_validado", "INTEGER DEFAULT 0"),
        ("foto_hash_dhash", "TEXT DEFAULT ''"),
        ("foto_hash_miolo", "TEXT DEFAULT ''"),
        ("foto_meta_json", "TEXT DEFAULT ''"),
        ("foto_risco_nivel", "TEXT DEFAULT 'normal'"),
        ("ip_criacao", "TEXT DEFAULT ''"),
        ("clone_alerta_ref_id", "INTEGER DEFAULT 0"),
    ]
    for col_name, col_def in novas_colunas:
        if col_name not in cols:
            cur.execute(f"ALTER TABLE alertas ADD COLUMN {col_name} {col_def};")
    try:
        cur.execute("""
            UPDATE alertas
            SET precisao_local = 'exata'
            WHERE tipo = 'pet_avistado'
              AND COALESCE(subtipo_evento, 'avistamento') != 'resgatado'
              AND COALESCE(precisao_local, '') != 'exata'
        """)
    except Exception:
        pass

    # Backfill unico de cidade_norm para filtro indexado antes do LIMIT (escala nacional)
    rows_sem_cidnorm = cur.execute("SELECT id, cidade FROM alertas WHERE COALESCE(cidade_norm, '') = ''").fetchall()
    for row_cid in rows_sem_cidnorm:
        cur.execute(
            "UPDATE alertas SET cidade_norm = ? WHERE id = ?",
            (normalizar_cidade_busca(row_cid["cidade"] or "Cascavel"), row_cid["id"]),
        )

    # Índices para performance do Dashboard Slim, Escala Nacional e Mapa de Calor
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alertas_ativo_pilar ON alertas (ativo, pilar, cidade);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alertas_ativo_pilar_cidnorm ON alertas (ativo, pilar, cidade_norm, created_at DESC);")

    # Tabela Escalável de Chat de Transparência / Comentários nos Animais (Rede Social de Busca e Proteção Animal • Diretriz Rigo)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS comentarios_pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alerta_id INTEGER NOT NULL,
            autor_token TEXT NOT NULL,
            autor_nome TEXT NOT NULL,
            autor_foto TEXT DEFAULT '',
            autor_papel TEXT DEFAULT 'usuario',
            texto TEXT NOT NULL,
            foto_url TEXT DEFAULT '',
            foto_risco_nivel TEXT DEFAULT 'normal',
            foto_risco_motivo TEXT DEFAULT '',
            foto_meta_json TEXT DEFAULT '',
            fixado INTEGER DEFAULT 0,
            denunciado INTEGER DEFAULT 0,
            motivo_denuncia TEXT DEFAULT '',
            ativo INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    for _c_col, _c_def in [
        ("foto_url", "TEXT DEFAULT ''"),
        ("foto_risco_nivel", "TEXT DEFAULT 'normal'"),
        ("foto_risco_motivo", "TEXT DEFAULT ''"),
        ("foto_meta_json", "TEXT DEFAULT ''"),
    ]:
        try:
            cur.execute(f"ALTER TABLE comentarios_pets ADD COLUMN {_c_col} {_c_def}")
        except Exception:
            pass
    cur.execute("CREATE INDEX IF NOT EXISTS idx_comentarios_alerta_ordem ON comentarios_pets (alerta_id, ativo, fixado DESC, id DESC);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_comentarios_autor_tempo ON comentarios_pets (autor_token, created_at DESC);")

    # Tabela da Esteira de Mediação Presencial (ONG / Protetor + Ponto Seguro Parceiro)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mediacoes_pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alerta_id INTEGER NOT NULL,
            solicitante_token TEXT NOT NULL,
            solicitante_nome TEXT DEFAULT '',
            solicitante_papel TEXT DEFAULT 'tutor',
            cidade TEXT DEFAULT 'Cascavel',
            tipo_mediacao TEXT DEFAULT 'entrega_segura',
            ponto_seguro_nome TEXT DEFAULT '',
            observacao TEXT DEFAULT '',
            status TEXT DEFAULT 'aberta',
            mediador_token TEXT DEFAULT '',
            mediador_nome TEXT DEFAULT '',
            mediador_tipo TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            accepted_at TIMESTAMP DEFAULT NULL,
            concluded_at TIMESTAMP DEFAULT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mediacoes_cidade_status ON mediacoes_pets (cidade, status, id DESC);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_mediacoes_alerta ON mediacoes_pets (alerta_id, status);")
    
    # Tabela de Apoios a Pets na Rede de Busca
    cur.execute('''
        CREATE TABLE IF NOT EXISTS apoios_pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pet_id INTEGER NOT NULL,
            autor_token TEXT,
            tipo_busca TEXT DEFAULT 'normal',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(pet_id, autor_token)
        )
    ''')
    cur.execute("CREATE INDEX IF NOT EXISTS idx_apoios_pets_pet_id ON apoios_pets (pet_id);")

    cur.execute('''
        CREATE TABLE IF NOT EXISTS tentativas_clonagem_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_hora TEXT DEFAULT '',
            tipo_evento TEXT DEFAULT '',
            alerta_original_id INTEGER DEFAULT 0,
            alerta_suspeito_id INTEGER DEFAULT 0,
            autor_tentativa_token TEXT DEFAULT '',
            autor_tentativa_nome TEXT DEFAULT '',
            autor_tentativa_email TEXT DEFAULT '',
            autor_tentativa_ip TEXT DEFAULT '',
            distancia_dhash INTEGER DEFAULT 64,
            distancia_miolo INTEGER DEFAULT 64,
            motivo TEXT DEFAULT '',
            titulo_tentado TEXT DEFAULT '',
            especie TEXT DEFAULT '',
            cidade TEXT DEFAULT '',
            payload_resumo TEXT DEFAULT ''
        )
    ''')
    cur.execute("CREATE INDEX IF NOT EXISTS idx_clonagem_data ON tentativas_clonagem_log (id DESC);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_clonagem_orig ON tentativas_clonagem_log (alerta_original_id, id DESC);")

    # Tabela de Apoios Persistentes na Rede (ONGs e Protetores)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS apoios_rede (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo_alvo TEXT NOT NULL,
            alvo_id INTEGER NOT NULL,
            autor_token TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tipo_alvo, alvo_id, autor_token)
        )
    ''')
    cur.execute("CREATE INDEX IF NOT EXISTS idx_apoios_rede_alvo ON apoios_rede (tipo_alvo, alvo_id);")

    # Tabela de Cidades Liberadas (Chave Dinâmica na Mesa Operacional • Diretriz 19 Rigo)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS cidades_liberadas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cidade TEXT NOT NULL,
            cidade_norm TEXT NOT NULL,
            uf TEXT DEFAULT 'PR',
            regiao TEXT DEFAULT '',
            lat REAL DEFAULT -24.9555,
            lng REAL DEFAULT -53.4552,
            modulo_rede INTEGER DEFAULT 1,
            modulo_parceiros INTEGER DEFAULT 1,
            modulo_denuncias INTEGER DEFAULT 1,
            ativa INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(cidade_norm, uf)
        )
    ''')
    cur.execute("""
        INSERT OR IGNORE INTO cidades_liberadas
            (cidade, cidade_norm, uf, regiao, lat, lng, modulo_rede, modulo_parceiros, modulo_denuncias, ativa)
        VALUES
            ('Cascavel', 'cascavel', 'PR', 'Oeste do Paraná (Cidade-Piloto)', -24.9555, -53.4552, 1, 1, 1, 1)
    """)
    cur.execute("PRAGMA table_info(cidades_liberadas)")
    cid_cols = {r[1] for r in cur.fetchall()}
    if "regiao_metropolitana" not in cid_cols:
        cur.execute("ALTER TABLE cidades_liberadas ADD COLUMN regiao_metropolitana TEXT DEFAULT '';")
    if "observacoes" not in cid_cols:
        cur.execute("ALTER TABLE cidades_liberadas ADD COLUMN observacoes TEXT DEFAULT '';")
    cur.execute("UPDATE cidades_liberadas SET regiao_metropolitana = 'Região Metropolitana de Cascavel (Oeste PR)' WHERE cidade_norm = 'cascavel' AND COALESCE(regiao_metropolitana, '') = ''")

    # Tabela de Leads de Expansão Nacional (ONGs, Protetores e Parceiros interessados em novas cidades)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS leads_cidades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cidade TEXT NOT NULL,
            cidade_norm TEXT NOT NULL,
            uf TEXT DEFAULT '',
            tipo_interesse TEXT DEFAULT 'ong',
            nome TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            email TEXT DEFAULT '',
            entidade TEXT DEFAULT '',
            observacao TEXT DEFAULT '',
            autor_token TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Tabela de Aceite Digital de Adoção Responsável (Lei Sansão 14.064/2020)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS adocao_aceites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pet_id INTEGER NOT NULL,
            adotante_token TEXT,
            adotante_nome TEXT,
            adotante_whatsapp TEXT,
            ip_origem TEXT,
            protocolo_hash TEXT UNIQUE,
            tipo_moradia TEXT DEFAULT 'Casa com Quintal',
            seguranca_imovel TEXT DEFAULT 'Muros altos e portão seguro',
            criancas_casa TEXT DEFAULT 'Apenas adultos',
            qtd_moradores TEXT DEFAULT '2 a 3 pessoas',
            outros_pets TEXT DEFAULT 'Nenhum outro animal',
            consenso_familiar INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    for col_def in [
        ("tipo_moradia", "TEXT DEFAULT 'Casa com Quintal'"),
        ("seguranca_imovel", "TEXT DEFAULT 'Muros altos e portão seguro'"),
        ("criancas_casa", "TEXT DEFAULT 'Apenas adultos'"),
        ("qtd_moradores", "TEXT DEFAULT '2 a 3 pessoas'"),
        ("outros_pets", "TEXT DEFAULT 'Nenhum outro animal'"),
        ("pets_castrados", "TEXT DEFAULT 'Nao se aplica'"),
        ("pets_sociaveis", "TEXT DEFAULT 'Nao se aplica'"),
        ("consenso_familiar", "INTEGER DEFAULT 1")
    ]:
        try:
            cur.execute(f"ALTER TABLE adocao_aceites ADD COLUMN {col_def[0]} {col_def[1]};")
        except Exception:
            pass
    cur.execute("CREATE INDEX IF NOT EXISTS idx_adocao_aceites_pet ON adocao_aceites (pet_id);")

    cur.execute("CREATE INDEX IF NOT EXISTS idx_alertas_pet_pai ON alertas (pet_pai_id);")

    # Tabelas de Governança e Blindagem Anti-Trote / Anti-Spam de Avistamentos (Diretriz Suprema Rigo)
    cur.execute('''
        CREATE TABLE IF NOT EXISTS avistamentos_denuncias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            avistamento_id INTEGER NOT NULL,
            pet_pai_id INTEGER NOT NULL,
            tutor_token TEXT NOT NULL,
            avistador_token TEXT,
            motivo TEXT DEFAULT 'trote',
            bloquear_informante INTEGER DEFAULT 0,
            tipo_sinalizacao TEXT DEFAULT 'trote',
            status_analise TEXT DEFAULT 'pendente',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    avd_cols = {r[1] for r in cur.execute("PRAGMA table_info(avistamentos_denuncias)").fetchall()}
    for c_nm, c_df in [
        ("tipo_sinalizacao", "TEXT DEFAULT 'trote'"),
        ("status_analise", "TEXT DEFAULT 'pendente'"),
    ]:
        if c_nm not in avd_cols:
            cur.execute(f"ALTER TABLE avistamentos_denuncias ADD COLUMN {c_nm} {c_df};")
    cur.execute('''
        CREATE TABLE IF NOT EXISTS informantes_bloqueados_tutor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tutor_token TEXT NOT NULL,
            informante_token TEXT NOT NULL,
            motivo TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tutor_token, informante_token)
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS usuarios_bloqueados (
            token TEXT PRIMARY KEY,
            motivo TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS notificacoes_usuario (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            autor_token TEXT NOT NULL,
            tipo TEXT DEFAULT 'sistema',
            titulo TEXT NOT NULL,
            mensagem TEXT NOT NULL,
            codigo_extra TEXT DEFAULT '',
            link_extra TEXT DEFAULT '',
            lida INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS dispositivos_visitantes (
            device_id TEXT PRIMARY KEY,
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            plataforma TEXT DEFAULT 'Web',
            cadastrado INTEGER DEFAULT 0,
            etapa_acesso TEXT DEFAULT 'navegando',
            tempo_uso_segundos INTEGER DEFAULT 0,
            ultimo_batimento TIMESTAMP,
            autor_token TEXT DEFAULT '',
            primeiro_acesso TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ultimo_acesso TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    cur.execute("PRAGMA table_info(dispositivos_visitantes)")
    dvcols = {r[1] for r in cur.fetchall()}
    if "etapa_acesso" not in dvcols:
        cur.execute("ALTER TABLE dispositivos_visitantes ADD COLUMN etapa_acesso TEXT DEFAULT 'navegando';")
    if "tempo_uso_segundos" not in dvcols:
        cur.execute("ALTER TABLE dispositivos_visitantes ADD COLUMN tempo_uso_segundos INTEGER DEFAULT 0;")
    if "ultimo_batimento" not in dvcols:
        cur.execute("ALTER TABLE dispositivos_visitantes ADD COLUMN ultimo_batimento TIMESTAMP;")
    if "autor_token" not in dvcols:
        cur.execute("ALTER TABLE dispositivos_visitantes ADD COLUMN autor_token TEXT DEFAULT '';")
    cur.execute('''
        CREATE TABLE IF NOT EXISTS mesa_setores_senhas (
            setor TEXT PRIMARY KEY,
            nome_exibicao TEXT NOT NULL,
            login_usuario TEXT DEFAULT '',
            senha TEXT NOT NULL,
            ordem INTEGER DEFAULT 10,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    for _setor, _nome, _login_u, _senha, _ordem in MESA_SETORES_SEED:
        cur.execute(
            """
            INSERT OR IGNORE INTO mesa_setores_senhas (setor, nome_exibicao, login_usuario, senha, ordem)
            VALUES (?, ?, ?, ?, ?)
            """,
            (_setor, _nome, _login_u, _senha, _ordem),
        )
    cur.execute('''
        CREATE TABLE IF NOT EXISTS mesa_plano_rebranding (
            item_num INTEGER PRIMARY KEY,
            concluido INTEGER DEFAULT 0,
            nota TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    _ensure_agenda_table(cur)
    _ensure_leads_parceiros_table(cur)

    # Tabela de Perfil / Cadastro do Cidadão (v3.1 + FCM Push)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            autor_token TEXT UNIQUE NOT NULL,
            nome TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            bairro TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            foto_url TEXT DEFAULT '',
            fcm_token TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("PRAGMA table_info(usuarios)")
    ucols = {r[1] for r in cur.fetchall()}
    if "fcm_token" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN fcm_token TEXT DEFAULT '';")
    if "estado" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN estado TEXT DEFAULT 'PR';")
    if "uf" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN uf TEXT DEFAULT 'PR';")
    if "endereco" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN endereco TEXT DEFAULT '';")
    if "tipo_perfil" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN tipo_perfil TEXT DEFAULT 'tutor';")
    if "bio" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN bio TEXT DEFAULT '';")
    if "instagram" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN instagram TEXT DEFAULT '';")
    if "chave_pix" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN chave_pix TEXT DEFAULT '';")
    if "email" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN email TEXT DEFAULT '';")
    if "auth_provider" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN auth_provider TEXT DEFAULT '';")
    if "google_sub" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN google_sub TEXT DEFAULT '';")
    if "email_verificado" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN email_verificado INTEGER DEFAULT 0;")
    if "total_resgates" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN total_resgates INTEGER DEFAULT 0;")
    if "verificado" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN verificado INTEGER DEFAULT 0;")
    if "ong_id" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN ong_id INTEGER DEFAULT NULL;")
    if "ong_nome" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN ong_nome TEXT DEFAULT '';")
    if "verificado_ong" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN verificado_ong INTEGER DEFAULT 0;")
    if "copiloto_prefs_json" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN copiloto_prefs_json TEXT DEFAULT '';")
    if "capa_url" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN capa_url TEXT DEFAULT '';")
    if "categorias_perfil" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN categorias_perfil TEXT DEFAULT '';")
    if "ip_cadastro" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN ip_cadastro TEXT DEFAULT '';")
    if "ip_ultimo_acesso" not in ucols:
        cur.execute("ALTER TABLE usuarios ADD COLUMN ip_ultimo_acesso TEXT DEFAULT '';")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS copiloto_prefs_dispositivo (
            autor_token TEXT PRIMARY KEY,
            prefs_json TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Tabela Oficial de ONGs e Associações (Estrutura Rede de Proteção Animal • Diretriz Rigo)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ongs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cnpj TEXT DEFAULT '',
            responsavel_nome TEXT DEFAULT '',
            email TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            bairro TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            bio TEXT DEFAULT '',
            instagram TEXT DEFAULT '',
            chave_pix TEXT DEFAULT '',
            foto_url TEXT DEFAULT '',
            admin_token TEXT DEFAULT '',
            codigo_convite TEXT UNIQUE NOT NULL,
            status TEXT DEFAULT 'pendente',
            approval_token TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    for col_sql in (
        "ALTER TABLE ongs ADD COLUMN logo_url TEXT DEFAULT ''",
        "ALTER TABLE ongs ADD COLUMN codigo_registro TEXT DEFAULT ''",
        "ALTER TABLE ongs ADD COLUMN endereco TEXT DEFAULT ''",
        "ALTER TABLE ongs ADD COLUMN lat REAL DEFAULT 0",
        "ALTER TABLE ongs ADD COLUMN lng REAL DEFAULT 0",
        "ALTER TABLE ongs ADD COLUMN whatsapp_url TEXT DEFAULT ''",
    ):
        try:
            cur.execute(col_sql)
        except Exception:
            pass
    # Garante Registro Oficial permanente (Modelo B: ONG-UF-0000) em todas as ONGs existentes
    try:
        sem_reg = cur.execute("SELECT id, estado FROM ongs WHERE COALESCE(codigo_registro, '') = ''").fetchall()
        for r_ong in sem_reg:
            uf_reg = ((r_ong["estado"] or "PR").strip().upper()[:2]) or "PR"
            cod_reg = f"ONG-{uf_reg}-{int(r_ong['id']):04d}"
            cur.execute("UPDATE ongs SET codigo_registro = ? WHERE id = ?", (cod_reg, r_ong["id"]))
    except Exception:
        pass
    AUTO_SEED_DEMO = os.environ.get("AUTO_SEED_DEMO", "0").strip() == "1"
    if AUTO_SEED_DEMO:
        # Seed oficial das 3 ONGs completas de Cascavel (somente quando AUTO_SEED_DEMO=1)
        ongs_seed = [
            (
                "Coletivo Patinhas do Oeste", "12.345.678/0001-90", "Mariana Cavalcanti",
                "", "554598143263", "Alto Alegre", "Cascavel", "PR",
                "Rede colaborativa de protetores e lares temporários de Cascavel. Socorremos animais em situação de risco, promovemos castrações solidárias e conectamos adotantes responsáveis.",
                "", "",
                "/static/darkplanner_pets/cachorra_02_caramelo.jpg",
                "/static/brand/ong_patinhas_oeste.svg",
                "ong_seed_patinhas", "PATINHAS-CVEL", "aprovada", "seed_ok_1"
            ),
            (
                "Associação Amigos de 4 Patas Cascavel", "98.765.432/0001-10", "Dra. Camila Nogueira",
                "", "", "São Cristóvão", "Cascavel", "PR",
                "Associação civil sem fins lucrativos dedicada ao resgate emergencial, tratamento veterinário, castração comunitária e feiras de adoção responsável de cães e gatos em Cascavel.",
                "", "",
                "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg",
                "/static/brand/ong_quatro_patas.svg",
                "admin_ong_quatro_patas", "QUATROPATAS-CVEL", "aprovada", "seed_ok_2"
            ),
            (
                "Associação Trono da Promessa", "12.345.678/0001-99", "Rigoberto Bockhorny",
                "tronodapromessa@gmail.com", "554598143263", "Centro", "Cascavel", "PR",
                "Entidade fundadora dedicada ao resgate, acolhimento comunitário, recuperação de animais abandonados e mobilização cidadã pela causa animal em Cascavel e região.",
                "", "",
                "/static/darkplanner_pets/cachorro_01_caramelo_macho.jpg",
                "/static/brand/ong_trono_promessa.svg",
                "token_teste_rigo_presidente", "TRONOPROMESSA-CVEL", "aprovada", "seed_ok_3"
            ),
        ]
        for ong_row in ongs_seed:
            nome_ong = ong_row[0]
            cur.execute("SELECT id, foto_url, logo_url, instagram, chave_pix FROM ongs WHERE LOWER(nome) = LOWER(?)", (nome_ong,))
            existente = cur.fetchone()
            if not existente:
                cur.execute("""
                    INSERT INTO ongs (nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado, bio, instagram, chave_pix, foto_url, logo_url, admin_token, codigo_convite, status, approval_token)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, ong_row)
            else:
                ong_id, f_atual, l_atual, ig_atual, pix_atual = existente[0], existente[1], existente[2], existente[3], existente[4]
                nova_foto = f_atual if (f_atual and f_atual.endswith((".jpg", ".jpeg", ".png", ".webp"))) else ong_row[11]
                nova_logo = l_atual if l_atual else ong_row[12]
                novo_ig = ""
                novo_pix = ""
                cur.execute("""
                    UPDATE ongs
                    SET foto_url = ?, logo_url = ?, instagram = ?, chave_pix = ?, status = 'aprovada'
                    WHERE id = ?
                """, (nova_foto, nova_logo, novo_ig, novo_pix, ong_id))

    # Tabela de Parceiros Comerciais e Empresas Amigas de Cascavel (v3.8)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS parceiros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            categoria TEXT DEFAULT 'pet_vet',
            subtitulo TEXT DEFAULT '',
            descricao TEXT DEFAULT '',
            bairro TEXT DEFAULT 'Centro',
            endereco TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            telefone_whatsapp TEXT DEFAULT '',
            logo_url TEXT DEFAULT '',
            foto_capa TEXT DEFAULT '',
            selo_tipo TEXT DEFAULT 'ouro',
            destaque_esteira INTEGER DEFAULT 1,
            ativo INTEGER DEFAULT 1,
            ordem INTEGER DEFAULT 0,
            email TEXT DEFAULT '',
            site_url TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    for _col_p, _def_p in [
        ("email", "TEXT DEFAULT ''"),
        ("site_url", "TEXT DEFAULT ''"),
        ("whatsapp_url", "TEXT DEFAULT ''"),
        ("ponto_seguro_mediacao", "INTEGER DEFAULT 0"),
        ("possui_leitor_microchip", "INTEGER DEFAULT 0"),
        ("atendimento_24h", "INTEGER DEFAULT 0"),
    ]:
        try:
            cur.execute(f"ALTER TABLE parceiros ADD COLUMN {_col_p} {_def_p}")
        except Exception:
            pass

    # Tabela de Produtos / Serviços em Promoção dos Parceiros
    cur.execute("""
        CREATE TABLE IF NOT EXISTS parceiro_produtos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            parceiro_id INTEGER NOT NULL,
            titulo TEXT NOT NULL,
            descricao TEXT DEFAULT '',
            preco_original REAL DEFAULT 0,
            preco_promocional REAL DEFAULT 0,
            tag_desconto TEXT DEFAULT '',
            foto_url TEXT DEFAULT '',
            ativo INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(parceiro_id) REFERENCES parceiros(id) ON DELETE CASCADE
        )
    """)

    # Seed de Parceiros e Promoções modelo de Cascavel (somente quando AUTO_SEED_DEMO=1)
    cur.execute("SELECT COUNT(*) FROM parceiros")
    if AUTO_SEED_DEMO and cur.fetchone()[0] == 0:
        parceiros_iniciais = [
            (
                "Hospital Veterinário 24h Cascavel",
                "pet_vet",
                "Emergências, Cirurgias e Internamento 24 Horas",
                "Atendimento veterinário ininterrupto com UTI, raio-x digital e equipe cirúrgica de plantão em Cascavel.",
                "Centro",
                "Rua Paraná, 2840 - Centro",
                "Cascavel",
                -24.9540,
                -53.4560,
                "",
                "ouro",
                1,
                1,
                1,
                [
                    ("Consulta Veterinária de Urgência", "Plantão 24h com avaliação clínica completa", 180.0, 129.90, "28% OFF"),
                    ("Vacina V10 Importada + Avaliação", "Imunização completa com carteirinha oficial", 120.0, 89.90, "OFERTA"),
                ]
            ),
            (
                "Pet Shop & Estética Patinhas",
                "pet_shop",
                "Banho, Tosa, Ração Super Premium e Acessórios",
                "Ambiente climatizado, tosa higiênica e táxi dog com busca e entrega nos bairros de Cascavel.",
                "Cancelli",
                "Rua Manaus, 1420 - Cancelli",
                "Cascavel",
                -24.9440,
                -53.4730,
                "",
                "ouro",
                1,
                1,
                2,
                [
                    ("Banho + Tosa Higiênica + Hidratação", "Para cães de pequeno e médio porte com produtos hipoalergênicos", 85.0, 59.90, "PROMOÇÃO"),
                    ("Ração Premium Especial Cães 15kg", "Fórmula sem corantes com alta absorção nutricional", 189.0, 149.90, "OFERTA"),
                ]
            ),
            (
                "Auto Center & Pneus Cascavel",
                "auto_center",
                "Pneus, Alinhamento 3D, Balanceamento e Freios",
                "Revisão veicular preventiva, troca de óleo e suspensão com garantia e equipe especializada.",
                "Alto Alegre",
                "Av. Brasil, 8900 - Alto Alegre",
                "Cascavel",
                -24.9570,
                -53.4950,
                "",
                "cidadao",
                1,
                1,
                3,
                [
                    ("Alinhamento 3D + Balanceamento 4 Rodas", "Ajuste a laser para maior durabilidade dos pneus e segurança", 120.0, 69.90, "42% OFF"),
                    ("Higienização de Ar-Condicionado + Filtro", "Elimina ácaros, fungos e odores com filtro novo incluso", 110.0, 79.90, "COMBO"),
                ]
            ),
            (
                "Posto & Conveniência Avenida",
                "posto",
                "Combustível de Qualidade, Troca de Óleo e Conveniência 24h",
                "Abastecimento 24 horas, loja de conveniência completa e ponto de apoio seguro em Cascavel.",
                "Centro",
                "Av. Brasil, 4500 - Centro",
                "Cascavel",
                -24.9565,
                -53.4510,
                "",
                "cidadao",
                1,
                1,
                4,
                [
                    ("Ducha Completa + Cera Líquida", "Lavagem rápida com cera protetora em qualquer abastecimento", 35.0, 19.90, "VANTAGEM"),
                ]
            ),
            (
                "Clínica Vet & Castração Solidária Vida Animal",
                "pet_vet",
                "Vacinação, Consultas e Castração a Preço Social",
                "Parceira ativa de protetores independentes e tutores no controle populacional e saúde animal.",
                "São Cristóvão",
                "Rua Jacarezinho, 1850 - São Cristóvão",
                "Cascavel",
                -24.9410,
                -53.4310,
                "",
                "ouro",
                1,
                1,
                5,
                [
                    ("Check-up Preventivo + Carteira de Vacinas", "Consulta clínica completa com orientação nutricional", 120.0, 69.00, "SOCIAL"),
                    ("Castração Solidária Felinos (Macho/Fêmea)", "Procedimento cirúrgico seguro com pós-operatório assistido", 220.0, 149.00, "SOCIAL"),
                ]
            ),
            (
                "Centro Automotivo & Baterias Neva",
                "auto_center",
                "Baterias Automotivas com Entrega Rápida e Auto Elétrica",
                "Socorro de bateria e panes elétricas em domicílio em todos os bairros de Cascavel.",
                "Neva",
                "Rua Pio XII, 2100 - Neva",
                "Cascavel",
                -24.9640,
                -53.4660,
                "",
                "cidadao",
                1,
                1,
                6,
                [
                    ("Bateria 60Ah Selada (Instalada no Local)", "Entrega e instalação grátis em até 30 minutos em Cascavel", 390.0, 319.90, "COM TROCA"),
                ]
            ),
        ]
        for p in parceiros_iniciais:
            nome, cat, sub, desc, bairro, end, cid, lat, lng, zap, selo, esteira, ativo, ordem, prods = p
            cur.execute("""
                INSERT INTO parceiros (nome, categoria, subtitulo, descricao, bairro, endereco, cidade, lat, lng, telefone_whatsapp, selo_tipo, destaque_esteira, ativo, ordem)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (nome, cat, sub, desc, bairro, end, cid, lat, lng, zap, selo, esteira, ativo, ordem))
            parceiro_id = cur.lastrowid
            for prod in prods:
                ptitulo, pdesc, porig, ppromo, ptag = prod
                cur.execute("""
                    INSERT INTO parceiro_produtos (parceiro_id, titulo, descricao, preco_original, preco_promocional, tag_desconto, ativo)
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                """, (parceiro_id, ptitulo, pdesc, porig, ppromo, ptag))

    # Higienização e classificação v3.0 (desativa legados de trânsito/radar/semáforo e não-pets do público)
    placeholders = ",".join("?" for _ in TIPOS_BLOQUEADOS_LEGADO)
    cur.execute(
        f"UPDATE alertas SET ativo = 0, pilar = 'legado' WHERE LOWER(tipo) IN ({placeholders}) AND ativo = 1",
        tuple(TIPOS_BLOQUEADOS_LEGADO),
    )

    # Qualquer registro antigo enviado por 'cidadao_alerta' que NÃO seja pet é desativado (governança v3.0)
    cur.execute("""
        UPDATE alertas
        SET ativo = 0, pilar = 'legado'
        WHERE fonte_tipo IN ('cidadao_alerta', 'parceiro_transito', 'oficial_transitar')
          AND LOWER(tipo) NOT LIKE 'pet%'
          AND ativo = 1
    """)

    # Normaliza pilares de registros válidos existentes
    cur.execute("""
        UPDATE alertas
        SET pilar = 'pet',
            cidade = COALESCE(NULLIF(cidade, ''), 'Cascavel'),
            fonte_nome = 'Comunidade Pet',
            status_pet = CASE
                WHEN status_pet IS NOT NULL AND status_pet != '' THEN status_pet
                WHEN LOWER(tipo) = 'pet_avistado' OR LOWER(titulo) LIKE '%encontrado%' OR LOWER(titulo) LIKE '%avistado%' THEN 'avistado'
                ELSE 'desaparecido'
            END
        WHERE LOWER(tipo) LIKE 'pet%'
    """)
    # EXTIRPAÇÃO TOTAL: Alerta Pet Brasil exclusivo (remove registros de segurança e utilidade)
    cur.execute("DELETE FROM alertas WHERE pilar != 'pet' OR pilar IS NULL")

    # LGPD: limpa telefones de registros já inativos/encerrados
    cur.execute("UPDATE alertas SET contato = '' WHERE ativo = 0 AND contato IS NOT NULL AND contato != ''")

    # Sincronização dos 45 parceiros comerciais e limpeza de usuários fictícios
    cur.execute("DELETE FROM usuarios WHERE autor_token LIKE 'token_ficticio%'")
    cur.execute("DELETE FROM alertas WHERE status_pet = 'encontrado' OR titulo LIKE '%RESGATADO%'")
    cur.execute("UPDATE alertas SET recompensa = ''")
    
    # Limpa cache ultimo_avistamento_* órfão quando não há nenhum avistamento ativo na trilha (ex.: descartado/removido)
    cur.execute("""
        UPDATE alertas
        SET ultimo_avistamento_at = '',
            ultimo_avistamento_lat = 0,
            ultimo_avistamento_lng = 0,
            ultimo_avistamento_bairro = ''
        WHERE pet_pai_id IS NULL
          AND (COALESCE(ultimo_avistamento_at, '') != '' OR COALESCE(ultimo_avistamento_bairro, '') != '')
          AND NOT EXISTS (
              SELECT 1 FROM alertas f
              WHERE f.pet_pai_id = alertas.id AND f.ativo = 1
                AND COALESCE(f.subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
                AND COALESCE(f.pendente_validacao_rastro, 0) = 0
          )
    """)

    # Sincronização dos animais reais de Cascavel (somente quando AUTO_SEED_DEMO=1)
    cur.execute("SELECT COUNT(*) FROM alertas WHERE pilar = 'pet' AND ativo = 1")
    count_pets_db = cur.fetchone()[0]
    if AUTO_SEED_DEMO and count_pets_db == 0:
        caminho_cgn = os.path.join(os.path.dirname(__file__), "static", "cgn_pets_15dias.json")
        if os.path.exists(caminho_cgn):
            try:
                with open(caminho_cgn, "r", encoding="utf-8") as f_cgn:
                    cgn_data = json.load(f_cgn)
                    for idx_p, p in enumerate(cgn_data, start=1):
                        cur.execute("""
                            INSERT INTO alertas (
                                id, tipo, pilar, cidade, estado, uf,
                                titulo, descricao, rua, bairro, lat, lng,
                                peso, confirmacoes, ativo, created_at, foto_url,
                                contato, recompensa, link_noticia, autor_token,
                                votos_passou, fonte_tipo, fonte_nome, especie,
                                porte, status_pet, sexo, severidade, autor_nome
                            ) VALUES (
                                ?, ?, 'pet', 'Cascavel', 'PR', 'PR',
                                ?, ?, ?, ?, ?, ?,
                                1, 1, 1, ?, ?,
                                ?, '', ?, 'imprensa_local',
                                0, 'imprensa', 'Imprensa Local', ?,
                                'Médio', ?, ?, 'normal', 'Imprensa Local'
                            )
                        """, (
                            idx_p, p.get('tipo', 'pet_perdido'),
                            p.get('titulo', ''), p.get('descricao', ''), p.get('rua', ''), p.get('bairro', 'Centro'),
                            float(p.get('lat', -24.9555)), float(p.get('lng', -53.4550)),
                            p.get('created_at', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
                            p.get('foto_url', ''), p.get('contato', ''), p.get('link_noticia', ''),
                            p.get('especie', 'cao'), p.get('status_pet', 'desaparecido'), p.get('sexo', 'indefinido')
                        ))
            except Exception as e_cgn:
                print("Erro ao sincronizar animais da imprensa local:", e_cgn)

    # Diretriz Suprema Rigo: nunca exibir nomes de veículos de imprensa (CGN/Catve/Tarobá/RPC) no app -> sempre "Imprensa Local"
    try:
        cur.execute("""
            UPDATE alertas
            SET autor_nome = 'Imprensa Local'
            WHERE LOWER(COALESCE(autor_nome, '')) LIKE '%cgn%'
               OR LOWER(COALESCE(autor_nome, '')) LIKE '%catve%'
               OR LOWER(COALESCE(autor_nome, '')) LIKE '%tarob%'
               OR LOWER(COALESCE(autor_nome, '')) LIKE '%rpc%'
        """)
        cur.execute("""
            UPDATE alertas
            SET fonte_nome = 'Imprensa Local'
            WHERE LOWER(COALESCE(fonte_nome, '')) LIKE '%cgn%'
               OR LOWER(COALESCE(fonte_nome, '')) LIKE '%catve%'
               OR LOWER(COALESCE(fonte_nome, '')) LIKE '%tarob%'
               OR LOWER(COALESCE(fonte_nome, '')) LIKE '%rpc%'
        """)
        # Diretriz Rigo: AVISTADO nao e categoria principal -> animais recolhidos/encontrados na rua sao RESGATADO
        cur.execute("""
            UPDATE alertas
            SET tipo = 'pet_resgatado', status_pet = 'resgatado'
            WHERE tipo = 'pet_avistado' OR LOWER(COALESCE(status_pet, '')) = 'avistado'
        """)
    except Exception:
        pass

    cur.execute("SELECT COUNT(*) FROM parceiros WHERE ativo = 1 AND lat != 0.0 AND endereco NOT LIKE 'Rua em Cascavel%'")
    count_parc = cur.fetchone()[0]
    if AUTO_SEED_DEMO and count_parc < 45:
        caminho_cat = os.path.join(os.path.dirname(__file__), "static", "darkplanner_parceiros_completos.json")
        if os.path.exists(caminho_cat):
            try:
                with open(caminho_cat, "r", encoding="utf-8") as f_cat:
                    parcs_cat = json.load(f_cat)
                    cur.execute("DELETE FROM parceiros")
                    for idx_p, p in enumerate(parcs_cat):
                        pos = p.get('posicao_mapa') or {}
                        lat = float(p.get('lat') or (pos.get('lat') if pos.get('fixado') else -24.9555))
                        lng = float(p.get('lng') or (pos.get('lng') if pos.get('fixado') else -53.4550))
                        endereco = p.get('endereco') or (pos.get('rua') if pos.get('fixado') else 'Cascavel')
                        cur.execute("""
                            INSERT INTO parceiros (
                                id, nome, categoria, subtitulo, descricao, bairro, endereco, cidade,
                                lat, lng, telefone_whatsapp, logo_url, foto_capa, selo_tipo, destaque_esteira, ativo, ordem
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                        """, (
                            idx_p + 1,
                            p.get('nome', ''),
                            p.get('categoria', 'pet_vet'),
                            p.get('subtitulo', ''),
                            p.get('descricao', ''),
                            p.get('bairro', 'Centro'),
                            endereco,
                            'Cascavel',
                            lat,
                            lng,
                            p.get('telefone', ''),
                            p.get('logo_url', ''),
                            p.get('banner_url', ''),
                            'ouro',
                            1,
                            idx_p + 1
                        ))
            except Exception as e_cat:
                print("Erro ao sincronizar catalogo de parceiros:", e_cat)

    # Sincronização dos Protetores de Animais & ONGs de Cascavel (somente quando AUTO_SEED_DEMO=1)
    cur.execute("SELECT COUNT(*) FROM usuarios WHERE tipo_perfil IN ('protetor', 'ong')")
    count_prot = cur.fetchone()[0]
    if AUTO_SEED_DEMO and count_prot < 3:
        protetores_iniciais = [
            (
                "protetor_mariana_cascavel",
                "Mariana Silva (Resgate Independente)",
                "",
                "Cascavel Velho",
                "Cascavel",
                "/static/darkplanner_pessoas/mulher_03_amanda.jpg",
                "protetor",
                "Resgatista voluntária e independente atuando há mais de 6 anos em Cascavel. Foco no acolhimento de mãezinhas com ninhadas, tratamento veterinário, castração e adoção responsável.",
                "",
                "",
                14,
                1
            ),
            (
                "protetor_patinhas_oeste",
                "Coletivo Patinhas do Oeste",
                "",
                "Alto Alegre",
                "Cascavel",
                "/static/darkplanner_pessoas/mulher_02_camila.jpg",
                "ong",
                "Rede colaborativa de protetores e lares temporários de Cascavel. Socorremos animais atropelados ou vítimas de abandono com castração solidária e encaminhamento consciente.",
                "",
                "",
                28,
                1
            ),
            (
                "protetor_carlos_saofrancisco",
                "Carlos Eduardo (Lar São Francisco)",
                "",
                "São Cristóvão",
                "Cascavel",
                "/static/darkplanner_pessoas/homem_04_lucas.jpg",
                "protetor",
                "Dedico minha chácara urbana em Cascavel para reabilitação de cães idosos, especiais e de grande porte resgatados de situações críticas. Toda vida merece dignidade e amor.",
                "",
                "",
                19,
                1
            ),
        ]
        for prot in protetores_iniciais:
            cur.execute("""
                INSERT INTO usuarios (autor_token, nome, whatsapp, bairro, cidade, foto_url, tipo_perfil, bio, instagram, chave_pix, total_resgates, verificado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(autor_token) DO UPDATE SET
                    nome=excluded.nome,
                    whatsapp=excluded.whatsapp,
                    bairro=excluded.bairro,
                    cidade=excluded.cidade,
                    foto_url=excluded.foto_url,
                    tipo_perfil=excluded.tipo_perfil,
                    bio=excluded.bio,
                    instagram=excluded.instagram,
                    chave_pix=excluded.chave_pix,
                    total_resgates=excluded.total_resgates,
                    verificado=excluded.verificado
            """, prot)
            
        adocao_ids = [r[0] for r in cur.execute("SELECT id FROM alertas WHERE tipo = 'pet_adocao' ORDER BY id").fetchall()]
        if len(adocao_ids) >= 12:
            for i in adocao_ids[:4]: cur.execute("UPDATE alertas SET autor_token = 'protetor_mariana_cascavel' WHERE id = ?", (i,))
            for i in adocao_ids[4:8]: cur.execute("UPDATE alertas SET autor_token = 'protetor_patinhas_oeste' WHERE id = ?", (i,))
            for i in adocao_ids[8:12]: cur.execute("UPDATE alertas SET autor_token = 'protetor_carlos_saofrancisco' WHERE id = ?", (i,))

    # LGPD / SEGURANCA: higieniza imediatamente qualquer numero ficticio residual ou de terceiros em DB persistente
    _WHITELIST_FONE_SUFIXOS = ("99985280", "98143263")

    def _eh_fone_whitelist(val):
        digs = re.sub(r"\D", "", str(val or ""))
        return bool(digs and any(digs.endswith(s) for s in _WHITELIST_FONE_SUFIXOS))

    try:
        # Remove apenas telefones explicitamente ficticios de sementes antigas sem apagar cadastros reais de empresas/patrocinadores
        _FONES_FICTICIOS = ("98013456", "999887766", "99801", "99900", "999332144", "998227711", "999558833")
        def _eh_fone_ficticio(val):
            digs = re.sub(r"\D", "", str(val or ""))
            return bool(digs and any(pat in digs for pat in _FONES_FICTICIOS))

        for pid_row in cur.execute("SELECT id, telefone_whatsapp FROM parceiros WHERE COALESCE(telefone_whatsapp, '') != ''").fetchall():
            if _eh_fone_ficticio(pid_row["telefone_whatsapp"]):
                cur.execute("UPDATE parceiros SET telefone_whatsapp = '', whatsapp_url = '' WHERE id = ?", (pid_row["id"],))

        for pat_row in cur.execute("SELECT id, whatsapp FROM patrocinadores_campanhas WHERE COALESCE(whatsapp, '') != ''").fetchall():
            if _eh_fone_ficticio(pat_row["whatsapp"]):
                cur.execute("UPDATE patrocinadores_campanhas SET whatsapp = '', whatsapp_url = '' WHERE id = ?", (pat_row["id"],))

        for ong_row in cur.execute("SELECT id, whatsapp, admin_token FROM ongs WHERE COALESCE(whatsapp, '') != ''").fetchall():
            tok_o = str(ong_row["admin_token"] or "")
            digs_o = re.sub(r"\D", "", str(ong_row["whatsapp"] or ""))
            if (not _eh_fone_whitelist(digs_o)) and (not tok_o.startswith("usr_") or _eh_fone_ficticio(digs_o)):
                cur.execute("UPDATE ongs SET whatsapp = '', whatsapp_url = '' WHERE id = ?", (ong_row["id"],))

        for u_row in cur.execute("SELECT id, autor_token, whatsapp, chave_pix FROM usuarios WHERE COALESCE(whatsapp, '') != '' OR COALESCE(chave_pix, '') != ''").fetchall():
            tok_u = str(u_row["autor_token"] or "")
            eh_seed_ou_mock = not tok_u.startswith("usr_")
            wa_u = str(u_row["whatsapp"] or "")
            pix_u = str(u_row["chave_pix"] or "")
            digs_wa = re.sub(r"\D", "", wa_u)
            digs_pix = re.sub(r"\D", "", pix_u)
            if wa_u and not _eh_fone_whitelist(digs_wa) and (
                eh_seed_ou_mock or "98013456" in digs_wa or "99801" in digs_wa or "999332144" in digs_wa or "998227711" in digs_wa or "999558833" in digs_wa or "9990" in digs_wa
            ):
                cur.execute("UPDATE usuarios SET whatsapp = '' WHERE id = ?", (u_row["id"],))
            if pix_u and not _eh_fone_whitelist(digs_pix) and (
                eh_seed_ou_mock or "98013456" in digs_pix or "99801" in digs_pix or "999558833" in digs_pix or "9990" in digs_pix
            ):
                cur.execute("UPDATE usuarios SET chave_pix = '' WHERE id = ?", (u_row["id"],))

        # Remove contato_avistador de avistamentos simples ("Apenas Avistei") e limpa telefones ficticios em alertas
        cur.execute("""
            UPDATE alertas
            SET contato_avistador = '', avistador_nome = ''
            WHERE tipo = 'pet_avistado' AND COALESCE(subtipo_evento, 'avistamento') = 'avistamento'
        """)
        for a_row in cur.execute("SELECT id, autor_token, contato, contato_avistador FROM alertas WHERE COALESCE(contato, '') != '' OR COALESCE(contato_avistador, '') != ''").fetchall():
            tok_a = str(a_row["autor_token"] or "")
            for col in ("contato", "contato_avistador"):
                val_c = str(a_row[col] or "")
                digs_c = re.sub(r"\D", "", val_c)
                if val_c and not _eh_fone_whitelist(digs_c) and (
                    (not tok_a.startswith("usr_") and col == "contato")
                    or "98013456" in digs_c or "99801" in digs_c or "9990" in digs_c
                ):
                    cur.execute(f"UPDATE alertas SET {col} = '' WHERE id = ?", (a_row["id"],))

        # DIRETRIZ RIGO: Remove TODOS os links/arrobas de Instagram e e-mails/Pix fictícios em DB persistente
        cur.execute("UPDATE usuarios SET instagram = '' WHERE COALESCE(instagram, '') != ''")
        cur.execute("UPDATE ongs SET instagram = '' WHERE COALESCE(instagram, '') != ''")
        cur.execute("UPDATE esteticas_pet SET instagram = '' WHERE COALESCE(instagram, '') != ''")
        cur.execute("UPDATE ongs SET chave_pix = '' WHERE COALESCE(chave_pix, '') != ''")
        cur.execute("UPDATE usuarios SET chave_pix = '' WHERE COALESCE(chave_pix, '') != ''")
        cur.execute("""
            UPDATE ongs SET email = ''
            WHERE LOWER(COALESCE(email, '')) LIKE 'contato@%.org%'
              AND COALESCE(admin_token, '') LIKE 'seed_%'
        """)
    except Exception:
        pass

    # REGRA OFICIAL RIGO: Perfil oficial do Alerta Pet Brasil + todo animal nasce com 2 Na Busca (Alerta Pet Brasil + Tutor)
    cur.execute("""
        INSERT INTO usuarios (autor_token, nome, whatsapp, bairro, cidade, tipo_perfil, bio, verificado)
        VALUES ('alerta_pet_brasil_oficial', 'Alerta Pet Brasil', '', 'Central', 'Cascavel', 'institucional',
                'Perfil oficial do Alerta Pet Brasil. Sempre o primeiro a entrar na busca por cada animalzinho.', 1)
        ON CONFLICT(autor_token) DO UPDATE SET nome='Alerta Pet Brasil', tipo_perfil='institucional', verificado=1
    """)

    cur.execute("SELECT id, autor_token FROM alertas WHERE ativo = 1")
    for al in cur.fetchall():
        al_id = al[0]
        al_tok = (al[1] or "").strip() or f"tutor_pet_{al_id}"
        if al_tok == "alerta_pet_brasil_oficial":
            al_tok = f"tutor_pet_{al_id}"
        cur.execute("""
            INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca)
            VALUES (?, 'alerta_pet_brasil_oficial', 'normal')
        """, (al_id,))
        cur.execute("""
            INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca)
            VALUES (?, ?, 'normal')
        """, (al_id, al_tok))
        cur.execute("""
            UPDATE alertas SET total_apoios = (SELECT COUNT(*) FROM apoios_pets WHERE pet_id = ?)
            WHERE id = ?
        """, (al_id, al_id))

    _ensure_patrocinadores_table(cur)

    # LIMPEZA UNICA PARA PLAY STORE / TESTADORES ('reset_producao_v1'):
    # Zera 100% perfis, pets, Alerta Urbano, ONGs, parceiros, patrocinadores, notificacoes, comentarios e fotos enviadas,
    # preservando apenas configuracao estrutural (cidades_liberadas, mesa_setores_senhas, cofre_diretoria) e executando uma unica vez.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sistema_flags (
            chave TEXT PRIMARY KEY,
            valor TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'reset_producao_v1'").fetchone():
        tabelas_zerar = (
            "adocao_aceites",
            "alertas",
            "alertas_comunidade",
            "alertas_comunidade_votos",
            "apoios_pets",
            "avistamentos_denuncias",
            "comentarios_pets",
            "dispositivos_visitantes",
            "informantes_bloqueados_tutor",
            "leads_cidades",
            "leads_parceiros",
            "notificacoes_usuario",
            "ongs",
            "parceiro_produtos",
            "parceiros",
            "patrocinadores_campanhas",
            "usuarios",
            "usuarios_bloqueados",
        )
        for tbl_z in tabelas_zerar:
            try:
                cur.execute(f"DELETE FROM {tbl_z}")
            except Exception:
                pass
        # Recria apenas o perfil institucional silencioso do sistema (nao aparece como protetor/ONG nem tem dados pessoais)
        cur.execute("""
            INSERT OR REPLACE INTO usuarios (autor_token, nome, whatsapp, bairro, cidade, tipo_perfil, bio, verificado)
            VALUES ('alerta_pet_brasil_oficial', 'Alerta Pet Brasil', '', 'Central', 'Cascavel', 'institucional',
                    'Perfil institucional oficial do sistema Alerta Pet Brasil.', 1)
        """)
        for pasta_up in (UPLOAD_FOLDER, REPO_UPLOAD_FOLDER):
            try:
                if pasta_up and os.path.isdir(pasta_up):
                    for fn_u in os.listdir(pasta_up):
                        fp_u = os.path.join(pasta_up, fn_u)
                        if os.path.isfile(fp_u):
                            os.remove(fp_u)
            except Exception:
                pass
        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('reset_producao_v1', 'ok')")

    # SEED PILOTO CASCAVEL PARA TESTADORES PLAY STORE ('seed_cascavel_piloto_v1') — ZERO TOKEN DE IA:
    # 2 Tutores (perdidos + resgatados), 2 Voluntários (resgatados), 2 Protetores (resgatados + adoção),
    # 3 ONGs aprovadas (resgatados + adoção), 4 Empresas (mini-cards + feed + Rede + Mapa) e
    # 1 ocorrência de cada categoria do Alerta Urbano (6 elementos, sem cron/IA).
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'seed_cascavel_piloto_v1'").fetchone():
        agora_seed = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 1. Garante Cascavel-PR liberada com Rede e Parceiros ativos
        try:
            cur.execute("UPDATE cidades_liberadas SET ativa = 1, modulo_rede = 1, modulo_parceiros = 1 WHERE cidade_norm = 'cascavel' AND UPPER(uf) = 'PR'")
        except Exception:
            pass

        # 2. 3 ONGs aprovadas de Cascavel
        ongs_piloto = [
            (
                "Coletivo Patinhas do Oeste", "12.345.678/0001-90", "Mariana Cavalcanti",
                "", "", "Alto Alegre", "Cascavel", "PR",
                "Rede colaborativa de protetores e lares temporários de Cascavel. Socorremos animais em risco e realizamos adoção responsável.",
                "", "", "/static/darkplanner_pets/cachorra_02_caramelo.jpg",
                "/static/brand/ong_patinhas_oeste.svg", "seed_ong_patinhas_cvel", "PATINHAS-CVEL", "aprovada", "seed_ok_1"
            ),
            (
                "Associação Amigos de 4 Patas Cascavel", "98.765.432/0001-10", "Dra. Camila Nogueira",
                "", "", "São Cristóvão", "Cascavel", "PR",
                "Associação civil sem fins lucrativos dedicada ao resgate emergencial, castração comunitária e adoção de cães e gatos.",
                "", "", "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg",
                "/static/brand/ong_quatro_patas.svg", "seed_ong_4patas_cvel", "QUATROPATAS-CVEL", "aprovada", "seed_ok_2"
            ),
            (
                "Instituto Vida Animal Oeste", "44.556.677/0001-22", "Ricardo Mendes",
                "", "", "Centro", "Cascavel", "PR",
                "Acolhimento, recuperação veterinária e conexão de tutores e adotantes em toda a região de Cascavel.",
                "", "", "/static/darkplanner_pets/cachorro_07_husky_siberiano.jpg",
                "/static/brand/ong_trono_promessa.svg", "seed_ong_vida_cvel", "VIDAANIMAL-CVEL", "aprovada", "seed_ok_3"
            ),
        ]
        ong_ids_map = {}
        for ong_tup in ongs_piloto:
            row_o = cur.execute("SELECT id FROM ongs WHERE codigo_convite = ?", (ong_tup[14],)).fetchone()
            if row_o:
                ong_ids_map[ong_tup[14]] = int(row_o[0])
            else:
                cur.execute("""
                    INSERT INTO ongs (
                        nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado,
                        bio, instagram, chave_pix, foto_url, logo_url, admin_token, codigo_convite, status, approval_token
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, ong_tup)
                novo_oid = int(cur.lastrowid)
                ong_ids_map[ong_tup[14]] = novo_oid
                cur.execute("UPDATE ongs SET codigo_registro = ? WHERE id = ?", (f"ONG-PR-{novo_oid:04d}", novo_oid))

        # 3. Perfis oficiais: 2 Tutores + 2 Voluntários + 2 Protetores + 3 Presidentes de ONG
        usuarios_piloto = [
            ("seed_tutor_lucas_cvel", "Lucas Andrade", "", "Centro", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg", "tutor",
             "Tutor em Cascavel atento aos pets da região central.", "", 1, 0, None, "", 0),
            ("seed_tutor_fernanda_cvel", "Fernanda Ribeiro", "", "Cancelli", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/gata_01_siamesa.jpg", "tutor",
             "Moradora do Cancelli apaixonada por cães e gatos.", "", 1, 0, None, "", 0),
            ("seed_vol_beatriz_cvel", "Beatriz Martins", "", "Neva", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorra_01_shih_tzu.jpg", "voluntario",
             "Voluntária disponível para lar temporário e apoio nas buscas no bairro Neva.", "", 3, 0, None, "", 0),
            ("seed_vol_rafael_cvel", "Rafael Souza", "", "Coqueiral", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorra_07_beagle.jpg", "voluntario",
             "Voluntário com carro disponível para carona solidária e resgates rápidos.", "", 4, 0, None, "", 0),
            ("seed_prot_mariana_cvel", "Mariana Oliveira", "", "Alto Alegre", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorro_04_border_collie.jpg", "protetor",
             "Protetora independente atuando com resgates, castração e adoção responsável em Cascavel.", "", 14, 1, None, "", 0),
            ("seed_prot_thiago_cvel", "Thiago Ferreira", "", "Maria Luiza", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/gata_07_ruiva_laranja.jpg", "protetor",
             "Protetor independente focado em recuperação de animais resgatados e feiras de adoção.", "", 9, 1, None, "", 0),
            ("seed_ong_patinhas_cvel", "Mariana Cavalcanti", "", "Alto Alegre", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorra_02_caramelo.jpg", "ong",
             "Presidência do Coletivo Patinhas do Oeste em Cascavel.", "", 28, 1, ong_ids_map.get("PATINHAS-CVEL"), "Coletivo Patinhas do Oeste", 1),
            ("seed_ong_4patas_cvel", "Dra. Camila Nogueira", "", "São Cristóvão", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg", "ong",
             "Coordenação veterinária e resgates da Associação Amigos de 4 Patas Cascavel.", "", 35, 1, ong_ids_map.get("QUATROPATAS-CVEL"), "Associação Amigos de 4 Patas Cascavel", 1),
            ("seed_ong_vida_cvel", "Ricardo Mendes", "", "Centro", "Cascavel", "PR", "PR",
             "/static/darkplanner_pets/cachorro_07_husky_siberiano.jpg", "ong",
             "Gestão e adoções responsáveis do Instituto Vida Animal Oeste.", "", 22, 1, ong_ids_map.get("VIDAANIMAL-CVEL"), "Instituto Vida Animal Oeste", 1),
        ]
        for u_tok, u_nom, u_wa, u_bai, u_cid, u_est, u_uf, u_foto, u_tipo, u_bio, u_ig, u_resg, u_ver, u_oid, u_onom, u_vong in usuarios_piloto:
            cur.execute("""
                INSERT OR REPLACE INTO usuarios (
                    autor_token, nome, whatsapp, bairro, cidade, estado, uf, foto_url,
                    tipo_perfil, bio, instagram, total_resgates, verificado, ong_id, ong_nome, verificado_ong,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (u_tok, u_nom, u_wa, u_bai, u_cid, u_est, u_uf, u_foto, u_tipo, u_bio, u_ig, u_resg, u_ver, u_oid, u_onom, u_vong, agora_seed, agora_seed))

        # 4. Pets de Tutores (perdidos + resgatados), Voluntários (resgatados), Protetores (resgatados + adoção) e ONGs (resgatados + adoção)
        pets_piloto = [
            # Tutores: perdidos + resgatados
            ("pet_perdido", "perdido", "Thor • Golden Retriever", "Golden Retriever macho, dócil, usa coleira azul. Saiu pelo portão próximo à Praça do Migrante.", "Av. Brasil, 5400", "Centro", -24.9558, -53.4582, "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg", "seed_tutor_lucas_cvel", "Lucas Andrade", "Cachorro", "Grande", "Golden Retriever", "Macho", "adulto", 1, 1),
            ("pet_resgatado", "resgatado", "Mel • Calopsita Amarela", "Calopsita mansa encontrada descansando na sacada; está segura e alimentada aguardando o tutor.", "Rua Paraná, 2910", "Centro", -24.9539, -53.4551, "/static/darkplanner_pets/ave_01_calopsita_amarela.jpg", "seed_tutor_lucas_cvel", "Lucas Andrade", "Ave", "Pequeno", "Calopsita", "Fêmea", "jovem", 0, 0),
            ("pet_perdido", "perdido", "Luna • Gata Siamês", "Gata siamesa castrada de olhos azuis, assustada com fogos. Vista perto da Praça do Cancelli.", "Rua Manaus, 1180", "Cancelli", -24.9438, -53.4718, "/static/darkplanner_pets/gata_01_siamesa.jpg", "seed_tutor_fernanda_cvel", "Fernanda Ribeiro", "Gato", "Pequeno", "Siamês", "Fêmea", "adulto", 1, 1),
            ("pet_resgatado", "resgatado", "Bidu • Poodle Branco", "Poodle idoso bem cuidado encontrado caminhando perdido na Rua Cuiabá; já está abrigado.", "Rua Cuiabá, 3210", "Cancelli", -24.9455, -53.4695, "/static/darkplanner_pets/cachorra_04_poodle.jpg", "seed_tutor_fernanda_cvel", "Fernanda Ribeiro", "Cachorro", "Pequeno", "Poodle", "Macho", "idoso", 1, 1),
            # Voluntários: resgatados
            ("pet_resgatado", "resgatado", "Pipoca • Shih-tzu Fêmea", "Encontrada sem coleira próxima ao mercado no bairro Neva; recebeu banho e está em lar temporário.", "Rua Pio XII, 2410", "Neva", -24.9635, -53.4618, "/static/darkplanner_pets/cachorra_01_shih_tzu.jpg", "seed_vol_beatriz_cvel", "Beatriz Martins", "Cachorro", "Pequeno", "Shih-tzu", "Fêmea", "adulto", 1, 1),
            ("pet_resgatado", "resgatado", "Toby • Beagle Macho", "Resgatado na Av. Tancredo Neves no Coqueiral, muito dócil e acostumado dentro de casa.", "Av. Tancredo Neves, 1650", "Coqueiral", -24.9592, -53.4795, "/static/darkplanner_pets/cachorra_07_beagle.jpg", "seed_vol_rafael_cvel", "Rafael Souza", "Cachorro", "Médio", "Beagle", "Macho", "adulto", 1, 1),
            # Protetores: resgatados + para adoção
            ("pet_resgatado", "resgatado", "Max • Border Collie", "Resgatado próximo ao Lago Municipal em bom estado, aguardando reconhecimento da família.", "Av. Rocha Pombo, 1420", "Alto Alegre", -24.9572, -53.4860, "/static/darkplanner_pets/cachorro_04_border_collie.jpg", "seed_prot_mariana_cvel", "Mariana Oliveira", "Cachorro", "Médio", "Border Collie", "Macho", "adulto", 1, 1),
            ("pet_adocao", "adocao", "Amora • Caramelo Dócil", "Vacinada, castrada e vermifugada! Convive muito bem com crianças e outros cães.", "Rua Tito Muffato, 840", "Alto Alegre", -24.9588, -53.4892, "/static/darkplanner_pets/cachorra_02_caramelo.jpg", "seed_prot_mariana_cvel", "Mariana Oliveira", "Cachorro", "Médio", "SRD", "Fêmea", "jovem", 1, 1),
            ("pet_resgatado", "resgatado", "Frajola • Gato Manso", "Gato preto e branco resgatado no Maria Luiza, muito carinhoso e acostumado com caixa de areia.", "Rua Carlos de Carvalho, 4120", "Maria Luiza", -24.9660, -53.4530, "/static/darkplanner_pets/gata_05_frajola.jpg", "seed_prot_thiago_cvel", "Thiago Ferreira", "Gato", "Pequeno", "SRD", "Macho", "jovem", 1, 1),
            ("pet_adocao", "adocao", "Fred • Pug Caramelo", "Pug muito companheiro pronto para adoção responsável com termo e acompanhamento.", "Rua General Osório, 3890", "Maria Luiza", -24.9675, -53.4508, "/static/darkplanner_pets/cachorro_06_pug.jpg", "seed_prot_thiago_cvel", "Thiago Ferreira", "Cachorro", "Pequeno", "Pug", "Macho", "adulto", 1, 1),
            # ONGs (3 ONGs): resgatados + para adoção
            ("pet_resgatado", "resgatado", "Rex • Pastor Alemão", "Resgatado pelo Coletivo Patinhas do Oeste após acidente leve; já recuperado e em observação.", "Av. Tancredo Neves, 2750", "Alto Alegre", -24.9562, -53.4845, "/static/darkplanner_pets/cachorro_02_pastor_alemao.jpg", "seed_ong_patinhas_cvel", "Coletivo Patinhas do Oeste", "Cachorro", "Grande", "Pastor Alemão", "Macho", "adulto", 1, 1),
            ("pet_adocao", "adocao", "Nina • Gata Tricolor", "Filhote alegre, vacinada e castrada pelo Coletivo Patinhas do Oeste, pronta para novo lar.", "Rua Flamboyant, 530", "Alto Alegre", -24.9548, -53.4820, "/static/darkplanner_pets/gata_03_calico_tricolor.jpg", "seed_ong_patinhas_cvel", "Coletivo Patinhas do Oeste", "Gato", "Pequeno", "Tricolor", "Fêmea", "filhote", 1, 1),
            ("pet_resgatado", "resgatado", "Bruce • Buldogue Francês", "Acolhido pela Associação Amigos de 4 Patas no São Cristóvão, passando por avaliação clínica.", "Rua Jacarezinho, 1980", "São Cristóvão", -24.9508, -53.4395, "/static/darkplanner_pets/cachorro_03_buldogue_frances.jpg", "seed_ong_4patas_cvel", "Associação Amigos de 4 Patas Cascavel", "Cachorro", "Pequeno", "Buldogue Francês", "Macho", "adulto", 1, 1),
            ("pet_adocao", "adocao", "Cacau • Labradora Chocolate", "Doce, obediente e vacinada. Aguarda adoção responsável pela Associação Amigos de 4 Patas.", "Av. Brasil, 2140", "São Cristóvão", -24.9524, -53.4358, "/static/darkplanner_pets/cachorra_10_labradora_chocolate.jpg", "seed_ong_4patas_cvel", "Associação Amigos de 4 Patas Cascavel", "Cachorro", "Grande", "Labrador", "Fêmea", "adulto", 1, 1),
            ("pet_resgatado", "resgatado", "Zeca • Spitz Alemão", "Resgatado pelo Instituto Vida Animal Oeste próximo à Catedral; bem cuidado e aguardando tutor.", "Rua Rio Grande do Sul, 1120", "Centro", -24.9532, -53.4525, "/static/darkplanner_pets/cachorra_08_spitz_alemao.jpg", "seed_ong_vida_cvel", "Instituto Vida Animal Oeste", "Cachorro", "Pequeno", "Spitz Alemão", "Macho", "adulto", 1, 1),
            ("pet_adocao", "adocao", "Apollo • Husky Siberiano", "Jovem saudável, vacinado e castrado pelo Instituto Vida Animal Oeste; ideal para quintal telado.", "Rua São Paulo, 1590", "Centro", -24.9569, -53.4540, "/static/darkplanner_pets/cachorro_07_husky_siberiano.jpg", "seed_ong_vida_cvel", "Instituto Vida Animal Oeste", "Cachorro", "Grande", "Husky Siberiano", "Macho", "jovem", 1, 1),
        ]
        for (p_tipo, p_status, p_tit, p_desc, p_rua, p_bai, p_lat, p_lng, p_foto, p_tok, p_anom,
             p_esp, p_porte, p_raca, p_sexo, p_faixa, p_cast, p_vac) in pets_piloto:
            cur.execute("""
                INSERT INTO alertas (
                    tipo, pilar, cidade, uf, estado, titulo, descricao, rua, bairro, lat, lng,
                    peso, confirmacoes, ativo, foto_url, contato, autor_token, autor_nome,
                    fonte_tipo, fonte_nome, especie, porte, status_pet, raca, sexo, faixa_etaria,
                    castrado, vacinado, created_at
                ) VALUES (?, 'pet', 'Cascavel', 'PR', 'PR', ?, ?, ?, ?, ?, ?, 1, 1, 1, ?, '', ?, ?, 'comunidade_pet', 'Comunidade', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (p_tipo, p_tit, p_desc, p_rua, p_bai, p_lat, p_lng, p_foto, p_tok, p_anom,
                  p_esp, p_porte, p_status, p_raca, p_sexo, p_faixa, p_cast, p_vac, agora_seed))

        # 5. 4 Empresas em Cascavel (Rede -> Empresas + Mapa -> Parceiros + Esteira de Mini-Cards + Feed Aba Início)
        _ensure_patrocinadores_table(cur)
        empresas_piloto = [
            (
                "Clínica Vet Oeste 24h", "pet_vet",
                "Urgências Veterinárias, Raio-X e Cirurgias 24h",
                "Atendimento clínico e cirúrgico 24 horas para cães e gatos em Cascavel com equipe de plantão.",
                "Centro", "Av. Brasil, 5120 - Centro", -24.9552, -53.4578,
                "/static/brand/empresa_logo_01.png", "ouro", 1,
                [("Consulta Clínica de Plantão 24h", "Avaliação completa com médico veterinário", 180.0, 129.90, "28% OFF")]
            ),
            (
                "Pet Shop & Banho Patinhas", "pet_shop",
                "Banho, Tosa Higiênica e Táxi Dog em Cascavel",
                "Estética animal climatizada, linha hipoalergênica e entrega rápida de rações em toda a cidade.",
                "Cancelli", "Rua Manaus, 1420 - Cancelli", -24.9440, -53.4730,
                "/static/brand/empresa_logo_02.png", "ouro", 2,
                [("Banho + Tosa Higiênica Completa", "Produtos neutros e secagem silenciosa antiestresse", 85.0, 59.90, "PROMO")]
            ),
            (
                "AgroPet Cascavel", "pet_shop",
                "Rações Super Premium, Coleiras e Acessórios",
                "Variedade completa de nutrição pet, placas de identificação e guias reforçadas.",
                "Alto Alegre", "Av. Tancredo Neves, 2310 - Alto Alegre", -24.9570, -53.4890,
                "/static/brand/empresa_logo_03.png", "ouro", 3,
                [("Kit Guia Reforçada + Placa de Identificação", "Prevenção essencial contra fugas em passeios", 79.0, 49.90, "37% OFF")]
            ),
            (
                "Farmácia Pet Vida", "pet_vet",
                "Medicamentos Veterinários, Vacinas e Antipulgas",
                "Farmácia pet especializada com orientação farmacêutica veterinária e entrega rápida em Cascavel.",
                "São Cristóvão", "Rua Jacarezinho, 1850 - São Cristóvão", -24.9510, -53.4380,
                "/static/brand/empresa_logo_04.png", "ouro", 4,
                [("Proteção Antipulgas e Carrapatos", "Linha mensal completa para cães e gatos", 110.0, 84.90, "OFERTA")]
            ),
        ]
        for (emp_nome, emp_cat, emp_sub, emp_desc, emp_bai, emp_end, emp_lat, emp_lng, emp_logo, emp_selo, emp_ord, emp_prods) in empresas_piloto:
            cur.execute("""
                INSERT INTO parceiros (
                    nome, categoria, subtitulo, descricao, bairro, endereco, cidade,
                    lat, lng, telefone_whatsapp, logo_url, foto_capa, selo_tipo,
                    destaque_esteira, ativo, ordem
                ) VALUES (?, ?, ?, ?, ?, ?, 'Cascavel', ?, ?, '', ?, '', ?, 1, 1, ?)
            """, (emp_nome, emp_cat, emp_sub, emp_desc, emp_bai, emp_end, emp_lat, emp_lng, emp_logo, emp_selo, emp_ord))
            pid_emp = int(cur.lastrowid)
            for (pr_tit, pr_desc, pr_orig, pr_prom, pr_tag) in emp_prods:
                cur.execute("""
                    INSERT INTO parceiro_produtos (parceiro_id, titulo, descricao, preco_original, preco_promocional, tag_desconto, ativo)
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                """, (pid_emp, pr_tit, pr_desc, pr_orig, pr_prom, pr_tag))

            cur.execute("""
                INSERT INTO patrocinadores_campanhas (
                    nome, segmento, cidade, estado, bairro, endereco, whatsapp, site_url,
                    titulo_campanha, descricao, tag_selo, logo_data, banner_data,
                    mostrar_minicards, mostrar_ocorrencias, intervalo_ocorrencias, intervalo_minicards,
                    ativo, ordem, lat, lng
                ) VALUES (?, ?, 'Cascavel', 'PR', ?, ?, '', '', ?, ?, 'EMPRESA PARCEIRA', ?, '', 1, 1, 15, 15, 1, ?, ?, ?)
            """, (emp_nome, emp_cat, emp_bai, emp_end, emp_sub, emp_desc, emp_logo, emp_ord, emp_lat, emp_lng))

        # 6. Alerta Urbano: exatamente 1 ocorrência de cada categoria (6 elementos, ZERO tokens de IA)
        _ensure_comunidade_tables(cur)
        expira_piloto = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d %H:%M:%S")
        urbano_piloto = [
            ("falta_luz", "oscilacao_meia_fase", "Falta de Energia • Neva",
             "⚡ Falta de Energia\nOscilação de energia / meia-fase\nBairro Neva\nRua Pio XII, entre Rua Minas Gerais e Av. Tancredo Neves",
             "Neva", "Rua Pio XII, 2400", -24.9640, -53.4620, "Beatriz Martins"),
            ("falta_agua", "pressao_baixa", "Falta de Água • Cancelli",
             "💧 Falta de Água\nPressão muito baixa na rede\nBairro Cancelli\nRua Manaus, entre Rua Cuiabá e Rua Souza Naves",
             "Cancelli", "Rua Manaus, 1300", -24.9445, -53.4720, "Fernanda Ribeiro"),
            ("transito", "congestionamento_bloqueio", "Trânsito • Centro",
             "🚗 Trânsito\nCongestionamento ou via bloqueada\nBairro Centro\nAv. Brasil, próximo ao Calçadão Central",
             "Centro", "Av. Brasil, 5300", -24.9555, -53.4552, "Lucas Andrade"),
            ("iluminacao", "poste_apagado", "Sem Iluminação • Alto Alegre",
             "💡 Sem Iluminação\nPoste com lâmpada apagada\nBairro Alto Alegre\nAv. Rocha Pombo, próximo à entrada do Lago",
             "Alto Alegre", "Av. Rocha Pombo, 1400", -24.9575, -53.4885, "Mariana Oliveira"),
            ("alagamento_via", "asfalto_cratera", "Problemas na Via • São Cristóvão",
             "🚧 Problemas na Via\nAsfalto danificado ou cratera na via\nBairro São Cristóvão\nRua Jacarezinho, próximo à esquina com Av. Brasil",
             "São Cristóvão", "Rua Jacarezinho, 1900", -24.9515, -53.4375, "Rafael Souza"),
            ("lixo_dengue", "descarte_irregular", "Acúmulo de Lixo • Cascavel Velho",
             "🗑️ Acúmulo de Lixo\nDescarte ilegal e irregular de lixo\nBairro Cascavel Velho\nRua Itália, próximo ao terreno da esquina",
             "Cascavel Velho", "Rua Itália, 650", -24.9850, -53.4450, "Thiago Ferreira"),
        ]
        for (u_cat, u_sub, u_tit, u_desc, u_bai, u_rua, u_lat, u_lng, u_autor) in urbano_piloto:
            cur.execute("""
                INSERT INTO alertas_comunidade (
                    categoria, subtipo, titulo, descricao, bairro, rua, cidade, estado,
                    lat, lng, autor_nome, autor_foto, autor_token, confirmacoes, resolvidos,
                    status_gestao, expira_em, ativo, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'Cascavel', 'PR', ?, ?, ?, '', 'seed_urbano_cvel', 2, 0, 'aberto', ?, 1, ?)
            """, (u_cat, u_sub, u_tit, u_desc, u_bai, u_rua, u_lat, u_lng, u_autor, expira_piloto, agora_seed))

        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('seed_cascavel_piloto_v1', 'ok')")

    # ── Perfil tutor "Imprensa" + 56 pets desaparecidos reais dos últimos 30 dias em Cascavel (ZERO telefones / ZERO CGN) ──
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'seed_imprensa_56_perdidos_v1'").fetchone():
        agora_imp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
            INSERT OR REPLACE INTO usuarios (
                autor_token, nome, whatsapp, bairro, cidade, estado, uf, foto_url,
                tipo_perfil, bio, instagram, total_resgates, verificado, ong_id, ong_nome, verificado_ong,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "seed_tutor_imprensa_cvel",
            "Imprensa",
            "",
            "Centro",
            "Cascavel",
            "PR",
            "PR",
            "/static/patinha_amarela_vazada.png",
            "tutor",
            "Perfil comunitário com registros de animais desaparecidos em Cascavel para testes no mapa e busca colaborativa.",
            "",
            0,
            0,
            None,
            "",
            0,
            agora_imp,
            agora_imp,
        ))

        caminho_imp_json = os.path.join(BASE_DIR, "static", "imprensa_pets_perdidos.json")
        if os.path.exists(caminho_imp_json):
            with open(caminho_imp_json, "r", encoding="utf-8") as f_imp:
                pets_imp = json.load(f_imp)
            for item in pets_imp:
                cur.execute("""
                    INSERT INTO alertas (
                        tipo, pilar, cidade, uf, estado, titulo, descricao, rua, bairro, lat, lng,
                        peso, confirmacoes, ativo, foto_url, contato, autor_token, autor_nome,
                        fonte_tipo, fonte_nome, especie, porte, status_pet, raca, sexo, faixa_etaria,
                        castrado, vacinado, total_apoios, created_at
                    ) VALUES (?, 'pet', 'Cascavel', 'PR', 'PR', ?, ?, ?, ?, ?, ?, 1, 1, 1, ?, '', ?, ?, 'comunidade_pet', 'Comunidade', ?, ?, ?, ?, ?, ?, ?, ?, 2, ?)
                """, (
                    item.get("tipo") or "pet_perdido",
                    item.get("titulo") or "Pet desaparecido em Cascavel",
                    item.get("descricao") or "",
                    item.get("rua") or "",
                    item.get("bairro") or "Centro",
                    float(item.get("lat") or -24.9555),
                    float(item.get("lng") or -53.4552),
                    item.get("foto_url") or "",
                    "seed_tutor_imprensa_cvel",
                    "Imprensa",
                    item.get("especie") or "Cachorro",
                    item.get("porte") or "Médio",
                    item.get("status_pet") or "desaparecido",
                    item.get("raca") or "SRD",
                    item.get("sexo") or "Não informado",
                    item.get("faixa_etaria") or "Adulto",
                    item.get("castrado") or "Não informado",
                    item.get("vacinado") or "Não informado",
                    item.get("created_at") or agora_imp,
                ))
                novo_id = cur.lastrowid
                cur.execute(
                    "INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca) VALUES (?, 'alerta_pet_brasil_oficial', 'normal')",
                    (novo_id,),
                )
                cur.execute(
                    "INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca) VALUES (?, 'seed_tutor_imprensa_cvel', 'normal')",
                    (novo_id,),
                )

        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('seed_imprensa_56_perdidos_v1', 'ok')")

    # ── Deduplicação única dos registros repetidos do perfil tutor "Imprensa" (56 -> 51 únicos) ──
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'dedup_imprensa_51_v1'").fetchone():
        dup_ids = [
            r[0] for r in cur.execute("""
                SELECT id FROM alertas
                WHERE autor_token = 'seed_tutor_imprensa_cvel'
                  AND id NOT IN (
                      SELECT MIN(id) FROM alertas
                      WHERE autor_token = 'seed_tutor_imprensa_cvel'
                      GROUP BY lower(trim(titulo)), lower(trim(bairro))
                  )
            """).fetchall()
        ]
        if dup_ids:
            placeholders = ",".join("?" * len(dup_ids))
            cur.execute(f"DELETE FROM apoios_pets WHERE pet_id IN ({placeholders})", dup_ids)
            cur.execute(f"DELETE FROM alertas WHERE id IN ({placeholders})", dup_ids)
        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('dedup_imprensa_51_v1', 'ok')")

    # ── Limpeza oficial Cascavel (21/12/2026): remove 14 fictícios piloto, todas as doações de Cascavel e fotos CGN com pessoas/braços/telefones/recompensa/redes ──
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'limpeza_cascavel_real_20261221_v1'").fetchone():
        try:
            fotos_banidas_cgn = (
                "imp_02.jpg", "imp_04.jpg", "imp_05.jpg", "imp_06.jpg", "imp_08.jpg",
                "imp_10.jpg", "imp_12.jpg", "imp_14.jpg", "imp_15.jpg", "imp_17.jpg",
                "imp_18.jpg", "imp_20.jpg", "imp_22.jpg", "imp_26.jpg", "imp_28.jpg",
                "imp_29.jpg", "imp_31.jpg", "imp_35.jpg", "imp_37.jpg", "imp_40.jpg",
                "imp_41.jpg", "imp_42.jpg", "imp_43.jpg", "imp_44.jpg", "imp_45.jpg",
                "imp_46.jpg", "imp_47.jpg", "imp_48.jpg", "imp_53.jpg", "imp_55.jpg",
            )
            cond_fotos = " OR ".join("LOWER(COALESCE(foto_url, '')) LIKE ?" for _ in fotos_banidas_cgn)
            params_fotos = [f"%/{fn}" for fn in fotos_banidas_cgn]

            ids_remover = set()
            # 1) Todos os fictícios de Cascavel + todas as doações em Cascavel
            for row_id in cur.execute("""
                SELECT id FROM alertas
                WHERE (
                    LOWER(TRIM(COALESCE(cidade, ''))) = 'cascavel'
                    OR LOWER(TRIM(COALESCE(cidade_norm, ''))) = 'cascavel'
                )
                AND (
                    (LOWER(COALESCE(autor_token, '')) LIKE 'seed_%' AND LOWER(COALESCE(autor_token, '')) != 'seed_tutor_imprensa_cvel')
                    OR LOWER(COALESCE(tipo, '')) = 'doacao_equipamento'
                    OR LOWER(COALESCE(status_pet, '')) IN ('doacao', 'doado')
                    OR LOWER(COALESCE(pilar, '')) = 'doacao'
                )
            """).fetchall():
                ids_remover.add(row_id[0])

            # 2) Posts da CGN/Imprensa com pessoas, braços, pés, redes sociais, perfis, telefones ou recompensa
            for row_id in cur.execute(f"""
                SELECT id FROM alertas
                WHERE LOWER(COALESCE(autor_token, '')) = 'seed_tutor_imprensa_cvel'
                  AND (
                      {cond_fotos}
                      OR LOWER(COALESCE(titulo, '')) LIKE '%recompensa%'
                      OR LOWER(COALESCE(descricao, '')) LIKE '%recompensa%'
                      OR LOWER(COALESCE(recompensa, '')) != ''
                  )
            """, params_fotos).fetchall():
                ids_remover.add(row_id[0])

            # 3) Registros filhos ligados aos IDs removidos
            if ids_remover:
                ids_list = sorted(ids_remover)
                ph = ",".join("?" * len(ids_list))
                for child_row in cur.execute(f"SELECT id FROM alertas WHERE pet_pai_id IN ({ph})", ids_list).fetchall():
                    ids_remover.add(child_row[0])

                ids_list = sorted(ids_remover)
                ph = ",".join("?" * len(ids_list))
                for tbl_col in [
                    ("apoios_pets", "pet_id"),
                    ("avistamentos_denuncias", "pet_id"),
                    ("adocao_aceites", "pet_id"),
                    ("comentarios_alertas", "alerta_id"),
                ]:
                    try:
                        cur.execute(f"DELETE FROM {tbl_col[0]} WHERE {tbl_col[1]} IN ({ph})", ids_list)
                    except Exception:
                        pass
                cur.execute(f"DELETE FROM alertas WHERE id IN ({ph})", ids_list)

            # Garantir zero telefone residual ou recompensa nos posts CGN mantidos
            cur.execute("""
                UPDATE alertas
                SET contato = '', recompensa = ''
                WHERE LOWER(COALESCE(autor_token, '')) = 'seed_tutor_imprensa_cvel'
            """)
            invalidar_cache_alertas()
        except Exception as exc_limp:
            print(f"[limpeza_cascavel] aviso: {exc_limp}")
        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('limpeza_cascavel_real_20261221_v1', 'ok')")

    # ── Limpeza oficial Cascavel v2 (21/12/2026): remove todas as propagandas/patrocinadores, ONGs piloto e empresas demo de Cascavel ──
    if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'limpeza_cascavel_sem_demo_rede_20261221_v1'").fetchone():
        try:
            _ensure_patrocinadores_table(cur)
            # 1) Patrocinadores / propagandas comerciais em Cascavel
            pat_ids = [
                r[0] for r in cur.execute("""
                    SELECT id FROM patrocinadores_campanhas
                    WHERE LOWER(TRIM(COALESCE(cidade, ''))) IN ('cascavel', '')
                """).fetchall()
            ]
            if pat_ids:
                ph = ",".join("?" * len(pat_ids))
                try:
                    cur.execute(f"DELETE FROM patrocinadores_eventos WHERE patrocinador_id IN ({ph})", pat_ids)
                except Exception:
                    pass
                cur.execute(f"DELETE FROM patrocinadores_campanhas WHERE id IN ({ph})", pat_ids)

            # 2) ONGs de Cascavel
            ong_ids = [
                r[0] for r in cur.execute("""
                    SELECT id FROM ongs
                    WHERE LOWER(TRIM(COALESCE(cidade, ''))) = 'cascavel'
                """).fetchall()
            ]
            if ong_ids:
                ph = ",".join("?" * len(ong_ids))
                try:
                    cur.execute(f"DELETE FROM apoios_rede WHERE tipo_alvo = 'ong' AND alvo_id IN ({ph})", ong_ids)
                except Exception:
                    pass
                cur.execute(f"DELETE FROM ongs WHERE id IN ({ph})", ong_ids)

            # 3) Empresas parceiras e produtos em Cascavel
            parc_ids = [
                r[0] for r in cur.execute("""
                    SELECT id FROM parceiros
                    WHERE LOWER(TRIM(COALESCE(cidade, ''))) = 'cascavel'
                """).fetchall()
            ]
            if parc_ids:
                ph = ",".join("?" * len(parc_ids))
                try:
                    cur.execute(f"DELETE FROM parceiro_produtos WHERE parceiro_id IN ({ph})", parc_ids)
                except Exception:
                    pass
                cur.execute(f"DELETE FROM parceiros WHERE id IN ({ph})", parc_ids)

            invalidar_cache_alertas()
        except Exception as exc_rede:
            print(f"[limpeza_cascavel_rede] aviso: {exc_rede}")
        cur.execute("INSERT INTO sistema_flags (chave, valor) VALUES ('limpeza_cascavel_sem_demo_rede_20261221_v1', 'ok')")

    # Tabela pública/privada de Meus Pets (carteira pública no perfil + chave de ciclo de status)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS meus_pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            autor_token TEXT NOT NULL,
            nome TEXT NOT NULL,
            especie TEXT DEFAULT 'cachorro',
            raca TEXT DEFAULT '',
            porte TEXT DEFAULT 'medio',
            sexo TEXT DEFAULT 'indefinido',
            cor TEXT DEFAULT '',
            idade_texto TEXT DEFAULT '',
            castrado INTEGER DEFAULT 0,
            vacinado INTEGER DEFAULT 0,
            observacoes TEXT DEFAULT '',
            foto_url TEXT DEFAULT '',
            status_ciclo TEXT DEFAULT 'seguro',
            alerta_ativo_id INTEGER DEFAULT NULL,
            bairro TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_meus_pets_autor ON meus_pets(autor_token, id DESC)")
    cur.execute("PRAGMA table_info(meus_pets)")
    cols_mp = {row[1] for row in cur.fetchall()}
    if "ficha_pet_json" not in cols_mp:
        cur.execute("ALTER TABLE meus_pets ADD COLUMN ficha_pet_json TEXT DEFAULT ''")
    if "visibilidade" not in cols_mp:
        cur.execute("ALTER TABLE meus_pets ADD COLUMN visibilidade TEXT DEFAULT 'discreto'")
    if "fotos_json" not in cols_mp:
        cur.execute("ALTER TABLE meus_pets ADD COLUMN fotos_json TEXT DEFAULT ''")
    if "resgate_origem_at" not in cols_mp:
        cur.execute("ALTER TABLE meus_pets ADD COLUMN resgate_origem_at TEXT DEFAULT ''")
        try:
            cur.execute("""
                UPDATE meus_pets
                SET resgate_origem_at = COALESCE(NULLIF(created_at, ''), COALESCE(updated_at, CURRENT_TIMESTAMP))
                WHERE LOWER(COALESCE(status_ciclo, '')) = 'resgatado' AND COALESCE(resgate_origem_at, '') = ''
            """)
        except Exception:
            pass

    # Trava 1: Garante migracao unica de registros antigos seguros ('publico' legado -> 'discreto')
    try:
        if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'migracao_trava1_meus_pets_discreto_v1'").fetchone():
            cur.execute("""
                UPDATE meus_pets
                SET visibilidade = 'discreto', updated_at = CURRENT_TIMESTAMP
                WHERE COALESCE(status_ciclo, 'seguro') = 'seguro'
            """)
            cur.execute(
                "INSERT OR REPLACE INTO sistema_flags (chave, valor) VALUES ('migracao_trava1_meus_pets_discreto_v1', '1')"
            )
    except Exception:
        pass

    # Higienizacao unica de titulos de pets no banco (remove sufixo de raca colado e manchetes antigas de jornal)
    try:
        if not cur.execute("SELECT 1 FROM sistema_flags WHERE chave = 'migracao_limpar_titulos_pet_20261225_v1'").fetchone():
            for ar_tit in cur.execute("""
                SELECT id, titulo, COALESCE(raca, '') AS raca
                FROM alertas
                WHERE pilar = 'pet'
                  AND COALESCE(tipo, '') NOT IN ('doacao_equipamento', 'carrossel_passeio', 'pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
            """).fetchall():
                t_orig = (ar_tit["titulo"] or "").strip()
                t_limpo = _limpar_titulo_pet_sem_raca(t_orig, ar_tit["raca"] or "")
                if t_limpo and t_limpo != t_orig:
                    cur.execute("UPDATE alertas SET titulo = ? WHERE id = ?", (t_limpo, int(ar_tit["id"])))
            cur.execute("INSERT OR REPLACE INTO sistema_flags (chave, valor) VALUES ('migracao_limpar_titulos_pet_20261225_v1', '1')")
    except Exception:
        pass

    # Tabelas Onda 2: Co-Tutor / Família (contas Google separadas sincronizadas) e Seguidores
    cur.execute("""
        CREATE TABLE IF NOT EXISTS familia_cotutores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_token TEXT NOT NULL,
            owner_nome TEXT DEFAULT '',
            owner_email TEXT DEFAULT '',
            cotutor_token TEXT DEFAULT '',
            cotutor_email TEXT NOT NULL,
            cotutor_nome TEXT DEFAULT '',
            status TEXT DEFAULT 'pendente',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(owner_token, cotutor_email)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_familia_owner ON familia_cotutores(owner_token, status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_familia_email ON familia_cotutores(cotutor_email, status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_familia_cotok ON familia_cotutores(cotutor_token, status)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS seguidores_perfil (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seguidor_token TEXT NOT NULL,
            seguido_token TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(seguidor_token, seguido_token)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_seguidores_alvo ON seguidores_perfil(seguido_token, seguidor_token)")

    # Novas tabelas de Páginas (Estética Animal / Banho & Tosa) + Membros + Denúncias de Carrossel
    try:
        cur.execute("ALTER TABLE parceiros ADD COLUMN admin_token TEXT DEFAULT ''")
    except Exception:
        pass
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esteticas_pet (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cnpj_mei TEXT DEFAULT '',
            responsavel_nome TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            email TEXT DEFAULT '',
            instagram TEXT DEFAULT '',
            bairro TEXT DEFAULT 'Centro',
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            bio TEXT DEFAULT '',
            foto_url TEXT DEFAULT '',
            capa_url TEXT DEFAULT '',
            admin_token TEXT DEFAULT '',
            codigo_convite TEXT UNIQUE NOT NULL,
            codigo_registro TEXT DEFAULT '',
            status TEXT DEFAULT 'pendente',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    try:
        cur.execute("ALTER TABLE esteticas_pet ADD COLUMN whatsapp_url TEXT DEFAULT ''")
    except Exception:
        pass
    cur.execute("CREATE INDEX IF NOT EXISTS idx_esteticas_status ON esteticas_pet(status, cidade)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_esteticas_admin ON esteticas_pet(admin_token)")

    _sincronizar_links_whatsapp_entidades(cur)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS estetica_membros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estetica_id INTEGER NOT NULL,
            autor_token TEXT NOT NULL,
            nome TEXT DEFAULT '',
            status TEXT DEFAULT 'ativo',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(estetica_id, autor_token)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_est_membros_tok ON estetica_membros(autor_token, status)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS estetica_pet_marcacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alerta_carrossel_id INTEGER DEFAULT 0,
            estetica_id INTEGER NOT NULL,
            estetica_nome TEXT DEFAULT '',
            pet_id INTEGER NOT NULL,
            tutor_token TEXT NOT NULL,
            autor_marcacao_token TEXT DEFAULT '',
            foto_url TEXT NOT NULL,
            legenda TEXT DEFAULT '',
            status TEXT DEFAULT 'pendente',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            respondida_em TIMESTAMP DEFAULT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_est_marc_pet ON estetica_pet_marcacoes(pet_id, status, id DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_est_marc_tutor ON estetica_pet_marcacoes(tutor_token, status, id DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_est_marc_alerta ON estetica_pet_marcacoes(alerta_carrossel_id, status, id DESC)")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS carrossel_denuncias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alerta_id INTEGER NOT NULL,
            reporter_token TEXT NOT NULL,
            motivo TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(alerta_id, reporter_token)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_carrossel_den_al ON carrossel_denuncias(alerta_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_alertas_carrossel_dia ON alertas(tipo, entidade_tipo, entidade_id, created_at)")

    # Garante bio expandida oficial do fundador se a conta já existir no banco sem bio personalizada (ou com texto legado)
    try:
        cur.execute("""
            UPDATE usuarios
            SET bio = ?, updated_at = CURRENT_TIMESTAMP
            WHERE (
                LOWER(TRIM(COALESCE(email, ''))) IN ('rigobertobockhorny@gmail.com', 'rigoberto.bocorni@gmail.com')
                OR autor_token IN ('token_teste_rigo_presidente', 'au_ycb93xuab4cmx0l046g')
                OR (LOWER(COALESCE(nome, '')) LIKE '%rigoberto%' AND (LOWER(COALESCE(nome, '')) LIKE '%bockhorny%' OR LOWER(COALESCE(nome, '')) LIKE '%bocorni%'))
            )
              AND (
                LENGTH(TRIM(COALESCE(bio, ''))) < 10
                OR TRIM(COALESCE(bio, '')) = ?
                OR bio LIKE 'Idealizador e fundador do Alerta Pet Brasil.%'
              )
        """, (BIO_FUNDADOR_RIGOBERTO, BIO_FUNDADOR_RIGOBERTO_LEGADO.strip()))
    except Exception:
        pass

    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerta_visao_assinaturas (
            alerta_id INTEGER PRIMARY KEY,
            foto_hash TEXT NOT NULL,
            assinatura_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


def _ensure_patrocinadores_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS patrocinadores_campanhas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            segmento TEXT DEFAULT 'pet_shop',
            cidade TEXT DEFAULT 'Cascavel',
            estado TEXT DEFAULT 'PR',
            bairro TEXT DEFAULT '',
            endereco TEXT DEFAULT '',
            whatsapp TEXT DEFAULT '',
            site_url TEXT DEFAULT '',
            titulo_campanha TEXT DEFAULT '',
            descricao TEXT DEFAULT '',
            tag_selo TEXT DEFAULT 'PATROCINADOR',
            logo_data TEXT DEFAULT '',
            banner_data TEXT DEFAULT '',
            mostrar_minicards INTEGER DEFAULT 1,
            mostrar_ocorrencias INTEGER DEFAULT 1,
            intervalo_ocorrencias INTEGER DEFAULT 15,
            intervalo_minicards INTEGER DEFAULT 15,
            ativo INTEGER DEFAULT 1,
            ordem INTEGER DEFAULT 0,
            visualizacoes INTEGER DEFAULT 0,
            cliques INTEGER DEFAULT 0,
            lat REAL DEFAULT 0,
            lng REAL DEFAULT 0,
            ong_id INTEGER DEFAULT 0,
            ong_nome TEXT DEFAULT '',
            plano_tipo TEXT DEFAULT 'semestral',
            vigencia_meses INTEGER DEFAULT 6,
            data_vencimento TEXT DEFAULT '',
            apadrinhamento_modo TEXT DEFAULT 'causa_cidade',
            comprovante_mantenedor TEXT DEFAULT '',
            teto_mensal_rs REAL DEFAULT 0,
            exibir_texto_rodape INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols_pat = {r[1] for r in cur.execute("PRAGMA table_info(patrocinadores_campanhas)").fetchall()}
    for pat_col, pat_def in [
        ("endereco", "TEXT DEFAULT ''"),
        ("ong_id", "INTEGER DEFAULT 0"),
        ("ong_nome", "TEXT DEFAULT ''"),
        ("plano_tipo", "TEXT DEFAULT 'semestral'"),
        ("vigencia_meses", "INTEGER DEFAULT 6"),
        ("data_vencimento", "TEXT DEFAULT ''"),
        ("apadrinhamento_modo", "TEXT DEFAULT 'causa_cidade'"),
        ("comprovante_mantenedor", "TEXT DEFAULT ''"),
        ("teto_mensal_rs", "REAL DEFAULT 0"),
        ("whatsapp_url", "TEXT DEFAULT ''"),
        ("ponto_seguro_mediacao", "INTEGER DEFAULT 0"),
        ("possui_leitor_microchip", "INTEGER DEFAULT 0"),
        ("atendimento_24h", "INTEGER DEFAULT 0"),
        ("exibir_texto_rodape", "INTEGER DEFAULT 0"),
    ]:
        if pat_col not in cols_pat:
            cur.execute(f"ALTER TABLE patrocinadores_campanhas ADD COLUMN {pat_col} {pat_def}")
    # Diretriz Rigo (15/12/2026): patrocinadores entre 10 e 20 (padrao 15) para nao poluir Rastros de Hoje e Passeio
    cur.execute("UPDATE patrocinadores_campanhas SET intervalo_ocorrencias = 15 WHERE COALESCE(intervalo_ocorrencias, 0) < 10")
    cur.execute("UPDATE patrocinadores_campanhas SET intervalo_minicards = 15 WHERE COALESCE(intervalo_minicards, 0) < 10")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS patrocinadores_eventos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patrocinador_id INTEGER NOT NULL,
            tipo TEXT NOT NULL,
            acao TEXT DEFAULT '',
            origem TEXT DEFAULT '',
            duracao_seg INTEGER DEFAULT 0,
            usuario_token TEXT DEFAULT '',
            cidade TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_pat_ev_pat_data ON patrocinadores_eventos(patrocinador_id, created_at)")


@app.after_request
def add_header(response):
    req_path = (request.path or "").lower()
    if response.status_code == 200 and req_path.startswith(("/static/pets_imprensa/", "/static/darkplanner_pets/", "/static/uploads/")):
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response
    if response.status_code == 200 and req_path.startswith("/static/") and req_path.endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".json")):
        if "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "public, max-age=3600"
        return response
    if "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def _obter_versao_html_atual():
    try:
        p_idx = os.path.join(BASE_DIR, "static", "index.html")
        st = os.stat(p_idx)
        return f"{int(st.st_mtime)}-{st.st_size}"
    except Exception:
        return "v1"


@app.route("/api/ping", methods=["GET"])
@app.route("/health", methods=["GET"])
def api_ping():
    return jsonify({
        "status": "ok",
        "ok": True,
        "app": "Alerta Pet Brasil",
        "timestamp": int(time.time()),
        "cidade": "Cascavel",
        "versao": "3.14.74",
        "html_ver": _obter_versao_html_atual(),
        "play_store_ativa": False,
        "min_build_play_store": 157,
        "play_store_url": "https://play.google.com/store/apps/details?id=com.alertaurbano.app",
    })


@app.route("/")
def index():
    resp = make_response(send_from_directory("static", "index.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.route("/privacidade")
@app.route("/politica-privacidade")
@app.route("/politica_privacidade.html")
def politica_privacidade():
    return send_from_directory("static", "politica_privacidade.html")


@app.route("/termos")
@app.route("/termos-de-uso")
@app.route("/termos_uso.html")
@app.route("/diretrizes")
def termos_uso():
    return send_from_directory("static", "termos_uso.html")


@app.route("/llms.txt")
@app.route("/llms-full.txt")
def rota_llms_txt():
    """Manual público oficial estruturado para IAs (Gemini, ChatGPT, Claude, Perplexity)."""
    resp = make_response(send_from_directory("static", "llms.txt", mimetype="text/plain; charset=utf-8"))
    resp.headers["Content-Type"] = "text/plain; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/ajuda")
@app.route("/ajuda.html")
@app.route("/faq")
def rota_central_ajuda():
    """Central de Ajuda e Perguntas Frequentes (FAQPage Schema.org) para usuários e buscadores/IAs."""
    resp = make_response(send_from_directory("static", "ajuda.html"))
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/studio-rigo")
def rota_studio_rigo():
    """Estúdio interativo de paletas Verde (base Copiloto), padrão Hello e árvore de botões para aprovação do Rigo."""
    resp = make_response(send_from_directory("static", "studio_rigo.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp


@app.route("/robots.txt")
def rota_robots_txt():
    """Diretrizes para mecanismos de busca e robôs de IA (libera páginas públicas e protege Mesa/Admin)."""
    base_url = request.host_url.rstrip("/")
    conteudo = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Allow: /ajuda",
        "Allow: /llms.txt",
        "Allow: /termos",
        "Allow: /privacidade",
        "Disallow: /mesa",
        "Disallow: /mesa-operacional",
        "Disallow: /studio-rigo",
        "Disallow: /mesa-patinhas",
        "Disallow: /admin/",
        "Disallow: /api/admin/",
        "Disallow: /api/mesa/",
        "",
        f"Sitemap: {base_url}/sitemap.xml",
        "",
    ])
    resp = make_response(conteudo, 200)
    resp.headers["Content-Type"] = "text/plain; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/sitemap.xml")
def rota_sitemap_xml():
    """Mapa oficial de páginas públicas do Alerta Pet Brasil para Google e buscadores de IA."""
    base_url = request.host_url.rstrip("/")
    hoje = datetime.now().strftime("%Y-%m-%d")
    urls = [
        (f"{base_url}/", "1.0", "daily"),
        (f"{base_url}/ajuda", "0.9", "weekly"),
        (f"{base_url}/llms.txt", "0.9", "weekly"),
        (f"{base_url}/termos", "0.5", "monthly"),
        (f"{base_url}/privacidade", "0.5", "monthly"),
    ]
    itens = "\n".join([
        f"  <url><loc>{u}</loc><lastmod>{hoje}</lastmod><changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        for u, prio, freq in urls
    ])
    xml_body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{itens}\n"
        "</urlset>\n"
    )
    resp = make_response(xml_body, 200)
    resp.headers["Content-Type"] = "application/xml; charset=utf-8"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/mesa")
@app.route("/mesa-operacional")
@app.route("/admin/mesa")
def mesa_operacional():
    if not _sessao_mesa_valida():
        resp = make_response(MESA_LOGIN_HTML, 200)
        resp.headers["Content-Type"] = "text/html; charset=utf-8"
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
        return resp
    resp = make_response(send_from_directory("static", "mesa_operacional.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return resp


@app.route("/barulhos-animais")
@app.route("/validar-barulhos")
@app.route("/PAINEL_VALIDACAO_BARULHOS_ANIMAIS.html")
def rota_barulhos_animais():
    resp = make_response(send_from_directory("static", "PAINEL_VALIDACAO_BARULHOS_ANIMAIS.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return resp


@app.route("/painel-vozes")
@app.route("/validar-vozes")
@app.route("/vozes")
@app.route("/PAINEL_VALIDACAO_VOZES_DARKPLANNER.html")
def rota_validar_vozes():
    resp = make_response(send_from_directory("static", "PAINEL_VALIDACAO_VOZES_DARKPLANNER.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return resp


@app.route("/mesa-vozes")
@app.route("/MESA_VALIDACAO_VOZES_OFICIAIS.html")
@app.route("/MESA_VALIDACAO_AUDIOS_PET_PERDIDO.html")
def rota_mesa_vozes():
    resp = make_response(send_from_directory("static", "MESA_VALIDACAO_AUDIOS_PET_PERDIDO.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return resp


@app.route("/mesa-patinhas")
@app.route("/MESA_PATINHAS.html")
@app.route("/MESA_ESTUDIO_PATINHAS.html")
def rota_mesa_patinhas():
    """Mesinha interativa de serviço e dimensionamento de patinhas (A4 / Folder / Corte / Camadas)."""
    resp = make_response(send_from_directory("static", "mesa_patinhas.html"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    return resp


@app.route("/vozes_frases_oficiais/<path:filename>")
def rota_arquivos_vozes_frases(filename):
    desktop_vozes = r"C:\Users\rigob\OneDrive\Desktop\Alerta Urbano\vozes_frases_oficiais"
    if os.path.exists(desktop_vozes) and os.path.exists(os.path.join(desktop_vozes, filename)):
        return send_from_directory(desktop_vozes, filename)
    static_vozes = os.path.join(BASE_DIR, "static", "vozes_frases_oficiais")
    return send_from_directory(static_vozes, filename)


@app.route("/vozes_darkplanner/<path:filename>")
def rota_arquivos_vozes(filename):
    desktop_vozes = r"C:\Users\rigob\OneDrive\Desktop\Alerta Urbano\vozes_darkplanner"
    return send_from_directory(desktop_vozes, filename)


@app.route("/audios-validacao")
@app.route("/validar-audios")
def rota_validar_audios():
    p = os.path.join(BASE_DIR, "static", "validador_audios.html")
    if os.path.exists(p):
        resp = make_response(send_from_directory("static", "validador_audios.html"))
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
        return resp
    return "<h3>Ferramenta interna de validação de áudios desativada no ambiente de produção.</h3>", 200


@app.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json", mimetype="application/manifest+json")


@app.route("/sw.js")
def service_worker():
    resp = make_response(send_from_directory("static", "sw.js", mimetype="application/javascript"))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.route("/baixar-apk")
@app.route("/baixar")
@app.route("/atualizar")
@app.route("/alerta_pet_brasil.apk")
@app.route("/ALERTA_URBANO_CASCAVEL.apk")
@app.route("/app.apk")
@app.route("/download")
def baixar_apk():
    candidatos = [
        os.path.join(BASE_DIR, "static", "download", "ALERTA_PET_BRASIL.apk"),
        os.path.join(BASE_DIR, "static", "alerta_pet_brasil.apk"),
        os.path.join(BASE_DIR, "ALERTA_PET_BRASIL_v3.14.6.apk"),
        os.path.join(BASE_DIR, "android_app", "app", "build", "outputs", "apk", "release", "app-release.apk")
    ]
    apk_path = None
    for c in candidatos:
        if os.path.exists(c):
            apk_path = c
            break
    if not apk_path:
        return "APK ainda sendo gerado...", 404
    resp = send_from_directory(
        os.path.dirname(apk_path),
        os.path.basename(apk_path),
        as_attachment=True,
        download_name="ALERTA_PET_BRASIL.apk",
        mimetype="application/vnd.android.package-archive",
        max_age=0,
    )
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.route("/api/falar")
def api_falar():
    """
    Serve exclusivamente as vozes oficiais do Dark Planner (Natalia e Guido).
    Purga total de sintetizadores externos ou vozes estrangeiras.
    """
    texto = (request.args.get("texto") or "").strip()
    voz_param = request.args.get("voz", "feminina").strip().lower()
    locutor = "guido" if voz_param in ["masculina", "guido", "masc"] else "natalia"
    texto_lower = texto.lower()

    vozes_dir = os.path.join(BASE_DIR, "static", "vozes_frases_oficiais")
    is_atualizacao = any(k in texto_lower for k in ["atualiza", "atualização", "atualizacao", "novidade"])

    if is_atualizacao:
        if any(k in texto_lower for k in ["cão", "cao", "cachorro", "cadela", "dog"]):
            nome_arq = f"{locutor}_05_atualizacao_cao.mp3"
        elif any(k in texto_lower for k in ["gato", "gata", "felino", "cat"]):
            nome_arq = f"{locutor}_06_atualizacao_gato.mp3"
        elif any(k in texto_lower for k in ["ave", "pássaro", "passaro", "calopsita", "periquito"]):
            nome_arq = f"{locutor}_07_atualizacao_ave.mp3"
        elif any(k in texto_lower for k in ["coelh", "lebre"]):
            nome_arq = f"{locutor}_15_atualizacao_coelho.mp3"
        elif any(k in texto_lower for k in ["rastro registrado", "do seu pet", "seu pet"]):
            nome_arq = f"{locutor}_16_atualizacao_rastro_tutor.mp3"
        elif any(k in texto_lower for k in ["rastro confirmado", "deslocamento ativo", "rastro"]):
            nome_arq = f"{locutor}_17_atualizacao_rastro_amigos.mp3"
        else:
            nome_arq = f"{locutor}_13_atualizacao_animal.mp3"
    else:
        if any(k in texto_lower for k in ["tempestade", "temporal", "chuva forte"]):
            nome_arq = f"{locutor}_08_clima_tempestade.mp3"
        elif any(k in texto_lower for k in ["granizo", "pedras de gelo"]):
            nome_arq = f"{locutor}_09_clima_granizo.mp3"
        elif any(k in texto_lower for k in ["geada", "frio extremo", "frio"]):
            nome_arq = f"{locutor}_10_clima_frio.mp3"
        elif any(k in texto_lower for k in ["calor", "onda de calor"]):
            nome_arq = f"{locutor}_11_clima_calor.mp3"
        elif any(k in texto_lower for k in ["apresenta", "amostra", "boas-vindas", "bem-vindo", "olá", "teste"]):
            nome_arq = f"{locutor}_01_apresentacao.mp3"
        elif any(k in texto_lower for k in ["gato", "gata", "felino", "cat"]):
            nome_arq = f"{locutor}_03_alerta_gato.mp3"
        elif any(k in texto_lower for k in ["ave", "pássaro", "passaro", "calopsita", "periquito"]):
            nome_arq = f"{locutor}_04_alerta_ave.mp3"
        elif any(k in texto_lower for k in ["coelh", "lebre"]):
            nome_arq = f"{locutor}_14_alerta_coelho.mp3"
        elif any(k in texto_lower for k in ["animal", "outro", "cavalo", "hamster", "roedor", "tartaruga"]):
            nome_arq = f"{locutor}_12_alerta_animal.mp3"
        else:
            nome_arq = f"{locutor}_02_alerta_cao.mp3"

    caminho = os.path.join(vozes_dir, nome_arq)
    if os.path.exists(caminho) and os.path.getsize(caminho) > 0:
        resp = send_file(caminho, mimetype="audio/mpeg")
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return resp

    fallback_path = os.path.join(vozes_dir, f"{locutor}_02_alerta_cao.mp3")
    if os.path.exists(fallback_path):
        resp = send_file(fallback_path, mimetype="audio/mpeg")
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return resp

    return jsonify({"error": "Audio oficial indisponivel"}), 404


_TERMOS_IA_EDICAO_FOTO = (
    "c2pa", "jumbf", "gemini", "imagen", "openai", "chatgpt", "dall-e",
    "midjourney", "stable diffusion", "firefly", "photoshop", "canva",
    "picsart", "snapseed", "remini", "facetune", "nano banana",
)


def _calcular_dhash_de_imagem_pil(im):
    """Calcula dHash perceptual (64 bits / 16 hex) em Pillow puro para barrar cópias/recortes."""
    try:
        from PIL import Image
        g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        px = g.tobytes()
        bits = 0
        for y in range(8):
            row_off = y * 9
            for x in range(8):
                bits = (bits << 1) | (1 if px[row_off + x] > px[row_off + x + 1] else 0)
        return f"{bits:016x}"
    except Exception:
        return ""


def _distancia_hamming_dhash(h1, h2):
    try:
        a = int(str(h1 or "").strip(), 16)
        b = int(str(h2 or "").strip(), 16)
        return (a ^ b).bit_count()
    except Exception:
        return 64


def _ler_bytes_foto_local_ou_b64(foto_val):
    s = str(foto_val or "").strip()
    if not s:
        return b""
    if s.startswith("data:image/") and "," in s:
        try:
            import base64 as _b64
            return _b64.b64decode(s.split(",", 1)[1], validate=False)
        except Exception:
            return b""
    if s.startswith("/static/uploads/"):
        fname = os.path.basename(s.split("?", 1)[0])
        fpath = os.path.join(app.config["UPLOAD_FOLDER"], fname)
        if os.path.isfile(fpath):
            try:
                with open(fpath, "rb") as f:
                    return f.read(6 * 1024 * 1024)
            except Exception:
                return b""
    if s.startswith("/static/"):
        rel = s.split("?", 1)[0].lstrip("/").replace("/", os.sep)
        fpath = os.path.join(BASE_DIR, rel)
        if os.path.isfile(fpath):
            try:
                with open(fpath, "rb") as f:
                    return f.read(6 * 1024 * 1024)
            except Exception:
                return b""
    return b""


def _dhash_eh_valido_para_clonagem(dhash_hex):
    s = str(dhash_hex or "").strip().lower()
    if len(s) != 16:
        return False
    try:
        ones = int(s, 16).bit_count()
        return 4 <= ones <= 60
    except Exception:
        return False


def _trim_borda_solida_pil(im):
    """Remove molduras/tarjas uniformes nos 4 cantos (screenshots/prints com borda) em Pillow puro."""
    try:
        from PIL import Image, ImageChops
        w, h = im.size
        if w < 40 or h < 40:
            return im
        rgb = im.convert("RGB")
        pts = [rgb.getpixel((0, 0)), rgb.getpixel((w - 1, 0)), rgb.getpixel((0, h - 1)), rgb.getpixel((w - 1, h - 1))]
        for ch in range(3):
            vals = [p[ch] for p in pts]
            if max(vals) - min(vals) > 28:
                return im
        bg = Image.new("RGB", rgb.size, pts[0])
        diff = ImageChops.difference(rgb, bg).convert("L").point(lambda p: 255 if p > 18 else 0)
        bbox = diff.getbbox()
        if bbox:
            bx0, by0, bx1, by1 = bbox
            bw, bh = bx1 - bx0, by1 - by0
            tem_quadro_4_lados = (bx0 >= 4 and by0 >= 4 and bx1 <= w - 4 and by1 <= h - 4)
            if bw >= w * 0.5 and bh >= h * 0.5 and tem_quadro_4_lados:
                return im.crop(bbox)
        return im
    except Exception:
        return im


def _calcular_dhash_miolo_pil(im):
    """Recorte central 20%-80% (focinho/tronco) após remover moldura sólida externa."""
    try:
        im_clean = _trim_borda_solida_pil(im)
        w, h = im_clean.size
        if w >= 25 and h >= 25:
            x0, y0 = int(w * 0.2), int(h * 0.2)
            x1, y1 = max(int(w * 0.8), x0 + 12), max(int(h * 0.8), y0 + 12)
            return _calcular_dhash_de_imagem_pil(im_clean.crop((x0, y0, x1, y1)))
        return _calcular_dhash_de_imagem_pil(im_clean)
    except Exception:
        return ""


def _resolver_hashes_foto(foto_val):
    raw = _ler_bytes_foto_local_ou_b64(foto_val)
    if not raw:
        return "", ""
    try:
        import io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(raw))
        return _calcular_dhash_de_imagem_pil(im), _calcular_dhash_miolo_pil(im)
    except Exception:
        return "", ""


def _resolver_dhash_foto(foto_val):
    dh, _ = _resolver_hashes_foto(foto_val)
    return dh


def _extrair_metadados_imagem_bytes(raw_bytes):
    """Lê EXIF/XMP e assinaturas C2PA ou de software IA nos bytes originais antes de qualquer conversão."""
    meta = {
        "tem_exif_camera": False,
        "camera_make": "",
        "camera_model": "",
        "data_original": "",
        "softwares_ia": [],
        "c2pa": False,
    }
    if not raw_bytes:
        return meta
    try:
        import io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(raw_bytes))
        exif = im.getexif() if hasattr(im, "getexif") else None
        if exif:
            make = str(exif.get(271) or "").strip()[:60]
            model = str(exif.get(272) or "").strip()[:60]
            sw = str(exif.get(305) or "").strip()[:80]
            dt_orig = str(exif.get(36867) or exif.get(306) or "").strip()[:40]
            meta["camera_make"] = make
            meta["camera_model"] = model
            meta["data_original"] = dt_orig
            if make or model or dt_orig:
                meta["tem_exif_camera"] = True
            if sw:
                sw_low = sw.lower()
                for t_ia in _TERMOS_IA_EDICAO_FOTO:
                    if t_ia in sw_low and t_ia not in meta["softwares_ia"]:
                        meta["softwares_ia"].append(t_ia)
    except Exception:
        pass
    try:
        chunk_low = raw_bytes[:262144].decode("latin-1", errors="ignore").lower()
        if "c2pa" in chunk_low or "jumb" in chunk_low or "trainedalgorithmicmedia" in chunk_low:
            meta["c2pa"] = True
        for t_ia in _TERMOS_IA_EDICAO_FOTO:
            if t_ia in chunk_low and t_ia not in meta["softwares_ia"]:
                meta["softwares_ia"].append(t_ia)
    except Exception:
        pass
    return meta


def _avaliar_risco_foto_avistamento(foto_val, origem_captura="", meta_cliente=None):
    """Combina metadados pré-compressão do celular + metadados no servidor para classificar risco sem custo."""
    mc = meta_cliente if isinstance(meta_cliente, dict) else {}
    motivos = []
    nivel = "normal"

    if not str(foto_val or "").strip():
        return "normal", {"motivos_risco": [], "sem_foto": True}

    softwares = []
    for item in (mc.get("softwares_ia") or []):
        s = str(item or "").strip().lower()[:40]
        if s and s not in softwares:
            softwares.append(s)

    srv_bytes = _ler_bytes_foto_local_ou_b64(foto_val)
    srv_meta = _extrair_metadados_imagem_bytes(srv_bytes)
    for s in (srv_meta.get("softwares_ia") or []):
        if s not in softwares:
            softwares.append(s)

    c2pa_det = bool(mc.get("c2pa") or srv_meta.get("c2pa"))
    tem_exif = bool(mc.get("tem_exif_camera") or srv_meta.get("tem_exif_camera"))
    camera_make = str(mc.get("camera_make") or srv_meta.get("camera_make") or "").strip()[:60]
    camera_model = str(mc.get("camera_model") or srv_meta.get("camera_model") or "").strip()[:60]
    data_orig = str(mc.get("data_original") or srv_meta.get("data_original") or "").strip()[:40]

    try:
        idade_seg = float(mc.get("idade_arquivo_seg") or 0)
    except (TypeError, ValueError):
        idade_seg = 0.0

    tela_meta = _analisar_foto_tela_ou_estatica_pil(srv_bytes)
    sinais_tela_cli = list(mc.get("tela_sinais") or [])
    sinais_tela_srv = list(tela_meta.get("sinais_tela") or [])
    sinais_tela = []
    for st_i in sinais_tela_cli + sinais_tela_srv:
        s_txt = str(st_i or "").strip()[:45]
        if s_txt and s_txt not in sinais_tela:
            sinais_tela.append(s_txt)

    if c2pa_det:
        motivos.append("assinatura_c2pa_ia_ou_editor")
        nivel = "alto"
    if softwares:
        motivos.append("software_edicao_ou_ia:" + ",".join(softwares[:3]))
        nivel = "alto"
    if origem_captura and origem_captura != "camera_ao_vivo":
        motivos.append("origem_fora_camera_ao_vivo")
        nivel = "alto"
    if len(sinais_tela) >= 2:
        motivos.append("suspeita_foto_de_tela_ou_imagem_estatica")
        nivel = "alto"
    elif len(sinais_tela) == 1:
        motivos.append("indicio_imagem_estatica:" + sinais_tela[0])
        if nivel == "normal":
            nivel = "atencao"
    if idade_seg > 1800:
        motivos.append("arquivo_antigo_acima_30min")
        if nivel == "normal":
            nivel = "atencao"
    if not tem_exif:
        motivos.append("sem_exif_original_camera")
        if nivel == "normal":
            nivel = "atencao"

    return nivel, {
        "origem_captura": origem_captura or "nao_informada",
        "tem_exif_camera": tem_exif,
        "camera_make": camera_make,
        "camera_model": camera_model,
        "data_original": data_orig,
        "c2pa": c2pa_det,
        "softwares_ia": softwares[:5],
        "sinais_tela": sinais_tela[:4],
        "tela_metricas": tela_meta.get("metricas") or {},
        "idade_arquivo_seg": int(idade_seg) if idade_seg > 0 else 0,
        "motivos_risco": motivos,
        "risco_nivel": nivel,
    }


def _analisar_foto_tela_ou_estatica_pil(raw_bytes):
    """
    Heuristicas rapidas R$ 0 em Pillow para sinalizar foto tirada de outra tela (celular/PC) ou impressao estatica:
    1) Moldura/borda abrupta uniforme em volta de area interna mais clara;
    2) Oscilacao periodica de subpixels RGB (efeito moire) no centro;
    3) Placas planas de brilho especular de vidro.
    """
    res = {"sinais_tela": [], "metricas": {}}
    if not raw_bytes:
        return res
    try:
        import io as _io
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(_io.BytesIO(raw_bytes))).convert("RGB")
        im_sm = im.resize((160, 160), Image.Resampling.BILINEAR)
        px = im_sm.load()

        # 1. Analise borda externa (10px) vs miolo central (80px)
        borda_vals, centro_vals = [], []
        glare_cnt = 0
        for y in range(160):
            for x in range(160):
                r, g, b = px[x, y]
                lum = (r * 0.299 + g * 0.587 + b * 0.114)
                if x < 10 or x >= 150 or y < 10 or y >= 150:
                    borda_vals.append(lum)
                elif 40 <= x < 120 and 40 <= y < 120:
                    centro_vals.append(lum)
                    if r > 246 and g > 246 and b > 246:
                        glare_cnt += 1

        borda_med = sum(borda_vals) / max(len(borda_vals), 1)
        centro_med = sum(centro_vals) / max(len(centro_vals), 1)
        borda_var = sum((v - borda_med) ** 2 for v in borda_vals) / max(len(borda_vals), 1)
        glare_ratio = glare_cnt / max(len(centro_vals), 1)

        if borda_var < 220 and (centro_med - borda_med) > 48:
            res["sinais_tela"].append("moldura_escura_retangular")

        # 2. Oscilacao RGB alternada horizontal/vertical (moire de grade LCD/OLED)
        inversoes_rgb = 0
        amostras_osc = 0
        for y in range(36, 124, 4):
            prev_diff = 0
            for x in range(36, 124):
                r1, g1, b1 = px[x - 1, y]
                r2, g2, b2 = px[x, y]
                diff = (r2 - g2) - (r1 - g1)
                if abs(diff) >= 8 and abs(prev_diff) >= 8 and ((diff > 0 > prev_diff) or (diff < 0 < prev_diff)):
                    inversoes_rgb += 1
                prev_diff = diff
                amostras_osc += 1
        taxa_moire = inversoes_rgb / max(amostras_osc, 1)
        if taxa_moire >= 0.24:
            res["sinais_tela"].append("grade_moire_subpixel")

        if 0.04 <= glare_ratio <= 0.35 and taxa_moire >= 0.14:
            res["sinais_tela"].append("reflexo_especular_tela")

        res["metricas"] = {
            "borda_var": round(borda_var, 1),
            "contraste_centro_borda": round(centro_med - borda_med, 1),
            "taxa_moire": round(taxa_moire, 3),
            "glare_ratio": round(glare_ratio, 3),
        }
    except Exception:
        pass
    return res


def _verificar_foto_copiada_anuncio(cur, pet_pai, foto_val, av_dhash):
    """Detecta cópia exata ou perceptual (dHash <= 6) de qualquer foto de anúncio do pet ou da base."""
    foto_s = str(foto_val or "").strip()
    if not foto_s:
        return False, ""

    pai_urls = [str(pet_pai["foto_url"] or "").strip()]
    try:
        raw_c = pet_pai["carrossel_fotos_json"] if "carrossel_fotos_json" in pet_pai.keys() else ""
        if raw_c:
            arr_c = json.loads(raw_c)
            if isinstance(arr_c, list):
                pai_urls.extend(str(x or "").strip() for x in arr_c if str(x or "").strip())
    except Exception:
        pass
    pai_urls = [u for u in pai_urls if u]

    if foto_s in pai_urls:
        return True, "Foto idêntica à publicada originalmente no anúncio do animal."

    hashes_pai = []
    pai_dh_db = str(pet_pai["foto_hash_dhash"] if "foto_hash_dhash" in pet_pai.keys() else "").strip()
    if pai_dh_db:
        hashes_pai.append(pai_dh_db)
    for pu in pai_urls[:4]:
        hp = _resolver_dhash_foto(pu)
        if hp and hp not in hashes_pai:
            hashes_pai.append(hp)
            if pu == pai_urls[0] and not pai_dh_db:
                try:
                    cur.execute("UPDATE alertas SET foto_hash_dhash = ? WHERE id = ?", (hp, int(pet_pai["id"])))
                except Exception:
                    pass

    if av_dhash:
        for hp in hashes_pai:
            if _distancia_hamming_dhash(av_dhash, hp) <= 6:
                return True, "Imagem copiada ou derivada da foto do anúncio original."

        # Também checa cópias de QUALQUER outro anúncio ativo cadastrado na plataforma (anti-reuso de fotos)
        outros = cur.execute(
            """
            SELECT id, foto_url, foto_hash_dhash
            FROM alertas
            WHERE ativo = 1 AND id != ?
              AND (COALESCE(foto_hash_dhash, '') != '' OR COALESCE(foto_url, '') = ?)
            ORDER BY id DESC LIMIT 250
            """,
            (int(pet_pai["id"]), foto_s),
        ).fetchall()
        for o in outros:
            if o["foto_url"] and str(o["foto_url"]).strip() == foto_s:
                return True, "Esta imagem já pertence a outro anúncio na plataforma."
            if o["foto_hash_dhash"] and _distancia_hamming_dhash(av_dhash, o["foto_hash_dhash"]) <= 4:
                return True, "Esta imagem já está em uso em outro anúncio da plataforma."

    return False, ""


def _eh_imagem_estoque_demo(url):
    u = str(url or "").strip().lower()
    if not u or u.startswith("data:image/gif"):
        return True
    return any(p in u for p in ("/static/darkplanner_pets/", "/static/pets_imprensa/", "/static/brand/", "/static/capas_oficiais/"))


def _limpar_texto_clonagem(txt):
    import unicodedata as _ucd
    s = _ucd.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode("ascii").lower()
    s = "".join(ch if ch.isalnum() else " " for ch in s)
    return " ".join(s.split())


def _registrar_log_clonagem(
    cur,
    tipo_evento,
    alerta_original_id=0,
    alerta_suspeito_id=0,
    autor_token="",
    autor_nome="",
    autor_email="",
    autor_ip="",
    distancia_dhash=64,
    distancia_miolo=64,
    motivo="",
    titulo_tentado="",
    especie="",
    cidade="",
    payload_resumo="",
):
    try:
        agora_log = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            INSERT INTO tentativas_clonagem_log (
                data_hora, tipo_evento, alerta_original_id, alerta_suspeito_id,
                autor_tentativa_token, autor_tentativa_nome, autor_tentativa_email, autor_tentativa_ip,
                distancia_dhash, distancia_miolo, motivo, titulo_tentado, especie, cidade, payload_resumo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                agora_log,
                str(tipo_evento or "")[:60],
                int(alerta_original_id or 0),
                int(alerta_suspeito_id or 0),
                str(autor_token or "")[:120],
                str(autor_nome or "")[:120],
                str(autor_email or "")[:160],
                str(autor_ip or "")[:80],
                int(distancia_dhash if distancia_dhash is not None else 64),
                int(distancia_miolo if distancia_miolo is not None else 64),
                str(motivo or "")[:300],
                str(titulo_tentado or "")[:180],
                str(especie or "")[:60],
                str(cidade or "")[:100],
                str(payload_resumo or "")[:600],
            ),
        )
    except Exception:
        pass


def _conta_usuario_nova_48h(cur, autor_token):
    if not autor_token:
        return False
    try:
        row_u = cur.execute("SELECT created_at FROM usuarios WHERE autor_token = ? LIMIT 1", (autor_token,)).fetchone()
        if not row_u or not row_u["created_at"]:
            return False
        dt_u = datetime.strptime(str(row_u["created_at"]).strip()[:19], "%Y-%m-%d %H:%M:%S")
        return (datetime.now() - dt_u).total_seconds() < 48 * 3600
    except Exception:
        return False


def _auditar_e_proteger_clonagem_anuncio(
    cur,
    conn,
    tipo,
    especie,
    raca,
    cidade,
    titulo,
    foto_url,
    dhash_full,
    dhash_miolo,
    autor_token,
    autor_nome="",
    autor_email="",
    ip_cli="",
    meta_risco_ia=False,
):
    """
    Bloqueia HTTP 409 APENAS se outra conta reutilizar a mesma foto/recorte central de anúncio ativo.
    Nunca bloqueia 2 animais reais da mesma raça na mesma cidade com fotos distintas (aciona Radar Silencioso).
    """
    if str(tipo or "").strip().lower() not in ("pet_perdido", "pet_encontrado", "pet_resgatado"):
        return {"bloqueado": False, "semelhantes": []}

    cid_norm = normalizar_cidade_busca(cidade or "Cascavel")
    esp_norm = _limpar_texto_clonagem(especie)
    tit_norm = _limpar_texto_clonagem(titulo)
    raca_norm = _limpar_texto_clonagem(raca)
    racas_genericas = {"", "srd", "vira lata", "viralata", "sem raca definida", "misto", "nao informado", "indefinida", "indefinido"}
    raca_especifica = (len(raca_norm) >= 4 and raca_norm not in racas_genericas)

    foto_s = str(foto_url or "").strip()
    foto_base = foto_s.split("?", 1)[0] if foto_s and not foto_s.startswith("data:") else foto_s
    foto_comp_valida = bool(
        foto_s
        and not _eh_imagem_estoque_demo(foto_s)
        and (not foto_s.startswith("data:") or len(foto_s) >= 120)
    )
    dh_full_ok = _dhash_eh_valido_para_clonagem(dhash_full)
    dh_miolo_ok = _dhash_eh_valido_para_clonagem(dhash_miolo)
    conta_nova = _conta_usuario_nova_48h(cur, autor_token)

    candidatos = cur.execute(
        """
        SELECT id, tipo, titulo, raca, especie, cidade, cidade_norm, autor_token, autor_nome,
               foto_url, foto_hash_dhash, COALESCE(foto_hash_miolo, '') AS foto_hash_miolo
        FROM alertas
        WHERE ativo = 1
          AND COALESCE(sigiloso, 0) = 0
          AND tipo IN ('pet_perdido', 'pet_encontrado', 'pet_resgatado')
          AND COALESCE(status_pet, 'desaparecido') NOT IN ('resolvido', 'encontrado', 'reencontrado', 'devolvido', 'rejeitado', 'excluido', 'adotado')
        ORDER BY id DESC LIMIT 400
        """
    ).fetchall()

    try:
        fam_toks = _obter_familia_tokens(cur, autor_token) if autor_token else set()
    except Exception:
        fam_toks = {autor_token} if autor_token else set()
    if autor_token:
        fam_toks.add(autor_token)

    semelhantes = []
    for cand in candidatos:
        cand_tok = str(cand["autor_token"] or "").strip()
        if cand_tok and cand_tok in fam_toks:
            continue

        cand_cid_norm = str(cand["cidade_norm"] or normalizar_cidade_busca(cand["cidade"] or "")).strip()
        cand_esp_norm = _limpar_texto_clonagem(cand["especie"] or "")
        mesma_cid_esp = (cand_cid_norm == cid_norm and cand_esp_norm == esp_norm and bool(esp_norm))

        c_foto = str(cand["foto_url"] or "").strip()
        c_foto_base = c_foto.split("?", 1)[0] if c_foto and not c_foto.startswith("data:") else c_foto
        url_identica = bool(foto_comp_valida and c_foto_base and c_foto_base == foto_base and not _eh_imagem_estoque_demo(c_foto))

        c_dh = str(cand["foto_hash_dhash"] or "").strip()
        c_miolo = str(cand["foto_hash_miolo"] or "").strip()
        if foto_comp_valida and not c_dh and not _eh_imagem_estoque_demo(c_foto):
            c_dh, c_miolo_res = _resolver_hashes_foto(c_foto)
            if c_dh or c_miolo_res:
                c_miolo = c_miolo or c_miolo_res
                try:
                    cur.execute(
                        "UPDATE alertas SET foto_hash_dhash = ?, foto_hash_miolo = ? WHERE id = ?",
                        (c_dh, c_miolo, int(cand["id"])),
                    )
                except Exception:
                    pass

        dist_full = _distancia_hamming_dhash(dhash_full, c_dh) if (dh_full_ok and _dhash_eh_valido_para_clonagem(c_dh)) else 64
        dist_miolo = _distancia_hamming_dhash(dhash_miolo, c_miolo) if (dh_miolo_ok and _dhash_eh_valido_para_clonagem(c_miolo)) else 64

        foto_clonada = (
            url_identica
            or dist_full <= 6
            or (dist_miolo <= 5 and (mesma_cid_esp or dist_full <= 14))
        )
        if foto_clonada:
            motivo_blk = (
                f"Escudo Anti-Clonagem: esta imagem corresponde à foto de um anúncio ativo (#{int(cand['id'])}). "
                "Para proteger tutores contra anúncios duplicados e falsos resgates, cada perfil deve usar fotos próprias."
            )
            _registrar_log_clonagem(
                cur,
                "bloqueio_foto",
                alerta_original_id=int(cand["id"]),
                autor_token=autor_token,
                autor_nome=autor_nome,
                autor_email=autor_email,
                autor_ip=ip_cli,
                distancia_dhash=dist_full,
                distancia_miolo=dist_miolo,
                motivo=motivo_blk,
                titulo_tentado=titulo,
                especie=especie,
                cidade=cidade,
                payload_resumo=json.dumps({"url_identica": url_identica, "cand_titulo": cand["titulo"]}, ensure_ascii=False),
            )
            try:
                conn.commit()
            except Exception:
                pass
            return {
                "bloqueado": True,
                "alerta_original_id": int(cand["id"]),
                "motivo": motivo_blk,
                "distancia_dhash": dist_full,
                "distancia_miolo": dist_miolo,
            }

        # Radar Silencioso de Homonimos / Raça na mesma cidade (NUNCA bloqueia publicação legítima!)
        if mesma_cid_esp and str(cand["tipo"] or "") == "pet_perdido":
            cand_tit_norm = _limpar_texto_clonagem(cand["titulo"] or "")
            cand_raca_norm = _limpar_texto_clonagem(cand["raca"] or "")
            mesmo_nome = (len(tit_norm) >= 3 and cand_tit_norm == tit_norm)
            mesma_raca_sinal = (raca_especifica and cand_raca_norm == raca_norm and (meta_risco_ia or conta_nova))
            if mesmo_nome or mesma_raca_sinal:
                semelhantes.append(
                    {
                        "alerta_original_id": int(cand["id"]),
                        "tutor_token": cand_tok,
                        "titulo_original": str(cand["titulo"] or ""),
                        "motivo": "Mesmo nome na cidade" if mesmo_nome else "Mesma raça específica com conta recente ou alerta visual",
                    }
                )

    return {"bloqueado": False, "semelhantes": semelhantes[:3]}


def _notificar_semelhantes_clonagem(cur, novo_alerta_id, titulo, especie, cidade, autor_token, autor_nome, autor_email, ip_cli, semelhantes):
    if not semelhantes:
        return
    agora_n = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for sem in semelhantes[:3]:
        orig_id = int(sem.get("alerta_original_id") or 0)
        tut_tok = str(sem.get("tutor_token") or "").strip()
        mot = str(sem.get("motivo") or "Publicação semelhante na cidade")
        _registrar_log_clonagem(
            cur,
            "alerta_semelhante_silencioso",
            alerta_original_id=orig_id,
            alerta_suspeito_id=int(novo_alerta_id or 0),
            autor_token=autor_token,
            autor_nome=autor_nome,
            autor_email=autor_email,
            autor_ip=ip_cli,
            motivo=mot,
            titulo_tentado=titulo,
            especie=especie,
            cidade=cidade,
        )
        if tut_tok:
            try:
                cur.execute(
                    """
                    INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                    VALUES (?, 'alerta_clone_semelhante', ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        tut_tok,
                        f"Radar Anti-Clonagem: anúncio semelhante em {cidade}",
                        f"Outra conta publicou '{titulo}' ({mot}). Caso seja tentativa de clonar o seu pet #{orig_id}, abra os 3 pontos do card e toque em 'Denunciar Anúncio Clonado / Falso Tutor'. Seu registro anterior já possui Prova de Anterioridade.",
                        f"clone_radar:{orig_id}:{int(novo_alerta_id or 0)}",
                        str(int(novo_alerta_id or orig_id)),
                        agora_n,
                    ),
                )
            except Exception:
                pass


class ClonagemBloqueadaError(Exception):
    def __init__(self, detalhes):
        super().__init__(detalhes.get("motivo") or "Clonagem detectada.")
        self.detalhes = detalhes


def _auditar_foto_risco_gemini(img_bytes, foto_pai_bytes=b""):
    """
    Arquitetura futura sob demanda (só executada quando foto estiver marcada como risco
    e ENABLE_GEMINI_FOTO_AUDIT=1 + GEMINI_API_KEY estiver configurada no Render).
    """
    ativo_fut = os.environ.get("ENABLE_GEMINI_FOTO_AUDIT", "0").strip() == "1"
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not ativo_fut or not api_key or not img_bytes:
        return None
    import base64 as _b64

    try:
        parts = [
            {
                "text": (
                    "Você é auditor antifraude de proteção animal. Analise se a primeira imagem apresenta sinais de "
                    "imagem gerada ou manipulada por IA, foto tirada da tela de outro celular/monitor ou divergência visual "
                    "grave em relação à segunda imagem (quando enviada). Responda SOMENTE um JSON válido: "
                    '{"suspeita_ia": true|false, "foto_de_tela": true|false, "mesmo_animal_provavel": true|false|null, '
                    '"risco_nivel": "baixo|atencao|alto", "alerta_tutor": "frase curta preventiva em portugues"}.'
                )
            },
            {"inline_data": {"mime_type": "image/jpeg", "data": _b64.b64encode(img_bytes).decode("ascii")}},
        ]
        if foto_pai_bytes:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": _b64.b64encode(foto_pai_bytes).decode("ascii")}})
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 240},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        resp = requests.post(url, json=payload, timeout=8)
        if resp.status_code != 200:
            return None
        cand_txt = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
        m = re.search(r"\{.*\}", cand_txt, re.S)
        if not m:
            return None
        parsed = json.loads(m.group(0))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


@app.route("/api/upload", methods=["POST"])
def upload_foto():
    # Blindagem Anti-Bot / Anti-Flood em uploads
    ip_cli = _obter_ip_cliente()
    ok_min, _ = _verificar_rate_limit_geral("upload_min", ip_cli, 60, 8, registrar=False)
    ok_hr, _ = _verificar_rate_limit_geral("upload_hr", ip_cli, 3600, 30, registrar=False)
    if not ok_min or not ok_hr:
        return jsonify({"error": "Muitas fotos enviadas em sequência. Aguarde alguns minutos e tente novamente."}), 429

    # Trava de teto de disco + faxina de arquivos órfãos (>24h sem vínculo)
    _limpar_uploads_orfaos_se_necessario()
    try:
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        uso_disco = shutil.disk_usage(app.config["UPLOAD_FOLDER"])
        pct_uso = (uso_disco.used / max(uso_disco.total, 1)) * 100.0
        disco_pequeno_cheio = (uso_disco.total <= 5 * 1024 * 1024 * 1024 and pct_uso >= 92.0)
        if disco_pequeno_cheio or uso_disco.free < 50 * 1024 * 1024:
            return jsonify({"error": "Armazenamento temporariamente no limite. Tente novamente em instantes."}), 507
    except Exception:
        pass

    _verificar_rate_limit_geral("upload_min", ip_cli, 60, 8, registrar=True)
    _verificar_rate_limit_geral("upload_hr", ip_cli, 3600, 30, registrar=True)

    # Suporta qualquer chave: 'foto', 'file', 'imagem', 'banner', 'logo' ou o primeiro arquivo presente
    file = None
    for k in ["foto", "file", "imagem", "banner", "logo"]:
        if k in request.files:
            file = request.files[k]
            break
    if not file and request.files:
        file = next(iter(request.files.values()), None)

    if not file:
        return jsonify({"error": "Nenhum arquivo enviado"}), 400
    if file.filename == "":
        return jsonify({"error": "Arquivo vazio"}), 400
    if file and allowed_file(file.filename):
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        nome_limpo = secure_filename(file.filename) or "foto.jpg"
        base_sem_ext = os.path.splitext(nome_limpo)[0]
        ext_orig = os.path.splitext(nome_limpo)[1].lower()

        # DIRETRIZ RIGO FASE 2: Backend salva prioritariamente em WebP leve (<80 KB)
        ext_final = ".webp" if ext_orig in [".png", ".jpg", ".jpeg", ".webp"] else ext_orig
        filename = f"upload_{int(time.time())}_{base_sem_ext}{ext_final}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

        dhash_upload = ""
        meta_upload = {}
        file.stream.seek(0)
        raw_upload_bytes = file.stream.read(6 * 1024 * 1024 + 1)
        meta_upload = _extrair_metadados_imagem_bytes(raw_upload_bytes)
        tela_upload = _analisar_foto_tela_ou_estatica_pil(raw_upload_bytes)
        if tela_upload.get("sinais_tela"):
            meta_upload["tela_sinais"] = tela_upload["sinais_tela"]
            meta_upload["tela_metricas"] = tela_upload.get("metricas") or {}
        try:
            import io as _io
            from PIL import Image
            im = Image.open(_io.BytesIO(raw_upload_bytes))
            w, h = im.size
            max_dim = 1080
            if max(w, h) > max_dim:
                scale = max_dim / max(w, h)
                im = im.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
            dhash_upload = _calcular_dhash_de_imagem_pil(im)
            dhash_miolo_upload = _calcular_dhash_miolo_pil(im)
            if ext_final == ".webp":
                im.save(filepath, "WEBP", quality=78, method=4)
            elif ext_orig in [".jpg", ".jpeg"]:
                im = im.convert("RGB")
                im.save(filepath, "JPEG", quality=78, optimize=True)
            else:
                im.save(filepath, optimize=True)
        except Exception as e_pil:
            print(f"[UPLOAD] Salva direta por fallback Pillow: {e_pil}")
            file.stream.seek(0)
            file.save(filepath)
            dhash_miolo_upload = dhash_miolo_upload if "dhash_miolo_upload" in locals() else ""

        return jsonify({
            "ok": True,
            "url": f"/static/uploads/{filename}",
            "dhash": dhash_upload,
            "dhash_miolo": dhash_miolo_upload,
            "meta_server": meta_upload,
        }), 201
    return jsonify({"error": "Formato de arquivo não suportado (use PNG, JPG, JPEG ou WEBP)"}), 400


_CLIMA_CACHE = {}
_CIDADE_GEO_CACHE = {}

UF_MAP = {
    "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA",
    "Ceará": "CE", "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO",
    "Maranhão": "MA", "Mato Grosso": "MT", "Mato Grosso do Sul": "MS", "Minas Gerais": "MG",
    "Pará": "PA", "Paraíba": "PB", "Paraná": "PR", "Pernambuco": "PE", "Piauí": "PI",
    "Rio de Janeiro": "RJ", "Rio Grande do Norte": "RN", "Rio Grande do Sul": "RS",
    "Rondônia": "RO", "Roraima": "RR", "Santa Catarina": "SC", "São Paulo": "SP",
    "Sergipe": "SE", "Tocantins": "TO"
}

CIDADES_COORD_FALLBACK = {
    "cascavel": (-24.9555, -53.4550, "Cascavel", "PR", "Paraná"),
    "salvador": (-12.9777, -38.5016, "Salvador", "BA", "Bahia"),
    "curitiba": (-25.4284, -49.2733, "Curitiba", "PR", "Paraná"),
    "sao paulo": (-23.5505, -46.6333, "São Paulo", "SP", "São Paulo"),
    "são paulo": (-23.5505, -46.6333, "São Paulo", "SP", "São Paulo"),
    "rio de janeiro": (-22.9068, -43.1729, "Rio de Janeiro", "RJ", "Rio de Janeiro"),
    "belo horizonte": (-19.9167, -43.9345, "Belo Horizonte", "MG", "Minas Gerais"),
    "brasilia": (-15.7975, -47.8919, "Brasília", "DF", "Distrito Federal"),
    "brasília": (-15.7975, -47.8919, "Brasília", "DF", "Distrito Federal"),
    "porto alegre": (-30.0346, -51.2177, "Porto Alegre", "RS", "Rio Grande do Sul"),
    "florianopolis": (-27.5954, -48.5480, "Florianópolis", "SC", "Santa Catarina"),
    "florianópolis": (-27.5954, -48.5480, "Florianópolis", "SC", "Santa Catarina"),
    "fortaleza": (-3.7172, -38.5433, "Fortaleza", "CE", "Ceará"),
    "recife": (-8.0476, -34.8770, "Recife", "PE", "Pernambuco"),
    "goiania": (-16.6869, -49.2648, "Goiânia", "GO", "Goiás"),
    "goiânia": (-16.6869, -49.2648, "Goiânia", "GO", "Goiás"),
    "manaus": (-3.1190, -60.0217, "Manaus", "AM", "Amazonas"),
    "belem": (-1.4558, -48.5039, "Belém", "PA", "Pará"),
    "belém": (-1.4558, -48.5039, "Belém", "PA", "Pará"),
    "foz do iguacu": (-25.5469, -54.5882, "Foz do Iguaçu", "PR", "Paraná"),
    "foz do iguaçu": (-25.5469, -54.5882, "Foz do Iguaçu", "PR", "Paraná"),
    "toledo": (-24.7244, -53.7419, "Toledo", "PR", "Paraná"),
    "maringa": (-23.4205, -51.9331, "Maringá", "PR", "Paraná"),
    "maringá": (-23.4205, -51.9331, "Maringá", "PR", "Paraná"),
    "londrina": (-23.3045, -51.1696, "Londrina", "PR", "Paraná"),
    "campo grande": (-20.4697, -54.6201, "Campo Grande", "MS", "Mato Grosso do Sul"),
    "cuiaba": (-15.6010, -56.0974, "Cuiabá", "MT", "Mato Grosso"),
    "cuiabá": (-15.6010, -56.0974, "Cuiabá", "MT", "Mato Grosso"),
    "vitoria": (-20.3155, -40.3128, "Vitória", "ES", "Espírito Santo"),
    "vitória": (-20.3155, -40.3128, "Vitória", "ES", "Espírito Santo"),
    "natal": (-5.7945, -35.2110, "Natal", "RN", "Rio Grande do Norte"),
    "joao pessoa": (-7.1150, -34.8631, "João Pessoa", "PB", "Paraíba"),
    "joão pessoa": (-7.1150, -34.8631, "João Pessoa", "PB", "Paraíba"),
    "maceio": (-9.6658, -35.7350, "Maceió", "AL", "Alagoas"),
    "maceió": (-9.6658, -35.7350, "Maceió", "AL", "Alagoas"),
    "aracaju": (-10.9472, -37.0731, "Aracaju", "SE", "Sergipe"),
    "teresina": (-5.0892, -42.8016, "Teresina", "PI", "Piauí"),
    "sao luis": (-2.5307, -44.3068, "São Luís", "MA", "Maranhão"),
    "são luís": (-2.5307, -44.3068, "São Luís", "MA", "Maranhão"),
    "palmas": (-10.1844, -48.3336, "Palmas", "TO", "Tocantins"),
    "porto velho": (-8.7619, -63.9039, "Porto Velho", "RO", "Rondônia"),
    "rio branco": (-9.9754, -67.8249, "Rio Branco", "AC", "Acre"),
    "macapa": (0.0356, -51.0705, "Macapá", "AP", "Amapá"),
    "macapá": (0.0356, -51.0705, "Macapá", "AP", "Amapá"),
    "boa vista": (2.8235, -60.6758, "Boa Vista", "RR", "Roraima")
}


def _resolver_cidade_por_coord(lat, lng, chave):
    """Geocodificação reversa inteligente (Nominatim + fallback regional por coordenadas) com cache."""
    if chave in _CIDADE_GEO_CACHE:
        return _CIDADE_GEO_CACHE[chave]

    res = {"cidade": "Cascavel", "uf": "PR", "estado": "Paraná"}
    try:
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        url = (f"https://nominatim.openstreetmap.org/reverse?format=json&zoom=10"
               f"&accept-language=pt-BR&lat={lat:.4f}&lon={lng:.4f}")
        req = urllib.request.Request(url, headers={"User-Agent": "AlertaPetBrasil/3.14 (contato@alertapetbrasil.com.br)"})
        with urllib.request.urlopen(req, context=ctx, timeout=4) as resp:
            j = json.loads(resp.read().decode("utf-8"))
        ad = j.get("address", {}) or {}
        nome = ad.get("city") or ad.get("town") or ad.get("municipality") or ad.get("village")
        estado = ad.get("state") or ""
        iso_uf = ad.get("ISO3166-2-lvl4", "")
        uf = iso_uf.replace("BR-", "") if "BR-" in iso_uf else UF_MAP.get(estado, "")
        if nome:
            res = {"cidade": nome, "uf": uf, "estado": estado}
            _CIDADE_GEO_CACHE[chave] = res
            return res
    except Exception as e:
        print(f"[CLIMA] Nominatim indisponível: {e}")

    # Fallback por distância euclidiana com capitais/principais cidades brasileiras
    melhor_dist = 999999
    melhor_cid = None
    for k, v in CIDADES_COORD_FALLBACK.items():
        c_lat, c_lng, c_nome, c_uf, c_est = v
        dist = ((lat - c_lat) ** 2 + (lng - c_lng) ** 2) ** 0.5
        if dist < melhor_dist:
            melhor_dist = dist
            melhor_cid = {"cidade": c_nome, "uf": c_uf, "estado": c_est}

    if melhor_cid and melhor_dist < 1.5:  # ~150km de raio
        res = melhor_cid

    _CIDADE_GEO_CACHE[chave] = res
    return res


def _resolver_coord_por_cidade(cidade_str, uf_str=""):
    """Localiza coordenadas reais a partir do nome da cidade e UF (5.570+ municipios via Open-Meteo + Nominatim fallback)."""
    if not cidade_str:
        return -24.9555, -53.4550, "Cascavel", "PR", "Paraná"
    
    # Preserva cidades com hifen no proprio nome (ex: Xique-Xique, Ji-Parana), removendo apenas ' - UF'
    cid_limpa = re.split(r"\s+-\s+", cidade_str.strip())[0].split("(")[0].strip()
    cid_key = cid_limpa.lower()
    uf_norm_param = (uf_str or "").strip().upper()
    if cid_key in CIDADES_COORD_FALLBACK:
        fb = CIDADES_COORD_FALLBACK[cid_key]
        if not uf_norm_param or (fb[3] or "").upper() == uf_norm_param:
            return fb

    import ssl
    import urllib.parse
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    # 1. Geocodificacao principal via Open-Meteo (ate 8 candidatos para respeitar UF exata)
    try:
        q_enc = urllib.parse.quote(cid_limpa)
        url = f"https://geocoding-api.open-meteo.com/v1/search?name={q_enc}&country=BR&count=8&language=pt&format=json"
        req = urllib.request.Request(url, headers={"User-Agent": "AlertaPetBrasil/3.14"})
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            j = json.loads(resp.read().decode("utf-8"))
        results = j.get("results", [])
        if results:
            r_sel = None
            if uf_norm_param:
                for cand in results:
                    est_c = cand.get("admin1", "")
                    uf_c = (UF_MAP.get(est_c, "") or "").upper()
                    if uf_c == uf_norm_param:
                        r_sel = cand
                        break
            else:
                r_sel = results[0]
            if r_sel:
                lat = float(r_sel.get("latitude", -24.9555))
                lng = float(r_sel.get("longitude", -53.4550))
                nome = r_sel.get("name", cid_limpa)
                estado = r_sel.get("admin1", "")
                uf = UF_MAP.get(estado, "") or uf_norm_param
                return lat, lng, nome, uf, estado
    except Exception as e_geo:
        print(f"[CLIMA] Geocoding Open-Meteo falhou para {cid_limpa}/{uf_norm_param}: {e_geo}")

    # 2. Fallback oficial Nominatim (para cidades compostas/raras nao indexadas pelo filtro rapido do Open-Meteo)
    try:
        q_nom = urllib.parse.quote(f"{cid_limpa}, {uf_norm_param}, Brasil" if uf_norm_param else f"{cid_limpa}, Brasil")
        url_nom = f"https://nominatim.openstreetmap.org/search?q={q_nom}&countrycodes=br&format=json&addressdetails=1&limit=3"
        req_nom = urllib.request.Request(url_nom, headers={"User-Agent": "AlertaPetBrasil/3.14 (contato@alertapetbrasil.com.br)"})
        with urllib.request.urlopen(req_nom, context=ctx, timeout=5) as resp_n:
            res_n = json.loads(resp_n.read().decode("utf-8"))
        if res_n:
            n0 = res_n[0]
            addr = n0.get("address") or {}
            estado_n = addr.get("state") or ""
            uf_n = UF_MAP.get(estado_n, "") or uf_norm_param
            return float(n0["lat"]), float(n0["lon"]), cid_limpa, uf_n, estado_n
    except Exception as e_nom:
        print(f"[CLIMA] Geocoding Nominatim falhou para {cid_limpa}/{uf_norm_param}: {e_nom}")

    return -24.9555, -53.4550, cid_limpa, uf_norm_param, ""

WMO_DESC_DAY = {
    0: ("Céu limpo", "☀️"),
    1: ("Predomínio de sol", "🌤️"),
    2: ("Parcialmente nublado", "⛅"),
    3: ("Nublado", "☁️"),
    45: ("Nevoeiro", "🌫️"),
    48: ("Nevoeiro com geada", "🌫️"),
    51: ("Garoa leve", "🌦️"),
    53: ("Garoa moderada", "🌦️"),
    55: ("Garoa forte", "🌧️"),
    61: ("Chuva leve", "🌦️"),
    63: ("Chuva moderada", "🌧️"),
    65: ("Chuva forte", "🌧️"),
    80: ("Pancadas de chuva", "🌦️"),
    81: ("Pancadas moderadas", "🌧️"),
    82: ("Chuva torrencial", "⛈️"),
    95: ("Tempestade", "⛈️"),
    96: ("Tempestade com granizo", "⛈️"),
    99: ("Tempestade severa", "⛈️"),
}

WMO_DESC_NIGHT = {
    0: ("Céu estrelado", "🌙"),
    1: ("Noite de céu limpo", "🌙"),
    2: ("Noite com poucas nuvens", "🌙"),
    3: ("Noite nublada", "☁️"),
    45: ("Nevoeiro noturno", "🌫️"),
    48: ("Nevoeiro noturno", "🌫️"),
    51: ("Garoa leve", "🌧️"),
    53: ("Garoa moderada", "🌧️"),
    55: ("Garoa forte", "🌧️"),
    61: ("Chuva leve", "🌧️"),
    63: ("Chuva moderada", "🌧️"),
    65: ("Chuva forte", "🌧️"),
    80: ("Pancadas de chuva", "🌧️"),
    81: ("Pancadas de chuva", "🌧️"),
    82: ("Chuva torrencial", "⛈️"),
    95: ("Tempestade noturna", "⛈️"),
    96: ("Tempestade com granizo", "⛈️"),
    99: ("Tempestade severa", "⛈️"),
}

WMO_DESC = WMO_DESC_DAY


def limitar_palavras_frase(texto, max_palavras=12):
    """Garante que qualquer frase da pílula não ultrapasse o teto de palavras estipulado (Diretriz Rigo)."""
    if not texto:
        return ""
    palavras = str(texto).strip().split()
    if len(palavras) <= max_palavras:
        return " ".join(palavras)
    return " ".join(palavras[:max_palavras]) + "..."


def normalizar_especie_pet(especie_raw, titulo="", descricao=""):
    """
    Padronização rígida de espécie animal (Diretriz Suprema Rigo):
    A autoridade absoluta da espécie é o que o usuário selecionou no cadastro.
    Se o usuário escolheu gato, soa gato. Se escolheu cachorro, soa cachorro.
    Se escolheu peixe, é peixe (exclusivo para doação/adoção, sem áudio).
    """
    import re
    esp = (especie_raw or "").lower().strip()
    if any(k in esp for k in ["gato", "gata", "felin"]):
        return "gato"
    if re.search(r"\b(ave|aves|p[aá]ssaro|p[aá]ssaros|calopsita|periquito|papagaio|can[aá]rio|arara)\b", esp):
        return "ave"
    if "peixe" in esp:
        return "peixe"
    if "coelho" in esp:
        return "coelho"
    if any(k in esp for k in ["cao", "cão", "cachorr", "cadel", "canin"]):
        return "cao"

    # Se o usuário digitou explicitamente outra espécie (ex.: Cabra, Cavalo, Jabuti, Hamster),
    # PRESERVAR a espécie informada sem sobrescrever para "cao"!
    if esp and esp not in ("outro", "outros", "animal", "pet", "indefinido"):
        raw_limpo = (especie_raw or "").strip()[:40]
        return raw_limpo[:1].upper() + raw_limpo[1:]

    # Fallback de segurança apenas se o campo vier totalmente vazio (registros legados)
    texto = (str(titulo) + " " + str(descricao)).lower()
    if re.search(r"\b(gato|gata|siam[eê]s|frajola|persa|felino)\b", texto):
        return "gato"
    if re.search(r"\b(ave|aves|p[aá]ssaro|p[aá]ssaros|calopsita|can[aá]rio|papagaio|periquito|arara)\b", texto):
        return "ave"
    if "peixe" in texto:
        return "peixe"
    if "coelho" in texto:
        return "coelho"
    return "cao"


_INMET_AVISOS_CACHE = {"ts": 0.0, "itens": []}
_CLIMA_ESTADO_CACHE = {}

_CIDADES_PAINEL_UF = {
    "PR": [
        ("Curitiba", -25.4284, -49.2733),
        ("Ponta Grossa", -25.0916, -50.1668),
        ("Palmas", -26.4839, -51.9889),
        ("Foz do Iguaçu", -25.5469, -54.5882),
        ("Londrina", -23.3045, -51.1696),
        ("Maringá", -23.4205, -51.9331),
        ("Cascavel", -24.9555, -53.4550),
    ],
    "SC": [
        ("Florianópolis", -27.5954, -48.5480),
        ("Joinville", -26.3045, -48.8487),
        ("Blumenau", -26.9194, -49.0661),
        ("Chapecó", -27.1004, -52.6152),
        ("Criciúma", -28.6775, -49.3697),
        ("Lages", -27.8161, -50.3261),
    ],
    "RS": [
        ("Porto Alegre", -30.0346, -51.2177),
        ("Caxias do Sul", -29.1678, -51.1794),
        ("Pelotas", -31.7654, -52.3376),
        ("Santa Maria", -29.6842, -53.8069),
        ("Passo Fundo", -28.2628, -52.4067),
        ("Uruguaiana", -29.7547, -57.0883),
    ],
    "SP": [
        ("São Paulo", -23.5505, -46.6333),
        ("Campinas", -22.9099, -47.0626),
        ("Ribeirão Preto", -21.1704, -47.8103),
        ("São José do Rio Preto", -20.8197, -49.3794),
        ("Santos", -23.9608, -46.3336),
        ("Presidente Prudente", -22.1256, -51.3889),
    ],
    "RJ": [
        ("Rio de Janeiro", -22.9068, -43.1729),
        ("Niterói", -22.8832, -43.1034),
        ("Campos dos Goytacazes", -21.7545, -41.3244),
        ("Petrópolis", -22.5050, -43.1786),
        ("Volta Redonda", -22.5202, -44.0996),
    ],
    "MG": [
        ("Belo Horizonte", -19.9167, -43.9345),
        ("Uberlândia", -18.9186, -48.2772),
        ("Juiz de Fora", -21.7642, -43.3503),
        ("Montes Claros", -16.7282, -43.8617),
        ("Poços de Caldas", -21.7879, -46.5614),
    ],
    "BA": [
        ("Salvador", -12.9777, -38.5016),
        ("Feira de Santana", -12.2664, -38.9663),
        ("Vitória da Conquista", -14.8615, -40.8442),
        ("Ilhéus", -14.7886, -39.0494),
        ("Barreiras", -12.1483, -44.9964),
    ],
}


def _buscar_clima_cidades_estado(uf="PR"):
    """Consulta em lote (Open-Meteo, cache 10 min) a temperatura atual nas principais cidades do Estado."""
    uf_up = (uf or "PR").strip().upper()[:2]
    lista_cfg = _CIDADES_PAINEL_UF.get(uf_up) or _CIDADES_PAINEL_UF["PR"]
    agora = time.time()
    cached = _CLIMA_ESTADO_CACHE.get(uf_up)
    if cached and (agora - cached.get("ts", 0.0) <= 600):
        return cached.get("itens") or []
    try:
        import ssl
        lats = ",".join(f"{it[1]:.4f}" for it in lista_cfg)
        lngs = ",".join(f"{it[2]:.4f}" for it in lista_cfg)
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lats}&longitude={lngs}"
            "&current=temperature_2m,weather_code,is_day,precipitation&timezone=auto"
        )
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={"User-Agent": "AlertaPetBrasil/3.14", "Accept": "application/json"})
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        arr = raw if isinstance(raw, list) else [raw]
        saida = []
        for idx, cfg in enumerate(lista_cfg):
            nome_c = cfg[0]
            bloco = arr[idx] if idx < len(arr) and isinstance(arr[idx], dict) else {}
            cur_c = bloco.get("current") or {}
            t_val = cur_c.get("temperature_2m")
            if t_val is None:
                continue
            wc = int(cur_c.get("weather_code", 0) or 0)
            precip_c = float(cur_c.get("precipitation", 0.0) or 0.0)
            if wc in (51, 53) and precip_c <= 0.15:
                wc = 2
            is_d = int(cur_c.get("is_day", 1) if cur_c.get("is_day") is not None else 1)
            cond_txt, cond_ico = (WMO_DESC_DAY if is_d == 1 else WMO_DESC_NIGHT).get(wc, ("Tempo estável", "🌤️"))
            saida.append({
                "cidade": nome_c,
                "uf": uf_up,
                "temp": round(float(t_val)),
                "condicao": cond_txt,
                "icone": cond_ico,
            })
        if saida:
            _CLIMA_ESTADO_CACHE[uf_up] = {"ts": agora, "itens": saida}
        return saida
    except Exception as e_est:
        print(f"[CLIMA][ESTADO] Falha ao consultar cidades de {uf_up}: {e_est}")
        return (cached or {}).get("itens") or []


def _norm_txt_clima(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or "").strip().lower())
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def buscar_avisos_inmet_ativos(cidade="Cascavel", uf="PR"):
    """
    Consulta a API OFICIAL pública de Avisos Meteorológicos Ativos do INMET (Brasil inteiro),
    com cache de 5 minutos (300s), filtrando ESTRITAMENTE pelo Município + UF do usuário.
    Evita falsos positivos de alertas estaduais distantes e evita colisões de homônimos
    (ex.: Cascavel - PR vs Cascavel - CE, ou substrings como 'Rio Branco' vs 'Rio Branco do Sul').
    Severidades oficiais INMET:
      - 'Grande Perigo'    -> Alerta Vermelho (critico)
      - 'Perigo'           -> Alerta Laranja (alerta)
      - 'Perigo Potencial' -> Alerta Amarelo (atencao)
    """
    import re
    agora = time.time()
    itens_inmet = _INMET_AVISOS_CACHE.get("itens") or []
    if (agora - _INMET_AVISOS_CACHE.get("ts", 0.0)) > 300 or not itens_inmet:
        try:
            import ssl
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(
                "https://apiprevmet3.inmet.gov.br/avisos/ativos",
                headers={"User-Agent": "AlertaPetBrasil/3.14", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=8) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            itens_inmet = raw.get("hoje") or []
            _INMET_AVISOS_CACHE["itens"] = itens_inmet
            _INMET_AVISOS_CACHE["ts"] = agora
        except Exception as e_inm:
            print(f"[CLIMA][INMET] Falha ao consultar avisos ativos: {e_inm}")
            itens_inmet = _INMET_AVISOS_CACHE.get("itens") or []

    cid_norm = _norm_txt_clima(cidade)
    uf_norm = _norm_txt_clima(uf)
    encontrados = []
    mapa_uf_estado = {
        "ac": "acre", "al": "alagoas", "ap": "amapa", "am": "amazonas", "ba": "bahia",
        "ce": "ceara", "df": "distrito federal", "es": "espirito santo", "go": "goias",
        "ma": "maranhao", "mt": "mato grosso", "ms": "mato grosso do sul", "mg": "minas gerais",
        "pa": "para", "pb": "paraiba", "pr": "parana", "pe": "pernambuco", "pi": "piaui",
        "rj": "rio de janeiro", "rn": "rio grande do norte", "rs": "rio grande do sul",
        "ro": "rondonia", "rr": "roraima", "sc": "santa catarina", "sp": "sao paulo",
        "se": "sergipe", "to": "tocantins",
    }
    mapa_uf_nome_oficial = {
        "ac": "Acre", "al": "Alagoas", "ap": "Amapá", "am": "Amazonas", "ba": "Bahia",
        "ce": "Ceará", "df": "Distrito Federal", "es": "Espírito Santo", "go": "Goiás",
        "ma": "Maranhão", "mt": "Mato Grosso", "ms": "Mato Grosso do Sul", "mg": "Minas Gerais",
        "pa": "Pará", "pb": "Paraíba", "pr": "Paraná", "pe": "Pernambuco", "pi": "Piauí",
        "rj": "Rio de Janeiro", "rn": "Rio Grande do Norte", "rs": "Rio Grande do Sul",
        "ro": "Rondônia", "rr": "Roraima", "sc": "Santa Catarina", "sp": "São Paulo",
        "se": "Sergipe", "to": "Tocantins",
    }
    mapa_estado_uf = {v: k for k, v in mapa_uf_estado.items()}
    if uf_norm and len(uf_norm) > 2:
        uf_norm = mapa_estado_uf.get(uf_norm, uf_norm)
    estado_norm = mapa_uf_estado.get(uf_norm, "")
    estado_nome_oficial = mapa_uf_nome_oficial.get(uf_norm, "")

    def _inmet_casa_municipio(municipios_str):
        if not cid_norm or not municipios_str:
            return False
        for token in str(municipios_str).split(","):
            item = re.sub(r"\s*\(\d+\)\s*$", "", token.strip())
            if not item:
                continue
            item_norm = _norm_txt_clima(item)
            if " - " in item_norm:
                mun_cid, mun_uf = item_norm.rsplit(" - ", 1)
                mun_cid = mun_cid.strip()
                mun_uf = mun_uf.strip()
            else:
                mun_cid, mun_uf = item_norm.strip(), ""
            if mun_cid == cid_norm:
                if not uf_norm or not mun_uf or mun_uf == uf_norm:
                    return True
        return False

    cid_label = str(cidade or "Cascavel").strip() or "Cascavel"
    uf_label = str(uf or "").strip().upper()
    if len(uf_label) > 2 and uf_norm in mapa_uf_estado:
        uf_label = uf_norm.upper()
    regiao_cid = f"{cid_label} - {uf_label}" if (uf_label and len(uf_label) == 2 and uf_label.lower() not in cid_label.lower()) else cid_label

    for av in itens_inmet:
        # Filtro rigoroso MUNICIPAL: só considera o aviso se o município exato (+ UF) constar na lista do INMET
        if not _inmet_casa_municipio(av.get("municipios") or ""):
            continue

        sev_raw = _norm_txt_clima(av.get("severidade") or "")
        if "grande perigo" in sev_raw:
            sev = "critico"
        elif "potencial" in sev_raw:
            sev = "atencao"
        elif "perigo" in sev_raw:
            sev = "alerta"
        else:
            sev = "atencao"

        desc_evento = (av.get("descricao") or "Alerta Meteorológico").strip()
        riscos = av.get("riscos") or []
        riscos_txt = " ".join(riscos[:2]) if isinstance(riscos, list) else str(riscos)

        ests_raw = [e.strip() for e in str(av.get("estados") or "").split(",") if e.strip()]
        est_local = next((e for e in ests_raw if estado_norm and estado_norm in _norm_txt_clima(e)), None)
        est_ref = estado_nome_oficial or est_local or (ests_raw[0] if ests_raw else "Estado")

        encontrados.append({
            "id": f"inmet_{av.get('id', 0)}",
            "titulo": desc_evento,
            "descricao": f"{av.get('severidade') or ''} — {desc_evento}. {riscos_txt}".strip(),
            "severidade": sev,
            "fonte_nome": "INMET",
            "regiao_aviso": regiao_cid,
            "estado_nome": est_ref,
            "municipios_resumo": cid_label,
            "afeta_cidade": True,
            "eh_regional": False,
            "escopo": "municipal",
            "estados": ", ".join(ests_raw) if ests_raw else est_ref,
            "inicio": av.get("inicio") or "",
            "fim": av.get("fim") or "",
            "created_at": av.get("inicio") or "",
        })

    ordem_sev = {"critico": 1, "alerta": 2, "atencao": 3}
    encontrados.sort(key=lambda x: ordem_sev.get(x["severidade"], 4))
    return encontrados


def robo_analisar_alertas_climaticos(clima_info, alertas_db, cidade="Cascavel", estado="", uf=""):
    """
    Analisa APENAS alertas climáticos oficiais em nível MUNICIPAL (INMET / Defesa Civil / Banco local da cidade).
    Diretriz Rigo:
      - O card e a pílula Vermelho/Laranja/Amarelo representam EXCLUSIVAMENTE o alerta ativo na CIDADE do usuário (ex.: Cascavel - PR),
        nunca exibindo alarme de outro município do estado na tela inicial.
      - Se não houver alerta ativo do INMET atingindo a cidade, retorna vazio (nível 'normal') e prevalece a previsão municipal normal.
    """
    frases_alertas = []
    chaves_vistas = set()

    def _add_alerta(tipo, nivel, cor, texto, prioridade):
        chave = f"{nivel}:{texto[:32].lower()}"
        if chave in chaves_vistas:
            return
        chaves_vistas.add(chave)
        frases_alertas.append({
            "tipo": tipo,
            "nivel": nivel,
            "cor": cor,
            "icone": "",
            "texto": limitar_palavras_frase(texto, 18),
            "prioridade": prioridade,
        })

    if alertas_db:
        sev_meta = {
            "critico": ("alerta_vermelho", "vermelho", "#DC2626", "Alerta Vermelho", "proteja seus animais!", 1),
            "alerta": ("alerta_laranja", "laranja", "#EA580C", "Alerta Laranja", "atenção redobrada com pets!", 2),
            "atencao": ("alerta_amarelo", "amarelo", "#EAB308", "Alerta Amarelo", "atenção com seus pets!", 3),
        }
        for al in alertas_db:
            sev = (al.get("severidade") or "atencao").lower()
            tit = (al.get("titulo") or "Alerta Meteorológico").strip()
            tit_norm = _norm_txt_clima(tit)
            eh_frio_inmet = any(k in tit_norm for k in ("geada", "frio", "declinio de temperatura", "neve"))
            reg_al = (al.get("regiao_aviso") or "").strip()
            escopo_cidade = (cidade or "").strip() or (al.get("municipios_resumo") or "").strip() or (reg_al.split(" - ")[0].strip() if reg_al else "") or "sua cidade"

            tipo_r, nivel_r, cor_r, prefixo_sev, acao_padrao, prio_r = sev_meta.get(sev, sev_meta["atencao"])
            acao_pet = "aqueça seus animais!" if eh_frio_inmet else acao_padrao
            tipo_evento = "" if (not tit or tit_norm in ("alerta meteorologico", "aviso meteorologico")) else f" de {tit}"
            _add_alerta(
                tipo_r,
                nivel_r,
                cor_r,
                f"{prefixo_sev}{tipo_evento} em {escopo_cidade}: {acao_pet}",
                prio_r,
            )

    # DIRETRIZ RIGO: prevalece SEMPRE apenas 1 único alerta oficial municipal — o de MAIOR gravidade (Vermelho > Laranja > Amarelo)!
    frases_alertas.sort(key=lambda x: x.get("prioridade", 9))
    return frases_alertas[:1]


@app.route("/api/clima", methods=["GET"])
def api_clima():
    """
    Retorna o clima em tempo real da região dinâmica do usuário (Open-Meteo, cache 60s) + alertas.
    Regra Suprema Rigo: segue rigorosamente a localização onde o usuário ESTÁ (GPS ao vivo).
    Se estiver em Cascavel avisa Cascavel, se for para Salvador na Bahia avisa Salvador!
    """
    agora_ts = time.time()
    lat_param = request.args.get("lat")
    lng_param = request.args.get("lng")
    cidade_param = (request.args.get("cidade") or "").strip()
    uf_param = (request.args.get("uf") or "").strip().upper()

    cidade = "Cascavel"
    uf = "PR"
    estado = "Paraná"
    lat_q = -24.9555
    lng_q = -53.4550

    if lat_param and lng_param:
        try:
            lat_q = float(lat_param)
            lng_q = float(lng_param)
            chave_geo = f"{round(lat_q, 2)},{round(lng_q, 2)}"
            geo_info = _resolver_cidade_por_coord(lat_q, lng_q, chave_geo)
            cidade = geo_info.get("cidade") or "Cascavel"
            uf = geo_info.get("uf") or ""
            estado = geo_info.get("estado") or ""
        except Exception as e_coord:
            print(f"[CLIMA] Erro ao ler coordenadas {lat_param},{lng_param}: {e_coord}")
    elif cidade_param and cidade_param.lower() != "todas":
        lat_q, lng_q, cidade, uf, estado = _resolver_coord_por_cidade(cidade_param, uf_param)

    chave_cache = f"{round(lat_q, 2)},{round(lng_q, 2)}"
    cache_item = _CLIMA_CACHE.get(chave_cache)

    if not cache_item or (agora_ts - cache_item.get("ts", 0) > 60):
        try:
            url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={lat_q:.4f}&longitude={lng_q:.4f}"
                "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,weather_code,wind_speed_10m,wind_gusts_10m,precipitation"
                "&hourly=weather_code,wind_gusts_10m,precipitation_probability"
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,sunshine_duration"
                "&timezone=auto&forecast_days=7&forecast_hours=3"
            )
            import ssl
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/json"
            })
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=12) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            cur_w = raw.get("current", {})
            day_w = raw.get("daily", {})
            
            # Detecção de Dia vs Noite precisa
            is_day_val = cur_w.get("is_day")
            is_day = int(is_day_val) if is_day_val is not None else 1

            precip_atual = float(cur_w.get("precipitation", 0.0) or 0.0)
            wcode = int(cur_w.get("weather_code", 0))
            if wcode in (51, 53) and precip_atual <= 0.15:
                wcode = 2
            if is_day == 1:
                cond_txt, cond_ico = WMO_DESC_DAY.get(wcode, ("Tempo instável", "⛅"))
            else:
                cond_txt, cond_ico = WMO_DESC_NIGHT.get(wcode, ("Noite de céu limpo", "🌙"))
                if cond_ico in ["☀️", "🌤️", "⛅"]:
                    cond_ico = "🌙"
                if "sol" in cond_txt.lower():
                    cond_txt = "Noite de céu limpo"

            # Previsão semanal (7 dias) calibrada com volume e probabilidade de chuva (evita rotular o dia inteiro como granizo/garoa por 1h isolada)
            _WMO_DAILY_PT = {
                0: ("Céu limpo", "☀️"),
                1: ("Predomínio de sol", "🌤️"),
                2: ("Parcialmente nublado", "⛅"),
                3: ("Nublado", "☁️"),
                45: ("Nevoeiro", "🌫️"),
                48: ("Nevoeiro", "🌫️"),
                51: ("Sol entre nuvens e chuvisco", "🌦️"),
                53: ("Chuvisco passageiro", "🌦️"),
                55: ("Chuva leve", "🌧️"),
                61: ("Chuva fraca", "🌦️"),
                63: ("Chuva moderada", "🌧️"),
                65: ("Chuva forte", "🌧️"),
                80: ("Sol e pancadas rápidas", "🌦️"),
                81: ("Pancadas de chuva", "🌧️"),
                82: ("Chuva forte", "⛈️"),
                95: ("Pancadas com trovoadas", "⛈️"),
                96: ("Chuva com trovoadas", "⛈️"),
                99: ("Tempestade com trovoadas", "⛈️"),
            }
            dias_abrev = ["SEG.", "TER.", "QUA.", "QUI.", "SEX.", "SÁB.", "DOM."]
            times = day_w.get("time", [])
            codes = day_w.get("weather_code", [])
            maxs = day_w.get("temperature_2m_max", [])
            mins = day_w.get("temperature_2m_min", [])
            probs_d = day_w.get("precipitation_probability_max", [])
            sums_d = day_w.get("precipitation_sum", [])
            suns_d = day_w.get("sunshine_duration", [])

            p7d = []
            for i in range(min(7, len(times))):
                try:
                    dt = datetime.strptime(times[i], "%Y-%m-%d")
                    dia_str = dias_abrev[dt.weekday()]
                except Exception:
                    dia_str = f"D+{i}"
                wc = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
                prob_dia = int(probs_d[i]) if i < len(probs_d) and probs_d[i] is not None else 0
                sum_dia = float(sums_d[i]) if i < len(sums_d) and sums_d[i] is not None else 0.0
                sun_horas = (float(suns_d[i]) / 3600.0) if (i < len(suns_d) and suns_d[i] is not None) else 6.0

                # Calibracao real por volume de chuva (mm) + insolacao: nao rotular dia seco (< 1.5mm) como chuva/garoa!
                if sum_dia < 1.5:
                    if wc == 0 or (sun_horas >= 8.5 and prob_dia < 35):
                        cond_dia, ico = ("Céu limpo", "☀️")
                    elif wc <= 1 or sun_horas >= 6.5:
                        cond_dia, ico = ("Predomínio de sol", "🌤️")
                    elif wc == 2 or prob_dia < 55:
                        cond_dia, ico = ("Sol entre nuvens", "⛅")
                    elif wc >= 95 and prob_dia >= 60:
                        cond_dia, ico = ("Nublado / chance de trovoadas", "⛅")
                    else:
                        cond_dia, ico = ("Nublado", "☁️")
                elif sum_dia < 5.0:
                    if wc >= 95:
                        cond_dia, ico = ("Sol e pancadas com trovoadas", "⛈️")
                    else:
                        cond_dia, ico = ("Sol e pancadas rápidas", "🌦️")
                else:
                    cond_dia, ico = _WMO_DAILY_PT.get(wc, WMO_DESC_DAY.get(wc, ("Chuva", "🌧️")))
                tmax = round(float(maxs[i])) if i < len(maxs) else 25
                tmin = round(float(mins[i])) if i < len(mins) else 18
                p7d.append({
                    "dia": dia_str,
                    "data": times[i],
                    "icone": ico,
                    "condicao": cond_dia,
                    "chuva_prob": prob_dia,
                    "chuva_mm": round(sum_dia, 1),
                    "max": tmax,
                    "min": tmin
                })

            hr_w = raw.get("hourly", {})
            hr_codes = hr_w.get("weather_code") or []
            hr_gusts = hr_w.get("wind_gusts_10m") or []
            rajada_atual = round(float(cur_w.get("wind_gusts_10m", cur_w.get("wind_speed_10m", 10)) or 10))
            max_rajada_3h = max([rajada_atual] + [round(float(g or 0)) for g in hr_gusts[:3]])
            tempestade_prox = any(int(c or 0) >= 96 for c in hr_codes[:3]) and max_rajada_3h >= 55

            data_clima = {
                "cidade": cidade,
                "uf": uf,
                "estado": estado,
                "cidade_display": f"{cidade} - {uf}" if uf else cidade,
                "is_day": is_day,
                "temp": round(float(cur_w.get("temperature_2m", 23))),
                "sensacao": round(float(cur_w.get("apparent_temperature", 23))),
                "umidade": int(cur_w.get("relative_humidity_2m", 65)),
                "vento": round(float(cur_w.get("wind_speed_10m", 10))),
                "rajada_vento": max_rajada_3h,
                "tempestade_proxima_3h": tempestade_prox,
                "condicao": cond_txt,
                "icone": cond_ico,
                "max": round(float((day_w.get("temperature_2m_max") or [27])[0])),
                "min": round(float((day_w.get("temperature_2m_min") or [18])[0])),
                "chance_chuva": int((day_w.get("precipitation_probability_max") or [0])[0]),
                "previsao_7_dias": p7d,
                "previsao_5_dias": p7d,
            }
            _CLIMA_CACHE[chave_cache] = {
                "data": data_clima,
                "ts": agora_ts
            }
        except Exception as e:
            print(f"[CLIMA] Falha Open-Meteo para {cidade} ({lat_q},{lng_q}): {e}")
            if not cache_item:
                dias_abrev = ["SEG.", "TER.", "QUA.", "QUI.", "SEX.", "SÁB.", "DOM."]
                hj_idx = datetime.now().weekday()
                fallback_7d = []
                for i in range(7):
                    fallback_7d.append({
                        "dia": dias_abrev[(hj_idx + i) % 7],
                        "data": "",
                        "icone": "⛅",
                        "condicao": "Parcialmente nublado",
                        "max": 25,
                        "min": 18
                    })
                hora_fallback = datetime.now().hour
                is_noite_fallback = (hora_fallback >= 19 or hora_fallback < 6)
                cond_fallback = "Noite de céu limpo" if is_noite_fallback else "Tempo estável"
                ico_fallback = "🌙" if is_noite_fallback else "🌤️"
                _CLIMA_CACHE[chave_cache] = {
                    "data": {
                        "cidade": cidade, "uf": uf, "estado": estado,
                        "cidade_display": f"{cidade} - {uf}" if uf else cidade,
                        "temp": 22, "sensacao": 22, "umidade": 65,
                        "vento": 10, "condicao": cond_fallback, "icone": ico_fallback,
                        "max": 25, "min": 17, "chance_chuva": 10,
                        "previsao_7_dias": fallback_7d,
                        "previsao_5_dias": fallback_7d
                    },
                    "ts": agora_ts
                }

    clima_atual = dict(_CLIMA_CACHE[chave_cache]["data"])
    clima_atual["cidade"] = cidade
    clima_atual["uf"] = uf
    clima_atual["estado"] = estado
    clima_atual["cidade_display"] = f"{cidade} - {uf}" if uf else cidade

    # Busca alertas climáticos oficiais no banco para a cidade ou gerais da região
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, titulo, descricao, severidade, fonte_nome, link_noticia, created_at
        FROM alertas
        WHERE ativo = 1
          AND pilar = 'utilidade'
          AND tipo = 'utilidade_clima'
          AND fonte_nome IN ('INMET', 'Simepar', 'Defesa Civil', 'Prefeitura')
          AND (LOWER(COALESCE(cidade, 'Cascavel')) = LOWER(?) OR LOWER(cidade) = 'todas')
          AND datetime(created_at, '+36 hours') >= datetime('now', 'localtime')
        ORDER BY
            CASE severidade WHEN 'critico' THEN 1 WHEN 'alerta' THEN 2 WHEN 'atencao' THEN 3 ELSE 4 END,
            created_at DESC
        LIMIT 5
    """, (cidade,))
    alertas_clima = [dict(r) for r in cur.fetchall()]
    conn.close()

    # INTEGRAÇÃO OFICIAL EM TEMPO REAL COM A API DE AVISOS ATIVOS DO INMET (BRASIL INTEIRO)
    avisos_inmet = buscar_avisos_inmet_ativos(cidade=cidade, uf=uf)
    if avisos_inmet:
        alertas_clima = avisos_inmet + alertas_clima

    frases_robo = robo_analisar_alertas_climaticos(clima_atual, alertas_clima, cidade=cidade, estado=estado, uf=uf)

    nivel = "normal"
    if frases_robo:
        nivel = frases_robo[0].get("nivel") or "normal"
    elif alertas_clima:
        sev0 = (alertas_clima[0].get("severidade") or "atencao").lower()
        nivel = "vermelho" if sev0 == "critico" else ("laranja" if sev0 == "alerta" else "amarelo")

    resp_data = dict(clima_atual)
    resp_data["nivel_alerta"] = nivel
    resp_data["alertas"] = alertas_clima
    resp_data["alertas_robo"] = frases_robo
    resp_data["cidades_estado"] = _buscar_clima_cidades_estado(uf or "PR")
    resp = jsonify(resp_data)
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp


def montar_notificacao_boas_vindas(nome, tipo_perfil):
    """Monta a notificação acolhedora e objetiva de boas-vindas para todo novo cadastro."""
    primeiro_nome = (nome or "").strip().split()[0] if (nome or "").strip() else ""
    saudacao_nome = f", {primeiro_nome}" if primeiro_nome else ""
    papel = (tipo_perfil or "tutor").strip().lower()

    if papel in ("ong", "presidente", "presidente_ong"):
        titulo = f"Bem-vindo(a) à Rede de Proteção{saudacao_nome}!"
        mensagem = "É uma honra caminhar ao lado da sua instituição na proteção animal. No Alerta Pet Brasil você cadastra animais resgatados e para adoção, acompanha alertas em tempo real e homologa sua ONG em Rede de Proteção & ONGs para gerar o código oficial da sua equipe. Ative a Patinha do Copiloto ao circular pela cidade — e acompanhe sempre por aqui em Minhas Notificações os avisos de avistamentos, possíveis tutores e comunicados oficiais. Vamos juntos salvar vidas!"
    elif papel == "protetor":
        titulo = f"Bem-vindo(a) à Rede de Proteção{saudacao_nome}!"
        mensagem = "Você é peça fundamental nessa corrente pela vida animal. Por aqui você publica animais resgatados e para adoção, ativa a Patinha do Copiloto para ser avisado quando passar perto de um pet desaparecido e pode se vincular a uma ONG oficial ou cadastrar sua própria instituição em Rede de Proteção & ONGs. Todos os avisos importantes chegam aqui em Minhas Notificações. Vamos trabalhar juntos por essa causa!"
    elif papel == "aquarista":
        titulo = f"Bem-vindo(a) ao ecossistema Aquarismo{saudacao_nome}!"
        mensagem = "Você agora faz parte da rede solidária do Alerta Pet Brasil com foco em aquarismo responsável e proteção animal. Por aqui você divulga peixes e plantas aquáticas para adoção ou doação solidária, doa equipamentos e aquários que não usa mais e acompanha as novidades do seu bairro. Tudo sem venda e com toda segurança!"
    elif papel == "voluntario":
        titulo = f"Bem-vindo(a) à corrente do bem{saudacao_nome}!"
        mensagem = "Sua disposição como Voluntário faz toda a diferença para transformar buscas em reencontros. No Alerta Pet Brasil você acompanha os pets perdidos e resgatados da sua cidade, liga a Patinha do Copiloto para receber alertas enquanto anda pelos bairros e registra avistamentos direto no mapa. Sempre que houver um retorno ou aviso para você, ele aparecerá aqui em Minhas Notificações. Conte conosco!"
    else:
        titulo = f"Bem-vindo(a) ao Alerta Pet Brasil{saudacao_nome}!"
        mensagem = "Você agora faz parte de uma rede solidária feita para proteger quem não pode pedir ajuda sozinho. Por aqui você acompanha alertas de pets perdidos, resgatados e para adoção na sua região, ativa a Patinha do Copiloto para ser avisado quando passar perto de um animal desaparecido e recebe aqui em Minhas Notificações qualquer pista, foto ou contato importante. Obrigado por fazer parte dessa causa!"
    return titulo, mensagem


_CATS_PERFIL_VALIDAS = ("tutor", "voluntario", "protetor", "aquarista")
_CATS_PERFIL_ROTULOS = {
    "ong": "ONG",
    "protetor": "Protetor",
    "voluntario": "Voluntário",
    "aquarista": "Aquarista",
    "tutor": "Tutor",
}


def _normalizar_categorias_perfil(raw_cats, tipo_fallback="tutor"):
    lista = []
    if isinstance(raw_cats, (list, tuple)):
        bruto = [str(x).strip().lower() for x in raw_cats]
    else:
        bruto = [s.strip().lower() for s in str(raw_cats or "").replace(";", ",").split(",")]
    for item in bruto:
        if item in _CATS_PERFIL_VALIDAS and item not in lista:
            lista.append(item)
    fb = str(tipo_fallback or "tutor").strip().lower()
    if fb == "ong":
        return "ong", ",".join(lista) if lista else "protetor"
    if not lista:
        if fb in _CATS_PERFIL_VALIDAS:
            lista = [fb]
        else:
            lista = ["tutor"]
    # Prioridade compatível com queries existentes (protetor > voluntario > aquarista > tutor)
    tipo_prim = next((c for c in ("protetor", "voluntario", "aquarista", "tutor") if c in lista), "tutor")
    return tipo_prim, ",".join(lista)


@app.route("/api/perfil", methods=["GET", "POST"])
def api_perfil():
    """Cadastro e consulta de perfil do cidadão/tutor/protetor (Nome, WhatsApp, Bairro, Cidade, Estado, Endereço, Foto, Tipo, Categorias, Bio)."""
    if request.method == "GET":
        token = request.args.get("autor_token", "").strip()
        if not token:
            return jsonify({"perfil": None})
        conn = get_db()
        row = conn.execute("SELECT autor_token, nome, whatsapp, bairro, cidade, estado, uf, endereco, foto_url, capa_url, tipo_perfil, COALESCE(categorias_perfil, '') AS categorias_perfil, bio, instagram, chave_pix, total_resgates, verificado, ong_id, ong_nome, verificado_ong, email, auth_provider, email_verificado FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
        minha_ong = conn.execute("SELECT id, nome, codigo_convite, status, cidade, estado FROM ongs WHERE admin_token = ? ORDER BY id DESC LIMIT 1", (token,)).fetchone()
        perfil_dict = dict(row) if row else None
        if perfil_dict and perfil_dict.get("email"):
            try:
                _auto_vincular_cotutor_usuario(conn.cursor(), token, perfil_dict.get("email") or "", perfil_dict.get("nome") or "")
                conn.commit()
            except Exception:
                pass
        if perfil_dict:
            eh_fundador = _eh_perfil_fundador(
                perfil_dict.get("autor_token") or token,
                perfil_dict.get("email") or "",
                perfil_dict.get("nome") or "",
            )
            if eh_fundador and _bio_fundador_deve_atualizar(perfil_dict.get("bio") or ""):
                perfil_dict["bio"] = BIO_FUNDADOR_RIGOBERTO
                try:
                    conn.execute("UPDATE usuarios SET bio = ? WHERE autor_token = ?", (BIO_FUNDADOR_RIGOBERTO, token))
                    conn.commit()
                except Exception:
                    pass
            perfil_dict["eh_fundador"] = eh_fundador
            perfil_dict["whatsapp"] = ""  # Diretriz Rigo: zero WhatsApp armazenado/exibido para cidadao comum
            perfil_dict["max_bio"] = 1200 if eh_fundador else 300
            try:
                tok_ref = perfil_dict.get("autor_token") or token
                perfil_dict["seguidores_count"] = int(
                    conn.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguido_token = ?", (tok_ref,)).fetchone()[0] or 0
                )
                perfil_dict["seguindo_count"] = int(
                    conn.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguidor_token = ?", (tok_ref,)).fetchone()[0] or 0
                )
            except Exception:
                perfil_dict["seguidores_count"] = 0
                perfil_dict["seguindo_count"] = 0
            if minha_ong:
                perfil_dict["minha_ong"] = dict(minha_ong)
        conn.close()
        return jsonify({"perfil": perfil_dict})

    data = request.json or {}
    token = (data.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"error": "Token do dispositivo ausente."}), 400
    if token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "Perfil institucional protegido contra edição pública."}), 403

    nome = (data.get("nome") or "").strip()[:100]
    whatsapp = ""  # Diretriz Rigo: cidadao comum nao informa nem expoe WhatsApp (somente ONG/Estetica/Empresa)
    bairro = (data.get("bairro") or "").strip()[:80]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or data.get("uf") or "PR").strip()[:10]
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
    if not ok_ibge:
        return jsonify({"error": err_ibge}), 400
    cidade = cid_ibge
    estado = uf_ibge
    endereco = (data.get("endereco") or "").strip()[:150]
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    foto_url = str(foto_url or "")[:250000]
    if foto_url and not (foto_url.startswith("data:image/") or foto_url.startswith("/static/") or foto_url.startswith("http")):
        foto_url = ""
    if foto_url.startswith("data:image/"):
        foto_url = _converter_data_image_para_upload_webp(foto_url, prefixo="avatar", max_dim=320, quality=80)
    capa_url = (data.get("capa_url") or "").strip()[:350000]
    if capa_url and not (capa_url.startswith("data:image/") or capa_url.startswith("/static/") or capa_url.startswith("http")):
        capa_url = ""
    if capa_url.startswith("data:image/"):
        capa_url = _converter_data_image_para_upload_webp(capa_url, prefixo="capa", max_dim=1200, quality=80)
    conn = get_db()
    cur = conn.cursor()
    ip_cli_perf = _obter_ip_cliente()
    existe_perf = cur.execute("SELECT bio, email, nome, tipo_perfil, COALESCE(categorias_perfil, '') AS categorias_perfil FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    raw_tipo_in = data.get("tipo_perfil")
    raw_cats_in = data.get("categorias_perfil")
    if raw_cats_in is None and raw_tipo_in is None and existe_perf:
        tipo_perfil = (existe_perf["tipo_perfil"] or "tutor").strip()[:30]
        categorias_perfil = (existe_perf["categorias_perfil"] or tipo_perfil or "tutor").strip()[:120]
    else:
        fb_tipo = raw_tipo_in if raw_tipo_in is not None else ((existe_perf["tipo_perfil"] or "tutor") if existe_perf else "tutor")
        if existe_perf and str(existe_perf["tipo_perfil"] or "").lower() == "ong" and raw_tipo_in is None:
            fb_tipo = "ong"
        tipo_perfil, categorias_perfil = _normalizar_categorias_perfil(raw_cats_in, fb_tipo)
    instagram = ""  # Diretriz Rigo: ZERO links externos/Instagram não verificados
    chave_pix = ""  # Diretriz Antifraude Rigo: ZERO Pix/dinheiro na plataforma
    email = (data.get("email") or "").strip().lower()[:150]
    auth_provider = (data.get("auth_provider") or "").strip().lower()[:30]
    email_verificado = 1 if (auth_provider == "google" and "@" in email) else 0
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not existe_perf:
        ok_cad_ip, _ = _verificar_rate_limit_geral("perfil_novo_ip", ip_cli_perf, 3600, 6, registrar=True)
        if not ok_cad_ip:
            conn.close()
            return jsonify({"error": "Muitas contas criadas nesta rede em sequência. Aguarde alguns minutos."}), 429

    email_eff = email or ((existe_perf["email"] or "") if existe_perf else "")
    nome_eff = nome or ((existe_perf["nome"] or "") if existe_perf else "")
    eh_fundador = _eh_perfil_fundador(token, email_eff, nome_eff)
    max_bio = 1200 if eh_fundador else 300
    if "bio" in data:
        bio = (data.get("bio") or "").strip()[:max_bio]
    else:
        bio = ((existe_perf["bio"] or "") if existe_perf else "").strip()[:max_bio]
    if eh_fundador and _bio_fundador_deve_atualizar(bio):
        bio = BIO_FUNDADOR_RIGOBERTO

    cur.execute("""
        INSERT INTO usuarios (autor_token, nome, whatsapp, bairro, cidade, estado, uf, endereco, foto_url, capa_url, tipo_perfil, categorias_perfil, bio, instagram, chave_pix, email, auth_provider, email_verificado, ip_cadastro, ip_ultimo_acesso, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(autor_token) DO UPDATE SET
            nome = excluded.nome,
            whatsapp = excluded.whatsapp,
            bairro = excluded.bairro,
            cidade = excluded.cidade,
            estado = excluded.estado,
            uf = excluded.uf,
            endereco = excluded.endereco,
            foto_url = CASE WHEN excluded.foto_url != '' THEN excluded.foto_url ELSE usuarios.foto_url END,
            capa_url = CASE WHEN excluded.capa_url != '' THEN excluded.capa_url ELSE usuarios.capa_url END,
            tipo_perfil = excluded.tipo_perfil,
            categorias_perfil = excluded.categorias_perfil,
            bio = excluded.bio,
            instagram = excluded.instagram,
            chave_pix = '',
            email = CASE WHEN excluded.email != '' THEN excluded.email ELSE usuarios.email END,
            auth_provider = CASE WHEN excluded.auth_provider != '' THEN excluded.auth_provider ELSE usuarios.auth_provider END,
            email_verificado = CASE WHEN excluded.email_verificado = 1 THEN 1 ELSE usuarios.email_verificado END,
            ip_cadastro = CASE WHEN COALESCE(usuarios.ip_cadastro, '') = '' THEN excluded.ip_cadastro ELSE usuarios.ip_cadastro END,
            ip_ultimo_acesso = excluded.ip_ultimo_acesso,
            updated_at = excluded.updated_at
    """, (token, nome, whatsapp, bairro, cidade, estado, estado, endereco, foto_url, capa_url, tipo_perfil, categorias_perfil, bio, instagram, chave_pix, email, auth_provider, email_verificado, ip_cli_perf, ip_cli_perf, agora, agora))

    # Atualiza o nome e a foto do perfil retroativamente em todos os posts, pets, alertas e comentários pessoais do usuário
    if nome:
        try:
            cur.execute(
                "UPDATE alertas SET autor_nome = ? WHERE autor_token = ? AND COALESCE(entidade_tipo, '') = '' AND COALESCE(fonte_tipo, '') != 'imprensa'",
                (nome, token),
            )
        except Exception:
            pass
        try:
            cur.execute("UPDATE alertas_comunidade SET autor_nome = ? WHERE autor_token = ?", (nome, token))
        except Exception:
            pass
        try:
            cur.execute("UPDATE comentarios_pets SET autor_nome = ? WHERE autor_token = ?", (nome, token))
        except Exception:
            pass
    if foto_url:
        try:
            cur.execute("UPDATE alertas_comunidade SET autor_foto = ? WHERE autor_token = ?", (foto_url, token))
        except Exception:
            pass
        try:
            cur.execute("UPDATE comentarios_pets SET autor_foto = ? WHERE autor_token = ?", (foto_url, token))
        except Exception:
            pass

    # Garante fonte única ativa por e-mail Google: remove duplicatas antigas de outros testes/cidades
    if auth_provider == "google" and "@" in email:
        try:
            cur.execute(
                "DELETE FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ? AND autor_token != ? AND autor_token NOT LIKE 'seed_%' AND autor_token != 'alerta_pet_brasil_oficial'",
                (email, token),
            )
        except Exception:
            pass

    # DIRETRIZ RIGO: Todo novo usuário cadastrado (Tutor, Voluntário, Protetor ou Presidente)
    # recebe automaticamente a 1ª notificação de boas-vindas em Minhas Notificações (sem duplicar em edições).
    boas_vindas_enviada = False
    try:
        ja_recebeu = cur.execute(
            "SELECT 1 FROM notificacoes_usuario WHERE autor_token = ? AND tipo = 'boas_vindas' LIMIT 1",
            (token,)
        ).fetchone()
        if not ja_recebeu and nome:
            bv_titulo, bv_msg = montar_notificacao_boas_vindas(nome, tipo_perfil)
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'boas_vindas', ?, ?, ?, '', 0, ?)
            """, (token, bv_titulo, bv_msg, tipo_perfil.lower(), agora))
            boas_vindas_enviada = True
    except Exception:
        pass

    try:
        _auto_vincular_cotutor_usuario(cur, token, email_eff, nome_eff)
    except Exception:
        pass

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "status": "ok",
        "nome": nome,
        "bairro": bairro,
        "cidade": cidade,
        "estado": estado,
        "tipo_perfil": tipo_perfil,
        "categorias_perfil": categorias_perfil,
        "bio": bio,
        "eh_fundador": eh_fundador,
        "max_bio": max_bio,
        "email": email,
        "auth_provider": auth_provider,
        "boas_vindas_enviada": boas_vindas_enviada,
    })


@app.route("/api/perfil/foto", methods=["POST"])
def api_perfil_atualizar_foto():
    """Atualiza somente a foto do perfil e propaga retroativamente para todos os posts e comentários do usuário."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    foto_url = str(foto_url or "")[:250000]
    if not token:
        return jsonify({"error": "Token do dispositivo ausente."}), 400
    if token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "Perfil institucional protegido contra edição pública."}), 403
    if foto_url and not (foto_url.startswith("data:image/") or foto_url.startswith("/static/") or foto_url.startswith("http")):
        foto_url = ""
    if foto_url.startswith("data:image/"):
        foto_url = _converter_data_image_para_upload_webp(foto_url, prefixo="avatar", max_dim=320, quality=80)
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE usuarios SET foto_url = ?, updated_at = ? WHERE autor_token = ?", (foto_url, agora, token))
    cur.execute("UPDATE alertas_comunidade SET autor_foto = ? WHERE autor_token = ?", (foto_url, token))
    cur.execute("UPDATE comentarios_pets SET autor_foto = ? WHERE autor_token = ?", (foto_url, token))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "foto_url": foto_url})


@app.route("/api/perfil/capa", methods=["POST"])
def api_perfil_atualizar_capa():
    """Salva a foto/banner de capa do perfil no banco para aparecer tanto no Meu Perfil quanto no Perfil Público."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    capa_url = (data.get("capa_url") or "").strip()[:350000]
    if not token:
        return jsonify({"error": "Token do dispositivo ausente."}), 400
    if token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "Perfil institucional protegido contra edição pública."}), 403
    if capa_url and not (capa_url.startswith("data:image/") or capa_url.startswith("/static/") or capa_url.startswith("http")):
        capa_url = ""
    if capa_url.startswith("data:image/"):
        capa_url = _converter_data_image_para_upload_webp(capa_url, prefixo="capa", max_dim=1200, quality=80)
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE usuarios SET capa_url = ?, updated_at = ? WHERE autor_token = ?", (capa_url, agora, token))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "capa_url": capa_url})


@app.route("/api/auth/google-verify", methods=["POST"])
def api_google_verify_token():
    """
    Valida criptograficamente um id_token oficial do Google via Google TokenInfo API
    para reforço OAuth/Firebase quando GOOGLE_CLIENT_ID estiver configurado.
    """
    data = request.json or {}
    id_token = (data.get("id_token") or "").strip()
    autor_token = (data.get("autor_token") or "").strip()[:100]
    if not id_token:
        return jsonify({"error": "id_token ausente."}), 400
    try:
        r = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": id_token}, timeout=8)
        if r.status_code != 200:
            return jsonify({"error": "Token Google inválido ou expirado."}), 401
        info = r.json()
        expected_aud = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        if expected_aud and info.get("aud") != expected_aud:
            return jsonify({"error": "Client ID Google não autorizado."}), 403
        email = (info.get("email") or "").strip().lower()
        nome = (info.get("name") or "").strip()[:100]
        sub = (info.get("sub") or "").strip()[:120]
        foto = (info.get("picture") or "").strip()[:300]
        if not email or str(info.get("email_verified")).lower() != "true":
            return jsonify({"error": "Conta Google sem e-mail verificado."}), 403
        if autor_token:
            agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ip_cli_g = _obter_ip_cliente()
            conn = get_db()
            conn.execute("""
                INSERT INTO usuarios (autor_token, nome, foto_url, email, auth_provider, google_sub, email_verificado, ip_cadastro, ip_ultimo_acesso, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'google', ?, 1, ?, ?, ?, ?)
                ON CONFLICT(autor_token) DO UPDATE SET
                    email = excluded.email,
                    auth_provider = 'google',
                    google_sub = excluded.google_sub,
                    email_verificado = 1,
                    ip_cadastro = CASE WHEN COALESCE(usuarios.ip_cadastro, '') = '' THEN excluded.ip_cadastro ELSE usuarios.ip_cadastro END,
                    ip_ultimo_acesso = excluded.ip_ultimo_acesso,
                    updated_at = excluded.updated_at
            """, (autor_token, nome, foto, email, sub, ip_cli_g, ip_cli_g, agora, agora))
            conn.commit()
            conn.close()
        return jsonify({"ok": True, "email": email, "nome": nome, "google_sub": sub, "foto_url": foto})
    except Exception:
        return jsonify({"error": "Falha ao validar Conta Google."}), 502


@app.route("/api/perfil/excluir", methods=["POST"])
def api_perfil_excluir():
    """
    Exclui permanentemente o perfil do usuário em conformidade com Google Play e LGPD,
    com Governança Inteligente de Ocorrências (Diretriz Rigo):
    - Tutor / Voluntário comum (sem ONG aprovada): desativa e anonimiza seus cards ativos (zero card fantasma no mapa).
    - Protetor vinculado a ONG aprovada: transfere os pets públicos ativos para a presidência da ONG (nenhum animal da ONG some).
    - Presidente de ONG aprovada: preserva a ONG ativa e coloca os pets sob custódia institucional (ong_custodia_<id>) até a Mesa nomear novo Presidente.
    """
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    email_req = (data.get("email") or "").strip().lower()
    pets_transferidos = 0
    pets_desativados = 0
    if token or (email_req and "@" in email_req):
        conn = get_db()
        cur = conn.cursor()

        usr = cur.execute("SELECT ong_id, ong_nome, tipo_perfil, email FROM usuarios WHERE autor_token = ?", (token,)).fetchone() if token else None
        email_del = email_req or ((usr["email"] or "").strip().lower() if usr and "email" in usr.keys() else "")
        ong_pres = cur.execute(
            "SELECT id, nome, admin_token FROM ongs WHERE admin_token = ? AND LOWER(COALESCE(status, '')) = 'aprovada'",
            (token,),
        ).fetchone()
        ong_vinc = None
        if not ong_pres and usr and usr["ong_id"]:
            ong_vinc = cur.execute(
                "SELECT id, nome, admin_token FROM ongs WHERE id = ? AND LOWER(COALESCE(status, '')) = 'aprovada'",
                (usr["ong_id"],),
            ).fetchone()

        if ong_pres:
            # Presidente de ONG aprovada: ONG e pets continuam vivos sob custódia institucional até novo presidente assumir
            custodia_tok = f"ong_custodia_{int(ong_pres['id'])}"
            cur.execute("""
                UPDATE alertas
                SET autor_token = ?, autor_nome = ?, contato = ''
                WHERE autor_token = ? AND ativo = 1 AND pilar = 'pet'
                  AND pet_pai_id IS NULL AND COALESCE(sigiloso, 0) = 0
            """, (custodia_tok, ong_pres["nome"], token))
            pets_transferidos = cur.rowcount
            # Desativa apenas denúncias sigilosas ou eventos pessoais restantes
            cur.execute("""
                UPDATE alertas
                SET ativo = 0, contato = '', contato_avistador = '', autor_nome = 'Conta excluída'
                WHERE autor_token = ? AND ativo = 1
            """, (token,))
            cur.execute("UPDATE ongs SET admin_token = '' WHERE id = ?", (ong_pres["id"],))
        elif ong_vinc:
            # Protetor vinculado a ONG aprovada: transfere pets públicos ativos para o Presidente da ONG
            destino_tok = (ong_vinc["admin_token"] or "").strip() or f"ong_custodia_{int(ong_vinc['id'])}"
            cur.execute("""
                UPDATE alertas
                SET autor_token = ?, autor_nome = ?, contato = ''
                WHERE autor_token = ? AND ativo = 1 AND pilar = 'pet'
                  AND pet_pai_id IS NULL AND COALESCE(sigiloso, 0) = 0
            """, (destino_tok, ong_vinc["nome"], token))
            pets_transferidos = cur.rowcount
            if pets_transferidos > 0 and (ong_vinc["admin_token"] or "").strip():
                cur.execute("""
                    INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
                    VALUES (?, 'sistema', ?, ?, '', '', 0)
                """, (
                    ong_vinc["admin_token"].strip(),
                    f"Animais transferidos para {ong_vinc['nome']}",
                    f"Um protetor vinculado à sua equipe encerrou a conta pessoal. Para proteger os animais, {pets_transferidos} registro(s) ativo(s) foram transferidos automaticamente para a gestão da sua ONG.\n\nAtenciosamente,\nEquipe Alerta Pet Brasil",
                ))
            cur.execute("""
                UPDATE alertas
                SET ativo = 0, contato = '', contato_avistador = '', autor_nome = 'Conta excluída'
                WHERE autor_token = ? AND ativo = 1
            """, (token,))
        else:
            # Tutor / Voluntário comum: desativa e limpa cards ativos (LGPD + Google Play, zero card fantasma)
            cur.execute("""
                UPDATE alertas
                SET ativo = 0, contato = '', contato_avistador = '', autor_nome = 'Conta excluída'
                WHERE autor_token = ? AND ativo = 1
            """, (token,))
            pets_desativados = cur.rowcount

        # Limpeza geral LGPD: notificações pessoais, solicitações pendentes de ONG, posts urbanos, comentários e conta do usuário
        tokens_para_limpar = []
        if token:
            tokens_para_limpar.append(token)
        if email_del and "@" in email_del:
            try:
                rows_em = cur.execute(
                    "SELECT autor_token FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ? AND autor_token NOT LIKE 'seed_%' AND autor_token != 'alerta_pet_brasil_oficial'",
                    (email_del,),
                ).fetchall()
                for re_row in rows_em:
                    t_e = (re_row["autor_token"] or "").strip()
                    if t_e and t_e not in tokens_para_limpar:
                        tokens_para_limpar.append(t_e)
            except Exception:
                pass
        for t_del in tokens_para_limpar:
            cur.execute("DELETE FROM copiloto_prefs_dispositivo WHERE autor_token = ?", (t_del,))
            cur.execute("DELETE FROM notificacoes_usuario WHERE autor_token = ?", (t_del,))
            try:
                cur.execute("DELETE FROM familia_cotutores WHERE owner_token = ? OR cotutor_token = ?", (t_del, t_del))
                cur.execute("DELETE FROM seguidores_perfil WHERE seguidor_token = ? OR seguido_token = ?", (t_del, t_del))
            except Exception:
                pass
            cur.execute("DELETE FROM ongs WHERE admin_token = ? AND LOWER(COALESCE(status, '')) != 'aprovada'", (t_del,))
            cur.execute("UPDATE ongs SET admin_token = '' WHERE admin_token = ?", (t_del,))
            try:
                cur.execute(
                    "UPDATE alertas_comunidade SET ativo = 0, autor_foto = '', autor_nome = 'Conta excluída' WHERE autor_token = ? AND ativo = 1",
                    (t_del,),
                )
            except Exception:
                pass
            try:
                cur.execute(
                    "UPDATE comentarios_pets SET ativo = 0, autor_foto = '', autor_nome = 'Conta excluída' WHERE autor_token = ? AND ativo = 1",
                    (t_del,),
                )
            except Exception:
                pass
            cur.execute("DELETE FROM usuarios WHERE autor_token = ?", (t_del,))
        if email_del and "@" in email_del:
            cur.execute(
                "DELETE FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ? AND autor_token NOT LIKE 'seed_%' AND autor_token != 'alerta_pet_brasil_oficial'",
                (email_del,),
            )
        conn.commit()
        conn.close()
        invalidar_cache_alertas()
    return jsonify({
        "ok": True,
        "mensagem": "Perfil excluído com sucesso.",
        "pets_desativados": pets_desativados,
        "pets_transferidos_ong": pets_transferidos,
    })


@app.route("/api/copiloto/prefs", methods=["GET", "POST"])
def api_copiloto_prefs():
    """Persiste e restaura preferências da Patinha/Copiloto por autor_token sem depender só do cache do WebView."""
    if request.method == "GET":
        token = (request.args.get("autor_token") or "").strip()[:100]
        if not token:
            return jsonify({"ok": True, "prefs": None})
        conn = get_db()
        row = conn.execute(
            "SELECT prefs_json FROM copiloto_prefs_dispositivo WHERE autor_token = ?",
            (token,),
        ).fetchone()
        raw = (row["prefs_json"] if row else "") or ""
        if not raw:
            urow = conn.execute(
                "SELECT copiloto_prefs_json FROM usuarios WHERE autor_token = ?",
                (token,),
            ).fetchone()
            raw = (urow["copiloto_prefs_json"] if urow else "") or ""
        conn.close()
        if not raw:
            return jsonify({"ok": True, "prefs": None})
        try:
            prefs = json.loads(raw)
            return jsonify({"ok": True, "prefs": prefs if isinstance(prefs, dict) else None})
        except Exception:
            return jsonify({"ok": True, "prefs": None})

    data = request.get_json(force=True, silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"error": "autor_token ausente"}), 400

    conn = get_db()
    cur = conn.cursor()
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if data.get("limpar"):
        cur.execute("DELETE FROM copiloto_prefs_dispositivo WHERE autor_token = ?", (token,))
        cur.execute("UPDATE usuarios SET copiloto_prefs_json = '' WHERE autor_token = ?", (token,))
        conn.commit()
        conn.close()
        return jsonify({"ok": True, "prefs": None})

    prefs = data.get("prefs")
    if not isinstance(prefs, dict):
        conn.close()
        return jsonify({"error": "prefs inválidas"}), 400

    raw = json.dumps(prefs, ensure_ascii=False)[:8192]
    cur.execute(
        """
        INSERT INTO copiloto_prefs_dispositivo (autor_token, prefs_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(autor_token) DO UPDATE SET
            prefs_json = excluded.prefs_json,
            updated_at = excluded.updated_at
        """,
        (token, raw, agora),
    )
    cur.execute("UPDATE usuarios SET copiloto_prefs_json = ? WHERE autor_token = ?", (raw, token))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/perfil/recuperar-google", methods=["POST"])
def api_perfil_recuperar_google():
    """
    Recupera automaticamente conta existente vinculada ao e-mail Google autenticado no Android
    (para casos de desinstalação acidental ou troca/roubo de aparelho).
    Se o usuário excluiu a conta anteriormente via /api/perfil/excluir, o registro não existe no banco
    e retorna encontrado=False para iniciar 100% zerado.
    """
    data = request.json or {}
    email = (data.get("email") or "").strip().lower()[:150]
    plataforma = (data.get("plataforma") or "").strip().lower()
    if not email or "@" not in email:
        return jsonify({"ok": True, "encontrado": False})
    # Proteção contra fraude em navegador web aberto: só recupera conta automaticamente
    # quando autenticado pelo seletor nativo oficial do Android ou OAuth verificado.
    if plataforma != "android_nativo":
        return jsonify({"ok": True, "encontrado": False})

    conn = get_db()
    row = conn.execute("""
        SELECT autor_token, nome, whatsapp, bairro, cidade, estado, uf, endereco, foto_url,
               tipo_perfil, bio, instagram, chave_pix, total_resgates, verificado, ong_id,
               ong_nome, verificado_ong, email, auth_provider, email_verificado
        FROM usuarios
        WHERE LOWER(TRIM(COALESCE(email, ''))) = ?
          AND LOWER(TRIM(COALESCE(auth_provider, ''))) = 'google'
          AND autor_token != 'alerta_pet_brasil_oficial'
        ORDER BY updated_at DESC, id DESC
        LIMIT 1
    """, (email,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": True, "encontrado": False})

    perfil_dict = dict(row)
    tok = (perfil_dict.get("autor_token") or "").strip()
    minha_ong = conn.execute(
        "SELECT id, nome, codigo_convite, status, cidade, estado FROM ongs WHERE admin_token = ? ORDER BY id DESC LIMIT 1",
        (tok,),
    ).fetchone()
    if minha_ong:
        perfil_dict["minha_ong"] = dict(minha_ong)
    conn.close()
    return jsonify({
        "ok": True,
        "encontrado": True,
        "autor_token": tok,
        "perfil": perfil_dict,
    })


@app.route("/api/ong/cancelar-solicitacao", methods=["POST"])
def api_ong_cancelar_solicitacao():
    """Permite ao solicitante cancelar uma solicitação de ONG que ainda está em análise na Mesa."""
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    ong_id = data.get("ong_id")
    if not token:
        return jsonify({"error": "Sessão inválida."}), 400
    conn = get_db()
    cur = conn.cursor()
    if ong_id:
        cur.execute(
            "DELETE FROM ongs WHERE id = ? AND admin_token = ? AND LOWER(COALESCE(status, '')) != 'aprovada'",
            (ong_id, token),
        )
    else:
        cur.execute(
            "DELETE FROM ongs WHERE admin_token = ? AND LOWER(COALESCE(status, '')) != 'aprovada'",
            (token,),
        )
    removidas = cur.rowcount
    conn.commit()
    conn.close()
    if removidas <= 0:
        return jsonify({"error": "Nenhuma solicitação pendente encontrada para cancelar."}), 404
    return jsonify({"ok": True, "mensagem": "Solicitação de ONG cancelada com sucesso."})


@app.route("/api/resumo", methods=["GET"])
def resumo_dashboard():
    """Resumo ultra-leve para os cards e banner climático do Dashboard Slim."""
    cidade = request.args.get("cidade", "").strip()
    conn = get_db()
    cur = conn.cursor()

    params = []
    cidade_clause = ""
    if cidade and cidade.lower() not in ("todas", "global", "brasil", "all", "todas as cidades"):
        cidade_clause = " AND LOWER(COALESCE(cidade, '')) = LOWER(?)"
        params.append(cidade)

    cur.execute(f"""
        SELECT
            SUM(CASE WHEN pilar = 'pet' AND status_pet != 'avistado' AND pet_pai_id IS NULL THEN 1 ELSE 0 END) AS pets_perdidos,
            SUM(CASE WHEN pilar = 'pet' AND (status_pet = 'avistado' OR pet_pai_id IS NOT NULL) THEN 1 ELSE 0 END) AS pets_avistados,
            SUM(CASE WHEN pilar = 'seguranca' AND datetime(created_at, '+48 hours') >= datetime('now', 'localtime') THEN 1 ELSE 0 END) AS seguranca,
            SUM(CASE WHEN pilar = 'utilidade' AND datetime(created_at, '+48 hours') >= datetime('now', 'localtime') THEN 1 ELSE 0 END) AS utilidade
        FROM alertas
        WHERE ativo = 1
          {cidade_clause}
          AND pilar IN ('pet', 'seguranca', 'utilidade')
    """, params)
    counts = dict(cur.fetchone() or {})

    clima_params = []
    clima_cidade_clause = ""
    if cidade and cidade.lower() not in ("todas", "global", "brasil", "all", "todas as cidades"):
        clima_cidade_clause = " AND LOWER(COALESCE(cidade, '')) = LOWER(?)"
        clima_params.append(cidade)

    cur.execute(f"""
        SELECT id, titulo, descricao, severidade, fonte_nome, link_noticia, created_at
        FROM alertas
        WHERE ativo = 1
          AND pilar = 'utilidade'
          AND tipo = 'utilidade_clima'
          {clima_cidade_clause}
          AND datetime(created_at, '+36 hours') >= datetime('now', 'localtime')
        ORDER BY
            CASE severidade WHEN 'critico' THEN 1 WHEN 'alerta' THEN 2 WHEN 'atencao' THEN 3 ELSE 4 END,
            created_at DESC
        LIMIT 1
    """, clima_params)
    clima_row = cur.fetchone()
    conn.close()

    return jsonify({
        "cidade": cidade or "Brasil",
        "pets_perdidos": counts.get("pets_perdidos") or 0,
        "pets_avistados": counts.get("pets_avistados") or 0,
        "seguranca": counts.get("seguranca") or 0,
        "utilidade": counts.get("utilidade") or 0,
        "alerta_clima": dict(clima_row) if clima_row else None,
        "ts": int(time.time()),
    })



EMAIL_COMERCIAL = os.environ.get("EMAIL_COMERCIAL", "comercial@vozdospets.com.br").strip() or "comercial@vozdospets.com.br"


def _ensure_leads_parceiros_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS leads_parceiros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_empresa TEXT NOT NULL,
            responsavel TEXT DEFAULT '',
            whatsapp TEXT NOT NULL,
            segmento TEXT DEFAULT '',
            cidade TEXT DEFAULT 'Cascavel',
            mensagem TEXT DEFAULT '',
            status TEXT DEFAULT 'novo',
            ong_id INTEGER DEFAULT 0,
            ong_nome TEXT DEFAULT '',
            origem_indicacao TEXT DEFAULT 'direto',
            plano_tipo TEXT DEFAULT 'semestral',
            apadrinhamento_modo TEXT DEFAULT 'causa_cidade',
            comprovante_mantenedor TEXT DEFAULT '',
            indicado_por_token TEXT DEFAULT '',
            ponto_seguro_mediacao INTEGER DEFAULT 0,
            possui_leitor_microchip INTEGER DEFAULT 0,
            atendimento_24h INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols_lp = {r[1] for r in cur.execute("PRAGMA table_info(leads_parceiros)").fetchall()}
    for col_name, col_def in [
        ("status", "TEXT DEFAULT 'novo'"),
        ("ong_id", "INTEGER DEFAULT 0"),
        ("ong_nome", "TEXT DEFAULT ''"),
        ("origem_indicacao", "TEXT DEFAULT 'direto'"),
        ("plano_tipo", "TEXT DEFAULT 'semestral'"),
        ("apadrinhamento_modo", "TEXT DEFAULT 'causa_cidade'"),
        ("comprovante_mantenedor", "TEXT DEFAULT ''"),
        ("indicado_por_token", "TEXT DEFAULT ''"),
        ("ponto_seguro_mediacao", "INTEGER DEFAULT 0"),
        ("possui_leitor_microchip", "INTEGER DEFAULT 0"),
        ("atendimento_24h", "INTEGER DEFAULT 0"),
    ]:
        if col_name not in cols_lp:
            cur.execute(f"ALTER TABLE leads_parceiros ADD COLUMN {col_name} {col_def}")


def _resolver_ong_indicadora(cur, ong_id_raw=0, codigo_raw=""):
    """Resolve ONG homologada por ID numerico, codigo_registro (ONG-UF-0001) ou codigo_convite."""
    try:
        oid = int(ong_id_raw or 0)
    except (TypeError, ValueError):
        oid = 0
    if oid > 0:
        row = cur.execute("SELECT * FROM ongs WHERE id = ? AND status = 'aprovada' LIMIT 1", (oid,)).fetchone()
        if row:
            return dict(row)
    cod = re.sub(r"\s+", "", str(codigo_raw or "").strip().upper())
    if cod:
        row = cur.execute(
            """
            SELECT * FROM ongs
            WHERE status = 'aprovada'
              AND (UPPER(COALESCE(codigo_registro, '')) = ? OR UPPER(COALESCE(codigo_convite, '')) = ?)
            LIMIT 1
            """,
            (cod, cod),
        ).fetchone()
        if row:
            return dict(row)
        # Fallback caso o link venha no padrao ONG-UF-0007 antes de backfill de codigo_registro
        m = re.match(r"^ONG-[A-Z]{2}-(\d+)$", cod)
        if m:
            row = cur.execute("SELECT * FROM ongs WHERE id = ? AND status = 'aprovada' LIMIT 1", (int(m.group(1)),)).fetchone()
            if row:
                return dict(row)
    return None


def _normalizar_plano_parceiro(plano_raw):
    p = str(plano_raw or "semestral").strip().lower()
    if p in ("anual", "12", "12m", "12 meses"):
        return "anual", 12
    return "semestral", 6


def _calcular_data_vencimento_plano(vigencia_meses=6, data_raw=""):
    s = str(data_raw or "").strip()[:20]
    if s:
        return s
    try:
        from datetime import timedelta
        dias = 365 if int(vigencia_meses or 6) >= 12 else 183
        return (datetime.now() + timedelta(days=dias)).strftime("%Y-%m-%d")
    except Exception:
        return ""


_MODOS_APADRINHAMENTO = ("ong_especifica", "causa_cidade", "mantenedor_ong", "patrocinador_master")


def _eh_patrocinador_master(modo_raw, tag_raw="", cidade_raw=""):
    """Redundancia multipla: identifica Patrocinador Master nacional mesmo se cidade ou campo antigo vier inconsistente."""
    m = str(modo_raw or "").strip().lower()
    t_up = str(tag_raw or "").strip().upper()
    c_low = str(cidade_raw or "").strip().lower()
    if m == "patrocinador_master" or "MASTER" in t_up:
        return True
    if c_low in ("todas", "todos", "brasil", "nacional", "*") and m not in ("ong_especifica",):
        return True
    return False


def _padronizar_categoria_e_selo_parceiro(modo_raw, tag_raw="", ong_id=0, teto_raw=0):
    """Separa formalmente Cota de Causa Maior (70/30), Vitrine Mantenedor (Teto R$ 150) e Patrocinador Master (100% Plataforma)."""
    m = str(modo_raw or "").strip().lower()
    if m not in _MODOS_APADRINHAMENTO:
        m = "ong_especifica" if int(ong_id or 0) > 0 else "causa_cidade"
    tag = str(tag_raw or "").strip()[:40]
    t_up = tag.upper()
    try:
        teto = max(0.0, float(teto_raw or 0))
    except (TypeError, ValueError):
        teto = 0.0

    if m == "patrocinador_master":
        # Regra anti-confusao: Master (100% Plataforma) NUNCA exibe selo de Cota Causa Maior
        if not tag or t_up in ("PATROCINADOR", "PARCEIRO DA CAUSA", "MANTENEDOR DA ONG") or "CAUSA MAIOR" in t_up:
            tag = "PATROCINADOR MASTER"
        return m, tag, 0.0
    if m == "mantenedor_ong":
        if not tag or t_up in ("PATROCINADOR", "PATROCINADOR MASTER", "MÍDIA OFICIAL"):
            tag = "MANTENEDOR DA ONG"
        if teto <= 0:
            teto = 150.0
        return m, tag, round(teto, 2)
    # Cota de Causa Maior 70/30 (ong_especifica ou causa_cidade)
    if not tag or t_up in ("PATROCINADOR", "PATROCINADOR MASTER", "MÍDIA OFICIAL", "MANTENEDOR DA ONG"):
        tag = "PARCEIRO DA CAUSA"
    return m, tag, 0.0


@app.route("/api/parceiros/anunciar", methods=["POST"])
def registrar_lead_parceiro():
    """
    Registra interesse de empresas parceiras para anunciar na plataforma Voz dos Pets Brasil,
    com suporte a link exclusivo de ONG, codigo de indicacao, modalidades Causa Maior / Mantenedor / Master e plano 6m/12m.
    """
    data = request.json or {}
    nome_empresa = (data.get("nome_empresa") or "").strip()[:100]
    responsavel = (data.get("responsavel") or "").strip()[:80]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    segmento = (data.get("segmento") or "").strip()[:50]
    cidade = (data.get("cidade") or "Cascavel").strip()[:60]
    mensagem = (data.get("mensagem") or "").strip()[:500]
    modo_req = (data.get("apadrinhamento_modo") or "").strip().lower()
    comprovante_mant = (data.get("comprovante_mantenedor") or "").strip()[:180]
    plano_tipo, _ = _normalizar_plano_parceiro(data.get("plano_tipo"))
    ong_id_raw = data.get("ong_id") or 0
    ong_cod_raw = (data.get("ong_codigo") or "").strip().upper()
    indicado_por_token = (data.get("indicado_por_token") or data.get("autor_token") or "").strip()[:100]

    if not nome_empresa or not whatsapp:
        return jsonify({"error": "Nome da empresa e WhatsApp são obrigatórios."}), 400

    conn = get_db()
    cur = conn.cursor()
    _ensure_leads_parceiros_table(cur)

    if modo_req == "patrocinador_master":
        conn.close()
        return jsonify({"error": "Patrocinador Master é atendido exclusivamente por reunião e e-mail comercial (comercial@vozdospets.com.br)."}), 400
    if modo_req == "mantenedor_ong":
        conn.close()
        return jsonify({"error": "Mantenedor Externo da ONG deve ser indicado pela própria ONG ou pelo e-mail ongs@vozdospets.com.br."}), 400

    ong_row = _resolver_ong_indicadora(cur, ong_id_raw, ong_cod_raw)
    if ong_cod_raw and not ong_row:
        conn.close()
        return jsonify({"error": f"Código de ONG '{ong_cod_raw}' não encontrado ou instituição ainda não homologada."}), 400

    if ong_row:
        ong_id_fin = int(ong_row["id"])
        ong_nome_fin = ong_row["nome"]
        apadrinhamento_fin = "causa_cidade" if modo_req == "causa_cidade" else "ong_especifica"
        origem_fin = (data.get("origem_indicacao") or ("link_ong" if ong_cod_raw else "app_direto_ong")).strip()[:30]
    else:
        ong_id_fin = 0
        ong_nome_fin = ""
        apadrinhamento_fin = "ong_especifica" if modo_req == "ong_especifica" else "causa_cidade"
        origem_fin = (data.get("origem_indicacao") or "direto").strip()[:30]

    if apadrinhamento_fin == "ong_especifica" and not ong_id_fin:
        conn.close()
        return jsonify({"error": "Escolha uma ONG homologada ou selecione 'Padrinho da Causa Animal da Cidade'."}), 400

    ponto_seguro_lp = 1 if data.get("ponto_seguro_mediacao") else 0
    leitor_chip_lp = 1 if data.get("possui_leitor_microchip") else 0
    atend_24h_lp = 1 if data.get("atendimento_24h") else 0

    cur.execute("""
        INSERT INTO leads_parceiros (
            nome_empresa, segmento, responsavel, whatsapp, cidade, mensagem, status,
            ong_id, ong_nome, origem_indicacao, plano_tipo, apadrinhamento_modo,
            comprovante_mantenedor, indicado_por_token,
            ponto_seguro_mediacao, possui_leitor_microchip, atendimento_24h
        )
        VALUES (?, ?, ?, ?, ?, ?, 'novo', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        nome_empresa, segmento, responsavel, whatsapp, cidade, mensagem,
        ong_id_fin, ong_nome_fin, origem_fin, plano_tipo, apadrinhamento_fin,
        comprovante_mant, indicado_por_token,
        ponto_seguro_lp, leitor_chip_lp, atend_24h_lp,
    ))
    lead_id = cur.lastrowid

    if ong_row and (ong_row.get("admin_token") or "").strip():
        try:
            agora_n = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            tit_ong = f"Nova empresa interessada via sua ONG: {nome_empresa}"
            msg_ong = (
                f"A empresa {nome_empresa} ({segmento or 'Parceiro'}) enviou interesse no plano "
                f"{'Anual (12 meses)' if plano_tipo == 'anual' else 'Semestral (6 meses)'} "
                f"vinculada à {ong_nome_fin}. Acompanhe o andamento em Perfil > Minhas Páginas."
            )
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'parceiro_lead_ong', ?, ?, ?, ?, 0, ?)
            """, (ong_row["admin_token"], tit_ong, msg_ong, f"lead_ong:{lead_id}", str(lead_id), agora_n))
        except Exception:
            pass

    conn.commit()
    conn.close()

    return jsonify({
        "status": "ok",
        "lead_id": lead_id,
        "ong_id": ong_id_fin,
        "ong_nome": ong_nome_fin,
        "plano_tipo": plano_tipo,
        "apadrinhamento_modo": apadrinhamento_fin,
        "mensagem": "Proposta registrada com sucesso!",
    })


@app.route("/api/ong/indicar-parceiro", methods=["POST"])
def api_ong_indicar_parceiro():
    """Permite ao Presidente da ONG homologada pre-indicar uma empresa ao Comercial (cota 70/30)."""
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:100]
    nome_empresa = (data.get("nome_empresa") or "").strip()[:100]
    responsavel = (data.get("responsavel") or "").strip()[:80]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    segmento = (data.get("segmento") or "Comércio / Serviços").strip()[:50]
    plano_tipo, _ = _normalizar_plano_parceiro(data.get("plano_tipo"))
    modo_ind = (data.get("apadrinhamento_modo") or "ong_especifica").strip().lower()
    if modo_ind not in ("ong_especifica", "mantenedor_ong"):
        modo_ind = "ong_especifica"
    obs = (data.get("mensagem") or "").strip()[:450]

    if not autor_token:
        return jsonify({"error": "Identificação da conta necessária."}), 401
    if not nome_empresa or len(re.sub(r"\D", "", whatsapp)) < 10:
        return jsonify({"error": "Informe o nome da empresa e um WhatsApp válido com DDD."}), 400

    conn = get_db()
    cur = conn.cursor()
    _ensure_leads_parceiros_table(cur)
    ong = cur.execute(
        "SELECT id, nome, cidade, estado, codigo_registro FROM ongs WHERE admin_token = ? AND status = 'aprovada' ORDER BY id DESC LIMIT 1",
        (autor_token,),
    ).fetchone()
    if not ong:
        conn.close()
        return jsonify({"error": "Apenas o Presidente de uma ONG homologada pode pré-indicar parceiros."}), 403

    cidade_uf = f"{ong['cidade'] or 'Cascavel'} - {(ong['estado'] or 'PR').upper()}"
    cur.execute("""
        INSERT INTO leads_parceiros (
            nome_empresa, segmento, responsavel, whatsapp, cidade, mensagem, status,
            ong_id, ong_nome, origem_indicacao, plano_tipo, apadrinhamento_modo, indicado_por_token
        )
        VALUES (?, ?, ?, ?, ?, ?, 'novo', ?, ?, 'ong_painel', ?, ?, ?)
    """, (
        nome_empresa, segmento, responsavel, whatsapp, cidade_uf, obs,
        int(ong["id"]), ong["nome"], plano_tipo, modo_ind, autor_token,
    ))
    lead_id = cur.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "ok": True,
        "lead_id": lead_id,
        "ong_id": int(ong["id"]),
        "ong_nome": ong["nome"],
        "plano_tipo": plano_tipo,
        "mensagem": f"Pré-indicação de '{nome_empresa}' enviada ao Comercial! Você acompanha tudo neste painel.",
    })


@app.route("/api/ong/meus-parceiros", methods=["GET"])
def api_ong_meus_parceiros():
    """Retorna link exclusivo, empresas pre-indicadas e patrocinadores ativos vinculados a ONG."""
    autor_token = (request.args.get("autor_token") or "").strip()[:100]
    if not autor_token:
        return jsonify({"error": "Identificação necessária."}), 401
    conn = get_db()
    cur = conn.cursor()
    _ensure_leads_parceiros_table(cur)
    _ensure_patrocinadores_table(cur)
    ong = cur.execute(
        "SELECT id, nome, cidade, estado, codigo_registro FROM ongs WHERE admin_token = ? AND status = 'aprovada' ORDER BY id DESC LIMIT 1",
        (autor_token,),
    ).fetchone()
    if not ong:
        conn.close()
        return jsonify({"ok": True, "ong": None, "indicacoes": [], "apoiadores_ativos": []})

    cod_reg = (ong["codigo_registro"] or "").strip() or f"ONG-{(ong['estado'] or 'PR').upper()}-{int(ong['id']):04d}"
    indicacoes = [dict(r) for r in cur.execute("""
        SELECT id, nome_empresa, responsavel, whatsapp, segmento, cidade, mensagem,
               COALESCE(status, 'novo') AS status,
               COALESCE(origem_indicacao, 'direto') AS origem_indicacao,
               COALESCE(plano_tipo, 'semestral') AS plano_tipo,
               COALESCE(apadrinhamento_modo, 'ong_especifica') AS apadrinhamento_modo,
               COALESCE(comprovante_mantenedor, '') AS comprovante_mantenedor,
               created_at
        FROM leads_parceiros
        WHERE ong_id = ?
        ORDER BY id DESC LIMIT 100
    """, (int(ong["id"]),)).fetchall()]
    apoiadores = [dict(r) for r in cur.execute("""
        SELECT id, nome, segmento, cidade, estado, tag_selo, plano_tipo, vigencia_meses,
               data_vencimento, apadrinhamento_modo,
               COALESCE(teto_mensal_rs, 0) AS teto_mensal_rs,
               COALESCE(comprovante_mantenedor, '') AS comprovante_mantenedor,
               ativo, visualizacoes, cliques, logo_data
        FROM patrocinadores_campanhas
        WHERE ong_id = ?
        ORDER BY ativo DESC, id DESC LIMIT 100
    """, (int(ong["id"]),)).fetchall()]
    conn.close()
    return jsonify({
        "ok": True,
        "ong": {
            "id": int(ong["id"]),
            "nome": ong["nome"],
            "codigo_registro": cod_reg,
            "link_parceiro": f"/?parceiro_ong={cod_reg}",
        },
        "indicacoes": indicacoes,
        "apoiadores_ativos": apoiadores,
    })


@app.route("/api/mesa/comercial/leads", methods=["GET"])
def api_mesa_comercial_leads():
    """Lista solicitações de 'Seja Parceiro' enviadas pelo aplicativo (Rede -> Credenciar)."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_leads_parceiros_table(cur)
    rows = [dict(r) for r in cur.execute("""
        SELECT id, nome_empresa, responsavel, whatsapp, segmento, cidade, mensagem,
               COALESCE(status, 'novo') as status,
               COALESCE(ong_id, 0) as ong_id,
               COALESCE(ong_nome, '') as ong_nome,
               COALESCE(origem_indicacao, 'direto') as origem_indicacao,
               COALESCE(plano_tipo, 'semestral') as plano_tipo,
               COALESCE(apadrinhamento_modo, 'causa_cidade') as apadrinhamento_modo,
               COALESCE(comprovante_mantenedor, '') as comprovante_mantenedor,
               created_at
        FROM leads_parceiros
        ORDER BY CASE WHEN COALESCE(status, 'novo') = 'novo' THEN 0 ELSE 1 END, id DESC
        LIMIT 300
    """).fetchall()]
    conn.close()
    return jsonify({"ok": True, "leads": rows})


@app.route("/api/mesa/comercial/leads/<int:lead_id>/status", methods=["POST"])
def api_mesa_comercial_lead_status(lead_id):
    """Atualiza status de uma solicitação de parceria enviada pelo celular."""
    data = request.get_json(silent=True) or {}
    novo_status = (data.get("status") or "em_contato").strip().lower()[:30]
    if novo_status not in ("novo", "em_contato", "aprovado", "arquivado"):
        return jsonify({"ok": False, "error": "Status inválido."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE leads_parceiros SET status = ? WHERE id = ?", (novo_status, lead_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": lead_id, "status": novo_status})

def _norm_cidade_rede(texto):
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.split(" - ")[0].split("/")[0].strip()


@app.route("/api/parceiros", methods=["GET"])
def listar_parceiros():
    """
    Lista empresas parceiras ativas da cidade solicitada e seus produtos/serviços promocionais.
    Filtros opcionais:
      - ?cidade=Cascavel (omitir ou 'todas' lista todas as cidades — Mesa Operacional)
      - ?categoria=pet_vet / pet_shop / auto_center / posto
      - ?apenas_esteira=1 (apenas para a esteira rotativa na aba pets)
    """
    categoria = request.args.get("categoria", "").strip().lower()
    apenas_esteira = request.args.get("apenas_esteira", "0").strip() == "1"
    cidade_param = (request.args.get("cidade") or "").strip()
    cidade_norm = _norm_cidade_rede(cidade_param) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""

    conn = get_db()
    cur = conn.cursor()

    query = """
        SELECT id, nome, categoria, subtitulo, descricao, bairro, endereco, cidade,
               lat, lng, telefone_whatsapp, logo_url, foto_capa, selo_tipo, destaque_esteira, ordem,
               COALESCE(email, '') as email, COALESCE(site_url, '') as site_url,
               COALESCE(ponto_seguro_mediacao, 0) as ponto_seguro_mediacao,
               COALESCE(possui_leitor_microchip, 0) as possui_leitor_microchip,
               COALESCE(atendimento_24h, 0) as atendimento_24h
        FROM parceiros
        WHERE ativo = 1
    """
    params = []

    if categoria and categoria != "todos":
        query += " AND LOWER(categoria) = ?"
        params.append(categoria)

    if apenas_esteira:
        query += " AND destaque_esteira = 1"

    query += " ORDER BY ordem ASC, id ASC"

    cur.execute(query, tuple(params))
    rows = cur.fetchall()

    parceiros = []
    for r in rows:
        if cidade_norm and _norm_cidade_rede(r["cidade"] or "Cascavel") != cidade_norm:
            continue
        pid = r["id"]
        cur.execute("""
            SELECT id, titulo, descricao, preco_original, preco_promocional, tag_desconto, foto_url
            FROM parceiro_produtos
            WHERE parceiro_id = ? AND ativo = 1
            ORDER BY id ASC
        """, (pid,))
        prods = [dict(pr) for pr in cur.fetchall()]

        p_dict = dict(r)
        # Normaliza e garante automaticamente o link de WhatsApp da empresa parceira
        _tel_norm_p = normalizar_telefone(p_dict.get("telefone_whatsapp") or "")
        if _tel_norm_p:
            p_dict["telefone_whatsapp"] = _tel_norm_p
            p_dict["whatsapp_url"] = gerar_link_whatsapp(_tel_norm_p, f"Olá! Vi sua empresa ({p_dict.get('nome') or ''}) no Voz dos Pets Brasil.")
        else:
            p_dict["telefone_whatsapp"] = ""
            p_dict["whatsapp_url"] = ""
        p_dict["produtos"] = prods
        parceiros.append(p_dict)

    conn.close()
    return jsonify(parceiros)


@app.route("/api/parceiros", methods=["POST"])
def salvar_parceiro():
    """
    Cadastra ou atualiza parceiro comercial de Cascavel e seus produtos promocionais.
    Sincroniza imediatamente com a esteira do app e o mapa tático.
    """
    data = request.json or {}
    nome = (data.get("nome") or "").strip()
    if not nome:
        return jsonify({"error": "Nome do parceiro é obrigatório."}), 400

    categoria = (data.get("categoria") or "auto_center").strip().lower()
    subtitulo = (data.get("subtitulo") or "").strip()
    descricao = (data.get("descricao") or "").strip()
    bairro = (data.get("bairro") or "Centro").strip()
    endereco = (data.get("endereco") or "").strip()
    cidade = (data.get("cidade") or "Cascavel").strip()
    lat = float(data.get("lat") or -24.9555)
    lng = float(data.get("lng") or -53.4550)
    telefone_raw = (data.get("telefone_whatsapp") or data.get("whatsapp") or data.get("telefone") or "").strip()
    telefone = normalizar_telefone(telefone_raw) or re.sub(r"\D", "", telefone_raw)[:15]
    whatsapp_url = gerar_link_whatsapp(telefone, f"Olá! Vi sua empresa ({nome}) no Voz dos Pets Brasil.") if telefone else ""
    logo_url = (data.get("logo_url") or "").strip()
    foto_capa = (data.get("foto_capa") or data.get("banner_url") or "").strip()
    selo_tipo = (data.get("selo_tipo") or "oficial").strip()
    destaque_esteira = 1 if data.get("destaque_esteira", 1) else 0
    ponto_seguro_p = 1 if data.get("ponto_seguro_mediacao") else 0
    leitor_chip_p = 1 if data.get("possui_leitor_microchip") else 0
    atend_24h_p = 1 if data.get("atendimento_24h") else 0
    parceiro_id = data.get("id")

    conn = get_db()
    cur = conn.cursor()

    # Verifica se já existe por id
    if parceiro_id and str(parceiro_id).isdigit():
        cur.execute("""
            UPDATE parceiros
            SET nome=?, categoria=?, subtitulo=?, descricao=?, bairro=?, endereco=?, cidade=?,
                lat=?, lng=?, telefone_whatsapp=?, whatsapp_url=?, logo_url=?, foto_capa=?, selo_tipo=?, destaque_esteira=?,
                ponto_seguro_mediacao=?, possui_leitor_microchip=?, atendimento_24h=?, ativo=1
            WHERE id=?
        """, (nome, categoria, subtitulo, descricao, bairro, endereco, cidade, lat, lng, telefone, whatsapp_url, logo_url, foto_capa, selo_tipo, destaque_esteira, ponto_seguro_p, leitor_chip_p, atend_24h_p, int(parceiro_id)))
        pid = int(parceiro_id)
        cur.execute("DELETE FROM parceiro_produtos WHERE parceiro_id=?", (pid,))
    else:
        cur.execute("""
            INSERT INTO parceiros (nome, categoria, subtitulo, descricao, bairro, endereco, cidade, lat, lng, telefone_whatsapp, whatsapp_url, logo_url, foto_capa, selo_tipo, destaque_esteira, ponto_seguro_mediacao, possui_leitor_microchip, atendimento_24h, ativo, ordem)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0)
        """, (nome, categoria, subtitulo, descricao, bairro, endereco, cidade, lat, lng, telefone, whatsapp_url, logo_url, foto_capa, selo_tipo, destaque_esteira, ponto_seguro_p, leitor_chip_p, atend_24h_p))
        pid = cur.lastrowid

    # Salva produtos promocionais
    produtos = data.get("produtos") or []
    for prod in produtos:
        p_tit = (prod.get("titulo") or "").strip()
        if not p_tit:
            continue
        p_desc = (prod.get("descricao") or "").strip()
        p_orig = (prod.get("preco_original") or "").strip()
        p_promo = (prod.get("preco_promocional") or "").strip()
        p_tag = (prod.get("tag_desconto") or "").strip()
        p_foto = (prod.get("foto_url") or "").strip()

        cur.execute("""
            INSERT INTO parceiro_produtos (parceiro_id, titulo, descricao, preco_original, preco_promocional, tag_desconto, foto_url, ativo)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        """, (pid, p_tit, p_desc, p_orig, p_promo, p_tag, p_foto))

    conn.commit()
    conn.close()

    return jsonify({"ok": True, "id": pid, "nome": nome, "mensagem": f"Parceiro {nome} salvo com sucesso!"}), 201


@app.route("/api/parceiros/<int:parceiro_id>", methods=["DELETE"])
def excluir_parceiro(parceiro_id):
    hdr_tok = (request.headers.get("X-Admin-Token") or "").strip()
    autorizado_hdr = bool(hdr_tok and hmac.compare_digest(hdr_tok, ADMIN_TOKEN))
    if not autorizado_hdr:
        sessao = _ler_sessao_mesa()
        if not sessao["portal_ok"]:
            return jsonify({"error": "Acesso restrito. Faça login na Mesa Operacional."}), 401
        if not sessao["eh_diretoria"] and "comercial" not in sessao["setores"]:
            return jsonify({"error": "Acesso negado: exclusão de parceiros pertence ao Comercial/Diretoria."}), 403

    data = request.get_json(silent=True) or {}
    sync_pat = str(request.args.get("sync", "")).lower() in ("1", "true", "sim") or bool(data.get("sync_patrocinador"))
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, nome, cidade FROM parceiros WHERE id=?", (parceiro_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "Parceiro não encontrado."}), 404

    nome_p = (row["nome"] or "").strip()
    cid_p = _norm_cidade_rede(row["cidade"] or "")
    cur.execute("DELETE FROM parceiro_produtos WHERE parceiro_id=?", (parceiro_id,))
    cur.execute("DELETE FROM parceiros WHERE id=?", (parceiro_id,))
    espelhos_removidos = 0
    if sync_pat and nome_p:
        _ensure_patrocinadores_table(cur)
        cands = cur.execute(
            "SELECT id, cidade FROM patrocinadores_campanhas WHERE LOWER(TRIM(COALESCE(nome, ''))) = LOWER(TRIM(?))",
            (nome_p,),
        ).fetchall()
        for c in cands:
            if not cid_p or _norm_cidade_rede(c["cidade"] or "") == cid_p:
                try:
                    cur.execute("DELETE FROM patrocinadores_eventos WHERE patrocinador_id=?", (c["id"],))
                except Exception:
                    pass
                cur.execute("DELETE FROM patrocinadores_campanhas WHERE id=?", (c["id"],))
                espelhos_removidos += 1
    conn.commit()
    conn.close()
    msg_extra = f" (+ {espelhos_removidos} campanha(s) espelhada(s) removida(s) dos Rastros/Passeio)" if espelhos_removidos else ""
    return jsonify({"ok": True, "id": parceiro_id, "espelhos_removidos": espelhos_removidos, "mensagem": f"Parceiro '{nome_p}' excluído com sucesso{msg_extra}."})


def _calcular_escassez_mercado(cur):
    """Calcula teto recomendado de patrocinadores por faixa de usuarios/downloads reais para manter escassez."""
    total_usuarios = cur.execute(
        "SELECT COUNT(*) FROM usuarios WHERE autor_token != 'alerta_pet_brasil_oficial'"
    ).fetchone()[0]
    total_pings = 0
    try:
        tem_pings = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dispositivos_pings'"
        ).fetchone()
        if tem_pings:
            total_pings = cur.execute("SELECT COUNT(*) FROM dispositivos_pings").fetchone()[0]
    except Exception:
        pass
    base_real = max(int(total_usuarios or 0), int(total_pings or 0))
    if base_real < 500:
        teto_cidade, teto_segmento, faixa = 2, 1, "Até 500 usuários (Escassez Máxima: 1 por nicho)"
    elif base_real < 2000:
        teto_cidade, teto_segmento, faixa = 4, 1, "500 a 2.000 usuários (Fase Inicial: até 4 exclusivos)"
    elif base_real < 10000:
        teto_cidade, teto_segmento, faixa = 8, 2, "2.000 a 10.000 usuários (Expansão: até 8 patrocinadores)"
    else:
        teto_cidade, teto_segmento, faixa = 15, 3, "10.000+ usuários (Escala Nacional: até 15 na cidade)"
    return {
        "base_usuarios": base_real,
        "teto_cidade_recomendado": teto_cidade,
        "teto_por_segmento": teto_segmento,
        "faixa_escassez": faixa,
    }


@app.route("/api/patrocinadores/ativos", methods=["GET"])
def api_patrocinadores_ativos():
    """Retorna campanhas ativas para esteira de mini cards e fluxo de ocorrencias do celular."""
    cidade_param = (request.args.get("cidade") or "").strip()
    cidade_norm = _norm_cidade_rede(cidade_param) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""
    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)
    rows = cur.execute("""
        SELECT id, nome, segmento, cidade, estado, bairro, endereco, whatsapp, site_url,
               titulo_campanha, descricao, tag_selo, logo_data, banner_data,
               mostrar_minicards, mostrar_ocorrencias, intervalo_ocorrencias,
               intervalo_minicards, ordem, visualizacoes, cliques, lat, lng,
               COALESCE(ong_id, 0) AS ong_id, COALESCE(ong_nome, '') AS ong_nome,
               COALESCE(plano_tipo, 'semestral') AS plano_tipo,
               COALESCE(vigencia_meses, 6) AS vigencia_meses,
               COALESCE(data_vencimento, '') AS data_vencimento,
               COALESCE(apadrinhamento_modo, 'causa_cidade') AS apadrinhamento_modo,
               COALESCE(teto_mensal_rs, 0) AS teto_mensal_rs,
               COALESCE(ponto_seguro_mediacao, 0) AS ponto_seguro_mediacao,
               COALESCE(possui_leitor_microchip, 0) AS possui_leitor_microchip,
               COALESCE(atendimento_24h, 0) AS atendimento_24h,
               COALESCE(exibir_texto_rodape, 0) AS exibir_texto_rodape
        FROM patrocinadores_campanhas
        WHERE ativo = 1
        ORDER BY ordem ASC, id DESC
    """).fetchall()
    conn.close()
    itens = []
    for r in rows:
        d = dict(r)
        d["exibir_texto_rodape"] = 1 if int(d.get("exibir_texto_rodape") or 0) == 1 else 0
        eh_master_p = _eh_patrocinador_master(d.get("apadrinhamento_modo"), d.get("tag_selo"), d.get("cidade"))
        cid_item = _norm_cidade_rede(d.get("cidade") or "Cascavel")
        if not eh_master_p and cidade_norm and cid_item not in ("todas", "brasil", "nacional", "") and cid_item != cidade_norm:
            continue
        if eh_master_p:
            d["apadrinhamento_modo"] = "patrocinador_master"
            d["cidade"] = "Todas"
            d["estado"] = "BR"
            d["cidade_alcance"] = "Brasil"
            d["ong_id"] = 0
            d["ong_nome"] = ""
        wa_norm_p = normalizar_telefone(d.get("whatsapp") or "")
        if wa_norm_p:
            d["whatsapp"] = wa_norm_p
            d["whatsapp_url"] = gerar_link_whatsapp(wa_norm_p, f"Olá! Vi sua empresa ({d.get('nome') or ''}) no Voz dos Pets Brasil.")
        else:
            d["whatsapp_url"] = d.get("whatsapp_url") or ""
        itens.append(d)
    return jsonify({"ok": True, "patrocinadores": itens})


@app.route("/api/patrocinadores/<int:pat_id>/metrica", methods=["POST"])
def api_patrocinador_metrica(pat_id):
    data = request.get_json(silent=True) or {}
    tipo = (data.get("tipo") or "view").strip().lower()
    if tipo not in ("view", "click", "dwell"):
        tipo = "view"
    acao = re.sub(r"[^a-z0-9_]", "", (data.get("acao") or "").strip().lower())[:40]
    origem = re.sub(r"[^a-z0-9_]", "", (data.get("origem") or "").strip().lower())[:40]
    usuario_token = (data.get("usuario_token") or "").strip()[:80]
    cidade = (data.get("cidade") or "").strip()[:80]
    try:
        duracao_seg = max(0, min(600, int(data.get("duracao_seg") or 0)))
    except Exception:
        duracao_seg = 0

    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)
    if tipo == "click":
        cur.execute("UPDATE patrocinadores_campanhas SET cliques = COALESCE(cliques, 0) + 1 WHERE id = ?", (pat_id,))
    elif tipo == "view":
        cur.execute("UPDATE patrocinadores_campanhas SET visualizacoes = COALESCE(visualizacoes, 0) + 1 WHERE id = ?", (pat_id,))
    if tipo != "dwell" or duracao_seg > 0:
        cur.execute(
            """
            INSERT INTO patrocinadores_eventos (
                patrocinador_id, tipo, acao, origem, duracao_seg, usuario_token, cidade
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (pat_id, tipo, acao, origem, duracao_seg, usuario_token, cidade),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/mesa/patrocinadores/relatorio", methods=["GET"])
def api_mesa_patrocinadores_relatorio():
    """Relatório analítico filtrado por patrocinador e período para prestação de contas ao cliente."""
    pat_param = (request.args.get("patrocinador_id") or "todos").strip().lower()
    periodo = (request.args.get("periodo") or "tudo").strip().lower()
    pat_id_alvo = int(pat_param) if pat_param.isdigit() else None

    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)

    if pat_id_alvo is not None:
        camp_rows = cur.execute("SELECT * FROM patrocinadores_campanhas WHERE id = ?", (pat_id_alvo,)).fetchall()
    else:
        camp_rows = cur.execute("SELECT * FROM patrocinadores_campanhas ORDER BY ativo DESC, ordem ASC, id DESC").fetchall()

    campanhas = [dict(r) for r in camp_rows]
    hist_views = sum(int(c.get("visualizacoes") or 0) for c in campanhas)
    hist_cliques = sum(int(c.get("cliques") or 0) for c in campanhas)

    conds = []
    params = []
    if pat_id_alvo is not None:
        conds.append("patrocinador_id = ?")
        params.append(pat_id_alvo)
    if periodo == "hoje":
        conds.append("DATE(created_at, '-3 hours') = DATE('now', '-3 hours')")
    elif periodo == "7d":
        conds.append("created_at >= datetime('now', '-7 days')")
    elif periodo == "30d":
        conds.append("created_at >= datetime('now', '-30 days')")

    where_sql = ("WHERE " + " AND ".join(conds)) if conds else ""
    ev_rows = cur.execute(
        f"SELECT patrocinador_id, tipo, acao, origem, duracao_seg, usuario_token, cidade, DATE(created_at, '-3 hours') as dia FROM patrocinadores_eventos {where_sql}",
        tuple(params),
    ).fetchall()
    conn.close()

    ev_views = 0
    ev_cliques = 0
    tokens_unicos = set()
    dwell_durs = []
    acoes = {
        "detalhe_aberto": 0,
        "whatsapp": 0,
        "navegar_gps": 0,
        "mapa": 0,
        "site": 0,
        "compartilhar": 0,
    }
    origens = {
        "esteira_topo": 0,
        "feed_inicio": 0,
        "aba_rede": 0,
        "modal_parceiro": 0,
    }
    cidades_map = {}
    serie_map = {}

    for r in ev_rows:
        tp = (r["tipo"] or "").strip()
        ac = (r["acao"] or "").strip()
        og = (r["origem"] or "").strip()
        tk = (r["usuario_token"] or "").strip()
        cid = (r["cidade"] or "").strip()
        dia = (r["dia"] or "").strip()
        dur = int(r["duracao_seg"] or 0)

        if tk:
            tokens_unicos.add(tk)
        if tp == "view":
            ev_views += 1
            if cid:
                cidades_map[cid] = cidades_map.get(cid, 0) + 1
            if dia:
                slot = serie_map.setdefault(dia, {"dia": dia, "views": 0, "cliques": 0})
                slot["views"] += 1
            if og in origens:
                origens[og] += 1
        elif tp == "click":
            ev_cliques += 1
            if ac in acoes:
                acoes[ac] += 1
            if og in origens:
                origens[og] += 1
            if dia:
                slot = serie_map.setdefault(dia, {"dia": dia, "views": 0, "cliques": 0})
                slot["cliques"] += 1
        elif tp == "dwell" and dur > 0:
            dwell_durs.append(dur)

    views_totais = max(ev_views, hist_views) if periodo == "tudo" else ev_views
    cliques_totais = max(ev_cliques, hist_cliques) if periodo == "tudo" else ev_cliques
    ctr_percent = round((cliques_totais / views_totais) * 100, 2) if views_totais > 0 else 0.0
    tempo_total_seg = sum(dwell_durs)
    tempo_medio_seg = round(tempo_total_seg / len(dwell_durs), 1) if dwell_durs else 0.0

    cidades_alcancadas = [
        {"cidade": k, "views": v}
        for k, v in sorted(cidades_map.items(), key=lambda x: (-x[1], x[0]))[:10]
    ]
    serie_diaria = [serie_map[k] for k in sorted(serie_map.keys())[-14:]]

    return jsonify({
        "ok": True,
        "filtro": {"patrocinador_id": pat_id_alvo or "todos", "periodo": periodo},
        "cliente": campanhas[0] if (pat_id_alvo is not None and campanhas) else None,
        "resumo": {
            "total_clientes": len(campanhas),
            "visualizacoes": views_totais,
            "cliques": cliques_totais,
            "ctr_percent": ctr_percent,
            "alcance_unico": len(tokens_unicos),
            "tempo_medio_seg": tempo_medio_seg,
            "tempo_total_seg": tempo_total_seg,
            "amostras_tempo": len(dwell_durs),
            "eventos_registrados_views": ev_views,
            "eventos_registrados_cliques": ev_cliques,
            "tem_historico_legado": bool(periodo == "tudo" and hist_views > ev_views),
            "acoes": acoes,
            "origens": origens,
            "cidades_alcancadas": cidades_alcancadas,
            "serie_diaria": serie_diaria,
        },
    })


@app.route("/api/mesa/patrocinadores", methods=["GET", "POST"])
def api_mesa_patrocinadores():
    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        nome = (data.get("nome") or "").strip()[:120]
        if not nome:
            conn.close()
            return jsonify({"ok": False, "error": "Informe o nome do patrocinador."}), 400
        pat_id = data.get("id")
        segmento = (data.get("segmento") or "pet_shop").strip()[:60]
        cidade = (data.get("cidade") or "Cascavel").strip()[:80] or "Cascavel"
        estado = (data.get("estado") or "PR").strip().upper()[:2] or "PR"
        bairro = (data.get("bairro") or "").strip()[:80]
        endereco = (data.get("endereco") or "").strip()[:220]
        wa_bruto = (data.get("whatsapp") or "").strip()
        whatsapp = normalizar_telefone(wa_bruto) or re.sub(r"\D", "", wa_bruto)[:15]
        whatsapp_url = gerar_link_whatsapp(whatsapp, f"Olá! Vi sua empresa ({nome}) no Voz dos Pets Brasil.") if whatsapp else ""
        site_url = (data.get("site_url") or "").strip()[:300]
        titulo_campanha = (data.get("titulo_campanha") or "").strip()[:140]
        descricao = (data.get("descricao") or "").strip()[:320]
        tag_selo = (data.get("tag_selo") or "PATROCINADOR").strip()[:40] or "PATROCINADOR"
        logo_data = (data.get("logo_data") or "").strip()[:800000]
        banner_data = (data.get("banner_data") or "").strip()[:1200000]
        for img_v in (logo_data, banner_data):
            if img_v and not (img_v.startswith("data:image/") or img_v.startswith("/") or img_v.startswith("http")):
                conn.close()
                return jsonify({"ok": False, "error": "Formato de imagem inválido."}), 400
        mostrar_minicards = 1 if data.get("mostrar_minicards", True) else 0
        mostrar_ocorrencias = 1 if data.get("mostrar_ocorrencias", True) else 0
        intervalo_ocorrencias = max(10, min(50, int(data.get("intervalo_ocorrencias") or 15)))
        intervalo_minicards = max(10, min(50, int(data.get("intervalo_minicards") or 15)))
        ativo = 1 if data.get("ativo", True) else 0
        ordem = int(data.get("ordem") or 0)
        lat = float(data.get("lat") or 0)
        lng = float(data.get("lng") or 0)
        try:
            ong_id_p = int(data.get("ong_id") or 0)
        except (TypeError, ValueError):
            ong_id_p = 0
        plano_tipo_p, vig_padrao_p = _normalizar_plano_parceiro(data.get("plano_tipo"))
        try:
            vigencia_meses_p = max(6, min(24, int(data.get("vigencia_meses") or vig_padrao_p)))
        except (TypeError, ValueError):
            vigencia_meses_p = vig_padrao_p
        ong_nome_p = ""
        ong_admin_tok_p = ""
        modo_req_p = (data.get("apadrinhamento_modo") or "").strip().lower()
        comp_mant_p = (data.get("comprovante_mantenedor") or "").strip()[:220]
        if _eh_patrocinador_master(modo_req_p, tag_selo, cidade):
            modo_req_p = "patrocinador_master"
            cidade = "Todas"
            estado = "BR"
            bairro = ""
            endereco = ""
            ong_id_p = 0
        elif modo_req_p == "causa_cidade":
            ong_id_p = 0
        elif ong_id_p > 0:
            ong_r = cur.execute("SELECT id, nome, admin_token FROM ongs WHERE id = ?", (ong_id_p,)).fetchone()
            if ong_r:
                ong_nome_p = ong_r["nome"]
                ong_admin_tok_p = (ong_r["admin_token"] or "").strip()
            else:
                ong_id_p = 0
        apadrinhamento_p, tag_selo, teto_mensal_p = _padronizar_categoria_e_selo_parceiro(
            modo_req_p, tag_selo, ong_id_p, data.get("teto_mensal_rs")
        )
        if apadrinhamento_p == "mantenedor_ong":
            if ong_id_p <= 0:
                conn.close()
                return jsonify({"ok": False, "error": "Vitrine Mantenedor exige selecionar uma ONG homologada vinculada."}), 400
            if len(comp_mant_p) < 3:
                conn.close()
                return jsonify({
                    "ok": False,
                    "error": "Trava anti-jeitinho: informe a comprovação/referência do apoio externo (>= R$ 1.000/mês) para liberar a Vitrine Mantenedor (Teto R$ 150/mês)."
                }), 400
        elif apadrinhamento_p == "ong_especifica" and ong_id_p <= 0:
            conn.close()
            return jsonify({"ok": False, "error": "Selecione a ONG homologada para a modalidade Apadrinhar ONG (70/30)."}), 400
        data_venc_p = _calcular_data_vencimento_plano(vigencia_meses_p, data.get("data_vencimento"))
        if modo_req_p == "patrocinador_master":
            ponto_seguro_pat = 0
            leitor_chip_pat = 0
            atend_24h_pat = 0
        else:
            ponto_seguro_pat = 1 if data.get("ponto_seguro_mediacao") else 0
            leitor_chip_pat = 1 if data.get("possui_leitor_microchip") else 0
            atend_24h_pat = 1 if data.get("atendimento_24h") else 0
        exibir_texto_rodape = 1 if data.get("exibir_texto_rodape") else 0

        if pat_id and str(pat_id).isdigit():
            cur.execute("""
                UPDATE patrocinadores_campanhas
                SET nome=?, segmento=?, cidade=?, estado=?, bairro=?, endereco=?, whatsapp=?, whatsapp_url=?, site_url=?,
                    titulo_campanha=?, descricao=?, tag_selo=?, logo_data=?, banner_data=?,
                    mostrar_minicards=?, mostrar_ocorrencias=?, intervalo_ocorrencias=?,
                    intervalo_minicards=?, ativo=?, ordem=?, lat=?, lng=?,
                    ong_id=?, ong_nome=?, plano_tipo=?, vigencia_meses=?, data_vencimento=?,
                    apadrinhamento_modo=?, comprovante_mantenedor=?, teto_mensal_rs=?,
                    ponto_seguro_mediacao=?, possui_leitor_microchip=?, atendimento_24h=?,
                    exibir_texto_rodape=?,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                nome, segmento, cidade, estado, bairro, endereco, whatsapp, whatsapp_url, site_url,
                titulo_campanha, descricao, tag_selo, logo_data, banner_data,
                mostrar_minicards, mostrar_ocorrencias, intervalo_ocorrencias,
                intervalo_minicards, ativo, ordem, lat, lng,
                ong_id_p, ong_nome_p, plano_tipo_p, vigencia_meses_p, data_venc_p,
                apadrinhamento_p, comp_mant_p, teto_mensal_p,
                ponto_seguro_pat, leitor_chip_pat, atend_24h_pat,
                exibir_texto_rodape,
                int(pat_id)
            ))
            novo_id = int(pat_id)
        else:
            cur.execute("""
                INSERT INTO patrocinadores_campanhas (
                    nome, segmento, cidade, estado, bairro, endereco, whatsapp, whatsapp_url, site_url,
                    titulo_campanha, descricao, tag_selo, logo_data, banner_data,
                    mostrar_minicards, mostrar_ocorrencias, intervalo_ocorrencias,
                    intervalo_minicards, ativo, ordem, lat, lng,
                    ong_id, ong_nome, plano_tipo, vigencia_meses, data_vencimento,
                    apadrinhamento_modo, comprovante_mantenedor, teto_mensal_rs,
                    ponto_seguro_mediacao, possui_leitor_microchip, atendimento_24h,
                    exibir_texto_rodape
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                nome, segmento, cidade, estado, bairro, endereco, whatsapp, whatsapp_url, site_url,
                titulo_campanha, descricao, tag_selo, logo_data, banner_data,
                mostrar_minicards, mostrar_ocorrencias, intervalo_ocorrencias,
                intervalo_minicards, ativo, ordem, lat, lng,
                ong_id_p, ong_nome_p, plano_tipo_p, vigencia_meses_p, data_venc_p,
                apadrinhamento_p, comp_mant_p, teto_mensal_p,
                ponto_seguro_pat, leitor_chip_pat, atend_24h_pat,
                exibir_texto_rodape
            ))
            novo_id = cur.lastrowid

        try:
            lead_id_conv = int(data.get("lead_id") or 0)
        except (TypeError, ValueError):
            lead_id_conv = 0
        if lead_id_conv > 0:
            _ensure_leads_parceiros_table(cur)
            cur.execute("UPDATE leads_parceiros SET status = 'aprovado' WHERE id = ?", (lead_id_conv,))

        if ativo == 1 and ong_id_p > 0 and ong_admin_tok_p:
            try:
                cod_not_pat = f"pat_ong:{novo_id}:{ong_id_p}"
                ja_not = cur.execute(
                    "SELECT 1 FROM notificacoes_usuario WHERE autor_token = ? AND codigo_extra = ? LIMIT 1",
                    (ong_admin_tok_p, cod_not_pat),
                ).fetchone()
                if not ja_not:
                    agora_n = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    tit_pat = f"Novo Apoiador Oficial na sua ONG: {nome}"
                    msg_pat = (
                        f"O patrocinador {nome} foi ativado no plano "
                        f"{'Anual (12 meses)' if plano_tipo_p == 'anual' else 'Semestral (6 meses)'} "
                        f"para apoiar a {ong_nome_p} e já aparece na sua Página Pública da ONG."
                    )
                    cur.execute("""
                        INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                        VALUES (?, 'parceiro_ativo_ong', ?, ?, ?, ?, 0, ?)
                    """, (ong_admin_tok_p, tit_pat, msg_pat, cod_not_pat, str(ong_id_p), agora_n))
            except Exception:
                pass
        conn.commit()
        row = dict(cur.execute("SELECT * FROM patrocinadores_campanhas WHERE id=?", (novo_id,)).fetchone())
        escassez = _calcular_escassez_mercado(cur)
        conn.close()
        return jsonify({"ok": True, "patrocinador": row, "escassez": escassez}), 201

    rows = [dict(r) for r in cur.execute("SELECT * FROM patrocinadores_campanhas ORDER BY ativo DESC, ordem ASC, id DESC").fetchall()]
    escassez = _calcular_escassez_mercado(cur)
    conn.close()
    return jsonify({"ok": True, "patrocinadores": rows, "escassez": escassez})


@app.route("/api/mesa/patrocinadores/<int:pat_id>/toggle", methods=["POST"])
def api_mesa_patrocinador_toggle(pat_id):
    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)
    row = cur.execute("SELECT ativo FROM patrocinadores_campanhas WHERE id=?", (pat_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "Patrocinador não encontrado."}), 404
    novo = 0 if int(row["ativo"] or 0) == 1 else 1
    cur.execute("UPDATE patrocinadores_campanhas SET ativo=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (novo, pat_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": pat_id, "ativo": novo})


@app.route("/api/mesa/patrocinadores/<int:pat_id>", methods=["DELETE"])
def api_mesa_patrocinador_delete(pat_id):
    data = request.get_json(silent=True) or {}
    sync_parc = str(request.args.get("sync", "")).lower() in ("1", "true", "sim") or bool(data.get("sync_parceiros"))
    conn = get_db()
    cur = conn.cursor()
    _ensure_patrocinadores_table(cur)
    row = cur.execute("SELECT id, nome, cidade FROM patrocinadores_campanhas WHERE id=?", (pat_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "Patrocinador não encontrado."}), 404
    nome_p = (row["nome"] or "").strip()
    cid_p = _norm_cidade_rede(row["cidade"] or "")
    try:
        cur.execute("DELETE FROM patrocinadores_eventos WHERE patrocinador_id=?", (pat_id,))
    except Exception:
        pass
    cur.execute("DELETE FROM patrocinadores_campanhas WHERE id=?", (pat_id,))
    espelhos_removidos = 0
    if sync_parc and nome_p:
        cands = cur.execute(
            "SELECT id, cidade FROM parceiros WHERE LOWER(TRIM(COALESCE(nome, ''))) = LOWER(TRIM(?))",
            (nome_p,),
        ).fetchall()
        for c in cands:
            if not cid_p or _norm_cidade_rede(c["cidade"] or "") == cid_p:
                cur.execute("DELETE FROM parceiro_produtos WHERE parceiro_id=?", (c["id"],))
                cur.execute("DELETE FROM parceiros WHERE id=?", (c["id"],))
                espelhos_removidos += 1
    conn.commit()
    conn.close()
    msg_extra = f" (+ {espelhos_removidos} pino(s) espelhado(s) removido(s) do Mapa/Comercial)" if espelhos_removidos else ""
    return jsonify({"ok": True, "id": pat_id, "espelhos_removidos": espelhos_removidos, "mensagem": f"Patrocinador '{nome_p}' excluído{msg_extra}."})


# =====================================================================
# REDE DE PROTETORES E HISTÓRIAS DE RESGATE DE CASCAVEL (v3.11.9)
# =====================================================================
def _anexar_apoios_rede(cur, itens, tipo_alvo, autor_token):
    """Anexa total_apoios e apoiado_por_mim consultando apoios_rede."""
    if not itens:
        return
    cur.execute(
        "SELECT alvo_id, COUNT(*) as total FROM apoios_rede WHERE tipo_alvo = ? GROUP BY alvo_id",
        (tipo_alvo,),
    )
    tot_map = {int(r["alvo_id"]): int(r["total"]) for r in cur.fetchall()}
    meus_set = set()
    tok = (autor_token or "").strip()
    if tok:
        cur.execute(
            "SELECT alvo_id FROM apoios_rede WHERE tipo_alvo = ? AND autor_token = ?",
            (tipo_alvo, tok),
        )
        meus_set = {int(r["alvo_id"]) for r in cur.fetchall()}
    for item in itens:
        aid = int(item["id"])
        item["total_apoios"] = tot_map.get(aid, 0)
        item["apoiado_por_mim"] = aid in meus_set


def _processar_apoio_rede(tipo_alvo, alvo_id):
    """Alterna e persiste apoio (curtida) em ONGs ou Protetores na tabela apoios_rede."""
    data = request.json or {}
    autor_token = (data.get("autor_token") or request.headers.get("X-User-Token") or "").strip()
    desapoiar = bool(data.get("desapoiar") or data.get("apoiando") is False or data.get("remover"))
    conn = get_db()
    cur = conn.cursor()
    if tipo_alvo == "ong":
        cur.execute("SELECT id FROM ongs WHERE id = ?", (alvo_id,))
    else:
        cur.execute("SELECT id FROM usuarios WHERE id = ?", (alvo_id,))
    if not cur.fetchone():
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404

    if desapoiar:
        if autor_token:
            cur.execute(
                "DELETE FROM apoios_rede WHERE tipo_alvo = ? AND alvo_id = ? AND autor_token = ?",
                (tipo_alvo, alvo_id, autor_token),
            )
        apoiando = False
    else:
        tok_efetivo = autor_token or f"anon_{uuid.uuid4().hex[:10]}"
        cur.execute(
            "INSERT OR IGNORE INTO apoios_rede (tipo_alvo, alvo_id, autor_token) VALUES (?, ?, ?)",
            (tipo_alvo, alvo_id, tok_efetivo),
        )
        apoiando = True

    cur.execute(
        "SELECT COUNT(*) as total FROM apoios_rede WHERE tipo_alvo = ? AND alvo_id = ?",
        (tipo_alvo, alvo_id),
    )
    row_tot = cur.fetchone()
    tot = int(row_tot["total"]) if row_tot else 0
    conn.commit()
    conn.close()
    return jsonify({
        "status": "ok",
        "tipo": tipo_alvo,
        "id": alvo_id,
        "total_apoios": tot,
        "apoiando": apoiando,
    })


@app.route("/api/protetores/<int:protetor_id>/apoiar", methods=["POST"])
def api_apoiar_protetor(protetor_id):
    return _processar_apoio_rede("protetor", protetor_id)


@app.route("/api/protetores", methods=["GET"])
def listar_protetores():
    """
    Lista protetores independentes e ONGs cadastrados na Rede Alerta Pet Brasil.
    Suporta filtro opcional ?cidade=<nome> (omitir ou 'todas' lista todos).
    """
    cidade_param = (request.args.get("cidade") or "").strip()
    autor_token = (request.args.get("autor_token") or request.headers.get("X-User-Token") or "").strip()
    cidade_norm = _norm_cidade_rede(cidade_param) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, autor_token, nome, whatsapp, bairro, cidade, foto_url, tipo_perfil, bio, instagram, chave_pix, total_resgates, verificado, ong_id, ong_nome, verificado_ong
        FROM usuarios
        WHERE tipo_perfil IN ('protetor', 'ong') AND (verificado_ong = 1 OR verificado = 1)
        ORDER BY verificado_ong DESC, verificado DESC, id ASC
    """)
    protetores = [
        dict(row) for row in cur.fetchall()
        if (not cidade_norm) or (_norm_cidade_rede(row["cidade"] or "Cascavel") == cidade_norm)
    ]
    
    # Para cada protetor, busca os animais cadastrados (resgates e adoções)
    for p in protetores:
        p["instagram"] = ""
        p["chave_pix"] = ""
        token = p["autor_token"]
        cur.execute("""
            SELECT id, titulo, tipo, status_pet, foto_url, especie, porte, bairro, descricao, created_at
            FROM alertas
            WHERE autor_token = ? AND ativo = 1 AND pilar = 'pet'
              AND pet_pai_id IS NULL
              AND COALESCE(tipo, '') NOT IN ('pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
            ORDER BY id DESC LIMIT 6
        """, (token,))
        p["animais"] = [dict(a) for a in cur.fetchall()]
        p["total_adocao"] = sum(1 for a in p["animais"] if a.get("tipo") == "pet_adocao")
    _anexar_apoios_rede(cur, protetores, "protetor", autor_token)

    conn.close()
    return jsonify({"protetores": protetores})


_ESTEIRA_CAPAS_OFICIAIS = [
    {"titulo": "Cão e Gato Laranja", "url": "/static/capas_oficiais/banner_01_cao_e_gato_laranja.webp"},
    {"titulo": "Cães no Parque", "url": "/static/capas_oficiais/banner_02_caes_no_parque.webp"},
    {"titulo": "Gatos ao Sol", "url": "/static/capas_oficiais/banner_03_gatos_laranja_ao_sol.webp"},
    {"titulo": "Aquário & Peixes", "url": "/static/capas_oficiais/banner_04_aquario_peixes_coloridos.webp"},
    {"titulo": "Aves & Pássaros", "url": "/static/capas_oficiais/banner_05_aves_passaros.webp"},
    {"titulo": "Coelhos no Jardim", "url": "/static/capas_oficiais/banner_06_coelhos_jardim.webp"},
    {"titulo": "Cavalos no Campo", "url": "/static/capas_oficiais/banner_07_cavalos_campo.webp"},
    {"titulo": "Roedores & Hamsters", "url": "/static/capas_oficiais/banner_08_roedores_fofos.webp"},
    {"titulo": "Répteis & Tartarugas", "url": "/static/capas_oficiais/banner_09_repteis_tartaruga.webp"},
    {"titulo": "Capivaras no Lago", "url": "/static/capas_oficiais/banner_10_capivaras_lago.webp"},
]

_ESTEIRA_CAMPANHAS_OFICIAIS = [
    ("inst_02_incluir_ocorrencia", "Como Funciona", "Cadastre facilmente no botão Incluir", "Na aba Início escolha Perdidos, Resgate, Adoção (inclusive ninhada) ou Denúncia sigilosa."),
    ("01_esperanca_reencontro", "Campanha Oficial", "Esperança e Reencontro", "Cada avistamento marcado no Mapa do Rastro acende um novo caminho de volta para casa."),
    ("inst_01_farejar_pet", "Como Funciona", "Encontre o pet com o Farejar Pet", "Filtre por espécie, porte, cor e bairro na aba Pets para localizar exatamente o animal perdido."),
    ("02_animal_comunitario_lei", "Proteção Animal", "Animal Comunitário tem lei que o protege", "Amparado pela Lei PR 17.422/12. Maus-tratos ou abandono são crimes com pena de 2 a 5 anos (Lei nº 14.064/20)."),
    ("05_escudo_antigolpe_pix", "Segurança", "Escudo Antigolpe: nunca pague antes de ver o animal", "O Alerta Pet não aconselha nem intermedia pagamentos. Nunca faça Pix ou transferência antecipada antes de ver e ter o pet em mãos."),
    ("inst_03_marcar_onde_vi", "Como Funciona", "Viu na rua? Toque em Marcar Onde Vi", "Registre o avistamento com foto e GPS: cada ponto constrói o Mapa do Rastro até o tutor."),
    ("07_entrega_segura_local_publico", "Segurança", "Escolha sempre um local público", "Combine pontos movimentados durante o dia ou peça apoio de um protetor ou ONG local."),
    ("15_coleira_identificacao", "Prevenção", "Plaquinha de identificação encurta a saudade", "Mantenha coleira com telefone atualizado, portões revisados e ficha pronta no Alerta Pet Brasil."),
    ("inst_04_mapa_gps", "Como Funciona", "Acompanhe tudo no Mapa com GPS", "Alterne entre pinos de Pets perdidos ou resgatados, ONGs cadastradas e Empresas Parceiras."),
    ("08_maus_tratos_cadeia_lei", "Lei Federal", "Maltratar ou abandonar animais é crime", "A Lei Federal nº 14.064/20 prevê reclusão de 2 a 5 anos, multa e perda da guarda."),
    ("10_nao_abandone_nunca", "Conscientização", "Quem olha com lealdade nunca merece ficar para trás", "Mudanças ou imprevistos não justificam abandono. Busque apoio ou adoção responsável no app."),
    ("inst_05_patinha_atenta", "Como Funciona", "Ative a Patinha Atenta com avisos por voz", "A patinha amarela flutua sobre a tela e avisa por voz se houver pet perdido próximo à sua rota."),
    ("11_adote_sem_raca_definida", "Adoção", "Multiplique esse amor adotando um pet de rua", "Milhares de cães e gatos esperam apenas uma chance real de retribuir carinho em dobro."),
    ("12_adote_transforme_uma_vida", "Adoção", "Adotar muda o mundo inteiro dele", "Descubra cães, gatos e ninhadas esperando um lar definitivo, seguro e responsável perto de você."),
    ("inst_06_alerta_climatico", "Como Funciona", "Proteja seu companheiro com o Alerta Climático", "Receba alertas vermelhos e laranjas de chuva forte, calor extremo ou frio intenso no seu estado."),
    ("16_alerta_climatico_protecao_pets", "Clima & Cuidados", "Sol forte, chuva ou frio intenso castigam", "Acompanhe os alertas climáticos estaduais no aplicativo e garanta água fresca, sombra e abrigo seco."),
    ("17_apoie_ongs_protetores", "Rede de Apoio", "Por trás de cada resgate há protetores", "Conheça protetores e ONGs locais, apoie com ração ou lar temporário e fortaleça a rede da sua cidade."),
    ("465_01_reencontro", "Campanha Oficial", "Quem ama nunca desiste do reencontro", "Cada aviso na rua aproxima o retorno de quem faz parte da família."),
    ("03_rede_colaborativa_nacional", "Rede Solidária", "Um olhar atento pode devolver um sorriso", "Tutores, voluntários e protetores unidos no Alerta Pet Brasil para buscar, resgatar e reunir vidas."),
    ("04_patinha_atenta_transito", "Mobilidade", "Quem circula pela cidade vê mais longe", "Com a Patinha Atenta, quem roda pelas ruas ajuda a localizar animais desaparecidos rapidamente."),
    ("465_07_entrega_segura", "Segurança", "Entrega segura em ponto público movimentado", "Prefira locais movimentados durante o dia para reconhecer e entregar o animal com tranquilidade."),
    ("06_chantagem_e_crime_190", "Lei Penal", "Exigir dinheiro para devolver pet é crime", "Extorsão e retenção indevida dão cadeia. Guarde mensagens, denuncie no app e acione o 190."),
    ("09_denuncia_falsa_e_crime", "Responsabilidade", "Denúncia falsa também é crime previsto em lei", "Cada alerta mobiliza voluntários reais na rua. Falsa comunicação atrapalha resgates urgentes."),
    ("465_08_maus_tratos_lei", "Lei Federal", "Maus-tratos ou abandono dá cadeia", "Lei Federal nº 14.064/20 prevê reclusão de 2 a 5 anos, multa e proibição da guarda."),
    ("13_castracao_e_vacinacao", "Saúde Pet", "Castração e vacinação em dia é amor", "Prevenir doenças, evitar crias indesejadas e reduzir fugas começa com cuidado dentro de casa."),
    ("14_proibicao_venda_animais", "Adoção Responsável", "Vida não se compra: adote com amor", "Um companheiro não é mercadoria. No Alerta Pet Brasil incentivamos a adoção responsável e gratuita."),
    ("465_09_identificacao_coleira", "Prevenção", "Identificação salva em minutos", "Mantenha a coleira com telefone atualizado e ficha pronta no aplicativo."),
    ("18_gatos_tela_e_cuidado", "Proteção Felina", "Tela na janela salva gatos de fugas e quedas", "Gatos curiosos exploram janelas e sacadas sem medo. Telar garante segurança e vida longa."),
    ("19_marque_onde_vi_rastro", "Colaboração", "Não passe direto: marque onde viu", "Mesmo sem conseguir resgatar na hora, registrar o ponto com foto cria o rastro exato para o tutor."),
    ("465_11_adote_pet_de_rua", "Adoção", "Adote um pet de rua e transforme uma vida", "Multiplicar amor começa dando uma chance real a quem espera por um lar."),
    ("20_alerta_pet_amigo_do_seu_pet", "Alerta Pet Brasil", "O amigo do seu pet em cada cidade", "Busca colaborativa de perdidos, resgates, adoção responsável e proteção animal em um só lugar."),
]

_ESTEIRA_EPOCH_INICIO = 1796950000  # 2026-12-10 ~21:46 UTC (referência fixa da fila)
_ESTEIRA_INTERVALO_SEG = 7200       # 2 em 2 horas em fila circular sequencial


def _obter_esteira_oficial():
    agora = time.time()
    decorrido = max(0.0, agora - _ESTEIRA_EPOCH_INICIO)
    ciclo_atual = int(decorrido // _ESTEIRA_INTERVALO_SEG)
    resto_ciclo = int(decorrido % _ESTEIRA_INTERVALO_SEG)
    total = len(_ESTEIRA_CAMPANHAS_OFICIAIS)

    def _item_formatado(pos_janela):
        idx = (ciclo_atual - pos_janela) % total
        slug, cat, titulo, desc = _ESTEIRA_CAMPANHAS_OFICIAIS[idx]
        idade_seg = resto_ciclo if pos_janela == 0 else (resto_ciclo + pos_janela * _ESTEIRA_INTERVALO_SEG)
        if idade_seg < 120:
            tempo_lbl = "Agora"
        elif idade_seg < 3600:
            tempo_lbl = f"há {idade_seg // 60} min"
        elif idade_seg < 86400:
            tempo_lbl = f"há {idade_seg // 3600}h"
        else:
            tempo_lbl = f"há {idade_seg // 86400}d"
        return {
            "id": f"of_{idx + 1}_{slug}",
            "ordem_fila": idx + 1,
            "total_fila": total,
            "categoria": cat,
            "titulo": titulo,
            "descricao": desc,
            "foto_url": f"/static/campanhas_oficiais/{slug}.webp",
            "autor_token": "alerta_pet_brasil_oficial",
            "autor_nome": "Alerta Pet Brasil",
            "tempo_label": tempo_lbl,
            "eh_oficial": True,
        }

    feed_ativos = [_item_formatado(k) for k in range(min(12, total))]
    catalogo_completo = [_item_formatado(k) for k in range(total)]
    proximo_em_min = max(1, (_ESTEIRA_INTERVALO_SEG - resto_ciclo) // 60)
    return {
        "ok": True,
        "intervalo_horas": 2,
        "ciclo_atual": ciclo_atual,
        "proximo_em_min": proximo_em_min,
        "capas": _ESTEIRA_CAPAS_OFICIAIS,
        "feed_ativos": feed_ativos,
        "catalogo_completo": catalogo_completo,
        "perfil": {
            "autor_token": "alerta_pet_brasil_oficial",
            "nome": "Alerta Pet Brasil",
            "tipo_perfil": "institucional",
            "cidade": "",
            "bairro": "",
            "foto_url": "/static/patinha_amarela_vazada.png",
            "verificado": 1,
            "bio": (
                "O Alerta Pet Brasil nasceu da convicção de que quem está nas ruas todos os dias pode transformar a angústia de um desaparecimento em esperança real de reencontro.\n\n"
                "Um cão ou um gato não entende o mundo pela aparência nem pelo interesse; eles conhecem apenas a lealdade e o afeto. Quando um companheiro escapa ou fica sozinho na calçada, cada olhar atento na vizinhança faz diferença.\n\n"
                "Nossos princípios são inegociáveis:\n"
                "• Respeito absoluto à vida e combate firme contra maus-tratos e abandono.\n"
                "• Defesa da adoção responsável, gratuita e consciente — somos a favor da adoção e do cuidado digno para cada animal.\n"
                "• União entre tutores, protetores independentes, ONGs, veterinários, motoristas e comércios amigos.\n"
                "• Informação segura, proteção contra golpes e uso responsável da tecnologia com a Patinha Atenta e o Mapa do Rastro.\n\n"
                "Nosso propósito é encurtar distâncias, fortalecer quem protege quem não pode pedir ajuda sozinho e ajudar cada bichinho a voltar em segurança para sua família."
            ),
        },
    }


@app.route("/api/oficial/esteira", methods=["GET"])
def api_oficial_esteira():
    """Retorna a fila circular ordenada (2 em 2h) de folders oficiais + 10 capas de perfil."""
    resp = make_response(jsonify(_obter_esteira_oficial()), 200)
    resp.headers["Cache-Control"] = "public, max-age=120"
    return resp


def _parse_carrossel_fotos(raw_json, fallback_foto="", max_itens=10):
    """Lê lista JSON de fotos (até max_itens: 4 para pet/doação, 10 para Carrossel)."""
    try:
        lim = max(1, min(10, int(max_itens or 10)))
    except (TypeError, ValueError):
        lim = 10
    fotos = []
    if raw_json:
        try:
            arr = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
            if isinstance(arr, list):
                for item in arr:
                    if isinstance(item, dict):
                        u = str(item.get("url") or "").strip()[:350000]
                    else:
                        u = str(item or "").strip()[:350000]
                    if u and (u.startswith("/static/") or u.startswith("http") or u.startswith("data:image/")) and u not in fotos:
                        fotos.append(u)
                    if len(fotos) >= lim:
                        break
        except Exception:
            pass
    fb = str(fallback_foto or "").strip()[:350000]
    if fb and (fb.startswith("/static/") or fb.startswith("http") or fb.startswith("data:image/")) and fb not in fotos and len(fotos) < lim:
        fotos.insert(0, fb)
    return fotos[:lim]


def _aplicar_limite_5_marcacoes_pet(cur, pet_id):
    """Mantém automaticamente até as 5 marcações aprovadas mais recentes de Banho & Tosa por animal."""
    try:
        pid = int(pet_id or 0)
    except (TypeError, ValueError):
        return
    if pid <= 0:
        return
    keep_rows = cur.execute("""
        SELECT id FROM estetica_pet_marcacoes
        WHERE pet_id = ? AND status = 'aprovada'
        ORDER BY id DESC LIMIT 5
    """, (pid,)).fetchall()
    keep_ids = [int(r["id"]) for r in keep_rows]
    if len(keep_ids) < 5:
        return
    placeholders = ",".join("?" * len(keep_ids))
    cur.execute(
        f"DELETE FROM estetica_pet_marcacoes WHERE pet_id = ? AND status = 'aprovada' AND id NOT IN ({placeholders})",
        (pid, *keep_ids),
    )


def _obter_marcacoes_estetica_por_pets(cur, pet_ids):
    """Retorna mapa {pet_id: [...]} com até 5 marcações aprovadas mais recentes por animal."""
    ids = []
    for x in (pet_ids or []):
        try:
            xi = int(x or 0)
            if xi > 0 and xi not in ids:
                ids.append(xi)
        except (TypeError, ValueError):
            pass
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = cur.execute(f"""
        SELECT m.id, m.alerta_carrossel_id, m.estetica_id,
               COALESCE(NULLIF(ep.nome, ''), m.estetica_nome) AS estetica_nome,
               COALESCE(ep.foto_url, '') AS estetica_foto,
               m.pet_id, m.foto_url, m.legenda, m.created_at, m.respondida_em
        FROM estetica_pet_marcacoes m
        JOIN esteticas_pet ep ON ep.id = m.estetica_id
        WHERE m.pet_id IN ({placeholders})
          AND m.status = 'aprovada'
          AND ep.status = 'aprovada'
        ORDER BY m.id DESC
    """, ids).fetchall()
    out = {}
    for r in rows:
        pid = int(r["pet_id"])
        lst = out.setdefault(pid, [])
        if len(lst) >= 5:
            continue
        lst.append({
            "id": int(r["id"]),
            "alerta_carrossel_id": int(r["alerta_carrossel_id"] or 0),
            "estetica_id": int(r["estetica_id"]),
            "estetica_nome": r["estetica_nome"] or "Estética Animal",
            "estetica_foto": r["estetica_foto"] or "",
            "foto_url": r["foto_url"] or "",
            "legenda": r["legenda"] or "",
            "created_at": r["created_at"] or "",
        })
    return out


def _normalizar_fotos_pet_payload(data, fotos_existentes=None, limite=4):
    """Normaliza até `limite` (padrão 4) fotos enviadas em `fotos` ou `foto_url`. Foto[0] vira capa (`foto_url`)."""
    lim = max(1, min(10, int(limite or 3)))
    fotos = []
    raw_lista = data.get("fotos")
    if isinstance(raw_lista, list):
        for item in raw_lista:
            u = str(item.get("url") if isinstance(item, dict) else (item or "")).strip()[:350000]
            if u and (u.startswith("/static/") or u.startswith("http") or u.startswith("data:image/")):
                if u.startswith("data:image/"):
                    u = _converter_data_image_para_upload_webp(u, prefixo="pet", max_dim=1080, quality=78)
                if u and u not in fotos:
                    fotos.append(u)
            if len(fotos) >= lim:
                break
        capa = fotos[0] if fotos else ""
        return capa, fotos, (json.dumps(fotos, ensure_ascii=False) if fotos else "")
    foto_in = (data.get("foto_url") or "").strip()[:350000]
    if foto_in and not (foto_in.startswith("/static/") or foto_in.startswith("http") or foto_in.startswith("data:image/")):
        foto_in = ""
    if foto_in.startswith("data:image/"):
        foto_in = _converter_data_image_para_upload_webp(foto_in, prefixo="pet", max_dim=1080, quality=78)
    base = list(fotos_existentes or [])
    if foto_in:
        if foto_in in base:
            base.remove(foto_in)
        base.insert(0, foto_in)
    base = base[:lim]
    capa = base[0] if base else foto_in
    return capa, base, (json.dumps(base, ensure_ascii=False) if base else "")


def _consultar_animais_perfil_publico(cur, where_sql, params_tuple, offset_ani=0, limit_ani=12):
    """Consulta paginada e totais exatos das publicações públicas do perfil."""
    filtro_base = f"""
        {where_sql} AND ativo = 1 AND pilar = 'pet'
          AND pet_pai_id IS NULL
          AND COALESCE(sigiloso, 0) = 0
          AND COALESCE(status_moderacao, 'ativo') = 'ativo'
          AND COALESCE(tipo, '') NOT IN ('pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao', 'pet_denuncia_maustratos')
          AND NOT (COALESCE(tipo, '') = 'carrossel_passeio' AND COALESCE(expira_em, '') != '' AND datetime(expira_em) <= datetime('now'))
    """
    agg = cur.execute(f"""
        SELECT COUNT(*) AS total_animais,
               COALESCE(SUM(CASE WHEN tipo = 'pet_adocao' OR status_pet = 'adocao' THEN 1 ELSE 0 END), 0) AS total_adocao
        FROM alertas
        WHERE {filtro_base}
    """, params_tuple).fetchone()
    total_animais = int(agg["total_animais"] or 0) if agg else 0
    total_adocao = int(agg["total_adocao"] or 0) if agg else 0
    cur.execute(f"""
        SELECT id, pilar, autor_token, autor_nome, titulo, tipo, status_pet, subtipo_evento, foto_url, especie, raca, cor, porte, sexo,
               faixa_etaria, castrado, vacinado, ficha_pet_json, bairro, cidade, estado, descricao, created_at, ativo,
               quantidade_adocao, ninhada_itens_json, ultimo_avistamento_at, ultimo_avistamento_bairro, lat, lng,
               carrossel_fotos_json, COALESCE(entidade_tipo, '') as entidade_tipo, COALESCE(entidade_id, 0) as entidade_id,
               COALESCE(expira_em, '') as expira_em,
               COALESCE(resgate_origem, 'rua') as resgate_origem,
               COALESCE(maus_tratos_bo, '') as maus_tratos_bo,
               COALESCE(maus_tratos_validado, 0) as maus_tratos_validado
        FROM alertas
        WHERE {filtro_base}
        ORDER BY id DESC
        LIMIT ? OFFSET ?
    """, (*params_tuple, limit_ani, offset_ani))
    animais = []
    for a_row in cur.fetchall():
        d_a = dict(a_row)
        d_a["pilar"] = d_a.get("pilar") or "pet"
        d_a["ninhada_itens"] = _parse_ninhada_itens(d_a.get("ninhada_itens_json"))
        d_a["ficha_pet"] = _parse_ficha_pet(d_a.get("ficha_pet_json"), incluir_privados=False)
        d_a.pop("ficha_pet_json", None)
        lim_f_a = 10 if d_a.get("tipo") == "carrossel_passeio" else 4
        fotos_a = _parse_carrossel_fotos(d_a.get("carrossel_fotos_json"), d_a.get("foto_url"), max_itens=lim_f_a)
        d_a["fotos"] = fotos_a
        d_a["carrossel_fotos"] = fotos_a if (d_a.get("tipo") == "carrossel_passeio" or len(fotos_a) > 1) else []
        animais.append(d_a)
    tem_mais = (offset_ani + len(animais)) < total_animais
    return animais, total_animais, total_adocao, tem_mais


def _rotulo_badge_perfil_publico(protetor):
    tipo_p = str(protetor.get("tipo_perfil") or "tutor").strip().lower()
    eh_verif = int(protetor.get("verificado") or 0) == 1
    if protetor.get("autor_token") == "alerta_pet_brasil_oficial":
        return "Perfil Oficial"
    cats_raw = [s.strip().lower() for s in str(protetor.get("categorias_perfil") or "").split(",") if s.strip()]
    rotulos = []
    if tipo_p == "ong":
        rotulos.append("ONG")
    for c in cats_raw:
        if c in _CATS_PERFIL_ROTULOS:
            lbl = _CATS_PERFIL_ROTULOS[c]
            if lbl not in rotulos:
                rotulos.append(lbl)
    if rotulos:
        return " • ".join(rotulos)
    if tipo_p == "protetor" or eh_verif:
        return "Protetor"
    if tipo_p == "aquarista":
        return "Aquarista"
    if tipo_p == "voluntario":
        return "Voluntário"
    return "Tutor"


@app.route("/api/protetor/<identificador>", methods=["GET"])
def detalhe_protetor(identificador):
    """
    Página Pública do Protetor / Tutor: detalhes completos, bio, Meus Pets e galeria pública paginada.
    """
    try:
        offset_ani = max(0, int(request.args.get("offset", 0) or 0))
    except (TypeError, ValueError):
        offset_ani = 0
    try:
        limit_ani = max(1, min(50, int(request.args.get("limit", 12) or 12)))
    except (TypeError, ValueError):
        limit_ani = 12
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, autor_token, nome, whatsapp, bairro, cidade, foto_url, capa_url, tipo_perfil, COALESCE(categorias_perfil, '') AS categorias_perfil, bio, instagram, chave_pix, total_resgates, verificado, ong_id, COALESCE(verificado_ong, 0) AS verificado_ong, email
        FROM usuarios
        WHERE autor_token = ? OR id = ?
    """, (identificador, int(identificador) if identificador.isdigit() else -1))
    row = cur.fetchone()
    if not row:
        # Busca no banco de alertas pelo autor_token, id do alerta ou autor_nome para tutores comunitários
        cur.execute("""
            SELECT id, autor_token, autor_nome, contato, bairro, cidade, created_at
            FROM alertas
            WHERE (autor_token = ? OR id = ? OR autor_nome = ?)
              AND COALESCE(sigiloso, 0) = 0
              AND COALESCE(tipo, '') != 'pet_denuncia_maustratos'
            ORDER BY id DESC LIMIT 1
        """, (identificador, int(identificador) if identificador.isdigit() else -1, identificador))
        alerta_row = cur.fetchone()
        if alerta_row:
            al_dict = dict(alerta_row)
            t_nome = al_dict.get("autor_nome") or "Tutor"
            t_token = al_dict.get("autor_token") or identificador
            protetor = {
                "id": al_dict.get("id"),
                "autor_token": t_token,
                "nome": t_nome,
                "whatsapp": "",
                "bairro": al_dict.get("bairro") or "",
                "cidade": al_dict.get("cidade") or "Cascavel",
                "foto_url": "",
                "capa_url": "",
                "tipo_perfil": "tutor",
                "badge_perfil": "Tutor",
                "bio": "Participante da rede Voz dos Pets Brasil.",
                "instagram": "",
                "chave_pix": "",
                "total_resgates": 1,
                "verificado": 0,
                "eh_fundador": _eh_perfil_fundador(t_token, "", t_nome),
            }
            animais, tot_ani, tot_ado, tem_mais = _consultar_animais_perfil_publico(
                cur, "(autor_token = ? OR autor_nome = ?) AND COALESCE(entidade_tipo, '') IN ('', 'protetor')", (t_token, t_nome), offset_ani, limit_ani
            )
            protetor["animais"] = animais
            protetor["total_animais"] = tot_ani
            protetor["tem_mais"] = tem_mais
            protetor["offset"] = offset_ani
            protetor["limit"] = limit_ani
            cur.execute("""
                SELECT id, autor_token, nome, especie, raca, porte, sexo, cor, idade_texto, castrado, vacinado, observacoes, foto_url, COALESCE(fotos_json, '') AS fotos_json, status_ciclo, alerta_ativo_id, bairro, cidade, estado, ficha_pet_json, created_at, updated_at
                FROM meus_pets
                WHERE autor_token = ?
                ORDER BY CASE status_ciclo WHEN 'perdido' THEN 0 WHEN 'adocao' THEN 1 WHEN 'resgatado' THEN 2 WHEN 'seguro' THEN 3 ELSE 4 END, id DESC
            """, (t_token,))
            rows_mp_fb = cur.fetchall()
            marc_map_fb = _obter_marcacoes_estetica_por_pets(cur, [r["id"] for r in rows_mp_fb])
            protetor["meus_pets"] = []
            for mp_row in rows_mp_fb:
                d_mp = dict(mp_row)
                d_mp["autor_nome"] = protetor.get("nome") or "Tutor"
                d_mp["autor_verificado"] = int(bool(protetor.get("verificado")))
                d_mp["ficha_pet"] = _parse_ficha_pet(d_mp.get("ficha_pet_json"), incluir_privados=False)
                d_mp.pop("ficha_pet_json", None)
                fotos_mp_pub = _parse_carrossel_fotos(d_mp.get("fotos_json"), d_mp.get("foto_url"), max_itens=4)
                d_mp["fotos"] = fotos_mp_pub
                d_mp["carrossel_fotos"] = fotos_mp_pub if len(fotos_mp_pub) > 1 else []
                d_mp["marcacoes_estetica"] = marc_map_fb.get(d_mp["id"], [])
                protetor["meus_pets"].append(d_mp)
            protetor["total_adocao"] = tot_ado
            protetor["total_historico_resgates"] = max(1, tot_ani)
            conn.close()
            return jsonify({"protetor": protetor})
        conn.close()
        return jsonify({"error": "Protetor não encontrado."}), 404

    protetor = dict(row)
    protetor["instagram"] = ""
    protetor["chave_pix"] = ""
    token = protetor["autor_token"]
    email_priv = protetor.pop("email", "") or ""
    eh_fundador = _eh_perfil_fundador(token, email_priv, protetor.get("nome") or "")
    protetor["eh_fundador"] = eh_fundador
    if eh_fundador and token != "alerta_pet_brasil_oficial" and _bio_fundador_deve_atualizar(protetor.get("bio") or ""):
        protetor["bio"] = BIO_FUNDADOR_RIGOBERTO

    if token == "alerta_pet_brasil_oficial":
        est = _obter_esteira_oficial()
        protetor["nome"] = est["perfil"]["nome"]
        protetor["foto_url"] = "/static/patinha_amarela_vazada.png"
        protetor["cidade"] = est["perfil"]["cidade"]
        protetor["bairro"] = est["perfil"]["bairro"]
        protetor["whatsapp"] = ""
        protetor["chave_pix"] = ""
        protetor["verificado"] = 1
        protetor["bio"] = est["perfil"]["bio"]
        protetor["capas_perfil"] = est["capas"]
        protetor["campanhas_oficiais"] = est["catalogo_completo"]

    # LGPD Universal: jamais expõe WhatsApp/chave_pix abertos para Tutor, Voluntário ou conta comum não homologada
    tipo_p_pub = str(protetor.get("tipo_perfil") or "tutor").strip().lower()
    eh_ong_ou_prot_verif = (tipo_p_pub in ("ong", "protetor")) or (int(protetor.get("verificado") or 0) == 1)
    if not eh_ong_ou_prot_verif or token == "alerta_pet_brasil_oficial":
        protetor["whatsapp"] = ""
        protetor["chave_pix"] = ""
    protetor["badge_perfil"] = _rotulo_badge_perfil_publico(protetor)

    animais, tot_ani, tot_ado, tem_mais = _consultar_animais_perfil_publico(
        cur, "autor_token = ? AND COALESCE(entidade_tipo, '') IN ('', 'protetor')", (token,), offset_ani, limit_ani
    )
    nome_atual_u = (protetor.get("nome") or "").strip()
    if nome_atual_u and token != "alerta_pet_brasil_oficial":
        for _ani in animais:
            if not _ani.get("entidade_tipo") and (_ani.get("fonte_tipo") or "") != "imprensa":
                _ani["autor_nome"] = nome_atual_u
    protetor["animais"] = animais
    protetor["total_animais"] = tot_ani
    protetor["tem_mais"] = tem_mais
    protetor["offset"] = offset_ani
    protetor["limit"] = limit_ani

    viewer_token = (request.args.get("viewer_token") or request.args.get("autor_token") or "").strip()[:100]
    seg_count = cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguido_token = ?", (token,)).fetchone()[0]
    seg_out_count = cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguidor_token = ?", (token,)).fetchone()[0]
    eu_sigo = False
    if viewer_token and viewer_token != token:
        eu_sigo = bool(cur.execute(
            "SELECT 1 FROM seguidores_perfil WHERE seguidor_token = ? AND seguido_token = ? LIMIT 1",
            (viewer_token, token),
        ).fetchone())
    protetor["seguidores_count"] = int(seg_count or 0)
    protetor["seguindo_count"] = int(seg_out_count or 0)
    protetor["eu_sigo"] = eu_sigo

    familia_tokens = _obter_familia_tokens(cur, token)
    eh_autorizado_discreto = bool(viewer_token and (viewer_token == token or viewer_token in familia_tokens or eu_sigo))

    cur.execute("""
        SELECT id, autor_token, nome, especie, raca, porte, sexo, cor, idade_texto, castrado, vacinado, observacoes, foto_url, COALESCE(fotos_json, '') AS fotos_json, status_ciclo, alerta_ativo_id, bairro, cidade, estado, ficha_pet_json, COALESCE(visibilidade, 'discreto') AS visibilidade, created_at, updated_at
        FROM meus_pets
        WHERE autor_token = ?
        ORDER BY CASE status_ciclo WHEN 'perdido' THEN 0 WHEN 'adocao' THEN 1 WHEN 'resgatado' THEN 2 WHEN 'seguro' THEN 3 ELSE 4 END, id DESC
    """, (token,))
    rows_mp_main = cur.fetchall()
    marc_map_main = _obter_marcacoes_estetica_por_pets(cur, [r["id"] for r in rows_mp_main])
    protetor["meus_pets"] = []
    for mp_row in rows_mp_main:
        d_mp = dict(mp_row)
        vis_mp = str(d_mp.get("visibilidade") or "discreto").strip().lower()
        cyc_mp = str(d_mp.get("status_ciclo") or "seguro").strip().lower()
        if vis_mp == "discreto" and cyc_mp == "seguro" and not eh_autorizado_discreto:
            continue
        d_mp["autor_nome"] = protetor.get("nome") or "Tutor"
        d_mp["autor_verificado"] = int(bool(int(protetor.get("verificado") or 0) == 1 or int(protetor.get("verificado_ong") or 0) == 1 or token == "alerta_pet_brasil_oficial"))
        d_mp["ficha_pet"] = _parse_ficha_pet(d_mp.get("ficha_pet_json"), incluir_privados=False)
        d_mp.pop("ficha_pet_json", None)
        fotos_mp_pub = _parse_carrossel_fotos(d_mp.get("fotos_json"), d_mp.get("foto_url"), max_itens=4)
        d_mp["fotos"] = fotos_mp_pub
        d_mp["carrossel_fotos"] = fotos_mp_pub if len(fotos_mp_pub) > 1 else []
        d_mp["marcacoes_estetica"] = marc_map_main.get(d_mp["id"], [])
        protetor["meus_pets"].append(d_mp)

    protetor["total_adocao"] = tot_ado
    protetor["total_historico_resgates"] = max(protetor.get("total_resgates") or 0, tot_ani)

    conn.close()
    return jsonify({"protetor": protetor})


@app.route("/api/perfil/<target_token>/seguir", methods=["POST"])
def api_toggle_seguir_perfil(target_token):
    """Permite seguir ou deixar de seguir outro perfil da comunidade (ONG, Protetor, Tutor ou Aquarista)."""
    data = request.get_json(silent=True) or {}
    viewer_token = (data.get("autor_token") or "").strip()[:100]
    alvo = (target_token or "").strip()[:100]
    if not viewer_token or not alvo:
        return jsonify({"error": "Identificação ausente."}), 400
    if viewer_token == alvo:
        return jsonify({"error": "Você não precisa seguir seu próprio perfil."}), 400

    conn = get_db()
    cur = conn.cursor()
    ja_segue = cur.execute(
        "SELECT id FROM seguidores_perfil WHERE seguidor_token = ? AND seguido_token = ?",
        (viewer_token, alvo),
    ).fetchone()
    if ja_segue:
        cur.execute("DELETE FROM seguidores_perfil WHERE id = ?", (ja_segue["id"],))
        seguindo = False
    else:
        cur.execute(
            "INSERT OR IGNORE INTO seguidores_perfil (seguidor_token, seguido_token) VALUES (?, ?)",
            (viewer_token, alvo),
        )
        seguindo = True
        try:
            u_row = cur.execute("SELECT nome FROM usuarios WHERE autor_token = ?", (viewer_token,)).fetchone()
            nome_seg = (u_row["nome"] if u_row and u_row["nome"] else "Alguém da comunidade").strip()[:80]
            cod_seg = f"seg:{viewer_token}"
            ja_notif = cur.execute(
                "SELECT id FROM notificacoes_usuario WHERE autor_token = ? AND tipo = 'novo_seguidor' AND codigo_extra = ? AND COALESCE(lida, 0) = 0 LIMIT 1",
                (alvo, cod_seg),
            ).fetchone()
            if not ja_notif and alvo != "alerta_pet_brasil_oficial":
                agora_seg = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    """
                    INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                    VALUES (?, 'novo_seguidor', ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        alvo,
                        f"{nome_seg} começou a seguir você",
                        f"{nome_seg} agora acompanha seu perfil, seus pets e suas publicações no Voz dos Pets.",
                        cod_seg,
                        viewer_token,
                        agora_seg,
                    ),
                )
        except Exception:
            pass
    total_seg = cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguido_token = ?", (alvo,)).fetchone()[0]
    total_seguindo_viewer = cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguidor_token = ?", (viewer_token,)).fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({
        "ok": True,
        "seguindo": seguindo,
        "seguidores_count": int(total_seg or 0),
        "viewer_seguindo_count": int(total_seguindo_viewer or 0),
    })


@app.route("/api/perfil/<target_token>/conexoes", methods=["GET"])
def api_listar_conexoes_perfil(target_token):
    """Lista seguidores e perfis seguidos (estilo Instagram/Facebook) com status de vínculo do usuário logado."""
    alvo = (target_token or "").strip()[:100]
    if not alvo:
        return jsonify({"error": "Perfil não informado."}), 400
    tipo = (request.args.get("tipo") or "seguidores").strip().lower()
    if tipo not in ("seguidores", "seguindo"):
        tipo = "seguidores"
    viewer_token = (request.args.get("viewer_token") or request.args.get("autor_token") or "").strip()[:100]
    busca_q = (request.args.get("q") or "").strip().lower()[:60]

    conn = get_db()
    cur = conn.cursor()
    seg_count = int(cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguido_token = ?", (alvo,)).fetchone()[0] or 0)
    seguindo_count = int(cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguidor_token = ?", (alvo,)).fetchone()[0] or 0)

    perfil_alvo_row = cur.execute(
        "SELECT tipo_perfil, COALESCE(verificado_ong, 0) AS verificado_ong FROM usuarios WHERE autor_token = ? LIMIT 1",
        (alvo,),
    ).fetchone()
    ong_alvo_row = cur.execute("SELECT 1 FROM ongs WHERE admin_token = ? AND status = 'aprovada' LIMIT 1", (alvo,)).fetchone()
    est_alvo_row = cur.execute("SELECT 1 FROM esteticas_pet WHERE admin_token = ? AND status = 'aprovada' LIMIT 1", (alvo,)).fetchone()
    eh_instituicao_alvo = (
        alvo == "alerta_pet_brasil_oficial"
        or bool(ong_alvo_row)
        or bool(est_alvo_row)
        or (perfil_alvo_row and str(perfil_alvo_row["tipo_perfil"] or "").strip().lower() in ("ong", "estetica"))
    )
    eh_dono_alvo = bool(viewer_token and viewer_token == alvo)
    if tipo == "seguidores" and not eh_dono_alvo and not eh_instituicao_alvo:
        conn.close()
        return jsonify({
            "ok": True,
            "tipo": tipo,
            "seguidores_count": seg_count,
            "seguindo_count": seguindo_count,
            "seguidores_privado": True,
            "mensagem_privacidade": "Por privacidade (LGPD), apenas o titular visualiza quem segue este perfil pessoal.",
            "itens": [],
        })

    if tipo == "seguidores":
        rows = cur.execute(
            """
            SELECT sp.seguidor_token AS token_rel, sp.created_at AS seg_at,
                   u.nome, u.bairro, u.cidade, COALESCE(NULLIF(u.estado, ''), NULLIF(u.uf, ''), 'PR') AS estado,
                   u.foto_url, u.tipo_perfil, COALESCE(u.categorias_perfil, '') AS categorias_perfil,
                   COALESCE(u.verificado, 0) AS verificado, COALESCE(u.verificado_ong, 0) AS verificado_ong, u.ong_nome
            FROM seguidores_perfil sp
            LEFT JOIN usuarios u ON u.autor_token = sp.seguidor_token
            WHERE sp.seguido_token = ?
            ORDER BY sp.id DESC
            LIMIT 200
            """,
            (alvo,),
        ).fetchall()
    else:
        rows = cur.execute(
            """
            SELECT sp.seguido_token AS token_rel, sp.created_at AS seg_at,
                   u.nome, u.bairro, u.cidade, COALESCE(NULLIF(u.estado, ''), NULLIF(u.uf, ''), 'PR') AS estado,
                   u.foto_url, u.tipo_perfil, COALESCE(u.categorias_perfil, '') AS categorias_perfil,
                   COALESCE(u.verificado, 0) AS verificado, COALESCE(u.verificado_ong, 0) AS verificado_ong, u.ong_nome
            FROM seguidores_perfil sp
            LEFT JOIN usuarios u ON u.autor_token = sp.seguido_token
            WHERE sp.seguidor_token = ?
            ORDER BY sp.id DESC
            LIMIT 200
            """,
            (alvo,),
        ).fetchall()

    eu_sigo_set = set()
    if viewer_token:
        for sr in cur.execute("SELECT seguido_token FROM seguidores_perfil WHERE seguidor_token = ?", (viewer_token,)).fetchall():
            eu_sigo_set.add(sr["seguido_token"])

    lista = []
    tokens_sem_usuario = [r["token_rel"] for r in rows if not r["nome"]]
    fallback_nomes = {}
    if tokens_sem_usuario:
        ph = ",".join("?" * len(tokens_sem_usuario))
        for ar in cur.execute(
            f"SELECT autor_token, autor_nome, bairro, cidade, estado FROM alertas WHERE autor_token IN ({ph}) ORDER BY id DESC",
            tokens_sem_usuario,
        ).fetchall():
            if ar["autor_token"] not in fallback_nomes:
                fallback_nomes[ar["autor_token"]] = dict(ar)

    for r in rows:
        t_rel = r["token_rel"]
        fb = fallback_nomes.get(t_rel, {})
        nome_exib = (r["nome"] or fb.get("autor_nome") or "Participante").strip()
        if t_rel == "alerta_pet_brasil_oficial":
            nome_exib = "Voz dos Pets Brasil"
        if re.search(r"(cgn|catve|tarob|rpc|globo|ricmais)", nome_exib, re.IGNORECASE):
            nome_exib = "Imprensa Local"
        bairro_exib = (r["bairro"] or fb.get("bairro") or "").strip()
        cidade_exib = (r["cidade"] or fb.get("cidade") or "").strip()
        estado_exib = (r["estado"] or fb.get("estado") or "").strip()
        if busca_q:
            blob_b = f"{nome_exib} {bairro_exib} {cidade_exib}".lower()
            if busca_q not in blob_b:
                continue
        lista.append({
            "autor_token": t_rel,
            "nome": nome_exib,
            "bairro": bairro_exib,
            "cidade": cidade_exib,
            "estado": estado_exib,
            "foto_url": r["foto_url"] or "",
            "tipo_perfil": (r["tipo_perfil"] or "tutor").lower(),
            "categorias_perfil": r["categorias_perfil"] or "",
            "verificado": bool(int(r["verificado"] or 0) == 1 or int(r["verificado_ong"] or 0) == 1 or t_rel == "alerta_pet_brasil_oficial"),
            "ong_nome": r["ong_nome"] or "",
            "eu_sigo": t_rel in eu_sigo_set,
            "eh_proprio": bool(viewer_token and viewer_token == t_rel),
            "seguido_em": r["seg_at"] or "",
        })

    conn.close()
    return jsonify({
        "ok": True,
        "tipo": tipo,
        "seguidores_count": seg_count,
        "seguindo_count": seguindo_count,
        "itens": lista,
    })


_MEUS_PETS_CICLOS_VALIDOS = {"seguro", "perdido", "adocao", "resgatado", "memorial"}
_MEUS_PETS_VISIBILIDADES_VALIDAS = {"publico", "discreto"}


def _auto_vincular_cotutor_usuario(cur, token, email, nome=""):
    """Vincula cotutor_token automaticamente quando o usuário autentica com o e-mail convidado."""
    tok = (token or "").strip()[:100]
    em = (email or "").strip().lower()[:150]
    nm = (nome or "").strip()[:100]
    if not tok or not em or "@" not in em:
        return
    cur.execute("""
        UPDATE familia_cotutores
        SET cotutor_token = ?,
            cotutor_nome = CASE WHEN ? != '' THEN ? ELSE cotutor_nome END,
            updated_at = CURRENT_TIMESTAMP
        WHERE LOWER(TRIM(cotutor_email)) = ?
          AND COALESCE(status, 'pendente') IN ('pendente', 'ativo')
          AND owner_token != ?
    """, (tok, nm, nm, em, tok))


def _obter_familia_tokens(cur, token):
    """Retorna o conjunto de tokens da família (próprio usuário + co-tutores ativos vinculados)."""
    tok = (token or "").strip()[:100]
    if not tok:
        return set()
    tokens = {tok}
    try:
        rows = cur.execute("""
            SELECT owner_token, cotutor_token
            FROM familia_cotutores
            WHERE status = 'ativo'
              AND (owner_token = ? OR cotutor_token = ?)
        """, (tok, tok)).fetchall()
        for r in rows:
            if r["owner_token"]:
                tokens.add(r["owner_token"])
            if r["cotutor_token"]:
                tokens.add(r["cotutor_token"])
    except Exception:
        pass
    return tokens


def _notificar_familia_sync(cur, tokens_familia, autor_acao_token, titulo, mensagem, codigo_extra=""):
    """Grava notificação no app para familiares vinculados e retorna lista de FCM tokens para push pós-commit."""
    fcm_destinos = []
    destinos = [t for t in (tokens_familia or set()) if t and t != autor_acao_token and t != "alerta_pet_brasil_oficial"]
    if not destinos:
        return fcm_destinos
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for tok_dest in destinos:
        try:
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'familia_cotutor', ?, ?, ?, '', 0, ?)
            """, (tok_dest, titulo[:120], mensagem[:500], str(codigo_extra or "")[:60], agora))
            u_r = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (tok_dest,)).fetchone()
            if u_r and u_r["fcm_token"]:
                fcm_destinos.append(u_r["fcm_token"])
        except Exception:
            pass
    return fcm_destinos


def _resolver_coord_pet_ciclo(lat_raw, lng_raw, cidade, estado):
    try:
        if lat_raw is not None and lng_raw is not None and str(lat_raw).strip() != "" and str(lng_raw).strip() != "":
            lat_f, lng_f = float(lat_raw), float(lng_raw)
            if -35.0 <= lat_f <= 6.0 and -75.0 <= lng_f <= -30.0:
                return lat_f, lng_f
    except (TypeError, ValueError):
        pass
    cid_k = re.sub(r"\s+", " ", (cidade or "Cascavel").strip().lower())
    if cid_k in CIDADES_COORD_FALLBACK:
        fb = CIDADES_COORD_FALLBACK[cid_k]
        return float(fb[0]), float(fb[1])
    return geocodificar_cidade_nominatim(cidade, estado)


def _registrar_comentario_fixado_tutor(cur, alerta_id, token_autor, texto):
    """Registra um comentário oficial fixado pelo tutor no card ao confirmar reencontro/adoção."""
    txt = (texto or "").strip()[:400]
    if not alerta_id or not txt:
        return None
    tok = (token_autor or "").strip()[:100]
    al_row = cur.execute("SELECT id, autor_token, autor_nome FROM alertas WHERE id = ?", (int(alerta_id),)).fetchone()
    if not al_row:
        return None
    tok_efetivo = tok or (al_row["autor_token"] or "")
    u_row = cur.execute("SELECT nome, foto_url FROM usuarios WHERE autor_token = ?", (tok_efetivo,)).fetchone() if tok_efetivo else None
    autor_nome = ((u_row["nome"] if u_row and u_row["nome"] else "") or al_row["autor_nome"] or "Tutor")[:80]
    autor_foto = (u_row["foto_url"] if u_row and u_row["foto_url"] else "")[:350000]
    cur.execute("UPDATE comentarios_pets SET fixado = 0 WHERE alerta_id = ?", (int(alerta_id),))
    cur.execute("""
        INSERT INTO comentarios_pets (alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto, fixado, ativo)
        VALUES (?, ?, ?, ?, 'tutor', ?, 1, 1)
    """, (int(alerta_id), tok_efetivo, autor_nome, autor_foto, txt))
    cid = cur.lastrowid
    cur.execute("UPDATE alertas SET total_comentarios = (SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1) WHERE id = ?", (int(alerta_id), int(alerta_id)))
    return cid


def _sincronizar_alerta_meu_pet_cur(cur, pet_d, data, novo_status):
    """Sincroniza ou cria o alerta público vinculado a um pet de meus_pets."""
    agora_iso = datetime.now().isoformat()
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    alerta_ativo_id = pet_d.get("alerta_ativo_id")
    alerta_criado_id = None
    alerta_desfecho_id = None
    fcm_protetores = []

    cidade_ev = (data.get("cidade") or pet_d.get("cidade") or "Cascavel").strip()[:80]
    estado_ev = (data.get("estado") or data.get("uf") or pet_d.get("estado") or "PR").strip().upper()[:10]
    ok_ibge, cid_ibge, uf_ibge, _ = validar_cidade_uf_ibge(cidade_ev, estado_ev)
    if ok_ibge:
        cidade_ev, estado_ev = cid_ibge, uf_ibge
    cidade_norm_ev = normalizar_cidade_busca(cidade_ev)
    bairro_ev = (data.get("bairro") or pet_d.get("bairro") or "Centro").strip()[:80]
    rua_ev = (data.get("rua") or "").strip()[:120]
    obs_local = (data.get("observacao_local") or "").strip()[:240]

    if alerta_ativo_id:
        old_al = cur.execute("SELECT id, tipo, status_pet, ativo, foto_url, COALESCE(carrossel_fotos_json, '') AS carrossel_fotos_json FROM alertas WHERE id = ?", (alerta_ativo_id,)).fetchone()
        eh_edicao_memorial_existente = bool(old_al and novo_status == "memorial" and old_al["tipo"] == "pet_memorial")
        precisa_fechar = (
            not eh_edicao_memorial_existente
            and (
                novo_status in ("seguro", "resgatado", "memorial")
                or (old_al and old_al["tipo"] == "pet_perdido" and novo_status != "perdido")
                or (old_al and old_al["tipo"] == "pet_adocao" and novo_status != "adocao")
            )
        )
        if eh_edicao_memorial_existente:
            obs_mem_ed = (data.get("observacoes") or data.get("descricao") or pet_d.get("observacoes") or "").strip()[:600]
            if not obs_mem_ed:
                obs_mem_ed = f"Em memória de {pet_d['nome']}. Sempre lembrado com amor pela família."
            foto_mem_ed = (data.get("foto_url") or pet_d.get("foto_url") or "").strip()[:350000]
            fotos_mem_l = _parse_carrossel_fotos(pet_d.get("fotos_json"), foto_mem_ed, max_itens=4)
            fotos_mem_json = json.dumps(fotos_mem_l, ensure_ascii=False) if fotos_mem_l else ""
            cur.execute("""
                UPDATE alertas
                SET ativo = 1, status_pet = 'memorial', tipo = 'pet_memorial', descricao = ?,
                    foto_url = CASE WHEN ? != '' THEN ? ELSE foto_url END,
                    carrossel_fotos_json = CASE WHEN ? != '' THEN ? ELSE carrossel_fotos_json END,
                    data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                    contato = '', contato_avistador = ''
                WHERE id = ?
            """, (obs_mem_ed, foto_mem_ed, foto_mem_ed, fotos_mem_json, fotos_mem_json, agora_iso, alerta_ativo_id))
            alerta_criado_id = alerta_ativo_id
        elif old_al and precisa_fechar:
            if novo_status == "seguro" and old_al["tipo"] in ("pet_perdido", "pet_adocao"):
                status_final = "adotado" if old_al["tipo"] == "pet_adocao" else "reencontrado"
                foto_reenc = (data.get("foto_reencontro") or data.get("foto_atual") or "").strip()[:350000]
                if foto_reenc and (foto_reenc.startswith("/static/") or foto_reenc.startswith("http") or foto_reenc.startswith("data:image/")):
                    fotos_ant_al = _parse_carrossel_fotos(old_al["carrossel_fotos_json"], old_al["foto_url"], max_itens=4)
                    f_re_capa, _, f_re_json = _normalizar_fotos_pet_payload({"foto_url": foto_reenc}, fotos_existentes=fotos_ant_al, limite=4)
                    cur.execute("""
                        UPDATE alertas
                        SET ativo = 1, status_pet = ?, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                            contato = '', contato_avistador = '',
                            foto_url = CASE WHEN id = ? THEN ? ELSE foto_url END,
                            carrossel_fotos_json = CASE WHEN id = ? THEN ? ELSE carrossel_fotos_json END
                        WHERE id = ? OR pet_pai_id = ?
                    """, (status_final, agora_iso, alerta_ativo_id, f_re_capa, alerta_ativo_id, f_re_json, alerta_ativo_id, alerta_ativo_id))
                else:
                    cur.execute("""
                        UPDATE alertas
                        SET ativo = 1, status_pet = ?, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                            contato = '', contato_avistador = ''
                        WHERE id = ? OR pet_pai_id = ?
                    """, (status_final, agora_iso, alerta_ativo_id, alerta_ativo_id))
                alerta_desfecho_id = int(old_al["id"])
            else:
                cur.execute("""
                    UPDATE alertas
                    SET ativo = 0, contato = '', contato_avistador = ''
                    WHERE id = ? OR pet_pai_id = ?
                """, (alerta_ativo_id, alerta_ativo_id))
            alerta_ativo_id = None

    if novo_status in ("perdido", "adocao", "memorial"):
        tipo_alerta = "pet_memorial" if novo_status == "memorial" else ("pet_perdido" if novo_status == "perdido" else "pet_adocao")
        status_pet_al = "memorial" if novo_status == "memorial" else ("desaparecido" if novo_status == "perdido" else "adocao")
        ja_existe_ativo = False
        if alerta_ativo_id:
            chk_al = cur.execute("SELECT id, ativo, tipo FROM alertas WHERE id = ?", (alerta_ativo_id,)).fetchone()
            if chk_al and chk_al["ativo"] == 1 and chk_al["tipo"] == tipo_alerta:
                ja_existe_ativo = True

        if not ja_existe_ativo and (novo_status != "memorial" or data.get("divulgar_no_feed", True)):
            u_row = cur.execute("SELECT nome, whatsapp, COALESCE(email, '') AS email FROM usuarios WHERE autor_token = ?", (pet_d["autor_token"],)).fetchone()
            autor_nome = (data.get("autor_nome") or (u_row["nome"] if u_row and u_row["nome"] else "") or "Tutor")[:100]
            autor_email_mp = (u_row["email"] if u_row and "email" in u_row.keys() else "") or ""
            consent_cont = 0 if novo_status == "memorial" else (1 if data.get("consentimento_contato", True) else 0)
            contato_wa = ""  # Diretriz Rigo: ZERO WhatsApp pessoal em alertas de pets (comunicacao no Chat de Transparencia / Mediacao)
            lat_f, lng_f = _resolver_coord_pet_ciclo(data.get("lat"), data.get("lng"), cidade_ev, estado_ev)

            if novo_status == "memorial":
                obs_mem_novo = (data.get("observacoes") or data.get("descricao") or pet_d.get("observacoes") or "").strip()[:600]
                desc_final = obs_mem_novo or f"Em memória de {pet_d['nome']}. Sempre lembrado com amor pela família."
            else:
                detalhes_partes = []
                if pet_d.get("raca"):
                    detalhes_partes.append(f"Raça: {pet_d['raca']}")
                if pet_d.get("cor"):
                    detalhes_partes.append(f"Cor: {pet_d['cor']}")
                if pet_d.get("idade_texto"):
                    detalhes_partes.append(f"Idade: {pet_d['idade_texto']}")
                obs_extra = (data.get("descricao") or pet_d.get("observacoes") or "").strip()
                if obs_extra:
                    detalhes_partes.append(obs_extra)
                desc_final = " • ".join(detalhes_partes)[:580] or (
                    f"{pet_d['nome']} sumiu nas proximidades do bairro {bairro_ev}." if novo_status == "perdido" else f"{pet_d['nome']} está disponível para adoção responsável em {cidade_ev}."
                )
            titulo_final = (pet_d.get("nome") or "Animal")[:120]

            fotos_sync_mp = _parse_carrossel_fotos(
                (json.dumps(data.get("fotos"), ensure_ascii=False) if isinstance(data.get("fotos"), list) else "") or pet_d.get("fotos_json"),
                data.get("foto_url") or pet_d.get("foto_url") or "",
                max_itens=4,
            )
            foto_capa_sync = fotos_sync_mp[0] if fotos_sync_mp else (data.get("foto_url") or pet_d.get("foto_url") or "")
            fotos_sync_json = json.dumps(fotos_sync_mp, ensure_ascii=False) if fotos_sync_mp else ""
            ficha_mp_json = (pet_d.get("ficha_pet_json") or "").strip()
            if data.get("ficha_pet") is not None:
                ficha_mp_json = json.dumps(_sanitizar_ficha_pet(data.get("ficha_pet")), ensure_ascii=False)
            if novo_status == "adocao":
                ficha_ado_obj = _sanitizar_ficha_pet(ficha_mp_json)
                if (pet_d.get("resgate_origem_at") or "").strip():
                    _, q_pass_sync, _ = _verificar_quarentena_resgate_dias(pet_d.get("resgate_origem_at"), QUARENTENA_RESGATADO_DIAS)
                    ficha_ado_obj["origem_resgate_tutor"] = "sim"
                    ficha_ado_obj["dias_busca_tutor"] = str(max(QUARENTENA_RESGATADO_DIAS, q_pass_sync))
                    ficha_ado_obj["data_transicao_adocao"] = agora[:10]
                else:
                    ficha_ado_obj["origem_tutor_meu_pet"] = "sim"
                ficha_mp_json = json.dumps(ficha_ado_obj, ensure_ascii=False)
            prec_local_mp = _resolver_precisao_local(tipo_alerta, status_pet_al, "", data.get("precisao_local"))
            rua_ins_mp = "" if prec_local_mp == "aproximada_200m" else rua_ev
            ip_cli_mp = _obter_ip_cliente()
            dhash_mp, miolo_mp = _resolver_hashes_foto(foto_capa_sync) if foto_capa_sync else ("", "")
            res_clone_mp = {"bloqueado": False, "semelhantes": []}
            if novo_status == "perdido":
                res_clone_mp = _auditar_e_proteger_clonagem_anuncio(
                    cur,
                    None,
                    tipo_alerta,
                    pet_d.get("especie") or "cachorro",
                    pet_d.get("raca") or "",
                    cidade_ev,
                    titulo_final,
                    foto_capa_sync,
                    dhash_mp,
                    miolo_mp,
                    pet_d["autor_token"],
                    autor_nome=autor_nome,
                    autor_email=autor_email_mp,
                    ip_cli=ip_cli_mp,
                )
                if res_clone_mp.get("bloqueado"):
                    res_clone_mp["_payload_tentativa"] = {
                        "autor_token": pet_d["autor_token"],
                        "autor_nome": autor_nome,
                        "autor_email": autor_email_mp,
                        "autor_ip": ip_cli_mp,
                        "titulo": titulo_final,
                        "especie": pet_d.get("especie") or "cachorro",
                        "cidade": cidade_ev,
                    }
                    raise ClonagemBloqueadaError(res_clone_mp)

            cur.execute("""
                INSERT INTO alertas (
                    tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
                    peso, foto_url, carrossel_fotos_json, foto_hash_dhash, foto_hash_miolo, ip_criacao,
                    contato, recompensa, link_noticia, autor_token, autor_nome,
                    fonte_tipo, fonte_nome, especie, raca, cor, porte, status_pet, pet_pai_id,
                    severidade, consentimento_contato, castrado, vacinado, faixa_etaria,
                    sexo, sigiloso, orgao_destino, denunciante_nome, denunciante_whatsapp,
                    infrator_nome, status_denuncia, ficha_pet_json, precisao_local, created_at
                )
                VALUES (?, 'pet', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, '', '', ?, ?, 'comunidade_pet', 'Comunidade Pet', ?, ?, ?, ?, ?, NULL, 'normal', ?, ?, ?, ?, ?, 0, '', '', '', '', 'nova', ?, ?, ?)
            """, (
                tipo_alerta, cidade_ev, cidade_norm_ev, estado_ev, estado_ev, titulo_final, desc_final, rua_ins_mp, bairro_ev, float(lat_f), float(lng_f),
                foto_capa_sync, fotos_sync_json, dhash_mp, miolo_mp, ip_cli_mp, contato_wa, pet_d["autor_token"], autor_nome,
                pet_d.get("especie") or "cachorro", pet_d.get("raca") or "", pet_d.get("cor") or "", pet_d.get("porte") or "medio", status_pet_al,
                consent_cont, int(pet_d.get("castrado") or 0), int(pet_d.get("vacinado") or 0),
                (pet_d.get("idade_texto") or "adulto")[:30], (pet_d.get("sexo") or "indefinido")[:20], ficha_mp_json, prec_local_mp, agora,
            ))
            alerta_criado_id = cur.lastrowid
            alerta_ativo_id = alerta_criado_id
            if res_clone_mp.get("semelhantes"):
                _notificar_semelhantes_clonagem(
                    cur,
                    alerta_criado_id,
                    titulo_final,
                    pet_d.get("especie") or "cachorro",
                    cidade_ev,
                    pet_d["autor_token"],
                    autor_nome,
                    autor_email_mp,
                    ip_cli_mp,
                    res_clone_mp["semelhantes"],
                )
            if novo_status == "adocao":
                try:
                    qtd_adocao_mp = max(1, min(50, int(data.get("quantidade_adocao") or 1)))
                except (TypeError, ValueError):
                    qtd_adocao_mp = 1
                ninhada_itens_mp = _normalizar_ninhada_itens(data.get("ninhada_itens"))
                if ninhada_itens_mp:
                    ninhada_json_mp = json.dumps(ninhada_itens_mp, ensure_ascii=False)
                    restantes_n_mp = max(1, sum(1 for it in ninhada_itens_mp if not it["adotado"]))
                    cur.execute(
                        "UPDATE alertas SET quantidade_adocao = ?, ninhada_itens_json = ? WHERE id = ?",
                        (restantes_n_mp, ninhada_json_mp, alerta_criado_id),
                    )
                else:
                    cur.execute("UPDATE alertas SET quantidade_adocao = ? WHERE id = ?", (qtd_adocao_mp, alerta_criado_id))
            if novo_status == "memorial":
                cur.execute(
                    "UPDATE alertas SET data_reencontro = ?, origem_reencontro = 'app_alerta_pet' WHERE id = ?",
                    (agora_iso, alerta_criado_id),
                )

            cur.execute("INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca) VALUES (?, 'alerta_pet_brasil_oficial', 'normal')", (alerta_criado_id,))
            cur.execute("INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca) VALUES (?, ?, 'normal')", (alerta_criado_id, pet_d["autor_token"]))
            cur.execute("UPDATE alertas SET total_apoios = (SELECT COUNT(*) FROM apoios_pets WHERE pet_id = ?) WHERE id = ?", (alerta_criado_id, alerta_criado_id))

            if novo_status == "perdido":
                try:
                    prot_rows = cur.execute("""
                        SELECT fcm_token FROM usuarios
                        WHERE LOWER(COALESCE(cidade, '')) = LOWER(?)
                          AND (tipo_perfil IN ('protetor', 'ong') OR COALESCE(verificado_ong, 0) = 1)
                          AND COALESCE(fcm_token, '') != ''
                          AND autor_token != ?
                        LIMIT 60
                    """, (cidade_ev, pet_d["autor_token"])).fetchall()
                    fcm_protetores = [r["fcm_token"] for r in prot_rows if r["fcm_token"]]
                except Exception:
                    fcm_protetores = []

    return alerta_ativo_id, alerta_criado_id, cidade_ev, bairro_ev, fcm_protetores, alerta_desfecho_id


@app.route("/api/meus-pets", methods=["GET", "POST"])
def api_meus_pets():
    """Carteira pública/privada Meus Pets: lista (incluindo família/co-tutores) e cadastra/edita os animais."""
    if request.method == "GET":
        token = (request.args.get("autor_token") or "").strip()[:100]
        if not token:
            return jsonify({"pets": []})
        conn = get_db()
        cur = conn.cursor()
        fam_tokens = list(_obter_familia_tokens(cur, token))
        placeholders = ",".join("?" * len(fam_tokens))
        rows = cur.execute(f"""
            SELECT mp.id, mp.autor_token, mp.nome, mp.especie, mp.raca, mp.porte, mp.sexo, mp.cor, mp.idade_texto,
                   mp.castrado, mp.vacinado, mp.observacoes, mp.foto_url, COALESCE(mp.fotos_json, '') AS fotos_json, mp.status_ciclo, mp.alerta_ativo_id,
                   mp.bairro, mp.cidade, mp.estado, mp.ficha_pet_json,
                   COALESCE(mp.visibilidade, 'discreto') AS visibilidade,
                   mp.created_at, mp.updated_at,
                   COALESCE(u.nome, '') AS tutor_responsavel_nome
            FROM meus_pets mp
            LEFT JOIN usuarios u ON u.autor_token = mp.autor_token
            WHERE mp.autor_token IN ({placeholders})
            ORDER BY CASE mp.status_ciclo WHEN 'perdido' THEN 0 WHEN 'adocao' THEN 1 WHEN 'resgatado' THEN 2 WHEN 'seguro' THEN 3 ELSE 4 END, mp.id DESC
        """, fam_tokens).fetchall()
        marc_map_mp = _obter_marcacoes_estetica_por_pets(cur, [r["id"] for r in rows])
        conn.close()
        pets_out = []
        for r in rows:
            d = dict(r)
            d["eh_cotutor"] = (d.get("autor_token") != token)
            d["ficha_pet"] = _parse_ficha_pet(d.get("ficha_pet_json"), incluir_privados=True)
            fotos_mp_g = _parse_carrossel_fotos(d.get("fotos_json"), d.get("foto_url"), max_itens=4)
            d["fotos"] = fotos_mp_g
            d["carrossel_fotos"] = fotos_mp_g if len(fotos_mp_g) > 1 else []
            d["marcacoes_estetica"] = marc_map_mp.get(d["id"], [])
            pets_out.append(d)
        return jsonify({"pets": pets_out})

    data = request.json or {}
    token = (data.get("autor_token") or "").strip()[:100]
    if not token or token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "Conta autenticada obrigatória para cadastrar Meus Pets."}), 400

    pet_id = data.get("id")
    nome = (data.get("nome") or "").strip()[:80]
    if not nome:
        return jsonify({"error": "Informe o nome do pet."}), 400

    especie_raw = (data.get("especie") or "cachorro").strip()[:40]
    especie = normalizar_especie_pet(especie_raw, nome, data.get("observacoes") or "")
    raca = (data.get("raca") or "").strip()[:60]
    porte = (data.get("porte") or "medio").strip().lower()[:30]
    sexo = (data.get("sexo") or "indefinido").strip().lower()[:20]
    cor = (data.get("cor") or "").strip()[:60]
    idade_texto = (data.get("idade_texto") or "").strip()[:40]
    castrado = 1 if data.get("castrado") else 0
    vacinado = 1 if data.get("vacinado") else 0
    ficha_sanit = _sanitizar_ficha_pet(data.get("ficha_pet"))
    ficha_pet_json_str = json.dumps(ficha_sanit, ensure_ascii=False) if ficha_sanit else ""
    if not castrado and ficha_sanit.get("castrado_status") == "sim":
        castrado = 1
    if not vacinado and ficha_sanit.get("vacinado_status") in ("em_dia", "parcial"):
        vacinado = 1
    observacoes = (data.get("observacoes") or "").strip()[:600]
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)[:350000]
    if foto_url and not (foto_url.startswith("/static/") or foto_url.startswith("http") or foto_url.startswith("data:image/")):
        foto_url = ""

    status_ciclo = (data.get("status_ciclo") or "seguro").strip().lower()
    if data.get("publicar_perdido"):
        status_ciclo = "perdido"
    if status_ciclo not in _MEUS_PETS_CICLOS_VALIDOS:
        status_ciclo = "seguro"

    bairro = (data.get("bairro") or "").strip()[:80]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or "PR").strip().upper()[:10]
    ok_ibge, cid_ibge, uf_ibge, _ = validar_cidade_uf_ibge(cidade, estado)
    if ok_ibge:
        cidade, estado = cid_ibge, uf_ibge

    vis_raw = (data.get("visibilidade") or "").strip().lower()
    visibilidade = vis_raw if vis_raw in _MEUS_PETS_VISIBILIDADES_VALIDAS else "discreto"

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    cur = conn.cursor()
    fam_tokens = _obter_familia_tokens(cur, token)

    if pet_id:
        atual = cur.execute("SELECT id, autor_token, alerta_ativo_id, status_ciclo, COALESCE(resgate_origem_at, '') AS resgate_origem_at, created_at, updated_at, foto_url, COALESCE(fotos_json, '') AS fotos_json, COALESCE(visibilidade, 'discreto') AS visibilidade FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
        if not atual:
            conn.close()
            return jsonify({"error": "Pet não encontrado em Meus Pets."}), 404
        if atual["autor_token"] not in fam_tokens and token != ADMIN_TOKEN:
            conn.close()
            return jsonify({"error": "Permissão negada para editar este pet."}), 403
        eh_origem_resg_upd = (
            str(atual["status_ciclo"] or "").strip().lower() == "resgatado"
            or bool(str(atual["resgate_origem_at"] or "").strip())
        )
        if eh_origem_resg_upd and status_ciclo == "adocao" and token != ADMIN_TOKEN:
            ref_resg_upd = str(atual["resgate_origem_at"] or "").strip() or (atual["updated_at"] or atual["created_at"])
            q_ok_u, q_pass_u, q_rest_u = _verificar_quarentena_resgate_dias(ref_resg_upd, QUARENTENA_RESGATADO_DIAS)
            if not q_ok_u:
                conn.close()
                return jsonify({
                    "error": (
                        f"Prazo legal de busca pelo tutor ativo: faltam {q_rest_u} dia(s). "
                        f"Animal vindo de resgate precisa cumprir no mínimo {QUARENTENA_RESGATADO_DIAS} dias em divulgação antes da Adoção (Art. 169 CP)."
                    ),
                    "quarentena_bloqueada": True,
                    "dias_passados": q_pass_u,
                    "dias_restantes": q_rest_u,
                    "minimo_dias": QUARENTENA_RESGATADO_DIAS,
                }), 403
        if vis_raw not in _MEUS_PETS_VISIBILIDADES_VALIDAS:
            visibilidade = str(atual["visibilidade"] or "discreto").strip().lower()
            if visibilidade not in _MEUS_PETS_VISIBILIDADES_VALIDAS:
                visibilidade = "discreto"
        fotos_ant = _parse_carrossel_fotos(atual["fotos_json"], atual["foto_url"], max_itens=4)
        foto_final, fotos_mp_list, fotos_mp_json = _normalizar_fotos_pet_payload(data, fotos_existentes=fotos_ant, limite=4)
        if not foto_final and "fotos" not in data:
            foto_final = atual["foto_url"] or ""
            fotos_mp_json = json.dumps(fotos_ant, ensure_ascii=False) if fotos_ant else ""
        cur.execute("""
            UPDATE meus_pets
            SET nome = ?, especie = ?, raca = ?, porte = ?, sexo = ?, cor = ?, idade_texto = ?,
                castrado = ?, vacinado = ?, observacoes = ?, foto_url = ?, fotos_json = ?, ficha_pet_json = ?,
                visibilidade = ?, bairro = ?, cidade = ?, estado = ?, updated_at = ?
            WHERE id = ?
        """, (nome, especie, raca, porte, sexo, cor, idade_texto, castrado, vacinado, observacoes, foto_final, fotos_mp_json, ficha_pet_json_str, visibilidade, bairro, cidade, estado, agora, pet_id))
        if atual["alerta_ativo_id"]:
            try:
                cur.execute("""
                    UPDATE alertas
                    SET especie = ?, raca = ?, cor = ?, porte = ?, sexo = ?, castrado = ?, vacinado = ?,
                        ficha_pet_json = ?,
                        foto_url = CASE WHEN ? != '' OR ? THEN ? ELSE foto_url END,
                        carrossel_fotos_json = CASE WHEN ? != '' OR ? THEN ? ELSE carrossel_fotos_json END
                    WHERE id = ? AND autor_token = ?
                """, (especie, raca, cor, porte, sexo, castrado, vacinado, ficha_pet_json_str, foto_final, ("fotos" in data), foto_final, fotos_mp_json, ("fotos" in data), fotos_mp_json, atual["alerta_ativo_id"], atual["autor_token"]))
            except Exception:
                pass
        saved_id = int(pet_id)
    else:
        if status_ciclo == "adocao" and bool(data.get("exigir_termo_tutor_meu_pet")) and not bool(data.get("aceite_tutor_adocao")):
            conn.close()
            return jsonify({"error": "Confirme que o animal é de sua tutela legítima (próprio ou cria) e não recém-encontrado na rua."}), 400
        qtd_atual = cur.execute("SELECT COUNT(*) FROM meus_pets WHERE autor_token = ?", (token,)).fetchone()[0]
        if qtd_atual >= 40 and not _eh_perfil_fundador(token):
            conn.close()
            return jsonify({"error": "Limite de 40 registros em Meus Pets atingido nesta conta."}), 429
        foto_final_ins, _, fotos_mp_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
        resg_orig_ins = agora if status_ciclo == "resgatado" else ""
        cur.execute("""
            INSERT INTO meus_pets (
                autor_token, nome, especie, raca, porte, sexo, cor, idade_texto,
                castrado, vacinado, observacoes, foto_url, fotos_json, ficha_pet_json, visibilidade, status_ciclo, alerta_ativo_id,
                resgate_origem_at, bairro, cidade, estado, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
        """, (token, nome, especie, raca, porte, sexo, cor, idade_texto, castrado, vacinado, observacoes, foto_final_ins, fotos_mp_json_ins, ficha_pet_json_str, visibilidade, status_ciclo, resg_orig_ins, bairro, cidade, estado, agora, agora))
        saved_id = cur.lastrowid

    row_saved = cur.execute("SELECT * FROM meus_pets WHERE id = ?", (saved_id,)).fetchone()
    alerta_criado_id = None
    fcm_protetores = []
    if status_ciclo in ("perdido", "adocao") or (pet_id and data.get("sincronizar_ciclo")):
        try:
            al_id_f, alerta_criado_id, cid_sync, bai_sync, fcm_protetores, _ = _sincronizar_alerta_meu_pet_cur(
                cur, dict(row_saved), data, status_ciclo
            )
        except ClonagemBloqueadaError as exc_cl:
            conn.rollback()
            conn.close()
            det = exc_cl.detalhes or {}
            pt = det.get("_payload_tentativa") or {}
            try:
                conn_l = get_db()
                _registrar_log_clonagem(
                    conn_l.cursor(),
                    "bloqueio_foto",
                    alerta_original_id=det.get("alerta_original_id") or 0,
                    autor_token=pt.get("autor_token") or token,
                    autor_nome=pt.get("autor_nome") or "",
                    autor_email=pt.get("autor_email") or "",
                    autor_ip=pt.get("autor_ip") or "",
                    distancia_dhash=det.get("distancia_dhash") or 64,
                    distancia_miolo=det.get("distancia_miolo") or 64,
                    motivo=det.get("motivo") or "",
                    titulo_tentado=pt.get("titulo") or "",
                    especie=pt.get("especie") or "",
                    cidade=pt.get("cidade") or "",
                )
                conn_l.commit()
                conn_l.close()
            except Exception:
                pass
            return jsonify({
                "error": det.get("motivo") or "Foto duplicada bloqueada pelo Escudo Anti-Clonagem.",
                "clonagem_bloqueada": True,
                "alerta_original_id": det.get("alerta_original_id") or 0,
                "distancia_dhash": det.get("distancia_dhash") or 64,
                "distancia_miolo": det.get("distancia_miolo") or 64,
            }), 409
        cur.execute(
            "UPDATE meus_pets SET status_ciclo = ?, alerta_ativo_id = ?, updated_at = ? WHERE id = ?",
            (status_ciclo, al_id_f, agora, saved_id),
        )
        row_saved = cur.execute("SELECT * FROM meus_pets WHERE id = ?", (saved_id,)).fetchone()
    else:
        cid_sync, bai_sync = cidade, bairro

    fcm_familia = _notificar_familia_sync(
        cur,
        fam_tokens,
        token,
        f"Meus Pets atualizado: {nome}",
        f"{'Alerta de perdido ativado' if status_ciclo == 'perdido' else 'Cadastro/ficha atualizada'} na carteira da família ({nome}).",
        codigo_extra=str(saved_id),
    )

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    if alerta_criado_id and status_ciclo == "perdido":
        for tk_prot in fcm_protetores:
            try:
                enviar_push_firebase(
                    tk_prot,
                    f"Pet Perdido em {cid_sync}",
                    f"{row_saved['nome']} ({bai_sync or 'Centro'}) — alerta publicado via Meus Pets.",
                    {"pet_id": alerta_criado_id, "tipo": "alerta_protetor_novo_pet"},
                )
            except Exception:
                pass
    for tk_fam in fcm_familia:
        try:
            enviar_push_firebase(
                tk_fam,
                f"Família Meus Pets • {nome}",
                "A carteira compartilhada da família foi atualizada.",
                {"meu_pet_id": saved_id, "tipo": "familia_cotutor"},
            )
        except Exception:
            pass
    return jsonify({"status": "ok", "pet": dict(row_saved), "alerta_criado_id": alerta_criado_id}), (200 if pet_id else 201)


@app.route("/api/meus-pets/<int:pet_id>/ciclo", methods=["POST"])
def api_ciclo_meu_pet(pet_id):
    """
    Chave de ciclo de vida do pet em 1 toque (sem apagar a ficha):
    - seguro <-> perdido (cria alerta público pet_perdido com foto e dados já salvos)
    - seguro <-> adocao (cria publicação pet_adocao)
    - seguro / resgatado / memorial (fecha eventual alerta ativo mantendo o card salvo)
    """
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()[:100]
    novo_status = (data.get("novo_status") or "").strip().lower()
    if not token or novo_status not in _MEUS_PETS_CICLOS_VALIDOS:
        return jsonify({"error": "Parâmetros de status inválidos."}), 400

    conn = get_db()
    cur = conn.cursor()
    fam_tokens = _obter_familia_tokens(cur, token)
    pet = cur.execute("SELECT * FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
    if not pet:
        conn.close()
        return jsonify({"error": "Pet não encontrado em Meus Pets."}), 404
    if pet["autor_token"] not in fam_tokens and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Apenas o responsável ou co-tutor vinculado pode alterar o status do pet."}), 403

    pet_d = dict(pet)
    # Blindagem 15 dias vale inclusive contra atalho resgatado -> seguro -> adocao e para ONGs (Diretriz Rigo)
    resg_orig_mp = str(pet_d.get("resgate_origem_at") or "").strip()
    eh_origem_resgate_mp = (str(pet_d.get("status_ciclo") or "").strip().lower() == "resgatado") or bool(resg_orig_mp)
    if eh_origem_resgate_mp and novo_status == "adocao" and token != ADMIN_TOKEN:
        ref_dt_mp = resg_orig_mp or (pet_d.get("updated_at") or pet_d.get("created_at"))
        q_ok_mp, q_pass_mp, q_rest_mp = _verificar_quarentena_resgate_dias(
            ref_dt_mp, QUARENTENA_RESGATADO_DIAS
        )
        if not q_ok_mp:
            conn.close()
            return jsonify({
                "error": (
                    f"Prazo legal de busca pelo tutor ativo: faltam {q_rest_mp} dia(s). "
                    f"É obrigatório manter o animal resgatado divulgado por no mínimo {QUARENTENA_RESGATADO_DIAS} dias antes da Adoção (Art. 169 CP)."
                ),
                "quarentena_bloqueada": True,
                "dias_passados": q_pass_mp,
                "dias_restantes": q_rest_mp,
                "minimo_dias": QUARENTENA_RESGATADO_DIAS,
            }), 403
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        alerta_ativo_id, alerta_criado_id, cidade_ev, bairro_ev, fcm_protetores, alerta_desfecho_id = _sincronizar_alerta_meu_pet_cur(
            cur, pet_d, data, novo_status
        )
    except ClonagemBloqueadaError as exc_cl:
        conn.commit()
        conn.close()
        det = exc_cl.detalhes or {}
        return jsonify({
            "error": det.get("motivo") or "Foto duplicada bloqueada pelo Escudo Anti-Clonagem.",
            "clonagem_bloqueada": True,
            "alerta_original_id": det.get("alerta_original_id") or 0,
            "distancia_dhash": det.get("distancia_dhash") or 64,
            "distancia_miolo": det.get("distancia_miolo") or 64,
        }), 409
    comentario_fixado_id = None
    if novo_status == "seguro" and alerta_desfecho_id and (data.get("comentario_fixado") or "").strip():
        comentario_fixado_id = _registrar_comentario_fixado_tutor(cur, alerta_desfecho_id, token, data.get("comentario_fixado"))
    estado_ev = (data.get("estado") or pet_d.get("estado") or "PR").strip().upper()[:10]
    ok_ibge, _, uf_ibge, _ = validar_cidade_uf_ibge(cidade_ev, estado_ev)
    if ok_ibge:
        estado_ev = uf_ibge

    obs_ciclo = data.get("observacoes") if "observacoes" in data else data.get("descricao")
    obs_ciclo_val = (obs_ciclo or "").strip()[:600] if obs_ciclo is not None else (pet_d.get("observacoes") or "")
    fotos_ant_ciclo = _parse_carrossel_fotos(pet_d.get("fotos_json"), pet_d.get("foto_url"), max_itens=4)
    foto_reenc_mp = (data.get("foto_reencontro") or "").strip()[:350000]
    if novo_status == "seguro" and foto_reenc_mp and (foto_reenc_mp.startswith("/static/") or foto_reenc_mp.startswith("http") or foto_reenc_mp.startswith("data:image/")):
        fotos_mp_acum = list(fotos_ant_ciclo)
        if foto_reenc_mp not in fotos_mp_acum:
            if len(fotos_mp_acum) < 3:
                fotos_mp_acum.append(foto_reenc_mp)
            else:
                fotos_mp_acum = [fotos_mp_acum[0], fotos_mp_acum[1], foto_reenc_mp]
        foto_ciclo_val = fotos_mp_acum[0] if fotos_mp_acum else foto_reenc_mp
        fotos_json_ciclo = json.dumps(fotos_mp_acum[:3], ensure_ascii=False)
    else:
        foto_ciclo_val, _, fotos_json_ciclo = _normalizar_fotos_pet_payload(data, fotos_existentes=fotos_ant_ciclo, limite=4)
    if not foto_ciclo_val:
        foto_ciclo_val = pet_d.get("foto_url") or ""
        fotos_json_ciclo = json.dumps(fotos_ant_ciclo, ensure_ascii=False) if fotos_ant_ciclo else ""

    resg_orig_save = resg_orig_mp or (agora if novo_status == "resgatado" else "")
    cur.execute("""
        UPDATE meus_pets
        SET status_ciclo = ?, alerta_ativo_id = ?, bairro = ?, cidade = ?, estado = ?,
            observacoes = ?, foto_url = ?, fotos_json = ?, resgate_origem_at = ?, updated_at = ?
        WHERE id = ?
    """, (novo_status, alerta_ativo_id, bairro_ev, cidade_ev, estado_ev, obs_ciclo_val, foto_ciclo_val, fotos_json_ciclo, resg_orig_save, agora, pet_id))

    fcm_familia = _notificar_familia_sync(
        cur,
        fam_tokens,
        token,
        f"Status alterado • {pet_d['nome']}",
        f"{pet_d['nome']} passou para o estado '{novo_status.upper()}' em {bairro_ev or cidade_ev}.",
        codigo_extra=str(pet_id),
    )

    row_atualizado = cur.execute("SELECT * FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
    conn.commit()
    conn.close()
    invalidar_cache_alertas()

    for tk_prot in fcm_protetores:
        try:
            enviar_push_firebase(
                tk_prot,
                f"Pet Perdido em {cidade_ev}",
                f"{pet_d['nome']} ({bairro_ev}) — alerta ativado pelo perfil Meus Pets.",
                {"pet_id": alerta_criado_id, "tipo": "alerta_protetor_novo_pet"},
            )
        except Exception:
            pass
    for tk_fam in fcm_familia:
        try:
            enviar_push_firebase(
                tk_fam,
                f"Família Meus Pets • {pet_d['nome']}",
                f"{pet_d['nome']} mudou para {novo_status.upper()}.",
                {"meu_pet_id": pet_id, "tipo": "familia_cotutor"},
            )
        except Exception:
            pass

    return jsonify({
        "status": "ok",
        "pet": dict(row_atualizado),
        "alerta_criado_id": alerta_criado_id,
        "alerta_desfecho_id": alerta_desfecho_id,
        "comentario_fixado_id": comentario_fixado_id,
    })


@app.route("/api/meus-pets/cotutores", methods=["GET"])
def api_listar_cotutores_familia():
    """Lista vínculos ativos e convites enviados/recebidos de Co-Tutor / Família."""
    token = (request.args.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"ativos": [], "enviados": [], "recebidos": []})
    conn = get_db()
    cur = conn.cursor()
    u_self = cur.execute("SELECT email, nome FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    self_email = (u_self["email"] or "").strip().lower() if u_self else ""
    if self_email:
        try:
            _auto_vincular_cotutor_usuario(cur, token, self_email, (u_self["nome"] or "") if u_self else "")
            conn.commit()
        except Exception:
            pass

    rows_rel = cur.execute("""
        SELECT fc.*,
               uo.nome AS owner_nome_real, uo.email AS owner_email_real, uo.foto_url AS owner_foto,
               uc.nome AS cotutor_nome_real, uc.foto_url AS cotutor_foto
        FROM familia_cotutores fc
        LEFT JOIN usuarios uo ON uo.autor_token = fc.owner_token
        LEFT JOIN usuarios uc ON uc.autor_token = fc.cotutor_token
        WHERE fc.owner_token = ?
           OR fc.cotutor_token = ?
           OR (? != '' AND LOWER(TRIM(fc.cotutor_email)) = ?)
        ORDER BY fc.id DESC
    """, (token, token, self_email, self_email)).fetchall()
    conn.close()

    ativos, enviados, recebidos = [], [], []
    for r in rows_rel:
        d = dict(r)
        st = str(d.get("status") or "pendente").lower()
        if st in ("recusado", "removido"):
            continue
        item = {
            "id": d["id"],
            "owner_token": d["owner_token"],
            "owner_nome": d.get("owner_nome_real") or d.get("owner_nome") or "Familiar",
            "owner_email": d.get("owner_email_real") or d.get("owner_email") or "",
            "owner_foto": d.get("owner_foto") or "",
            "cotutor_token": d.get("cotutor_token") or "",
            "cotutor_nome": d.get("cotutor_nome_real") or d.get("cotutor_nome") or d.get("cotutor_email"),
            "cotutor_email": d.get("cotutor_email") or "",
            "cotutor_foto": d.get("cotutor_foto") or "",
            "status": st,
            "sou_owner": (d["owner_token"] == token),
        }
        if st == "ativo":
            ativos.append(item)
        elif d["owner_token"] == token:
            enviados.append(item)
        else:
            recebidos.append(item)
    return jsonify({"ativos": ativos, "enviados": enviados, "recebidos": recebidos})


@app.route("/api/meus-pets/cotutores/convidar", methods=["POST"])
def api_convidar_cotutor_familia():
    """Envia convite de Co-Tutor / Família por e-mail Google mantendo 2 contas separadas e pets sincronizados."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    email_conv = (data.get("email_convidado") or "").strip().lower()[:150]
    if not token or token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "Conta autenticada obrigatória para convidar familiar."}), 400
    if not email_conv or "@" not in email_conv or "." not in email_conv.split("@", 1)[-1]:
        return jsonify({"error": "Informe o e-mail Google válido do familiar ou cônjuge."}), 400

    conn = get_db()
    cur = conn.cursor()
    owner_u = cur.execute("SELECT nome, email FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    owner_nome = (owner_u["nome"] or "Tutor") if owner_u else "Tutor"
    owner_email = (owner_u["email"] or "").strip().lower() if owner_u else ""
    if owner_email and owner_email == email_conv:
        conn.close()
        return jsonify({"error": "Você informou o seu próprio e-mail. Use o e-mail Google da outra pessoa."}), 400

    alvo_u = cur.execute(
        "SELECT autor_token, nome, fcm_token FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ? AND autor_token != 'alerta_pet_brasil_oficial' ORDER BY id DESC LIMIT 1",
        (email_conv,),
    ).fetchone()
    cotok = (alvo_u["autor_token"] or "") if alvo_u else ""
    conome = (alvo_u["nome"] or "") if alvo_u else (data.get("nome_convidado") or "").strip()[:100]
    if cotok == token:
        conn.close()
        return jsonify({"error": "Este e-mail já pertence à conta atual."}), 400

    cur.execute("""
        INSERT INTO familia_cotutores (owner_token, owner_nome, owner_email, cotutor_token, cotutor_email, cotutor_nome, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pendente', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ON CONFLICT(owner_token, cotutor_email) DO UPDATE SET
            owner_nome = excluded.owner_nome,
            owner_email = excluded.owner_email,
            cotutor_token = CASE WHEN excluded.cotutor_token != '' THEN excluded.cotutor_token ELSE familia_cotutores.cotutor_token END,
            cotutor_nome = CASE WHEN excluded.cotutor_nome != '' THEN excluded.cotutor_nome ELSE familia_cotutores.cotutor_nome END,
            status = CASE WHEN familia_cotutores.status = 'ativo' THEN 'ativo' ELSE 'pendente' END,
            updated_at = CURRENT_TIMESTAMP
    """, (token, owner_nome, owner_email, cotok, email_conv, conome))
    conv_row = cur.execute("SELECT * FROM familia_cotutores WHERE owner_token = ? AND cotutor_email = ?", (token, email_conv)).fetchone()

    if cotok:
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
            VALUES (?, 'familia_cotutor_convite', ?, ?, ?, '', 0)
        """, (
            cotok,
            f"Convite Co-Tutor de {owner_nome}",
            f"{owner_nome} convidou você para compartilhar a carteira Meus Pets da família nos dois celulares. Abra Perfil → Meus Pets para aceitar!",
            str(conv_row["id"]),
        ))
    conn.commit()
    fcm_alvo = (alvo_u["fcm_token"] or "") if alvo_u else ""
    conn.close()
    if fcm_alvo:
        try:
            enviar_push_firebase(
                fcm_alvo,
                f"Convite Co-Tutor • {owner_nome}",
                "Abra Meu Perfil → Meus Pets para aceitar e sincronizar os animais da casa.",
                {"tipo": "familia_cotutor_convite"},
            )
        except Exception:
            pass
    return jsonify({"status": "ok", "convite": dict(conv_row), "usuario_ja_cadastrado": bool(cotok)})


@app.route("/api/meus-pets/cotutores/<int:convite_id>/responder", methods=["POST"])
def api_responder_cotutor_familia(convite_id):
    """Aceita ou recusa convite de Co-Tutor / Família."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    acao = (data.get("acao") or "").strip().lower()
    if not token or acao not in ("aceitar", "recusar"):
        return jsonify({"error": "Parâmetros inválidos."}), 400

    conn = get_db()
    cur = conn.cursor()
    conv = cur.execute("SELECT * FROM familia_cotutores WHERE id = ?", (convite_id,)).fetchone()
    if not conv:
        conn.close()
        return jsonify({"error": "Convite não encontrado."}), 404

    u_self = cur.execute("SELECT nome, email FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    self_email = (u_self["email"] or "").strip().lower() if u_self else ""
    self_nome = (u_self["nome"] or "Familiar") if u_self else "Familiar"
    email_match = bool(self_email and self_email == (conv["cotutor_email"] or "").strip().lower())
    if conv["cotutor_token"] != token and not email_match:
        conn.close()
        return jsonify({"error": "Este convite foi enviado para outro usuário Google."}), 403

    novo_st = "ativo" if acao == "aceitar" else "recusado"
    cur.execute("""
        UPDATE familia_cotutores
        SET status = ?, cotutor_token = ?, cotutor_nome = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (novo_st, token, self_nome, convite_id))
    if acao == "aceitar":
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
            VALUES (?, 'familia_cotutor', ?, ?, ?, '', 0)
        """, (
            conv["owner_token"],
            f"{self_nome} entrou como Co-Tutor!",
            f"{self_nome} aceitou o vínculo de Família em Meus Pets. Os animais agora sincronizam nos dois celulares.",
            str(convite_id),
        ))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "status": novo_st})


@app.route("/api/meus-pets/cotutores/<int:convite_id>", methods=["DELETE"])
def api_remover_cotutor_familia(convite_id):
    """Desvincula um Co-Tutor ou cancela convite pendente."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or request.args.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"error": "Token ausente."}), 400
    conn = get_db()
    cur = conn.cursor()
    conv = cur.execute("SELECT owner_token, cotutor_token FROM familia_cotutores WHERE id = ?", (convite_id,)).fetchone()
    if not conv:
        conn.close()
        return jsonify({"error": "Vínculo não encontrado."}), 404
    if token not in (conv["owner_token"], conv["cotutor_token"]) and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Sem permissão para desvincular."}), 403
    cur.execute("DELETE FROM familia_cotutores WHERE id = ?", (convite_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/farejar/compativeis", methods=["GET"])
def api_farejar_meus_pets_compativeis():
    """
    Farejar nos 2 Mundos (Bloco 2): consulta pets cadastrados em Meus Pets na cidade mediante filtros específicos.
    Blindagem antifurto/LGPD: exige filtros específicos (espécie + característica) e nunca expõe dono/WhatsApp/rua.
    """
    cidade = (request.args.get("cidade") or "").strip()
    especie = (request.args.get("especie") or "").strip().lower()
    porte = (request.args.get("porte") or "").strip().lower()
    sexo = (request.args.get("sexo") or "").strip().lower()
    cor = (request.args.get("cor") or "").strip().lower()
    raca = (request.args.get("raca") or "").strip().lower()

    if not especie or not any([porte, cor, raca]):
        return jsonify({"pets": [], "requer_filtro_especifico": True})

    def _norm_s(v):
        import unicodedata
        s = unicodedata.normalize("NFD", str(v or "").strip().lower())
        return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")

    esp_n = _norm_s(especie)
    if esp_n in ("cao", "cão"):
        esp_n = "cachorro"
    porte_n = _norm_s(porte)
    sexo_n = _norm_s(sexo)
    cor_n = _norm_s(cor)
    raca_n = _norm_s(raca)
    cid_n = normalizar_cidade_busca(cidade or "Cascavel")

    conn = get_db()
    cur = conn.cursor()
    rows = cur.execute("""
        SELECT id, nome, especie, raca, porte, sexo, cor, idade_texto, bairro, cidade, estado, foto_url, ficha_pet_json, status_ciclo
        FROM meus_pets
        WHERE (
            COALESCE(status_ciclo, 'seguro') IN ('resgatado', 'adocao')
            OR (COALESCE(status_ciclo, 'seguro') = 'seguro' AND COALESCE(visibilidade, 'discreto') = 'publico')
        )
        ORDER BY id DESC
        LIMIT 400
    """).fetchall()
    conn.close()

    compativeis = []
    for r in rows:
        d = dict(r)
        if cid_n and normalizar_cidade_busca(d.get("cidade") or "Cascavel") != cid_n:
            continue
        r_esp = _norm_s(d.get("especie") or "")
        if r_esp in ("cao", "cão"):
            r_esp = "cachorro"
        if esp_n == "outro":
            if r_esp in ("cachorro", "gato", "ave", "peixe", "coelho"):
                continue
        elif esp_n and r_esp != esp_n and esp_n not in r_esp:
            continue

        if porte_n:
            r_porte = _norm_s(d.get("porte") or "")
            if porte_n not in r_porte and not r_porte.startswith(porte_n[:3]):
                continue
        if sexo_n:
            r_sexo = _norm_s(d.get("sexo") or "")
            if not r_sexo.startswith(sexo_n[0]):
                continue
        ficha_pub = _parse_ficha_pet(d.get("ficha_pet_json"), incluir_privados=False)
        if cor_n:
            cor_cand = _norm_s(f"{d.get('cor') or ''} {ficha_pub.get('cor') or ''} {ficha_pub.get('padrao_cor') or ''}")
            if cor_n == "rajado":
                if not any(k in cor_cand for k in ("rajad", "tricol", "malhad", "tigrad", "frajol", "manch")):
                    continue
            elif cor_n not in cor_cand:
                continue
        if raca_n and raca_n not in _norm_s(d.get("raca") or ""):
            continue

        compativeis.append({
            "id": d["id"],
            "nome": d.get("nome") or "Pet",
            "especie": d.get("especie") or "",
            "raca": d.get("raca") or "",
            "porte": d.get("porte") or "",
            "sexo": d.get("sexo") or "",
            "cor": d.get("cor") or ficha_pub.get("cor") or "",
            "idade_texto": d.get("idade_texto") or ficha_pub.get("idade_exata") or ficha_pub.get("idade_faixa") or "",
            "bairro": d.get("bairro") or d.get("cidade") or "",
            "cidade": d.get("cidade") or "",
            "estado": d.get("estado") or "",
            "foto_url": d.get("foto_url") or "",
            "ficha_pet": ficha_pub,
            "status_ciclo": d.get("status_ciclo") or "seguro",
        })
        if len(compativeis) >= 20:
            break

    return jsonify({"pets": compativeis})


_TIPOS_PET_BUSCA_VISUAL_PUBLICA = (
    "pet",
    "pet_perdido",
    "pet_resgatado",
    "pet_adocao",
    "pet_avistado",
    "animal_comunitario",
)


def _ensure_alerta_visao_table(cur):
    """Garante a existência da tabela de cache de assinaturas visuais no SQLite."""
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerta_visao_assinaturas (
            alerta_id INTEGER PRIMARY KEY,
            foto_hash TEXT NOT NULL,
            assinatura_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


def _resolver_foto_principal_alerta(foto_url, carrossel_fotos_json=""):
    """Retorna a URL principal da foto do pet, considerando carrossel caso foto_url venha vazia."""
    u = str(foto_url or "").strip()
    if u:
        return u
    raw_car = str(carrossel_fotos_json or "").strip()
    if raw_car.startswith("["):
        try:
            itens = json.loads(raw_car)
            if isinstance(itens, list):
                for it in itens:
                    s = str(it or "").strip()
                    if s:
                        return s
        except Exception:
            pass
    return ""


def _carregar_bytes_foto_pet_local(foto_url):
    """Carrega bytes de imagem de /static/, uploads persistentes ou data:image Base64 sem acessar rede externa."""
    import base64 as _b64

    s = str(foto_url or "").strip()
    if not s:
        return None, ""
    if s.startswith("data:image/"):
        if "," not in s:
            return None, ""
        try:
            _, b64_part = s.split(",", 1)
            raw = _b64.b64decode(b64_part, validate=False)
            if not raw or len(raw) > 6 * 1024 * 1024:
                return None, ""
            return raw, hashlib.sha1(raw).hexdigest()[:16]
        except Exception:
            return None, ""

    limpo = s.split("?", 1)[0].split("#", 1)[0].strip()
    if limpo.startswith("/static/uploads/"):
        fname = os.path.basename(limpo)
        if not fname:
            return None, ""
        for pasta in (app.config.get("UPLOAD_FOLDER"), REPO_UPLOAD_FOLDER):
            if not pasta:
                continue
            cand = os.path.realpath(os.path.join(pasta, fname))
            base_real = os.path.realpath(pasta)
            if cand.startswith(base_real + os.sep) and os.path.isfile(cand):
                try:
                    st = os.stat(cand)
                    with open(cand, "rb") as f:
                        return f.read(), f"{fname}:{int(st.st_mtime)}:{st.st_size}"
                except Exception:
                    return None, ""
        return None, ""

    if limpo.startswith("/static/"):
        rel = limpo[len("/static/"):].lstrip("/\\")
        static_root = os.path.realpath(os.path.join(BASE_DIR, "static"))
        cand = os.path.realpath(os.path.join(static_root, rel))
        if cand.startswith(static_root + os.sep) and os.path.isfile(cand):
            try:
                st = os.stat(cand)
                with open(cand, "rb") as f:
                    return f.read(), f"{rel}:{int(st.st_mtime)}:{st.st_size}"
            except Exception:
                return None, ""
    return None, ""


def _classificar_pelagem_pixel_hsv(h_deg, sat, val):
    """Classifica um pixel RGB/HSV em um dos 9 grupos visuais de pelagem animal."""
    if val < 0.22:
        return 0  # Preto
    if sat < 0.20:
        if val < 0.48:
            return 1  # Cinza Escuro
        if val < 0.78:
            return 2  # Cinza Claro / Prata
        return 3  # Branco / Creme Claro
    if 18.0 <= h_deg <= 52.0 and val >= 0.45:
        return 4  # Caramelo / Dourado
    if 10.0 <= h_deg <= 46.0 and val < 0.45:
        return 5  # Marrom / Castanho
    if h_deg < 18.0 or h_deg >= 340.0:
        return 6  # Ruivo / Ferrugem
    if 52.0 < h_deg <= 76.0 and val >= 0.50:
        return 7  # Amarelo / Creme
    return 8  # Tons Frios / Colorido


_NOMES_PELAGEM_VISAO = (
    "Preto",
    "Cinza Escuro",
    "Cinza Claro",
    "Branco",
    "Caramelo / Dourado",
    "Marrom / Chocolate",
    "Ruivo / Avermelhado",
    "Amarelo / Creme",
    "Colorido / Fundo",
)


def _extrair_assinatura_visual_pet(img_bytes):
    """Extrai assinatura visual multi-sinal em Pillow puro (sem NumPy/OpenCV) para compatibilidade no Render."""
    import colorsys as _cs
    import io as _io
    import math as _m
    from PIL import Image, ImageOps

    if not img_bytes:
        return None
    im = Image.open(_io.BytesIO(img_bytes))
    im = ImageOps.exif_transpose(im)
    if im.mode != "RGB":
        im = im.convert("RGB")
    w_orig, h_orig = im.size
    if w_orig < 8 or h_orig < 8:
        return None

    # Foco central reforçado no rosto/tronco do animal para reduzir interferência de piso/parede do fundo
    cx0, cy0 = int(w_orig * 0.18), int(h_orig * 0.16)
    cx1, cy1 = max(cx0 + 4, int(w_orig * 0.82)), max(cy0 + 4, int(h_orig * 0.84))
    im_center = im.crop((cx0, cy0, cx1, cy1))

    coat_bins = [0.0] * 9
    center_coat_bins = [0.0] * 9
    hsv_bins = [0.0] * 28  # 24 cromaticos (6 H x 2 S x 2 V) + 4 neutros
    for idx_f, (frame, peso) in enumerate(((im.resize((40, 40), Image.Resampling.BILINEAR), 0.22), (im_center.resize((48, 48), Image.Resampling.BILINEAR), 0.78))):
        pixels = frame.getdata()
        inv_n = peso / max(len(pixels), 1)
        inv_center = 1.0 / max(len(pixels), 1)
        for r, g, b in pixels:
            h, s, v = _cs.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            h_deg = h * 360.0
            c_idx = _classificar_pelagem_pixel_hsv(h_deg, s, v)
            coat_bins[c_idx] += inv_n
            if idx_f == 1:
                center_coat_bins[c_idx] += inv_center
            if s < 0.18:
                n_idx = min(3, int(v * 4.0))
                hsv_bins[24 + n_idx] += inv_n
            else:
                h_i = min(5, int(h * 6.0))
                s_i = 0 if s < 0.50 else 1
                v_i = 0 if v < 0.52 else 1
                hsv_bins[h_i * 4 + s_i * 2 + v_i] += inv_n

    # Descritor espacial 3x3 no recorte central (pelagem topo/centro/patas)
    im_zone = im_center.resize((3, 3), Image.Resampling.BILINEAR)
    zone_vec = []
    for r, g, b in im_zone.getdata():
        _, s, v = _cs.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        zone_vec.extend([round(r / 255.0, 4), round(g / 255.0, 4), round(b / 255.0, 4), round(s * 0.6 + v * 0.4, 4)])

    # Estrutura luminosa 8x8 centrada com media zero e norma unitaria
    im_gray = im_center.convert("L").resize((8, 8), Image.Resampling.BILINEAR)
    lum = [float(p) for p in im_gray.getdata()]
    if (max(lum) - min(lum)) < 10.0 and max(center_coat_bins[:8]) > 0.92:
        return {"v": 2, "blank_error": True}
    media_l = sum(lum) / max(len(lum), 1)
    cent = [x - media_l for x in lum]
    norm_l = _m.sqrt(sum(x * x for x in cent))
    struct_vec = [round(x / norm_l, 4) for x in cent] if norm_l > 1e-6 else [0.0] * 64

    # Resumo legivel de pelagem baseado estritamente no centro do animal (evita fundo branco/chao)
    pares_cores = sorted(
        [(center_coat_bins[i], _NOMES_PELAGEM_VISAO[i]) for i in range(8)],
        key=lambda x: x[0],
        reverse=True,
    )
    cores_detectadas = [nome for prop, nome in pares_cores[:3] if prop >= 0.18]
    if not cores_detectadas and pares_cores:
        cores_detectadas = [pares_cores[0][1]]

    return {
        "v": 2,
        "coat_vec": [round(x, 5) for x in coat_bins],
        "hsv_vec": [round(x, 5) for x in hsv_bins],
        "zone_vec": zone_vec,
        "struct_vec": struct_vec,
        "cores": cores_detectadas,
        "aspect": round(w_orig / max(h_orig, 1), 3),
    }


def _cosine_similarity_vecs(va, vb):
    """Calcula similaridade cosseno [0.0..1.0] entre dois vetores numericos."""
    import math as _m

    if not va or not vb or len(va) != len(vb):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for a, b in zip(va, vb):
        fa = float(a)
        fb = float(b)
        dot += fa * fb
        na += fa * fa
        nb += fb * fb
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (_m.sqrt(na) * _m.sqrt(nb))))


def _calcular_compatibilidade_visual_pet(sig_q, sig_c, cand_meta=None, vision_tags=None):
    """Combina pelagem, HSV, distribuicao espacial e estrutura visual retornando (score_0_99, motivos)."""
    sim_coat = max(0.0, _cosine_similarity_vecs(sig_q.get("coat_vec"), sig_c.get("coat_vec")))
    sim_hsv = max(0.0, _cosine_similarity_vecs(sig_q.get("hsv_vec"), sig_c.get("hsv_vec")))

    zv_q = sig_q.get("zone_vec") or []
    zv_c = sig_c.get("zone_vec") or []
    if zv_q and zv_c and len(zv_q) == len(zv_c):
        dist_sq = sum((float(a) - float(b)) ** 2 for a, b in zip(zv_q, zv_c)) / len(zv_q)
        sim_zone = max(0.0, 1.0 - min(1.0, (dist_sq ** 0.5) * 2.2))
    else:
        sim_zone = 0.0

    sim_struct = max(0.0, _cosine_similarity_vecs(sig_q.get("struct_vec"), sig_c.get("struct_vec")))

    bruto = (sim_coat * 0.38) + (sim_hsv * 0.27) + (sim_zone * 0.20) + (sim_struct * 0.15)
    bonus = 0.0
    motivos = []

    cores_q = [c.lower() for c in (sig_q.get("cores") or [])]
    cores_c = [c.lower() for c in (sig_c.get("cores") or [])]
    cores_comuns = [c for c in (sig_c.get("cores") or []) if c.lower() in cores_q]
    if cores_comuns:
        motivos.append(f"Pelagem em comum ({' • '.join(cores_comuns[:2])})")
    elif sim_coat >= 0.78:
        motivos.append("Tonalidade de pelagem semelhante")

    if sim_zone >= 0.72:
        motivos.append("Padrão de distribuição de cores parecido")
    if sim_struct >= 0.58:
        motivos.append("Contraste/silhueta central compatível")

    if vision_tags and cand_meta:
        esp_ia = _norm_txt_clima(vision_tags.get("especie") or "")
        esp_c = _norm_txt_clima(cand_meta.get("especie") or "")
        if esp_ia and esp_c:
            if esp_ia in esp_c or esp_c in esp_ia:
                bonus += 0.06
                motivos.append("Espécie confirmada por IA")
            elif (esp_ia in ("cao", "cachorro") and "gat" in esp_c) or (esp_ia in ("gato", "gat") and ("cao" in esp_c or "cachor" in esp_c)):
                bonus -= 0.12

        palavras_ia = " ".join(str(x) for x in (vision_tags.get("cores") or []) + (vision_tags.get("palavras_chave") or []))
        palavras_ia_n = _norm_txt_clima(palavras_ia)
        cor_c_n = _norm_txt_clima(f"{cand_meta.get('cor') or ''} {cand_meta.get('raca') or ''} {cand_meta.get('descricao') or ''}")
        if palavras_ia_n and cor_c_n:
            for tk in palavras_ia_n.split():
                if len(tk) >= 4 and tk in cor_c_n:
                    bonus += 0.03
                    break

    score = int(round(max(0.0, min(0.99, bruto + bonus)) * 100.0))
    if not motivos:
        motivos.append("Semelhança visual aproximada")
    return score, motivos[:3]


def _analisar_pet_gemini_vision(img_bytes):
    """Hook opcional para Gemini Vision quando GEMINI_API_KEY estiver configurada no servidor."""
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not api_key or not img_bytes:
        return None
    import base64 as _b64

    try:
        b64 = _b64.b64encode(img_bytes).decode("ascii")
        prompt = (
            "Analise apenas a imagem deste animal de estimação e responda SOMENTE um JSON válido com as chaves: "
            '{"especie": "cao|gato|ave|coelho|outro", "cores": ["lista curta em portugues"], '
            '"raca_provavel": "texto curto ou SRD", "porte_estimado": "pequeno|medio|grande", '
            '"caracteristicas": "frase curta descrevendo focinho, orelhas e manchas", "palavras_chave": ["3 palavras"]}.'
        )
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                ]
            }],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 250},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        resp = requests.post(url, json=payload, timeout=6)
        if resp.status_code != 200:
            return None
        cand_txt = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
        m = re.search(r"\{.*\}", cand_txt, re.S)
        if not m:
            return None
        parsed = json.loads(m.group(0))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


@app.route("/api/farejar/por-foto", methods=["POST"])
def api_farejar_por_foto():
    """Embrião da busca visual por IA: analisa foto enviada contra alertas ativos públicos (exclui Meus Pets discretos)."""
    import base64 as _b64
    import io as _io
    from PIL import Image

    ip_cli = _obter_ip_cliente()
    ok_min, _ = _verificar_rate_limit_geral("farejar_ia_min", ip_cli, 60, 12, registrar=True)
    if not ok_min:
        return jsonify({"error": "Muitas análises visuais em sequência. Aguarde alguns segundos e tente novamente."}), 429

    img_bytes = None
    cidade_raw = ""
    filtro_tipo = "todos"
    especie_filtro = ""
    autor_token_req = ""

    if request.files:
        f = next((request.files[k] for k in ("foto", "file", "imagem") if k in request.files), None) or next(iter(request.files.values()), None)
        if f:
            img_bytes = f.read(6 * 1024 * 1024 + 1)
        cidade_raw = (request.form.get("cidade") or "").strip()
        filtro_tipo = (request.form.get("filtro_tipo") or "todos").strip().lower()
        especie_filtro = (request.form.get("especie") or "").strip().lower()
        autor_token_req = (request.form.get("autor_token") or "").strip()
    else:
        data = request.get_json(silent=True) or {}
        b64_str = str(data.get("foto_base64") or "").strip()
        if b64_str:
            if "," in b64_str:
                b64_str = b64_str.split(",", 1)[1]
            try:
                img_bytes = _b64.b64decode(b64_str, validate=False)
            except Exception:
                img_bytes = None
        cidade_raw = (data.get("cidade") or "").strip()
        filtro_tipo = (data.get("filtro_tipo") or "todos").strip().lower()
        especie_filtro = (data.get("especie") or "").strip().lower()
        autor_token_req = (data.get("autor_token") or "").strip()

    if not img_bytes or len(img_bytes) > 6 * 1024 * 1024:
        return jsonify({"error": "Envie uma foto válida do animal (até 6 MB) para análise."}), 400

    try:
        im_check = Image.open(_io.BytesIO(img_bytes))
        im_check.verify()
        sig_query = _extrair_assinatura_visual_pet(img_bytes)
    except Exception:
        sig_query = None

    if not sig_query:
        return jsonify({"error": "Não foi possível ler a imagem enviada. Tente outra foto JPG, PNG ou WEBP."}), 400
    if sig_query.get("blank_error"):
        return jsonify({"error": "A imagem enviada parece estar em branco ou sem detalhes. Selecione outra foto da galeria."}), 400

    # Normaliza imagem para JPEG leve caso Gemini Vision esteja habilitado no servidor
    vision_tags = None
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        try:
            im_v = Image.open(_io.BytesIO(img_bytes)).convert("RGB")
            im_v.thumbnail((640, 640))
            buf_v = _io.BytesIO()
            im_v.save(buf_v, "JPEG", quality=82)
            vision_tags = _analisar_pet_gemini_vision(buf_v.getvalue())
        except Exception:
            vision_tags = None

    tipos_map = {
        "pet_perdido": ("pet_perdido", "pet"),
        "pet_resgatado": ("pet_resgatado",),
        "pet_adocao": ("pet_adocao",),
        "pet_avistado": ("pet_avistado",),
    }
    tipos_alvo = tipos_map.get(filtro_tipo, _TIPOS_PET_BUSCA_VISUAL_PUBLICA)
    placeholders = ",".join(["?"] * len(tipos_alvo))

    cidade_norm = ""
    if cidade_raw and cidade_raw.lower() not in ("todas", "global", "brasil", "all", "todas as cidades"):
        cidade_norm = normalizar_cidade_busca(cidade_raw)

    conn = get_db()
    cur = conn.cursor()
    _ensure_alerta_visao_table(cur)

    sql = f"""
        SELECT a.*, COALESCE(u.nome, a.autor_nome) AS autor_nome_real,
               COALESCE(u.foto_url, '') AS autor_foto_real,
               COALESCE(u.verificado, 0) AS autor_verificado_flag
        FROM alertas a
        LEFT JOIN usuarios u ON u.autor_token = a.autor_token AND COALESCE(a.autor_token, '') != ''
        WHERE a.pilar = 'pet'
          AND a.ativo = 1
          AND COALESCE(a.sigiloso, 0) = 0
          AND a.tipo IN ({placeholders})
          AND COALESCE(a.status_pet, '') NOT IN ('reencontrado', 'encontrado', 'adotado', 'doado', 'memorial')
    """
    params = list(tipos_alvo)
    if cidade_norm:
        sql += " AND a.cidade_norm = ?"
        params.append(cidade_norm)
    sql += " ORDER BY a.id DESC LIMIT 240"
    rows = [dict(r) for r in cur.execute(sql, params).fetchall()]

    # Fallback nacional caso nao haja fotos na cidade filtrada
    if not rows and cidade_norm:
        sql_global = sql.replace(" AND a.cidade_norm = ?", "")
        rows = [dict(r) for r in cur.execute(sql_global, list(tipos_alvo)).fetchall()]

    cache_db = {
        int(c["alerta_id"]): (c["foto_hash"], c["assinatura_json"])
        for c in cur.execute("SELECT alerta_id, foto_hash, assinatura_json FROM alerta_visao_assinaturas").fetchall()
    }

    novos_cache = []
    avaliados = []
    esp_filtro_n = _norm_txt_clima(especie_filtro)
    esp_alvo_norm = "" if (not esp_filtro_n or esp_filtro_n in ("outro", "outros")) else normalizar_especie_pet(especie_filtro).lower()
    for r in rows:
        if esp_filtro_n:
            r_esp_norm = normalizar_especie_pet(r.get("especie") or "", r.get("titulo") or "", r.get("descricao") or "").lower()
            if esp_filtro_n in ("outro", "outros"):
                if r_esp_norm in ("cao", "gato", "ave"):
                    continue
            elif esp_alvo_norm and r_esp_norm != esp_alvo_norm:
                continue

        foto_al = _resolver_foto_principal_alerta(r.get("foto_url"), r.get("carrossel_fotos_json"))
        if not foto_al:
            continue

        img_cand_bytes, cand_hash = _carregar_bytes_foto_pet_local(foto_al)
        if not img_cand_bytes:
            continue
        cand_hash_v2 = f"v2:{cand_hash}"

        sig_cand = None
        cached = cache_db.get(int(r["id"]))
        if cached and cached[0] == cand_hash_v2:
            try:
                sig_cand = json.loads(cached[1])
            except Exception:
                sig_cand = None

        if not sig_cand:
            try:
                sig_cand = _extrair_assinatura_visual_pet(img_cand_bytes)
            except Exception:
                sig_cand = None
            if sig_cand and not sig_cand.get("blank_error"):
                novos_cache.append((int(r["id"]), cand_hash_v2, json.dumps(sig_cand, ensure_ascii=False)))

        if not sig_cand or sig_cand.get("blank_error"):
            continue

        ficha_raw = _parse_ficha_pet(r.get("ficha_pet_json"), incluir_privados=False)
        meta_c = {
            "especie": r.get("especie") or ficha_raw.get("especie") or "",
            "cor": ficha_raw.get("cor") or "",
            "raca": ficha_raw.get("raca") or "",
            "descricao": r.get("descricao") or "",
        }
        score_ia, motivos_ia = _calcular_compatibilidade_visual_pet(sig_query, sig_cand, meta_c, vision_tags)

        eh_dono = bool(autor_token_req and r.get("autor_token") and r["autor_token"] == autor_token_req)
        prec_r = _resolver_precisao_local(r.get("tipo"), r.get("status_pet"), r.get("subtipo_evento"), r.get("precisao_local"))
        lat_ex, lng_ex = (r.get("lat"), r.get("lng"))
        if prec_r == "aproximada_200m":
            lat_ex, lng_ex = _aplicar_mascara_area_200m(r.get("id"), lat_ex, lng_ex)

        item_pub = {
            "id": r["id"],
            "pilar": "pet",
            "tipo": r.get("tipo") or "pet_perdido",
            "status_pet": r.get("status_pet") or "",
            "titulo": r.get("titulo") or "Animal na Rede",
            "descricao": r.get("descricao") or "",
            "bairro": r.get("bairro") or r.get("cidade") or "",
            "cidade": r.get("cidade") or "",
            "estado": r.get("estado") or "",
            "especie": r.get("especie") or "",
            "porte": r.get("porte") or "",
            "sexo": r.get("sexo") or "",
            "foto_url": foto_al,
            "lat": lat_ex,
            "lng": lng_ex,
            "precisao_local": prec_r,
            "area_protegida": bool(prec_r == "aproximada_200m"),
            "autor_token": r.get("autor_token") or "",
            "autor_nome": r.get("autor_nome_real") or r.get("autor_nome") or "Cidadão",
            "autor_foto": r.get("autor_foto_real") or "",
            "autor_verificado": int(r.get("autor_verificado_flag") or 0),
            "fonte_tipo": r.get("fonte_tipo") or "",
            "tem_tutor_notificavel": bool(r.get("autor_token") and r.get("autor_token") != "imprensa_local" and (r.get("fonte_tipo") or "") != "imprensa"),
            "ficha_pet": _parse_ficha_pet(r.get("ficha_pet_json"), incluir_privados=eh_dono),
            "created_at": r.get("created_at") or "",
            "score_ia": score_ia,
            "motivos_ia": motivos_ia,
            "cores_detectadas_cand": sig_cand.get("cores") or [],
        }
        avaliados.append(item_pub)

    if novos_cache:
        cur.executemany("""
            INSERT INTO alerta_visao_assinaturas (alerta_id, foto_hash, assinatura_json, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(alerta_id) DO UPDATE SET
                foto_hash = excluded.foto_hash,
                assinatura_json = excluded.assinatura_json,
                updated_at = CURRENT_TIMESTAMP
        """, novos_cache)
        conn.commit()
    conn.close()

    avaliados.sort(key=lambda x: (x["score_ia"], 1 if x.get("tipo") == "pet_perdido" else 0, x["id"]), reverse=True)
    filtrados = [x for x in avaliados if x["score_ia"] >= 56]
    top_resultados = filtrados[:8]
    for it_r in top_resultados:
        sc = int(it_r.get("score_ia") or 0)
        it_r["match_nivel"] = "alta" if sc >= 75 else ("media" if sc >= 58 else "aproximada")

    return jsonify({
        "ok": True,
        "motor_ia": "hibrido_gemini_vision" if vision_tags else "visual_local",
        "analise": {
            "cores_detectadas": sig_query.get("cores") or [],
            "especie_ia": (vision_tags or {}).get("especie") or "",
            "raca_ia": (vision_tags or {}).get("raca_provavel") or "",
            "caracteristicas_ia": (vision_tags or {}).get("caracteristicas") or "",
            "total_analisados": len(avaliados),
            "aviso_beta": "Farejar por IA (versão inicial): classifica os animais ativos mais próximos visualmente por pelagem, distribuição de cores e formato. Nunca inclui cadastros discretos de Meus Pets.",
        },
        "resultados": top_resultados,
    })


@app.route("/api/meus-pets/<int:pet_id>/avisar-encontrado", methods=["POST"])
def api_avisar_encontrado_meu_pet(pet_id):
    """Notifica imediatamente o tutor e co-tutores quando alguém avista/encontra um pet cadastrado em Meus Pets (SEM WhatsApp P2P)."""
    data = request.get_json(silent=True) or {}
    av_nome = (data.get("avistador_nome") or "Cidadão na Rede").strip()[:80]
    bairro = (data.get("bairro") or "").strip()[:80]
    obs = (data.get("observacao") or "").strip()[:300]

    conn = get_db()
    cur = conn.cursor()
    mp = cur.execute("SELECT id, autor_token, nome, cidade, bairro, alerta_ativo_id FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
    if not mp:
        conn.close()
        return jsonify({"error": "Pet não encontrado."}), 404

    fam_tokens = _obter_familia_tokens(cur, mp["autor_token"])
    destinos = [t for t in fam_tokens if t]
    local_txt = bairro or mp["bairro"] or mp["cidade"] or "sua cidade"
    msg = (
        f"ATENÇÃO! {av_nome} marcou 'Achei este animal!' perto de {local_txt} para o seu pet {mp['nome']}."
        + (f" Obs.: {obs}" if obs else "")
        + " Combine sempre pelo Chat de Transparência ou com apoio da Mediação por ONG em local público seguro."
    )
    link_alerta = str(mp["alerta_ativo_id"]) if mp["alerta_ativo_id"] else ""
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fcm_destinos = []
    for tok_d in destinos:
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
            VALUES (?, 'achei_meu_pet', ?, ?, ?, ?, 0, ?)
        """, (tok_d, f"POSSÍVEL ENCONTRO: {mp['nome']}!", msg[:580], str(pet_id), link_alerta, agora))
        ur = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (tok_d,)).fetchone()
        if ur and ur["fcm_token"]:
            fcm_destinos.append(ur["fcm_token"])
    conn.commit()
    conn.close()

    for tk_f in fcm_destinos:
        try:
            enviar_push_firebase(
                tk_f,
                f"Achei seu pet {mp['nome']}!",
                f"Alguém marcou possível encontro em {local_txt}. Abra Minhas Notificações!",
                {"meu_pet_id": pet_id, "tipo": "achei_meu_pet"},
            )
        except Exception:
            pass
    return jsonify({"ok": True, "mensagem": "Aviso urgente enviado para a família do pet em Minhas Notificações!"})


@app.route("/api/meus-pets/<int:pet_id>", methods=["DELETE"])
def api_excluir_meu_pet(pet_id):
    """Remove o pet de Meus Pets e desativa eventual alerta público vinculado."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or request.args.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"error": "Token ausente."}), 400
    conn = get_db()
    cur = conn.cursor()
    pet = cur.execute("SELECT id, autor_token, alerta_ativo_id FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
    if not pet:
        conn.close()
        return jsonify({"error": "Pet não encontrado."}), 404
    if pet["autor_token"] != token and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Sem permissão para excluir este pet."}), 403
    if pet["alerta_ativo_id"]:
        cur.execute("UPDATE alertas SET ativo = 0, contato = '', contato_avistador = '' WHERE id = ? OR pet_pai_id = ?", (pet["alerta_ativo_id"], pet["alerta_ativo_id"]))
    cur.execute("DELETE FROM meus_pets WHERE id = ?", (pet_id,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "excluido": pet_id})


@app.route("/api/mesa/salvar-catalogo", methods=["POST"])
def salvar_catalogo_mesa():
    """
    Grava as coordenadas e dados dos parceiros diretamente no disco do servidor
    (static/darkplanner_parceiros_completos.json) e sincroniza as coordenadas com o banco SQLite.
    Garante persistência permanente mesmo se o cache for limpo ou se o servidor reiniciar.
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        parceiros = data.get("parceiros", [])
        if not parceiros:
            return jsonify({"error": "Lista de parceiros vazia."}), 400

        caminho_json = os.path.join(os.path.dirname(__file__), "static", "darkplanner_parceiros_completos.json")
        with open(caminho_json, "w", encoding="utf-8") as f:
            json.dump(parceiros, f, ensure_ascii=False, indent=2)

        # Sincroniza posições no banco SQLite
        conn = get_db()
        cur = conn.cursor()
        for p in parceiros:
            nome = (p.get("nome") or "").strip()
            pos = p.get("posicao_mapa") or {}
            lat = pos.get("lat") or p.get("lat")
            lng = pos.get("lng") or p.get("lng")
            bairro = pos.get("bairro") or p.get("bairro") or "Centro"
            endereco = pos.get("endereco") or p.get("endereco") or ""
            categoria = p.get("categoria") or "geral"
            whats = p.get("telefone_whatsapp") or p.get("telefone") or ""
            ativo = 0 if pos.get("oculto") else 1

            if nome and lat and lng:
                try:
                    cur.execute("SELECT id FROM parceiros WHERE nome = ?", (nome,))
                    row = cur.fetchone()
                    if row:
                        cur.execute("""
                            UPDATE parceiros
                            SET lat = ?, lng = ?, bairro = ?, endereco = ?, telefone_whatsapp = ?, categoria = ?, ativo = ?
                            WHERE id = ?
                        """, (float(lat), float(lng), bairro, endereco, whats, categoria, ativo, row["id"]))
                    else:
                        cur.execute("""
                            INSERT INTO parceiros (nome, categoria, bairro, endereco, telefone_whatsapp, lat, lng, ativo)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (nome, categoria, bairro, endereco, whats, float(lat), float(lng), ativo))
                except Exception as sql_err:
                    print(f"[MESA] Aviso ao sincronizar parceiro {nome} no SQLite: {sql_err}")

        conn.commit()
        conn.close()

        print(f"[MESA] Catálogo de parceiros salvo com sucesso: {len(parceiros)} registros.")
        return jsonify({"ok": True, "total": len(parceiros), "mensagem": "Catálogo salvo permanentemente no disco e no banco!"})
    except Exception as e:
        print(f"[MESA] Erro ao salvar catálogo no servidor: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/mesa/salvar-perfis", methods=["POST"])
def salvar_perfis_mesa():
    """
    Grava as coordenadas e dados dos perfis de pets diretamente no disco
    (static/darkplanner_perfis_completos.json) e sincroniza as ocorrências no banco SQLite.
    Garante persistência permanente das ruas e bairros definidos pelo Rigo na Mesa.
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        perfis = data.get("perfis", [])
        if not perfis:
            return jsonify({"error": "Lista de perfis vazia."}), 400

        caminho_json = os.path.join(os.path.dirname(__file__), "static", "darkplanner_perfis_completos.json")
        with open(caminho_json, "w", encoding="utf-8") as f:
            json.dump(perfis, f, ensure_ascii=False, indent=2)

        # Sincroniza posições e ocorrências no SQLite
        conn = get_db()
        cur = conn.cursor()
        for idx, p in enumerate(perfis):
            pet = p.get("pet", {})
            tutor = p.get("tutor", {})
            pos = p.get("posicao_mapa", {})
            nome_pet = pet.get("nome", "Pet")
            raca = pet.get("raca", "")
            titulo = f"{nome_pet} • {raca}" if raca else nome_pet
            eh_adocao = (pet.get("tipo_ocorrencia") == "adocao")
            tipo = "pet_adocao" if eh_adocao else "pet_perdido"
            status_pet = "adocao" if eh_adocao else "desaparecido"
            lat = pos.get("lat")
            lng = pos.get("lng")
            rua = pos.get("rua") or "Cascavel"
            bairro = pos.get("bairro") or tutor.get("bairro_origem") or "Cascavel"
            tutor_nome = tutor.get("nome") or "Tutor em Cascavel"
            telefone = tutor.get("telefone") or ""
            foto_url = pet.get("foto_url") or ""
            alerta_id = pos.get("alerta_id") or (5500 + idx + 1)

            if lat and lng and pos.get("fixado"):
                cur.execute("SELECT id FROM alertas WHERE id = ?", (alerta_id,))
                if cur.fetchone():
                    cur.execute("""
                        UPDATE alertas
                        SET titulo = ?, tipo = ?, status_pet = ?, lat = ?, lng = ?, rua = ?, bairro = ?,
                            foto_url = ?, contato = ?, autor_nome = ?, fonte_nome = ?, ativo = 1
                        WHERE id = ?
                    """, (titulo, tipo, status_pet, float(lat), float(lng), rua, bairro, foto_url, telefone, tutor_nome, tutor_nome, alerta_id))
                else:
                    cur.execute("""
                        INSERT INTO alertas (
                            id, tipo, pilar, cidade, titulo, descricao, rua, bairro, lat, lng,
                            peso, confirmacoes, ativo, created_at, foto_url, contato, recompensa,
                            fonte_tipo, fonte_nome, especie, porte, status_pet, autor_nome
                        ) VALUES (?, ?, 'pet', 'Cascavel', ?, ?, ?, ?, ?, ?, 1, 1, 1, datetime('now'), ?, ?, '', 'comunidade_pet', ?, ?, ?, ?, ?)
                    """, (alerta_id, tipo, titulo, f"{pet.get('detalhes','')} Tutor: {tutor_nome}.", rua, bairro, float(lat), float(lng), foto_url, telefone, tutor_nome, pet.get("categoria","cao"), pet.get("porte","Médio"), status_pet, tutor_nome))
        conn.commit()
        conn.close()
        print(f"[MESA] {len(perfis)} perfis de pets salvos com sucesso permanente no disco e banco!")
        return jsonify({"ok": True, "total": len(perfis), "mensagem": "Perfis e ruas gravados com sucesso permanente!"})
    except Exception as e:
        print(f"[MESA] Erro ao salvar perfis: {e}")
        return jsonify({"error": str(e)}), 500


# ============================================================================
# COCKPIT EXECUTIVO & PAINEL DE CONTROLE DIRETO DO RIGO (SEM DEPENDÊNCIA DE IA)
# ============================================================================

@app.route("/api/cockpit/metricas", methods=["GET"])
def cockpit_metricas():
    """
    Dashboard Master Executivo: Contadores reais em tempo real do banco de dados SQLite.
    Perfis, Animais Perdidos, Adoção, Encontrados, Denúncias, Segurança, Utilidade e Parceiros.
    """
    cidade = request.args.get("cidade", "Cascavel").strip()
    conn = get_db()
    cur = conn.cursor()

    # Contagem de usuários/perfis cadastrados
    try:
        cur.execute("SELECT COUNT(*) FROM usuarios")
        total_usuarios_db = cur.fetchone()[0]
    except Exception:
        total_usuarios_db = 0

    # Contagem de alertas por tipo/status
    cur.execute("""
        SELECT
            SUM(CASE WHEN pilar = 'pet' AND status_pet = 'desaparecido' AND ativo = 1 THEN 1 ELSE 0 END) AS pets_desaparecidos,
            SUM(CASE WHEN pilar = 'pet' AND (status_pet = 'adocao' OR tipo = 'pet_adocao') AND ativo = 1 THEN 1 ELSE 0 END) AS pets_adocao,
            SUM(CASE WHEN pilar = 'pet' AND status_pet = 'encontrado' THEN 1 ELSE 0 END) AS pets_encontrados,
            SUM(CASE WHEN (COALESCE(sigiloso, 0) = 1 OR LOWER(tipo) LIKE '%denuncia%') AND ativo = 1 THEN 1 ELSE 0 END) AS denuncias_total,
            SUM(CASE WHEN pilar = 'seguranca' AND ativo = 1 THEN 1 ELSE 0 END) AS seguranca_total,
            SUM(CASE WHEN pilar = 'utilidade' AND ativo = 1 THEN 1 ELSE 0 END) AS utilidade_total
        FROM alertas
        WHERE LOWER(COALESCE(cidade, 'Cascavel')) = LOWER(?)
    """, (cidade,))
    row_alertas = dict(cur.fetchone() or {})

    # Parceiros cadastrados (100% real do banco, sem número mínimo fictício)
    try:
        cur.execute("SELECT COUNT(*) FROM parceiros WHERE ativo = 1")
        parceiros_db = cur.fetchone()[0]
    except Exception:
        parceiros_db = 0

    # ONGs cadastradas (100% real do banco — corrige antigo fallback fixo 6)
    try:
        cur.execute("SELECT COUNT(*) FROM ongs WHERE COALESCE(ativo, 1) = 1")
        ongs_db = cur.fetchone()[0]
    except Exception:
        try:
            cur.execute("SELECT COUNT(*) FROM ongs")
            ongs_db = cur.fetchone()[0]
        except Exception:
            ongs_db = 0

    # Ocorrências ativas totais no banco
    try:
        cur.execute("SELECT COUNT(*) FROM alertas WHERE ativo = 1")
        ocorrencias_ativas_total = cur.fetchone()[0]
    except Exception:
        ocorrencias_ativas_total = 0

    conn.close()

    return jsonify({
        "ok": True,
        "cidade": cidade,
        "total_perfis": total_usuarios_db,
        "perfis_cadastrados_app": total_usuarios_db,
        "total_ongs": ongs_db,
        "ongs": ongs_db,
        "ocorrencias_total": ocorrencias_ativas_total,
        "animais_perdidos": int(row_alertas.get("pets_desaparecidos") or 0),
        "animais_adocao": int(row_alertas.get("pets_adocao") or 0),
        "animais_encontrados": int(row_alertas.get("pets_encontrados") or 0),
        "denuncias_total": int(row_alertas.get("denuncias_total") or 0),
        "seguranca_total": int(row_alertas.get("seguranca_total") or 0),
        "utilidade_total": int(row_alertas.get("utilidade_total") or 0),
        "parceiros_total": parceiros_db
    })


@app.route("/api/mesa/ti/reset-producao", methods=["POST"])
def mesa_ti_reset_producao():
    """
    Reset de Lançamento (Preparação para Operação Real):
    Exclui os dados de teste/demonstração mantendo 100% do esqueleto do banco,
    cidades_liberadas, lógica e o perfil oficial alerta_pet_brasil_oficial.
    Exige confirmacao == 'ZERAR'.
    """
    data = request.get_json(silent=True) or {}
    if str(data.get("confirmacao", "")).strip().upper() != "ZERAR":
        return jsonify({"ok": False, "error": "Confirmação inválida. Digite ZERAR."}), 400

    manter_rigo = bool(data.get("manter_rigo", True))
    conn = get_db()
    cur = conn.cursor()
    removidos = {}

    for tbl in ["alertas", "apoios_pets", "adocao_aceites", "avistamentos_denuncias", "informantes_bloqueados_tutor", "parceiro_produtos", "parceiros", "leads_cidades"]:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {tbl}")
            removidos[tbl] = cur.fetchone()[0]
            cur.execute(f"DELETE FROM {tbl}")
        except Exception:
            pass

    try:
        if manter_rigo:
            cur.execute("DELETE FROM usuarios WHERE autor_token NOT IN ('alerta_pet_brasil_oficial', 'tutor_rodrigo', 'au_ycb93xuab4cmx0l046g')")
            cur.execute("DELETE FROM ongs WHERE LOWER(COALESCE(nome, '')) NOT LIKE '%trono da promessa%'")
        else:
            cur.execute("DELETE FROM usuarios WHERE autor_token != 'alerta_pet_brasil_oficial'")
            cur.execute("DELETE FROM ongs")
    except Exception:
        pass

    conn.commit()
    conn.close()
    return jsonify({"ok": True, "removidos": removidos, "manter_rigo": manter_rigo})


@app.route("/api/cockpit/feed", methods=["GET"])
def cockpit_feed():
    """
    Feed de Moderação & Auditoria: lista as últimas postagens públicas e denúncias
    para o Rigo poder fiscalizar, excluir ou banir com 1 clique direto da Mesa.
    """
    filtro = request.args.get("filtro", "todos").strip().lower()
    conn = get_db()
    cur = conn.cursor()

    query = """
        SELECT id, tipo, titulo, descricao, rua, bairro, cidade, uf, estado,
               especie, porte, autor_nome, fonte_nome, lat, lng, foto_url, contato, pilar,
               status_pet, sigiloso, orgao_destino, created_at, ativo, autor_token,
               denunciante_nome, denunciante_whatsapp, infrator_nome
        FROM alertas
    """
    params = []
    if filtro == "pet":
        query += " WHERE pilar = 'pet'"
    elif filtro == "denuncia":
        query += " WHERE COALESCE(sigiloso, 0) = 1 OR LOWER(tipo) LIKE '%denuncia%'"
    elif filtro == "seguranca":
        query += " WHERE pilar = 'seguranca'"
    elif filtro == "utilidade":
        query += " WHERE pilar = 'utilidade'"

    query += " ORDER BY id DESC LIMIT 500"

    cur.execute(query, tuple(params))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({"ok": True, "feed": rows, "total": len(rows)})


@app.route("/api/cockpit/excluir-postagem/<int:alerta_id>", methods=["DELETE", "POST"])
def cockpit_excluir_postagem(alerta_id):
    """
    Exclusão Direta da Mesa Operacional: remove a postagem imprópria/spam/pornografia
    do app e do mapa imediatamente (Bypass Master do Rigo).
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE alertas SET ativo = 0, contato = '' WHERE id = ? OR pet_pai_id = ?", (alerta_id, alerta_id))
    cur.execute("DELETE FROM alertas WHERE id = ? OR pet_pai_id = ?", (alerta_id, alerta_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": alerta_id, "mensagem": f"Postagem #{alerta_id} excluída com sucesso do aplicativo."})


@app.route("/api/cockpit/excluir-por-pet", methods=["DELETE", "POST"])
def cockpit_excluir_por_pet():
    """
    Exclui ocorrências de um pet específico pelo nome (ex: Mel, Rex) quando retirado da Mesa.
    Garante sincronização total entre o mapa de GPS e o Painel Geral.
    """
    nome = request.args.get("nome", "").strip()
    if not nome:
        data = request.get_json(force=True, silent=True) or {}
        nome = (data.get("nome") or "").strip()
    if not nome:
        return jsonify({"error": "Nome do pet obrigatório."}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM alertas WHERE titulo LIKE ? OR descricao LIKE ?", (f"%{nome}%", f"%{nome}%"))
    qtd = cur.rowcount
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "removidos": qtd, "mensagem": f"Ocorrências de '{nome}' excluídas com sucesso."})


@app.route("/api/cockpit/banir-usuario", methods=["POST"])
def cockpit_banir_usuario():
    """
    Banimento Exclusivo da Mesa Operacional / Diretoria:
    Recebe o autor_token, protege contas administrativas/fundadores, desativa todas as
    publicações do infrator e bloqueia novos envios em usuarios_bloqueados.
    """
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    motivo = (data.get("motivo") or "Conteúdo indevido / Violação das Diretrizes").strip()

    if not token:
        return jsonify({"error": "autor_token é obrigatório para banimento."}), 400

    conn = get_db()
    cur = conn.cursor()
    if _eh_conta_protegida_admin(cur, token):
        conn.close()
        return jsonify({"error": "Conta oficial ou de administrador protegida — não pode ser banida."}), 403
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios_bloqueados (
            token TEXT PRIMARY KEY,
            motivo TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("INSERT OR REPLACE INTO usuarios_bloqueados (token, motivo) VALUES (?, ?)", (token, motivo))
    cur.execute("UPDATE alertas SET ativo = 0 WHERE autor_token = ?", (token,))
    cur.execute("UPDATE usuarios SET fcm_token = '' WHERE autor_token = ?", (token,))
    try:
        cur.execute(
            "UPDATE avistamentos_denuncias SET status_analise = 'banido_mesa' WHERE avistador_token = ? AND COALESCE(status_analise, 'pendente') = 'pendente'",
            (token,),
        )
    except Exception:
        pass
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "token": token, "mensagem": "Usuário banido pela Mesa com sucesso e todas as publicações removidas do ar."})


@app.route("/api/cockpit/desbanir-usuario", methods=["POST"])
def cockpit_desbanir_usuario():
    """Permite exclusivamente à Mesa Operacional reverter um banimento em usuarios_bloqueados."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    if not token:
        return jsonify({"error": "autor_token é obrigatório."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM usuarios_bloqueados WHERE token = ?", (token,))
    removido = cur.rowcount
    try:
        cur.execute(
            "UPDATE avistamentos_denuncias SET status_analise = 'dispensado_mesa' WHERE avistador_token = ? AND status_analise = 'banido_mesa'",
            (token,),
        )
    except Exception:
        pass
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "token": token, "removido": removido, "mensagem": "Bloqueio removido pela Mesa com sucesso."})


@app.route("/api/mesa/sinalizacoes-avistamentos", methods=["GET"])
def mesa_listar_sinalizacoes_avistamentos():
    """
    Painel de Inteligência Anti-Trote (Exclusivo Mesa):
    Agrupa sinalizações de 'Não é o meu pet', 'Informação Errada' e 'Golpe/Chantagem' por
    informante para a Mesa detectar quem erra/mente repetidamente entre vários tutores e decidir se bane.
    """
    conn = get_db()
    cur = conn.cursor()
    rows = cur.execute("""
        SELECT d.id, d.avistamento_id, d.pet_pai_id, d.tutor_token, d.avistador_token,
               d.motivo, COALESCE(d.tipo_sinalizacao, 'trote') AS tipo_sinalizacao,
               COALESCE(d.status_analise, 'pendente') AS status_analise, d.created_at,
               pai.titulo AS pet_titulo, pai.bairro AS pet_bairro,
               u_inf.nome AS inf_nome, u_inf.email AS inf_email, u_inf.whatsapp AS inf_whatsapp,
               u_inf.cidade AS inf_cidade, COALESCE(u_inf.verificado, 0) AS inf_verificado,
               u_tut.nome AS tutor_nome,
               ub.motivo AS ban_motivo, ub.created_at AS ban_em
        FROM avistamentos_denuncias d
        LEFT JOIN alertas pai ON pai.id = d.pet_pai_id
        LEFT JOIN usuarios u_inf ON u_inf.autor_token = d.avistador_token
        LEFT JOIN usuarios u_tut ON u_tut.autor_token = d.tutor_token
        LEFT JOIN usuarios_bloqueados ub ON ub.token = d.avistador_token
        WHERE COALESCE(TRIM(d.avistador_token), '') != ''
        ORDER BY d.id DESC
        LIMIT 500
    """).fetchall()

    grupos = {}
    for r in rows:
        tok = (r["avistador_token"] or "").strip()
        if not tok:
            continue
        tsin = (r["tipo_sinalizacao"] or "trote").strip().lower()
        st_an = (r["status_analise"] or "pendente").strip().lower()
        g = grupos.setdefault(tok, {
            "avistador_token": tok,
            "nome": r["inf_nome"] or "Usuário sem nome",
            "email": r["inf_email"] or "",
            "whatsapp": r["inf_whatsapp"] or "",
            "cidade": r["inf_cidade"] or "",
            "verificado": int(r["inf_verificado"] or 0),
            "eh_protegida": _eh_conta_protegida_admin(cur, tok),
            "ja_banido": bool(r["ban_motivo"]),
            "ban_motivo": r["ban_motivo"] or "",
            "total_sinalizacoes": 0,
            "pendentes": 0,
            "tutores_set": set(),
            "qtd_nao_confirmado": 0,
            "qtd_erro": 0,
            "qtd_golpe": 0,
            "ultima_data": r["created_at"] or "",
            "eventos": [],
        })
        g["total_sinalizacoes"] += 1
        if st_an == "pendente":
            g["pendentes"] += 1
        if r["tutor_token"]:
            g["tutores_set"].add(r["tutor_token"])
        if tsin == "nao_confirmado_tutor":
            g["qtd_nao_confirmado"] += 1
        elif tsin == "golpe_chantagem":
            g["qtd_golpe"] += 1
        else:
            g["qtd_erro"] += 1
        if len(g["eventos"]) < 6:
            g["eventos"].append({
                "id": r["id"],
                "pet_pai_id": r["pet_pai_id"],
                "pet_titulo": r["pet_titulo"] or f"Pet #{r['pet_pai_id']}",
                "bairro": r["pet_bairro"] or "",
                "tutor_nome": r["tutor_nome"] or "Tutor",
                "tipo_sinalizacao": tsin,
                "motivo": r["motivo"] or "",
                "status_analise": st_an,
                "created_at": r["created_at"] or "",
            })

    reincidentes = []
    for g in grupos.values():
        qtd_tut = len(g.pop("tutores_set"))
        g["qtd_tutores_distintos"] = qtd_tut
        if g["qtd_golpe"] > 0 or g["qtd_erro"] >= 3 or qtd_tut >= 3:
            g["nivel_alerta"] = "critico"
        elif g["qtd_erro"] >= 1 or qtd_tut >= 2 or g["total_sinalizacoes"] >= 2:
            g["nivel_alerta"] = "atencao"
        else:
            g["nivel_alerta"] = "baixo"
        reincidentes.append(g)

    reincidentes.sort(
        key=lambda x: (
            1 if x["pendentes"] > 0 else 0,
            x["qtd_golpe"],
            x["qtd_erro"],
            x["qtd_tutores_distintos"],
            x["total_sinalizacoes"],
        ),
        reverse=True,
    )

    banidos_rows = cur.execute("""
        SELECT ub.token, ub.motivo, ub.created_at,
               u.nome, u.email, u.whatsapp, u.cidade
        FROM usuarios_bloqueados ub
        LEFT JOIN usuarios u ON u.autor_token = ub.token
        ORDER BY ub.created_at DESC
        LIMIT 200
    """).fetchall()
    banidos = [dict(b) for b in banidos_rows]
    conn.close()
    return jsonify({"ok": True, "reincidentes": reincidentes, "banidos": banidos})


@app.route("/api/mesa/sinalizacoes-avistamentos/dispensar", methods=["POST"])
def mesa_dispensar_sinalizacoes_avistamento():
    """Marca sinalizações pendentes de um informante como revisadas/dispensadas pela Mesa."""
    data = request.get_json(silent=True) or {}
    tok = (data.get("avistador_token") or "").strip()
    if not tok:
        return jsonify({"error": "avistador_token obrigatório."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE avistamentos_denuncias SET status_analise = 'dispensado_mesa' WHERE avistador_token = ? AND COALESCE(status_analise, 'pendente') = 'pendente'",
        (tok,),
    )
    atualizados = cur.rowcount
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "atualizados": atualizados})



@app.route("/api/proxy-imagem", methods=["GET"])
def proxy_imagem_cors():
    """
    Proxy seguro de imagens externas para permitir renderização limpa no Canvas
    de compartilhamento (Card Folder PNG) sem bloqueio de CORS (Tainted Canvas).
    """
    from urllib.parse import urlparse
    import urllib.request
    import socket
    import ipaddress

    url = (request.args.get("url") or "").strip()
    if not url or not url.startswith(("http://", "https://")):
        return jsonify({"error": "URL inválida."}), 400

    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
            return jsonify({"error": "Host bloqueado."}), 403
        try:
            ip_str = socket.gethostbyname(host)
            ip_obj = ipaddress.ip_address(ip_str)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                return jsonify({"error": "IP privado bloqueado."}), 403
        except Exception:
            pass

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            ctype = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
            if not ctype.startswith("image/"):
                return jsonify({"error": "Recurso não é uma imagem."}), 400
            data = resp.read(8 * 1024 * 1024)
            out = make_response(data)
            out.headers["Content-Type"] = ctype
            out.headers["Access-Control-Allow-Origin"] = "*"
            out.headers["Cache-Control"] = "public, max-age=3600"
            return out
    except Exception as e:
        return jsonify({"error": f"Falha ao carregar imagem: {e}"}), 502

def _parse_ninhada_itens(raw_val):
    """Lê a lista estruturada de animais de uma ninhada (num, label, adotado)."""
    if not raw_val:
        return []
    try:
        arr = json.loads(raw_val) if isinstance(raw_val, str) else raw_val
        if not isinstance(arr, list):
            return []
        out = []
        for idx, it in enumerate(arr, start=1):
            if not isinstance(it, dict):
                continue
            num = int(it.get("num") or idx)
            lbl = str(it.get("label") or "").strip()[:80]
            out.append({
                "num": num,
                "label": lbl or f"Filhote {num:02d}",
                "adotado": bool(it.get("adotado")),
            })
        return out
    except Exception:
        return []


_FICHA_PET_STR_KEYS = (
    "raca_sel", "raca_outro", "peso_faixa", "peso_kg", "peso_outro", "estrutura",
    "idade_faixa", "idade_exata", "fase_outro",
    "cor", "cor_outro", "cor_secundaria", "padrao_cor", "padrao_cor_outro",
    "pelagem", "pelagem_outro", "recem_tosado",
    "orelhas", "orelhas_outro", "cauda", "cauda_outro", "olhos", "olhos_outro",
    "marcas_detalhe", "estado_reprodutivo",
    "acessorio", "acessorio_cor", "acessorio_outro",
    "medalhinha", "medalhinha_texto", "medalhinha_outro", "rga_sinpatinhas",
    "castrado_status", "vacinado_status", "vacina_data", "vacina_outro",
    "teste_viral", "exame_outro", "parasitas", "parasitas_produto", "parasitas_outro",
    "tipo_sanguineo", "medicacao_detalhe",
    "clinica_vet_nome", "clinica_vet_tel", "pet_shop_nome",
    "atende_nome", "palavra_chave", "abordagem", "abordagem_outro", "energia",
    "alimentacao", "alimentacao_detalhe",
    "origem_resgate_tutor", "dias_busca_tutor", "data_transicao_adocao",
    "ocorrencia_quando", "ocorrencia_data_hora", "ocorrencia_gatilho", "gatilho_outro", "ocorrencia_direcao",
    "categoria_item", "categoria_item_outro", "estado_item", "para_especie", "tamanho_item", "tamanho_detalhe", "retirada_tipo", "marca_ou_material",
    "agua_tipo", "aquario_min",
    "ponto_cuidado", "casinha_local", "cuidado_castrado", "cuidado_vacinado",
)
_FICHA_PET_LIST_KEYS = ("marcas", "vacinas_lista", "condicoes_medicas", "medos", "convive_com", "rotina_habitos", "para_especies_lista")
_FICHA_PET_VET_KEYS = ("clinica_vet_nome", "clinica_vet_tel", "pet_shop_nome")
_FICHA_PET_SECRETO_KEYS = (
    "rga_sinpatinhas", "palavra_chave", "atende_nome", "medos", "rotina_habitos",
    "alimentacao", "alimentacao_detalhe",
)
_FICHA_PET_PRIV_KEYS = ("clinica_vet_nome", "clinica_vet_tel", "pet_shop_nome", "rga_sinpatinhas") + _FICHA_PET_SECRETO_KEYS
QUARENTENA_RESGATADO_DIAS = 15


def _verificar_quarentena_resgate_dias(created_at_str, min_dias=QUARENTENA_RESGATADO_DIAS):
    """Calcula dias corridos completos desde a publicação do resgate (padrão mínimo 15 dias — Art. 169 CP)."""
    bruto = str(created_at_str or "").strip()
    if not bruto:
        return False, 0, min_dias
    dt_ini = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt_ini = datetime.strptime(bruto[:19], fmt)
            break
        except ValueError:
            pass
    if dt_ini is None:
        try:
            dt_ini = datetime.fromisoformat(bruto.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return False, 0, min_dias
    secs = max(0.0, (datetime.now() - dt_ini).total_seconds())
    dias_passados = int(secs // 86400)
    dias_restantes = max(0, int(min_dias) - dias_passados)
    return (dias_passados >= int(min_dias)), dias_passados, dias_restantes


def _sanitizar_ficha_pet(raw_val):
    """Normaliza ficha estruturada do pet mantendo somente campos preenchidos pelo usuário."""
    if not raw_val:
        return {}
    try:
        obj = json.loads(raw_val) if isinstance(raw_val, str) else raw_val
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    if not isinstance(obj, dict):
        return {}
    out = {}
    for k in _FICHA_PET_STR_KEYS:
        val = obj.get(k)
        if val is not None:
            s = str(val).strip()[:160]
            if s:
                out[k] = s
    for lk in _FICHA_PET_LIST_KEYS:
        raw_arr = obj.get(lk)
        if isinstance(raw_arr, list):
            limpos = []
            for item in raw_arr[:12]:
                s = str(item or "").strip()[:60]
                if s and s not in limpos:
                    limpos.append(s)
            if limpos:
                out[lk] = limpos
    if obj.get("mostrar_vet_no_alerta"):
        out["mostrar_vet_no_alerta"] = True
    return out


def _parse_ficha_pet(raw_val, incluir_privados=False):
    """Lê ficha_pet_json ocultando dados privados do tutor sempre ao público e clínica salvo opt-in."""
    out = _sanitizar_ficha_pet(raw_val)
    if not out:
        return {}
    if not incluir_privados:
        for sk in _FICHA_PET_SECRETO_KEYS:
            out.pop(sk, None)
        if not out.get("mostrar_vet_no_alerta"):
            for vk in _FICHA_PET_VET_KEYS:
                out.pop(vk, None)
    return out


def _normalizar_ninhada_itens(raw_itens):
    """Normaliza e sanitiza os itens da ninhada enviados pelo formulário/edição."""
    if not isinstance(raw_itens, list):
        return []
    out = []
    for idx, it in enumerate(raw_itens[:50], start=1):
        if not isinstance(it, dict):
            continue
        try:
            num = max(1, min(50, int(it.get("num") or idx)))
        except (TypeError, ValueError):
            num = idx
        lbl = re.sub(r"\s+", " ", str(it.get("label") or "").strip())[:80]
        if not lbl:
            lbl = f"Filhote {num:02d}"
        out.append({
            "num": num,
            "label": lbl,
            "adotado": bool(it.get("adotado")),
        })
    return out


@app.route("/api/alertas", methods=["GET"])
def listar_alertas():
    """
    Lista exclusivamente registros ativos dos 3 pilares v3.0:
    - pet (desaparecidos, adoção responsável, sos público e comunitários)
    - seguranca (imprensa oficial; últimas 48h)
    - utilidade (fontes oficiais/imprensa; últimas 48h)
    * Denúncias sigilosas de maus-tratos NUNCA aparecem na listagem pública aberta!
    * Destravamento Nacional: aceita ?cidade=todas ou sem filtro para todo o Brasil.
    """
    cidade = request.args.get("cidade", "").strip()
    pilar = request.args.get("pilar", "").strip().lower()
    autor_token = request.args.get("autor_token", "").strip()
    ok_read, _ = _verificar_rate_limit_geral("alertas_get_ip", _obter_ip_cliente(), 60, 120, registrar=True)
    if not ok_read:
        return jsonify({"error": "Muitas requisições em sequência. Aguarde alguns segundos."}), 429
    try:
        limit_q = max(1, min(500, int(request.args.get("limit", 300) or 300)))
    except (TypeError, ValueError):
        limit_q = 300
    try:
        offset_q = max(0, int(request.args.get("offset", 0) or 0))
    except (TypeError, ValueError):
        offset_q = 0

    # BLINDAGEM DE ESCALA (ETag 304 + Cache em RAM por versão — reduz ~98% do tráfego/CPU de centenas de Patinhas)
    cache_key = f"{cidade.lower()}|{pilar}|{autor_token}|{limit_q}|{offset_q}"
    cache_hash = hashlib.md5(cache_key.encode("utf-8")).hexdigest()[:12]
    etag_atual = f'W/"apb-v{_ALERTAS_CACHE_VER}-{cache_hash}"'
    if request.headers.get("If-None-Match") == etag_atual:
        resp_304 = make_response("", 304)
        resp_304.headers["ETag"] = etag_atual
        resp_304.headers["Cache-Control"] = "no-cache"
        return resp_304

    cached_entry = _ALERTAS_CACHE_MEM.get(cache_key)
    if cached_entry and cached_entry[0] == _ALERTAS_CACHE_VER and (time.time() - cached_entry[1]) < 30:
        resp_hit = make_response(cached_entry[2], 200)
        resp_hit.headers["Content-Type"] = "application/json; charset=utf-8"
        resp_hit.headers["ETag"] = etag_atual
        resp_hit.headers["Cache-Control"] = "no-cache"
        return resp_hit

    conn = get_db()
    cur = conn.cursor()

    params = []
    def _norm_cid(s):
        return normalizar_cidade_busca(s)

    cidade_alvo_norm = ""
    if cidade and cidade.lower() not in ("todas", "global", "brasil", "all", "todas as cidades", "todas_as_cidades"):
        cidade_alvo_norm = _norm_cid(cidade)
    cidade_clause = ""
    if cidade_alvo_norm:
        cidade_clause = " AND cidade_norm = ?"
        params.append(cidade_alvo_norm)

    pilar_clause = ""
    if pilar in ("pet", "seguranca", "utilidade", "transito"):
        pilar_clause = " AND pilar = ?"
        params.append(pilar)

    sigiloso_clause = " AND (COALESCE(sigiloso, 0) = 0 OR (autor_token != '' AND autor_token = ?))"
    params.append(autor_token)
    params.extend([limit_q, offset_q])

    cur.execute(f"""
        SELECT * FROM alertas
        WHERE ativo = 1
          {cidade_clause}
          AND pilar = 'pet'
          AND pet_pai_id IS NULL
          AND COALESCE(tipo, '') NOT IN ('pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
          AND NOT (
            COALESCE(status_pet, '') IN ('reencontrado', 'encontrado', 'adotado', 'memorial')
            AND COALESCE(data_reencontro, '') != ''
            AND datetime(data_reencontro) < datetime('now', '-24 hours')
          )
          AND NOT (
            COALESCE(status_pet, '') = 'memorial'
            AND COALESCE(data_reencontro, '') = ''
          )
          AND COALESCE(status_moderacao, 'ativo') = 'ativo'
          AND NOT (
            COALESCE(tipo, '') = 'carrossel_passeio'
            AND COALESCE(expira_em, '') != ''
            AND datetime(expira_em) <= datetime('now')
          )
          {sigiloso_clause}
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?
    """, params)
    rows = [dict(r) for r in cur.fetchall()]

    # Anexa nome atual do usuário, nome da ONG vinculada e status oficial de validação (Patinha Amarela) por autor
    nome_por_token = {}
    ong_por_token = {}
    verif_por_token = {"alerta_pet_brasil_oficial": 1}
    foto_por_token = {}
    conta_nova_por_token = {}
    agora_dt_list = datetime.now()
    try:
        for ur in cur.execute("""
            SELECT autor_token, nome, ong_nome, foto_url, COALESCE(verificado, 0) AS verificado, COALESCE(verificado_ong, 0) AS verificado_ong, COALESCE(created_at, '') AS created_at
            FROM usuarios
            WHERE COALESCE(autor_token, '') != ''
        """).fetchall():
            tok_u = ur["autor_token"]
            if (ur["nome"] or "").strip():
                nome_por_token[tok_u] = (ur["nome"] or "").strip()
            if (ur["foto_url"] or "").strip():
                foto_por_token[tok_u] = (ur["foto_url"] or "").strip()
            if ur["ong_nome"]:
                ong_por_token[tok_u] = ur["ong_nome"]
            if int(ur["verificado"] or 0) == 1 or int(ur["verificado_ong"] or 0) == 1:
                verif_por_token[tok_u] = 1
            if (ur["created_at"] or "").strip():
                try:
                    dt_uc = datetime.strptime(str(ur["created_at"]).strip()[:19], "%Y-%m-%d %H:%M:%S")
                    if (agora_dt_list - dt_uc).total_seconds() < 48 * 3600:
                        conta_nova_por_token[tok_u] = True
                except Exception:
                    pass
        for orow in cur.execute("SELECT admin_token, nome FROM ongs WHERE status = 'aprovada' AND COALESCE(admin_token, '') != ''").fetchall():
            if orow["admin_token"] and orow["admin_token"] not in ong_por_token:
                ong_por_token[orow["admin_token"]] = orow["nome"]
            if orow["admin_token"]:
                verif_por_token[orow["admin_token"]] = 1
    except Exception:
        pass

    # Mapeamento booleano cego de microchip ativo na cidade/especie (NUNCA expoe numero de chip ou PII)
    chips_perdidos_cidade = []
    try:
        for ch_r in cur.execute("""
            SELECT id, autor_token, cidade_norm, especie, titulo, raca, ficha_pet_json
            FROM alertas
            WHERE ativo = 1 AND tipo = 'pet_perdido'
              AND COALESCE(status_pet, 'desaparecido') NOT IN ('resolvido', 'encontrado', 'reencontrado', 'devolvido', 'rejeitado', 'excluido', 'adotado')
              AND COALESCE(ficha_pet_json, '') LIKE '%rga_sinpatinhas%'
            ORDER BY id DESC LIMIT 250
        """).fetchall():
            f_ch = _sanitizar_ficha_pet(ch_r["ficha_pet_json"])
            if str(f_ch.get("rga_sinpatinhas") or "").strip():
                chips_perdidos_cidade.append((
                    int(ch_r["id"]),
                    str(ch_r["autor_token"] or "").strip(),
                    str(ch_r["cidade_norm"] or "").strip(),
                    _limpar_texto_clonagem(ch_r["especie"] or ""),
                    _limpar_texto_clonagem(ch_r["titulo"] or ""),
                    _limpar_texto_clonagem(ch_r["raca"] or ""),
                ))
    except Exception:
        chips_perdidos_cidade = []
    ong_ent_map = {}
    est_ent_map = {}
    emp_ent_map = {}
    try:
        for oe in cur.execute("SELECT id, nome, COALESCE(logo_url, foto_url, '') AS foto FROM ongs WHERE status = 'aprovada'").fetchall():
            ong_ent_map[int(oe["id"])] = {"nome": oe["nome"], "foto": oe["foto"] or ""}
        for ee in cur.execute("SELECT id, nome, foto_url FROM esteticas_pet WHERE status = 'aprovada'").fetchall():
            est_ent_map[int(ee["id"])] = {"nome": ee["nome"], "foto": ee["foto_url"] or ""}
        for pe in cur.execute("SELECT id, nome, logo_url FROM parceiros WHERE ativo = 1").fetchall():
            emp_ent_map[int(pe["id"])] = {"nome": pe["nome"], "foto": pe["logo_url"] or ""}
    except Exception:
        pass
    for r in rows:
        tok_r = r.get("autor_token") or ""
        r["autor_ong_nome"] = ong_por_token.get(tok_r, "")
        r["autor_verificado"] = int(verif_por_token.get(tok_r, 0))
        etipo = (r.get("entidade_tipo") or "").strip().lower()
        eid = int(r.get("entidade_id") or 0)
        if (not etipo or etipo == "protetor") and tok_r and tok_r in nome_por_token and (r.get("fonte_tipo") or "") != "imprensa":
            r["autor_nome"] = nome_por_token[tok_r]
        if (not etipo or etipo == "protetor") and tok_r and tok_r in foto_por_token and (r.get("fonte_tipo") or "") != "imprensa":
            r["autor_foto"] = foto_por_token[tok_r]
        else:
            r["autor_foto"] = r.get("autor_foto") or ""
        if etipo == "ong" and eid in ong_ent_map:
            r["entidade_nome"] = ong_ent_map[eid]["nome"]
            r["entidade_foto"] = ong_ent_map[eid]["foto"]
            r["autor_verificado"] = 1
        elif etipo == "estetica" and eid in est_ent_map:
            r["entidade_nome"] = est_ent_map[eid]["nome"]
            r["entidade_foto"] = est_ent_map[eid]["foto"]
        elif etipo == "empresa" and eid in emp_ent_map:
            r["entidade_nome"] = emp_ent_map[eid]["nome"]
            r["entidade_foto"] = emp_ent_map[eid]["foto"]
        elif etipo == "protetor":
            r["entidade_nome"] = nome_por_token.get(tok_r) or r.get("entidade_nome") or r.get("autor_nome") or "Protetor Verificado"
            r["entidade_foto"] = foto_por_token.get(tok_r, "")
            r["autor_verificado"] = 1
        else:
            r["entidade_nome"] = ""
            r["entidade_foto"] = ""

    # Anexa contagem de avistamentos reais ativos para cada pet desaparecido (exclui reivindicação/interesse)
    cur.execute("""
        SELECT pet_pai_id, COUNT(*) as total
        FROM alertas
        WHERE ativo = 1 AND pet_pai_id IS NOT NULL
          AND COALESCE(subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
          AND COALESCE(pendente_validacao_rastro, 0) = 0
        GROUP BY pet_pai_id
    """)
    avistamentos_map = {r["pet_pai_id"]: r["total"] for r in cur.fetchall()}

    # Anexa contagem de apoios da rede de busca e status do usuario atual
    user_apoios_set = set()
    try:
        cur.execute("""
            SELECT pet_id, COUNT(*) as total
            FROM apoios_pets
            GROUP BY pet_id
        """)
        apoios_map = {r["pet_id"]: r["total"] for r in cur.fetchall()}
        if autor_token:
            cur.execute("SELECT pet_id FROM apoios_pets WHERE autor_token = ?", (autor_token,))
            user_apoios_set = {r["pet_id"] for r in cur.fetchall()}
    except Exception:
        apoios_map = {}
    fixados_map = {}
    try:
        for fr in cur.execute("""
            SELECT alerta_id, autor_nome, texto, created_at
            FROM comentarios_pets
            WHERE fixado = 1 AND ativo = 1
            ORDER BY id DESC
        """).fetchall():
            aid_f = fr["alerta_id"]
            if aid_f not in fixados_map:
                fixados_map[aid_f] = {
                    "autor_nome": fr["autor_nome"] or "Tutor",
                    "texto": fr["texto"] or "",
                    "created_at": fr["created_at"] or "",
                }
    except Exception:
        fixados_map = {}

    marcacoes_al_map = {}
    carrossel_tags_map = {}
    mediacoes_al_map = {}
    try:
        al_ids_list = [int(x["id"]) for x in rows if x.get("id")]
        if al_ids_list:
            ph_al = ",".join("?" * len(al_ids_list))
            mp_links = cur.execute(
                f"SELECT id, alerta_ativo_id FROM meus_pets WHERE alerta_ativo_id IN ({ph_al})",
                al_ids_list,
            ).fetchall()
            if mp_links:
                m_by_pet = _obter_marcacoes_estetica_por_pets(cur, [lr["id"] for lr in mp_links])
                for lr in mp_links:
                    aid_k = int(lr["alerta_ativo_id"])
                    if int(lr["id"]) in m_by_pet:
                        marcacoes_al_map[aid_k] = m_by_pet[int(lr["id"])]
            car_ids_list = [int(x["id"]) for x in rows if x.get("tipo") == "carrossel_passeio" and x.get("id")]
            if car_ids_list:
                ph_car = ",".join("?" * len(car_ids_list))
                tag_rows = cur.execute(f"""
                    SELECT m.alerta_carrossel_id, m.pet_id, m.tutor_token, COALESCE(mp.nome, 'Pet') AS pet_nome
                    FROM estetica_pet_marcacoes m
                    LEFT JOIN meus_pets mp ON mp.id = m.pet_id
                    WHERE m.alerta_carrossel_id IN ({ph_car}) AND m.status = 'aprovada'
                    ORDER BY m.id DESC
                """, car_ids_list).fetchall()
                for tr in tag_rows:
                    cid_k = int(tr["alerta_carrossel_id"])
                    arr_t = carrossel_tags_map.setdefault(cid_k, [])
                    if not any(t["pet_id"] == int(tr["pet_id"]) for t in arr_t):
                        arr_t.append({
                            "pet_id": int(tr["pet_id"]),
                            "pet_nome": tr["pet_nome"] or "Pet",
                            "tutor_token": tr["tutor_token"] or "",
                        })
            for mr in cur.execute(f"""
                SELECT alerta_id, status, COALESCE(mediador_nome, '') AS mediador_nome, COALESCE(ponto_seguro_nome, '') AS ponto_seguro_nome
                FROM mediacoes_pets
                WHERE alerta_id IN ({ph_al}) AND status IN ('aberta', 'aceita')
                ORDER BY id DESC
            """, al_ids_list).fetchall():
                aid_m = int(mr["alerta_id"])
                if aid_m not in mediacoes_al_map:
                    mediacoes_al_map[aid_m] = {
                        "status": mr["status"] or "aberta",
                        "ong_nome": mr["mediador_nome"] or "",
                        "ponto": mr["ponto_seguro_nome"] or "",
                    }
    except Exception:
        marcacoes_al_map = {}
        carrossel_tags_map = {}
        mediacoes_al_map = {}

    conn.close()

    for r in rows:
        if r.get("pilar") == "pet" and r.get("tipo") not in ("doacao_equipamento", "carrossel_passeio"):
            r["titulo"] = _limpar_titulo_pet_sem_raca(r.get("titulo"), r.get("raca") or "")
        med_info = mediacoes_al_map.get(r["id"])
        r["mediacao_status"] = med_info["status"] if med_info else ""
        r["mediacao_ong_nome"] = med_info["ong_nome"] if med_info else ""
        r["mediacao_ponto"] = med_info["ponto"] if med_info else ""
        av_cnt = int(avistamentos_map.get(r["id"], 0) or 0)
        r["avistamentos_count"] = av_cnt
        r["qtd_avistamentos"] = av_cnt
        if av_cnt == 0:
            r["ultimo_avistamento_at"] = ""
            r["ultimo_avistamento_bairro"] = ""
            r["ultimo_avistamento_lat"] = 0
            r["ultimo_avistamento_lng"] = 0
        r["total_apoios"] = max(r.get("total_apoios") or 0, apoios_map.get(r["id"], 0))
        r["na_busca_por_mim"] = (r["id"] in user_apoios_set)
        r["comentario_fixado"] = fixados_map.get(r["id"])
        r["marcacoes_estetica"] = marcacoes_al_map.get(r["id"], [])
        if r.get("tipo") == "carrossel_passeio":
            r["pets_marcados_aprovados"] = carrossel_tags_map.get(r["id"], [])
        r["ninhada_itens"] = _parse_ninhada_itens(r.get("ninhada_itens_json"))
        lim_f_r = 10 if r.get("tipo") == "carrossel_passeio" else 4
        fotos_r = _parse_carrossel_fotos(r.get("carrossel_fotos_json"), r.get("foto_url"), max_itens=lim_f_r)
        r["fotos"] = fotos_r
        r["carrossel_fotos"] = fotos_r if (r.get("tipo") == "carrossel_passeio" or len(fotos_r) > 1) else []
        eh_dono_linha = bool(autor_token and r.get("autor_token") and r.get("autor_token") == autor_token)
        r["ficha_pet"] = _parse_ficha_pet(r.get("ficha_pet_json"), incluir_privados=eh_dono_linha)
        ficha_srv_chip = _sanitizar_ficha_pet(r.get("ficha_pet_json"))
        if not eh_dono_linha:
            r["ficha_pet_json"] = json.dumps(r["ficha_pet"], ensure_ascii=False) if r["ficha_pet"] else ""
        r["tem_microchip_sigiloso"] = bool(str(ficha_srv_chip.get("rga_sinpatinhas") or "").strip())
        tok_row_c = str(r.get("autor_token") or "").strip()
        r["autor_conta_nova"] = bool(conta_nova_por_token.get(tok_row_c, False))
        cid_row_n = str(r.get("cidade_norm") or normalizar_cidade_busca(r.get("cidade") or "")).strip()
        esp_row_n = _limpar_texto_clonagem(r.get("especie") or "")
        tit_row_n = _limpar_texto_clonagem(r.get("titulo") or "")
        raca_row_n = _limpar_texto_clonagem(r.get("raca") or "")
        racas_gen_c = {"", "srd", "vira lata", "viralata", "sem raca definida", "misto", "nao informado", "indefinida", "indefinido"}
        tem_chip_sem = False
        if r.get("tipo") in ("pet_perdido", "pet_encontrado", "pet_resgatado"):
            for ch_id, ch_tok, ch_cid, ch_esp, ch_tit, ch_raca in chips_perdidos_cidade:
                if ch_id == r.get("id") or (ch_tok and tok_row_c and ch_tok == tok_row_c):
                    continue
                if ch_cid == cid_row_n and ch_esp == esp_row_n and esp_row_n:
                    mesmo_t = (len(tit_row_n) >= 3 and ch_tit == tit_row_n)
                    mesma_rc = (len(raca_row_n) >= 4 and raca_row_n not in racas_gen_c and ch_raca == raca_row_n)
                    if mesmo_t or mesma_rc or (not r["tem_microchip_sigiloso"]):
                        tem_chip_sem = True
                        break
        r["cidade_tem_microchip_semelhante"] = tem_chip_sem
        r.pop("ip_criacao", None)
        r["tem_tutor_notificavel"] = bool(r.get("autor_token")) and r.get("fonte_tipo") != "imprensa"
        # Se for pet para adoção solidária e tutor autorizou LGPD, disponibiliza flag de contato
        eh_adocao = r.get("tipo") == "pet_adocao" or r.get("status_pet") == "adocao"
        r["tem_contato_adocao"] = bool(r.get("contato")) and eh_adocao and bool(r.get("consentimento_contato"))
        if not eh_adocao:
            r["contato"] = ""
        r["contato_avistador"] = ""
        # Nunca expõe dados sigilosos de denúncias na API pública
        r["denunciante_nome"] = ""
        r["denunciante_whatsapp"] = ""
        r["infrator_nome"] = ""
        # Blindagem LGPD: máscara real server-side de 200 m (nunca vaza coordenada residencial no JSON)
        prec_r = _resolver_precisao_local(r.get("tipo"), r.get("status_pet"), r.get("subtipo_evento"), r.get("precisao_local"))
        r["precisao_local"] = prec_r
        r["raio_privacidade_m"] = 200 if prec_r == "aproximada_200m" else 0
        if prec_r == "aproximada_200m":
            mlat, mlng = _aplicar_mascara_area_200m(r.get("id"), r.get("lat"), r.get("lng"))
            r["lat"] = mlat
            r["lng"] = mlng
            r["rua"] = ""

    payload_json = json.dumps(rows, ensure_ascii=False)
    if len(_ALERTAS_CACHE_MEM) > 400:
        _ALERTAS_CACHE_MEM.clear()
    _ALERTAS_CACHE_MEM[cache_key] = (_ALERTAS_CACHE_VER, time.time(), payload_json)
    resp_ok = make_response(payload_json, 200)
    resp_ok.headers["Content-Type"] = "application/json; charset=utf-8"
    resp_ok.headers["ETag"] = etag_atual
    resp_ok.headers["Cache-Control"] = "no-cache"
    return resp_ok


@app.route("/api/alertas", methods=["POST"])
def criar_alerta():
    """
    BLINDAGEM ANTI-FAKE NEWS v3.0 + HUB PET COMPLETO (Desaparecidos, Adoção e SOS):
    - Requisições públicas (usuário comum) criam registros de PETS:
      * pet_perdido (desaparecido)
      * pet_avistado (visto na rua)
      * pet_adocao (adoção solidária / responsável)
      * pet_sos_rua (animal atropelado / em risco urgente na via pública)
      * pet_denuncia_maustratos (denúncia sigilosa com dossiê oficial)
    - Registros de Segurança e Utilidade Pública exigem X-Robo-Token válido.
    """
    data = request.json or {}
    robo_token = request.headers.get("X-Robo-Token") or data.get("robo_token", "")
    eh_robo_autorizado = robo_token in (ROBO_API_TOKEN, ADMIN_TOKEN)

    tipo = (data.get("tipo") or "pet_perdido").strip().lower()
    if tipo == "pet":
        tipo = "pet_perdido"

    pilar = inferir_pilar(tipo)

    if pilar == "legado":
        return jsonify({
            "error": "Categoria descontinuada na versão 3.0. O Alerta Urbano foca exclusivamente em Pets, Segurança Oficial e Utilidade Pública."
        }), 400

    foto_url_chk = (data.get("foto_url") or "").strip().lower()
    if pilar == "pet" and (data.get("fonte_tipo") == "imprensa" or (not foto_url_chk.startswith("data:image/") and "cgn" in foto_url_chk)):
        return jsonify({"error": "Pets de imprensa não são permitidos na plataforma."}), 403

    if not eh_robo_autorizado and pilar not in ("pet", "transito"):
        return jsonify({
            "error": "Acesso restrito: alertas de Segurança são alimentados exclusivamente por fontes oficiais e imprensa."
        }), 403

    resgate_origem_req = (data.get("resgate_origem") or "rua").strip().lower()[:30]
    if resgate_origem_req not in ("rua", "maus_tratos"):
        resgate_origem_req = "rua"
    maus_tratos_bo_req = (data.get("maus_tratos_bo") or "").strip()[:120]

    if not eh_robo_autorizado and tipo == "pet_resgatado" and resgate_origem_req != "maus_tratos" and not bool(data.get("aceite_art_169")):
        return jsonify({
            "error": "É obrigatório confirmar ciência do Art. 169 do Código Penal e do prazo mínimo de 15 dias buscando o tutor antes de qualquer encaminhamento para adoção."
        }), 400

    if not eh_robo_autorizado and tipo == "pet_adocao":
        return jsonify({
            "error": "Publicação avulsa direta em Adoção desativada. Para colocar seu próprio animal ou cria para adoção, cadastre em Meu Pet (ou em Meus Pets -> Para Adoção). Se encontrou o animal na rua, publique como Resgate (15 dias buscando o tutor — Art. 169 CP)."
        }), 403

    lat = data.get("lat")
    lng = data.get("lng")
    if lat is None or lng is None:
        return jsonify({"error": "Localização (latitude e longitude) é obrigatória."}), 400

    titulo_padrao = "Pet Desaparecido"
    if tipo == "pet_avistado": titulo_padrao = "Pet Avistado"
    elif tipo == "pet_adocao": titulo_padrao = "Pet para Adoção"
    elif tipo == "pet_sos_rua": titulo_padrao = "Animal em Risco (Socorro Urgente)"
    elif tipo == "pet_denuncia_maustratos": titulo_padrao = "Denúncia de Maus-Tratos"
    elif tipo == "animal_comunitario": titulo_padrao = "Animal Comunitário"
    elif tipo == "doacao_equipamento": titulo_padrao = "Doação Solidária"
    elif tipo == "ponto_seguro": titulo_padrao = "Ponto Seguro • Policiamento Presente"
    elif tipo == "via_bloqueada": titulo_padrao = "Trânsito • Via Bloqueada"

    titulo_raw_post = (data.get("titulo") or titulo_padrao).strip()[:120]
    titulo = _limpar_titulo_pet_sem_raca(titulo_raw_post, data.get("raca") or "") if (pilar == "pet" and tipo not in ("doacao_equipamento", "carrossel_passeio", "pet_denuncia_maustratos")) else titulo_raw_post
    descricao = (data.get("descricao") or "").strip()[:600]
    rua = (data.get("rua") or "").strip()[:120]
    bairro = (data.get("bairro") or "Cascavel").strip()[:80]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or data.get("uf") or "PR").strip()[:10]
    if not eh_robo_autorizado:
        ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
        if not ok_ibge:
            return jsonify({"error": err_ibge}), 400
        cidade = cid_ibge
        estado = uf_ibge
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    recompensa = ""  # Diretriz Antifraude Rigo: campo Recompensa excluído (ZERO valores/dinheiro na plataforma)
    autor_token = (data.get("autor_token") or "").strip()[:100]

    # Blindagem Anti-Flood de publicações por IP e por conta
    ip_cli_alerta = _obter_ip_cliente()
    eh_isento_rl = eh_robo_autorizado or autor_token in ("token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "alerta_pet_brasil_oficial")
    if not eh_isento_rl:
        ip_cli_post = ip_cli_alerta
        ok_post_ip_hr, _ = _verificar_rate_limit_geral("post_ip_hr", ip_cli_post, 3600, 6, registrar=False)
        ok_post_ip_dia, _ = _verificar_rate_limit_geral("post_ip_dia", ip_cli_post, 86400, 15, registrar=False)
        if not ok_post_ip_hr or not ok_post_ip_dia:
            return jsonify({"error": "Limite temporário de publicações atingido. Aguarde alguns minutos."}), 429
        if autor_token:
            ok_post_tok, _ = _verificar_rate_limit_geral("post_tok_hr", autor_token, 3600, 5, registrar=False)
            if not ok_post_tok:
                return jsonify({"error": "Muitas publicações em sequência nesta conta. Aguarde alguns minutos."}), 429
        _verificar_rate_limit_geral("post_ip_hr", ip_cli_post, 3600, 6, registrar=True)
        _verificar_rate_limit_geral("post_ip_dia", ip_cli_post, 86400, 15, registrar=True)
        if autor_token:
            _verificar_rate_limit_geral("post_tok_hr", autor_token, 3600, 5, registrar=True)

    # Checagem de banimento e moderação ativa exclusiva da Mesa (contas admin protegidas)
    if autor_token:
        conn_b = get_db()
        cur_b = conn_b.cursor()
        if not _eh_conta_protegida_admin(cur_b, autor_token):
            cur_b.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usuarios_bloqueados'")
            if cur_b.fetchone():
                cur_b.execute("SELECT motivo FROM usuarios_bloqueados WHERE token = ?", (autor_token,))
                bloq = cur_b.fetchone()
                if bloq:
                    conn_b.close()
                    return jsonify({"error": f"Perfil bloqueado pela moderação: {bloq[0]}"}), 403
        conn_b.close()
    raw_esp = (data.get("especie") or "").strip()
    eh_doacao_item = (tipo == "doacao_equipamento")
    especie = "equipamento" if eh_doacao_item else normalizar_especie_pet(raw_esp, data.get("titulo", ""), data.get("descricao", ""))
    raca = "" if eh_doacao_item else (data.get("raca") or "").strip()[:60]
    cor = "" if eh_doacao_item else (data.get("cor") or "").strip()[:60]
    porte = "" if eh_doacao_item else (data.get("porte") or "").strip()[:40]
    ficha_sanit = _sanitizar_ficha_pet(data.get("ficha_pet"))
    if cor and not ficha_sanit.get("cor"):
        ficha_sanit["cor"] = cor
    ficha_pet_json_str = json.dumps(ficha_sanit, ensure_ascii=False) if ficha_sanit else ""
    pet_pai_id = data.get("pet_pai_id")
    severidade = (data.get("severidade") or "normal").strip().lower()
    link_noticia = (data.get("link_noticia") or "").strip()

    # Campos estruturados: Saúde, Idade e Identificação (nunca assume Sim/Não se não enviado; vazio em Doação de Item)
    castrado = 0 if eh_doacao_item else (1 if (data.get("castrado") or ficha_sanit.get("castrado_status") == "sim") else 0)
    vacinado = 0 if eh_doacao_item else (1 if (data.get("vacinado") or ficha_sanit.get("vacinado_status") in ("em_dia", "parcial")) else 0)
    faixa_etaria = "" if eh_doacao_item else (data.get("faixa_etaria") or ficha_sanit.get("idade_faixa") or "adulto").strip()[:30]
    sexo = "" if eh_doacao_item else (data.get("sexo") or "indefinido").strip()[:20]
    sigiloso = 1 if (data.get("sigiloso") or tipo == "pet_denuncia_maustratos") else 0
    orgao_destino = (data.get("orgao_destino") or "").strip()[:60]

    # LGPD: armazena WhatsApp apenas com consentimento explícito
    consentimento = 1 if data.get("consentimento_contato") else 0
    contato_bruto = data.get("contato") or ""
    contato = normalizar_telefone(contato_bruto) if (pilar == "pet" and consentimento) else ""

    if pilar == "pet":
        if tipo == "pet_adocao":
            status_pet = "adocao"
        elif tipo == "animal_comunitario":
            status_pet = "comunitario"
        elif tipo == "doacao_equipamento":
            status_pet = "doacao"
        elif tipo == "pet_sos_rua":
            status_pet = "sos_rua"
        elif tipo == "pet_resgatado":
            status_pet = "resgatado"
        elif tipo == "pet_reencontrado":
            status_pet = "encontrado"
        elif tipo == "pet_denuncia_maustratos":
            status_pet = "maustratos"
        elif tipo == "pet_avistado" or pet_pai_id:
            status_pet = "avistado"
        else:
            status_pet = "desaparecido"
        fonte_tipo = "comunidade_pet"
        fonte_nome = (data.get("fonte_nome") or "Comunidade Pet").strip()
    else:
        status_pet = ""
        fonte_tipo = "robo_oficial"
        padrao_fonte = "Segurança Pública" if pilar == "seguranca" else "Utilidade Pública"
        fonte_nome = (data.get("fonte_nome") or padrao_fonte).strip()
        if "cgn" in fonte_nome.lower() or "catve" in fonte_nome.lower() or "imprensa" in fonte_nome.lower():
            fonte_nome = padrao_fonte

    eh_denuncia_sigilosa = (tipo == "pet_denuncia_maustratos")
    autorizou_contato_den = bool(consentimento)

    if eh_denuncia_sigilosa and not autorizou_contato_den:
        # BLINDAGEM LGPD ABSOLUTA (DIRETRIZ RIGO):
        # Denunciante optou por NÃO autorizar contato -> NUNCA grava nome nem WhatsApp na denúncia!
        autor_nome_req = "Denunciante Sigiloso"
        denunciante_nome = ""
        denunciante_whatsapp = ""
        contato = ""
    else:
        autor_nome_req = (data.get("autor_nome") or "").strip()[:100]
        denunciante_nome = (data.get("denunciante_nome") or autor_nome_req or "").strip()[:120]
        denunciante_whatsapp = (data.get("denunciante_whatsapp") or data.get("whatsapp_denunciante") or contato_bruto or "").strip()[:40]
    infrator_nome = (data.get("infrator_nome") or "").strip()[:140]

    conn = get_db()
    cur = conn.cursor()
    if autor_token and not (eh_denuncia_sigilosa and not autorizou_contato_den) and (not autor_nome_req or (eh_denuncia_sigilosa and autorizou_contato_den and (not denunciante_nome or not denunciante_whatsapp))):
        cur.execute("SELECT nome, whatsapp FROM usuarios WHERE autor_token = ?", (autor_token,))
        u_row = cur.fetchone()
        if u_row:
            if not autor_nome_req and u_row["nome"]:
                autor_nome_req = u_row["nome"]
            if eh_denuncia_sigilosa and autorizou_contato_den:
                if not denunciante_nome and u_row["nome"]:
                    denunciante_nome = u_row["nome"]
                if not denunciante_whatsapp and u_row["whatsapp"]:
                    denunciante_whatsapp = u_row["whatsapp"]

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cidade_norm_ins = normalizar_cidade_busca(cidade or "Cascavel")
    ent_tipo_req = (data.get("entidade_tipo") or "").strip().lower()[:20]
    try:
        ent_id_req = int(data.get("entidade_id") or 0)
    except (TypeError, ValueError):
        ent_id_req = 0
    if ent_tipo_req and ent_id_req and autor_token and not eh_denuncia_sigilosa:
        if ent_tipo_req == "ong":
            o_auth = cur.execute("SELECT id, nome FROM ongs WHERE id = ? AND status = 'aprovada' AND admin_token = ?", (ent_id_req, autor_token)).fetchone()
            if o_auth:
                autor_nome_req = o_auth["nome"]
            else:
                ent_tipo_req, ent_id_req = "", 0
        elif ent_tipo_req == "estetica":
            e_auth = cur.execute("SELECT id, nome FROM esteticas_pet WHERE id = ? AND status = 'aprovada' AND (admin_token = ? OR EXISTS (SELECT 1 FROM estetica_membros em WHERE em.estetica_id = esteticas_pet.id AND em.autor_token = ? AND em.status = 'ativo'))", (ent_id_req, autor_token, autor_token)).fetchone()
            if e_auth:
                autor_nome_req = e_auth["nome"]
            else:
                ent_tipo_req, ent_id_req = "", 0
        elif ent_tipo_req == "empresa":
            p_auth = cur.execute("SELECT id, nome FROM parceiros WHERE id = ? AND ativo = 1 AND admin_token = ?", (ent_id_req, autor_token)).fetchone()
            if p_auth:
                autor_nome_req = p_auth["nome"]
            else:
                ent_tipo_req, ent_id_req = "", 0
        else:
            ent_tipo_req, ent_id_req = "", 0
    else:
        ent_tipo_req, ent_id_req = "", 0

    resgate_origem_ins = "rua"
    maus_tratos_bo_ins = ""
    maus_tratos_validado_ins = 0
    if tipo == "pet_resgatado" and resgate_origem_req == "maus_tratos":
        if ent_tipo_req != "ong" or ent_id_req <= 0:
            conn.close()
            return jsonify({
                "error": "Resgate por Maus-Tratos / Apreensão Oficial só pode ser publicado como Página Oficial de uma ONG homologada."
            }), 403
        if len(maus_tratos_bo_req) < 3:
            conn.close()
            return jsonify({
                "error": "Informe o número do B.O. ou órgão responsável pela apreensão oficial (ex.: Polícia Ambiental, GM, DEPEA)."
            }), 400
        resgate_origem_ins = "maus_tratos"
        maus_tratos_bo_ins = maus_tratos_bo_req
        # Sem validacao manual na Mesa: ONG registra B.O. sob responsabilidade propria e segue a regra geral dos 15 dias
        maus_tratos_validado_ins = 1

    prec_local_ins = _resolver_precisao_local(tipo, status_pet, "", data.get("precisao_local"))
    rua_ins_al = "" if (prec_local_ins == "aproximada_200m" and not eh_denuncia_sigilosa) else rua
    foto_dhash_ins, foto_miolo_ins = _resolver_hashes_foto(foto_url) if foto_url else ("", "")
    foto_meta_cli = data.get("foto_meta_cliente") or {}
    if isinstance(foto_meta_cli, str):
        try:
            foto_meta_cli = json.loads(foto_meta_cli)
        except Exception:
            foto_meta_cli = {}
    foto_meta_ins_str = ""
    foto_risco_ins = "normal"
    meta_risco_ia = False
    if foto_url and not _eh_imagem_estoque_demo(foto_url):
        try:
            origem_cap_al = "camera_ao_vivo" if data.get("origem_captura") == "camera_ao_vivo" else ""
            lvl_c, meta_c = _avaliar_risco_foto_avistamento(foto_url, origem_cap_al, foto_meta_cli)
            foto_meta_ins_str = json.dumps(meta_c, ensure_ascii=False)[:1800]
            if lvl_c == "alto" or meta_c.get("c2pa") or meta_c.get("softwares_ia"):
                foto_risco_ins = lvl_c
                meta_risco_ia = True
        except Exception:
            pass

    autor_email_al = ""
    if autor_token:
        try:
            u_em_r = cur.execute("SELECT COALESCE(email, '') AS email FROM usuarios WHERE autor_token = ?", (autor_token,)).fetchone()
            if u_em_r:
                autor_email_al = (u_em_r["email"] or "").strip()
        except Exception:
            pass

    res_clone_al = {"bloqueado": False, "semelhantes": []}
    if not eh_robo_autorizado and tipo in ("pet_perdido", "pet_encontrado", "pet_resgatado"):
        res_clone_al = _auditar_e_proteger_clonagem_anuncio(
            cur,
            conn,
            tipo,
            especie,
            raca,
            cidade,
            titulo,
            foto_url,
            foto_dhash_ins,
            foto_miolo_ins,
            autor_token,
            autor_nome=autor_nome_req,
            autor_email=autor_email_al,
            ip_cli=ip_cli_alerta,
            meta_risco_ia=meta_risco_ia,
        )
    if res_clone_al.get("bloqueado"):
        conn.close()
        return jsonify({
            "error": res_clone_al["motivo"],
            "clonagem_bloqueada": True,
            "alerta_original_id": res_clone_al["alerta_original_id"],
            "distancia_dhash": res_clone_al["distancia_dhash"],
            "distancia_miolo": res_clone_al["distancia_miolo"],
        }), 409

    cur.execute("""
        INSERT INTO alertas (
            tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
            peso, foto_url, carrossel_fotos_json, foto_hash_dhash, foto_hash_miolo, foto_meta_json, foto_risco_nivel, ip_criacao,
            contato, recompensa, link_noticia, autor_token, autor_nome,
            fonte_tipo, fonte_nome, especie, raca, cor, porte, status_pet, pet_pai_id,
            severidade, consentimento_contato, castrado, vacinado, faixa_etaria,
            sexo, sigiloso, orgao_destino, denunciante_nome, denunciante_whatsapp,
            infrator_nome, status_denuncia, ficha_pet_json, entidade_tipo, entidade_id, precisao_local,
            resgate_origem, maus_tratos_bo, maus_tratos_validado, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'nova', ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        tipo, pilar, cidade, cidade_norm_ins, estado, estado, titulo, descricao, rua_ins_al, bairro, float(lat), float(lng),
        foto_url, carrossel_fotos_json_ins, foto_dhash_ins, foto_miolo_ins, foto_meta_ins_str, foto_risco_ins, ip_cli_alerta,
        contato, recompensa, link_noticia, autor_token, autor_nome_req,
        fonte_tipo, fonte_nome, especie, raca, cor, porte, status_pet, pet_pai_id,
        severidade, consentimento, castrado, vacinado, faixa_etaria,
        sexo, sigiloso, orgao_destino, denunciante_nome, denunciante_whatsapp,
        infrator_nome, ficha_pet_json_str, ent_tipo_req, ent_id_req, prec_local_ins,
        resgate_origem_ins, maus_tratos_bo_ins, maus_tratos_validado_ins, agora,
    ))
    novo_id = cur.lastrowid
    if res_clone_al.get("semelhantes"):
        _notificar_semelhantes_clonagem(
            cur,
            novo_id,
            titulo,
            especie,
            cidade,
            autor_token,
            autor_nome_req,
            autor_email_al,
            ip_cli_alerta,
            res_clone_al["semelhantes"],
        )
    if tipo == "pet_adocao":
        try:
            qtd_adocao = max(1, min(50, int(data.get("quantidade_adocao") or 1)))
        except (TypeError, ValueError):
            qtd_adocao = 1
        ninhada_itens = _normalizar_ninhada_itens(data.get("ninhada_itens"))
        if ninhada_itens:
            ninhada_json = json.dumps(ninhada_itens, ensure_ascii=False)
            restantes_n = max(1, sum(1 for it in ninhada_itens if not it["adotado"]))
            cur.execute(
                "UPDATE alertas SET quantidade_adocao = ?, ninhada_itens_json = ? WHERE id = ?",
                (restantes_n, ninhada_json, novo_id),
            )
        else:
            cur.execute("UPDATE alertas SET quantidade_adocao = ? WHERE id = ?", (qtd_adocao, novo_id))

    # REGRA OFICIAL RIGO: Ao cadastrar qualquer animal, ja entram 2 Na Busca:
    # 1) Alerta Pet Brasil (perfil oficial) + 2) O proprio Tutor/Criador
    cur.execute("""
        INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca)
        VALUES (?, 'alerta_pet_brasil_oficial', 'normal')
    """, (novo_id,))
    tutor_tok = (autor_token or "").strip() or f"tutor_pet_{novo_id}"
    if tutor_tok == "alerta_pet_brasil_oficial":
        tutor_tok = f"tutor_pet_{novo_id}"
    cur.execute("""
        INSERT OR IGNORE INTO apoios_pets (pet_id, autor_token, tipo_busca)
        VALUES (?, ?, 'normal')
    """, (novo_id, tutor_tok))
    cur.execute("SELECT COUNT(*) as total FROM apoios_pets WHERE pet_id = ?", (novo_id,))
    rc_ini = cur.fetchone()
    tot_ini = rc_ini["total"] if rc_ini else 2
    cur.execute("UPDATE alertas SET total_apoios = ? WHERE id = ?", (tot_ini, novo_id))

    # ESTRATÉGIA DE PRESTÍGIO RIGO: Notifica automaticamente Protetores e ONGs da cidade quando um pet desaparece
    fcm_protetores = []
    if tipo == "pet_perdido" and sigiloso == 0:
        try:
            prot_rows = cur.execute("""
                SELECT fcm_token FROM usuarios
                WHERE LOWER(COALESCE(cidade, '')) = LOWER(?)
                  AND (tipo_perfil IN ('protetor', 'ong') OR COALESCE(verificado_ong, 0) = 1)
                  AND COALESCE(fcm_token, '') != ''
                  AND autor_token != ?
                LIMIT 60
            """, (cidade, autor_token or "")).fetchall()
            fcm_protetores = [r["fcm_token"] for r in prot_rows if r["fcm_token"]]
        except Exception:
            fcm_protetores = []

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    protetores_notificados = 0
    for tk_prot in fcm_protetores:
        try:
            if enviar_push_firebase(
                tk_prot,
                f"Novo Pet Perdido em {cidade}",
                f"{titulo} ({bairro}) — entre na busca e apoie este reencontro pelo Alerta Pet.",
                {"pet_id": novo_id, "tipo": "alerta_protetor_novo_pet"},
            ):
                protetores_notificados += 1
        except Exception:
            pass

    return jsonify({"status": "ok", "id": novo_id, "pilar": pilar, "tipo": tipo, "sigiloso": sigiloso, "total_apoios": tot_ini, "protetores_notificados": protetores_notificados}), 201


def enviar_push_firebase(fcm_token, titulo, corpo, dados=None):
    """
    Envia Notificação Push via Firebase Cloud Messaging (HTTP v1 / Admin SDK) quando configurado.
    100% gratuito via Google Firebase; falha silenciosa se ainda não houver credencial no servidor.
    """
    if not fcm_token:
        return False
    cred_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    cred_path = os.path.join(BASE_DIR, "firebase_service_account.json")
    if not cred_json and not os.path.exists(cred_path):
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
        if not firebase_admin._apps:
            if cred_json:
                cred = credentials.Certificate(json.loads(cred_json))
            else:
                cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred)
        msg = messaging.Message(
            notification=messaging.Notification(title=titulo, body=corpo),
            data={str(k): str(v) for k, v in (dados or {}).items()},
            token=fcm_token,
        )
        messaging.send(msg)
        return True
    except Exception as e:
        print(f"[FCM PUSH] Aviso ao enviar push: {e}")
        return False


@app.route("/api/fcm/registrar", methods=["POST"])
def registrar_fcm_token():
    """Vincula o token Push do Firebase do celular Android ao autor_token do usuário."""
    data = request.json or {}
    autor_token = (data.get("autor_token") or "").strip()[:100]

    # Checagem de banimento e moderação ativa exclusiva da Mesa (contas admin protegidas)
    if autor_token:
        conn_b = get_db()
        cur_b = conn_b.cursor()
        if not _eh_conta_protegida_admin(cur_b, autor_token):
            cur_b.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usuarios_bloqueados'")
            if cur_b.fetchone():
                cur_b.execute("SELECT motivo FROM usuarios_bloqueados WHERE token = ?", (autor_token,))
                bloq = cur_b.fetchone()
                if bloq:
                    conn_b.close()
                    return jsonify({"error": f"Perfil bloqueado pela moderação: {bloq[0]}"}), 403
        conn_b.close()
    fcm_token = (data.get("fcm_token") or "").strip()[:400]
    if not autor_token or not fcm_token:
        return jsonify({"error": "autor_token e fcm_token obrigatórios"}), 400
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    conn.execute("""
        INSERT INTO usuarios (autor_token, fcm_token, created_at, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(autor_token) DO UPDATE SET fcm_token = excluded.fcm_token, updated_at = excluded.updated_at
    """, (autor_token, fcm_token, agora, agora))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


def _garantir_notificacoes_resgate_15d(conn, token):
    """Dispara notificacao unica ao resgatante quando completam 15 dias sem reivindicacao do tutor."""
    if not token:
        return
    try:
        cur = conn.cursor()
        agora_n = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        pendentes_push = []

        alertas_resg = cur.execute("""
            SELECT id, titulo, created_at
            FROM alertas
            WHERE autor_token = ?
              AND ativo = 1
              AND COALESCE(sigiloso, 0) = 0
              AND COALESCE(resgate_origem, 'rua') != 'maus_tratos'
              AND (tipo = 'pet_resgatado' OR LOWER(COALESCE(status_pet, '')) = 'resgatado')
        """, (token,)).fetchall()
        for al in alertas_resg:
            q_ok, _, _ = _verificar_quarentena_resgate_dias(al["created_at"], QUARENTENA_RESGATADO_DIAS)
            if not q_ok:
                continue
            cod_chave = f"resgate_alerta:{al['id']}"
            if cur.execute(
                "SELECT 1 FROM notificacoes_usuario WHERE autor_token = ? AND tipo = 'resgate_15d_liberado' AND codigo_extra = ? LIMIT 1",
                (token, cod_chave),
            ).fetchone():
                continue
            nome_p = (al["titulo"] or "Animal resgatado").split("•")[0].strip()
            tit_n = f"15 dias concluídos • {nome_p} já pode ir para Adoção"
            msg_n = (
                f"O prazo obrigatório de 15 dias em busca pelo tutor de {nome_p} terminou sem reivindicação. "
                "Agora você já pode clicar em 'Colocar para Adoção' em Meus Resgates para ajudar o animal a encontrar uma família responsável."
            )
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'resgate_15d_liberado', ?, ?, ?, ?, 0, ?)
            """, (token, tit_n, msg_n, cod_chave, str(al["id"]), agora_n))
            pendentes_push.append((tit_n, msg_n, str(al["id"])))

        mps_resg = cur.execute("""
            SELECT id, nome, COALESCE(resgate_origem_at, created_at) AS ref_dt, COALESCE(alerta_ativo_id, 0) AS alerta_ativo_id
            FROM meus_pets
            WHERE autor_token = ?
              AND LOWER(COALESCE(status_ciclo, '')) = 'resgatado'
              AND COALESCE(alerta_ativo_id, 0) = 0
        """, (token,)).fetchall()
        for mp in mps_resg:
            q_ok_m, _, _ = _verificar_quarentena_resgate_dias(mp["ref_dt"], QUARENTENA_RESGATADO_DIAS)
            if not q_ok_m:
                continue
            cod_chave_m = f"resgate_meupet:{mp['id']}"
            if cur.execute(
                "SELECT 1 FROM notificacoes_usuario WHERE autor_token = ? AND tipo = 'resgate_15d_liberado' AND codigo_extra = ? LIMIT 1",
                (token, cod_chave_m),
            ).fetchone():
                continue
            nome_pm = (mp["nome"] or "Animal resgatado").strip()
            tit_m = f"15 dias concluídos • {nome_pm} já pode ir para Adoção"
            msg_m = (
                f"Os 15 dias em busca pelo tutor de {nome_pm} terminaram. "
                "Agora você já pode clicar em 'Para Adoção' em Meus Pets."
            )
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'resgate_15d_liberado', ?, ?, ?, '', 0, ?)
            """, (token, tit_m, msg_m, cod_chave_m, agora_n))
            pendentes_push.append((tit_m, msg_m, ""))

        if pendentes_push:
            conn.commit()
            row_fcm = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
            fcm_tok = (row_fcm["fcm_token"] or "").strip() if row_fcm else ""
            if fcm_tok:
                for t_p, m_p, aid_p in pendentes_push:
                    enviar_push_firebase(fcm_tok, t_p, m_p, {"tipo": "resgate_15d_liberado", "alerta_id": aid_p})
    except Exception:
        pass


@app.route("/api/meus-avistamentos", methods=["GET"])
def listar_meus_avistamentos():
    """
    PRIVACIDADE BLINDADA v3.3:
    Retorna EXCLUSIVAMENTE para o tutor (autor_token dono do pet) os avistamentos e resgates recebidos,
    incluindo a foto enviada por quem resgatou e o WhatsApp SOMENTE se autorizado.
    """
    token = request.args.get("autor_token", "").strip()
    if not token:
        return jsonify([])
    conn = get_db()
    _garantir_notificacoes_resgate_15d(conn, token)
    rows = conn.execute("""
        SELECT
            av.id, av.pet_pai_id, pai.titulo AS pet_titulo,
            av.descricao, av.bairro, av.lat, av.lng, av.foto_url,
            av.contato_avistador, av.avistador_nome,
            COALESCE(NULLIF(av.subtipo_evento, ''), 'avistamento') AS subtipo_evento,
            COALESCE(av.pendente_validacao_rastro, 0) AS pendente_validacao_rastro,
            COALESCE(NULLIF(av.foto_risco_nivel, ''), 'normal') AS foto_risco_nivel,
            COALESCE(av.foto_meta_json, '') AS foto_meta_json,
            pai.lat AS pet_pai_lat, pai.lng AS pet_pai_lng,
            av.created_at
        FROM alertas av
        JOIN alertas pai ON pai.id = av.pet_pai_id
        WHERE av.ativo = 1
          AND pai.autor_token = ?
          AND COALESCE(av.subtipo_evento, '') != 'atualizacao_tutor'
        ORDER BY
            CASE WHEN av.subtipo_evento IN ('resgatado', 'reivindicacao_tutor', 'interesse_adocao') THEN 0 ELSE 1 END,
            av.created_at DESC
        LIMIT 40
    """, (token,)).fetchall()
    notifs_sys = conn.execute("""
        SELECT id, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at
        FROM notificacoes_usuario
        WHERE autor_token = ? AND COALESCE(lida, 0) != 2
        ORDER BY COALESCE(lida, 0) ASC, id DESC
        LIMIT 30
    """, (token,)).fetchall()
    marc_notif_map = {}
    marc_ids_inbox = []
    for n in notifs_sys:
        ce = str(n["codigo_extra"] or "")
        if n["tipo"] == "marcacao_estetica" and ce.startswith("marcacao:"):
            try:
                mid = int(ce.split(":", 1)[1])
                if mid > 0:
                    marc_ids_inbox.append(mid)
            except (TypeError, ValueError):
                pass
    if marc_ids_inbox:
        ph_m = ",".join("?" * len(marc_ids_inbox))
        for mr in conn.execute(f"""
            SELECT m.id, m.estetica_nome, m.pet_id, m.foto_url, m.legenda, m.status, COALESCE(mp.nome, 'Seu pet') AS pet_nome
            FROM estetica_pet_marcacoes m
            LEFT JOIN meus_pets mp ON mp.id = m.pet_id
            WHERE m.id IN ({ph_m})
        """, marc_ids_inbox).fetchall():
            marc_notif_map[int(mr["id"])] = dict(mr)
    conn.close()

    resultado = []
    for n in notifs_sys:
        ce_n = str(n["codigo_extra"] or "")
        mid_n = 0
        if n["tipo"] == "marcacao_estetica" and ce_n.startswith("marcacao:"):
            try:
                mid_n = int(ce_n.split(":", 1)[1])
            except (TypeError, ValueError):
                mid_n = 0
        m_info = marc_notif_map.get(mid_n) if mid_n else None
        resultado.append({
            "id": n["id"],
            "notif_id": n["id"],
            "pet_pai_id": 0,
            "pet_titulo": n["titulo"],
            "descricao": n["mensagem"],
            "bairro": "",
            "lat": 0,
            "lng": 0,
            "foto_url": (m_info["foto_url"] if m_info else (n["link_extra"] if str(n["link_extra"] or "").startswith("/static/") else "")),
            "contato_avistador": "",
            "avistador_nome": "",
            "codigo_extra": n["codigo_extra"] or "",
            "link_extra": n["link_extra"] or "",
            "subtipo_evento": n["tipo"] or "sistema",
            "marcacao_id": mid_n,
            "marcacao_status": (m_info["status"] if m_info else ""),
            "estetica_nome": (m_info["estetica_nome"] if m_info else ""),
            "pet_id": (int(m_info["pet_id"]) if m_info else 0),
            "pet_nome": (m_info["pet_nome"] if m_info else ""),
            "lida": int(n["lida"] or 0),
            "created_at": n["created_at"],
        })
    for r in rows:
        item_av = dict(r)
        pai_lat_i = item_av.pop("pet_pai_lat", None)
        pai_lng_i = item_av.pop("pet_pai_lng", None)
        dist_km_i = None
        if (
            pai_lat_i is not None and pai_lng_i is not None
            and item_av.get("lat") is not None and item_av.get("lng") is not None
            and (float(pai_lat_i) != 0 or float(pai_lng_i) != 0)
            and (float(item_av["lat"]) != 0 or float(item_av["lng"]) != 0)
        ):
            dist_km_i = round(
                haversine_m(float(item_av["lat"]), float(item_av["lng"]), float(pai_lat_i), float(pai_lng_i)) / 1000.0,
                2,
            )
        item_av["pendente_validacao_rastro"] = int(item_av.get("pendente_validacao_rastro") or 0)
        item_av["dist_origem_km"] = dist_km_i
        raw_fm = item_av.pop("foto_meta_json", "") or ""
        try:
            item_av["foto_meta"] = json.loads(raw_fm) if raw_fm else {}
        except Exception:
            item_av["foto_meta"] = {}
        item_av["lida"] = 0
        resultado.append(item_av)
    return jsonify(resultado)


@app.route("/api/notificacoes/<int:notif_id>/lida", methods=["POST"])
def api_marcar_notificacao_lida(notif_id):
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    if not token:
        return jsonify({"error": "Sessão inválida."}), 400
    conn = get_db()
    conn.execute("UPDATE notificacoes_usuario SET lida = 1 WHERE id = ? AND autor_token = ? AND COALESCE(lida, 0) = 0", (notif_id, token))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/notificacoes/<int:notif_id>/excluir", methods=["POST"])
def api_excluir_notificacao_usuario(notif_id):
    """Remove a notificação da caixa de entrada do usuário (lida = 2), preservando controle de não-duplicação."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    if not token:
        return jsonify({"error": "Sessão inválida."}), 400
    conn = get_db()
    conn.execute("UPDATE notificacoes_usuario SET lida = 2 WHERE id = ? AND autor_token = ?", (notif_id, token))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


def haversine_m(lat1, lon1, lat2, lon2):
    import math
    if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
        return 999999.0
    try:
        lat1, lon1, lat2, lon2 = float(lat1), float(lon1), float(lat2), float(lon2)
        R = 6371000.0
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlam = math.radians(lon2 - lon1)
        a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
        return R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    except Exception:
        return 999999.0


@app.route("/api/pets/<int:pet_id>/trilha", methods=["GET"])
def trilha_cronologica_pet(pet_id):
    """
    Retorna a Trilha Cronológica completa de um Pet (ponto inicial + avistamentos/resgates em ordem de horário)
    para desenhar o caminho do animal no mapa (ZERO exposição de telefones).
    Calcula também o epicentro de cluster (baricentro ponderado) e raio dinâmico com rejeição de outliers.
    """
    autor_token_req = (request.args.get("autor_token") or "").strip()
    conn = get_db()
    pai = conn.execute("""
        SELECT id, autor_token, tipo, titulo, bairro, lat, lng, foto_url, created_at, status_pet,
               COALESCE(precisao_local, 'aproximada_200m') AS precisao_local
        FROM alertas
        WHERE id = ? AND pilar = 'pet'
    """, (pet_id,)).fetchone()
    if not pai:
        conn.close()
        return jsonify({"error": "Pet não encontrado"}), 404

    eh_tutor_gestor = _autorizado_gestao_tutor_pet(conn.cursor(), pai, autor_token_req) if autor_token_req else False

    eventos = conn.execute("""
        SELECT id, descricao, bairro, lat, lng, foto_url, avistador_nome,
               COALESCE(NULLIF(subtipo_evento, ''), 'avistamento') AS subtipo_evento,
               COALESCE(precisao_local, '') AS precisao_local,
               COALESCE(NULLIF(foto_risco_nivel, ''), 'normal') AS foto_risco_nivel,
               created_at
        FROM alertas
        WHERE pet_pai_id = ? AND ativo = 1
          AND COALESCE(subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
          AND COALESCE(pendente_validacao_rastro, 0) = 0
        ORDER BY created_at ASC, id ASC
    """, (pet_id,)).fetchall()
    conn.close()

    prec_pai = _resolver_precisao_local(pai["tipo"], pai["status_pet"], "", pai["precisao_local"])
    lat_pai_pub, lng_pai_pub = (
        _aplicar_mascara_area_200m(pai["id"], pai["lat"], pai["lng"])
        if prec_pai == "aproximada_200m"
        else (pai["lat"], pai["lng"])
    )
    pontos = [{
        "id": pai["id"],
        "etapa": 0,
        "tipo": "inicio",
        "titulo": "Área aproximada do desaparecimento (200 m)" if prec_pai == "aproximada_200m" else "Ponto inicial do desaparecimento",
        "bairro": pai["bairro"] or "Cascavel",
        "lat": lat_pai_pub,
        "lng": lng_pai_pub,
        "precisao_local": prec_pai,
        "raio_privacidade_m": 200 if prec_pai == "aproximada_200m" else 0,
        "foto_url": pai["foto_url"] or "",
        "created_at": pai["created_at"],
    }]
    coords_validas = []
    if lat_pai_pub is not None and lng_pai_pub is not None:
        coords_validas.append((float(lat_pai_pub), float(lng_pai_pub), 3.0))

    for idx, ev in enumerate(eventos, start=1):
        sub_ev = ev["subtipo_evento"]
        eh_resg = sub_ev == "resgatado"
        eh_tutor_upd = sub_ev == "atualizacao_tutor"
        prec_ev = _resolver_precisao_local("pet_avistado", "avistado", sub_ev, ev["precisao_local"])
        lat_ev_pub, lng_ev_pub = (
            _aplicar_mascara_area_200m(ev["id"], ev["lat"], ev["lng"])
            if prec_ev == "aproximada_200m"
            else (ev["lat"], ev["lng"])
        )
        titulo_ev = (
            "Possível Resgate (área aproximada 200 m)"
            if eh_resg
            else ("Atualizado pelo Tutor" if eh_tutor_upd else f"Avistamento #{idx}")
        )
        ponto_item = {
            "id": ev["id"],
            "etapa": idx,
            "tipo": "resgatado" if eh_resg else ("atualizacao_tutor" if eh_tutor_upd else "avistamento"),
            "titulo": titulo_ev,
            "descricao": ev["descricao"] or "",
            "bairro": ev["bairro"] or pai["bairro"] or "Cascavel",
            "lat": lat_ev_pub,
            "lng": lng_ev_pub,
            "precisao_local": prec_ev,
            "raio_privacidade_m": 200 if prec_ev == "aproximada_200m" else 0,
            "foto_url": ev["foto_url"] or "",
            "created_at": ev["created_at"],
        }
        if eh_tutor_gestor:
            ponto_item["avistador_nome"] = ev["avistador_nome"] or ("Você (Tutor)" if eh_tutor_upd else "")
            ponto_item["foto_risco_nivel"] = ev["foto_risco_nivel"] or "normal"
            if pai["lat"] is not None and pai["lng"] is not None and ev["lat"] is not None and ev["lng"] is not None:
                ponto_item["dist_origem_km"] = round(
                    haversine_m(float(pai["lat"]), float(pai["lng"]), float(ev["lat"]), float(ev["lng"])) / 1000.0,
                    2,
                )
        pontos.append(ponto_item)
        if lat_ev_pub is not None and lng_ev_pub is not None:
            dist_fuga = haversine_m(lat_pai_pub, lng_pai_pub, float(lat_ev_pub), float(lng_ev_pub)) if lat_pai_pub is not None else 0
            if dist_fuga <= 4000 or eh_tutor_upd:
                peso = 4.0 if eh_resg else (3.5 if eh_tutor_upd else 1.5)
                coords_validas.append((float(lat_ev_pub), float(lng_ev_pub), peso))

    if coords_validas:
        peso_total = sum(p[2] for p in coords_validas)
        lat_estimada = sum(p[0] * p[2] for p in coords_validas) / peso_total
        lng_estimada = sum(p[1] * p[2] for p in coords_validas) / peso_total
        max_dispersao = max(haversine_m(lat_estimada, lng_estimada, p[0], p[1]) for p in coords_validas)
        raio_estimado = max(500, int(max_dispersao + 150))
    else:
        lat_estimada, lng_estimada, raio_estimado = lat_pai_pub, lng_pai_pub, 500

    return jsonify({
        "pet_id": pai["id"],
        "pet_titulo": pai["titulo"],
        "precisao_local": prec_pai,
        "raio_privacidade_m": 200 if prec_pai == "aproximada_200m" else 0,
        "eh_tutor_gestor": bool(eh_tutor_gestor),
        "total_eventos": len(eventos),
        "pontos": pontos,
        "estimativa_epicentro": {
            "lat": round(lat_estimada, 6) if lat_estimada is not None else None,
            "lng": round(lng_estimada, 6) if lng_estimada is not None else None,
            "raio_m": min(raio_estimado, 1800),
            "pontos_cluster": len(coords_validas),
        }
    })


def _recalcular_ultimo_avistamento_pai_cur(cur, pet_pai_id):
    """Mantém ultimo_avistamento_* do pet pai sincronizado com os eventos ativos reais da trilha."""
    if not pet_pai_id:
        return
    ult = cur.execute("""
        SELECT created_at, lat, lng, bairro
        FROM alertas
        WHERE pet_pai_id = ? AND ativo = 1
          AND COALESCE(subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
          AND COALESCE(pendente_validacao_rastro, 0) = 0
        ORDER BY created_at DESC, id DESC
        LIMIT 1
    """, (int(pet_pai_id),)).fetchone()
    if ult:
        cur.execute("""
            UPDATE alertas
            SET ultimo_avistamento_at = ?,
                ultimo_avistamento_lat = ?,
                ultimo_avistamento_lng = ?,
                ultimo_avistamento_bairro = ?
            WHERE id = ?
        """, (ult["created_at"] or "", float(ult["lat"] or 0), float(ult["lng"] or 0), ult["bairro"] or "", int(pet_pai_id)))
    else:
        cur.execute("""
            UPDATE alertas
            SET ultimo_avistamento_at = '',
                ultimo_avistamento_lat = 0,
                ultimo_avistamento_lng = 0,
                ultimo_avistamento_bairro = ''
            WHERE id = ?
        """, (int(pet_pai_id),))


def _autorizado_gestao_tutor_pet(cur, pai_row, token):
    """Verifica se o token pertence ao tutor criador, Co-Tutor ativo ou equipe administrativa."""
    tok = (token or "").strip()
    if not tok or not pai_row:
        return False
    if pai_row["autor_token"] and pai_row["autor_token"] == tok:
        return True
    if tok in ("token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "tutor_rodrigo", "alerta_pet_brasil_oficial", ADMIN_TOKEN):
        return True
    try:
        cot = cur.execute(
            "SELECT 1 FROM familia_cotutores WHERE owner_token = ? AND cotutor_token = ? AND status = 'ativo' LIMIT 1",
            (pai_row["autor_token"] or "", tok),
        ).fetchone()
        if cot:
            return True
    except Exception:
        pass
    return False


@app.route("/api/avistamentos/<int:av_id>/confirmar-rastro", methods=["POST"])
def confirmar_avistamento_rastro_tutor(av_id):
    """
    Permite ao tutor aprovar um avistamento distante (> 4 km) antes de ele entrar
    no Mapa do Rastro e mover o epicentro da Patinha Atenta para outra região.
    """
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute(
        "SELECT id, pet_pai_id, ativo, pendente_validacao_rastro FROM alertas WHERE id = ? AND pet_pai_id IS NOT NULL",
        (av_id,),
    ).fetchone()
    if not row or not int(row["ativo"] or 0):
        conn.close()
        return jsonify({"error": "Avistamento não encontrado ou já descartado."}), 404
    pai = cur.execute("SELECT id, autor_token FROM alertas WHERE id = ?", (row["pet_pai_id"],)).fetchone()
    if not _autorizado_gestao_tutor_pet(cur, pai, token):
        conn.close()
        return jsonify({"error": "Apenas o tutor pode confirmar este ponto no Mapa do Rastro."}), 403

    estava_pendente = bool(int(row["pendente_validacao_rastro"] or 0))
    cur.execute("UPDATE alertas SET pendente_validacao_rastro = 0 WHERE id = ?", (av_id,))
    if estava_pendente:
        cur.execute(
            "UPDATE alertas SET confirmacoes = confirmacoes + 1, peso = peso + 1 WHERE id = ?",
            (row["pet_pai_id"],),
        )
    _recalcular_ultimo_avistamento_pai_cur(cur, row["pet_pai_id"])
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "avistamento_id": av_id, "pet_pai_id": row["pet_pai_id"]})


@app.route("/api/pets/<int:pet_id>/resetar-busca", methods=["POST"])
def resetar_busca_pet(pet_id):
    """
    Diretriz Rigo: permite ao tutor resetar a trilha de avistamentos e devolver
    imediatamente o epicentro e a Patinha Atenta para o Ponto 0 do desaparecimento.
    """
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    conn = get_db()
    cur = conn.cursor()
    pai = cur.execute(
        "SELECT id, autor_token, titulo FROM alertas WHERE id = ? AND pet_pai_id IS NULL",
        (pet_id,),
    ).fetchone()
    if not pai:
        conn.close()
        return jsonify({"error": "Pet não encontrado."}), 404
    if not _autorizado_gestao_tutor_pet(cur, pai, token):
        conn.close()
        return jsonify({"error": "Apenas o tutor responsável pode resetar a busca deste animal."}), 403

    cur.execute("""
        UPDATE alertas
        SET ativo = 0, contato_avistador = ''
        WHERE pet_pai_id = ? AND ativo = 1
          AND COALESCE(subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
    """, (pet_id,))
    removidos = cur.rowcount
    cur.execute("""
        UPDATE alertas
        SET ultimo_avistamento_at = '',
            ultimo_avistamento_lat = 0,
            ultimo_avistamento_lng = 0,
            ultimo_avistamento_bairro = ''
        WHERE id = ?
    """, (pet_id,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "status": "ok",
        "pet_id": pet_id,
        "removidos": removidos,
        "mensagem": "Busca reiniciada para o ponto inicial (Ponto 0).",
    })


@app.route("/api/pets/<int:pet_id>/atualizar-epicentro-tutor", methods=["POST"])
def atualizar_epicentro_tutor_pet(pet_id):
    """
    Exclusivo para o tutor responsavel (ou Co-Tutor ativo): permite mover o epicentro da busca
    e da Patinha Atenta para outro bairro/ponto de referencia sem apagar o Ponto 0 e sem liberar
    marcacao manual para terceiros (terceiros seguem travados em GPS real + Camera ao Vivo).
    """
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()
    lat_raw = data.get("lat")
    lng_raw = data.get("lng")
    try:
        lat = float(lat_raw)
        lng = float(lng_raw)
    except Exception:
        return jsonify({"error": "Selecione um local válido no mapa ou busque o endereço antes de confirmar."}), 400
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0) or (abs(lat) < 0.0001 and abs(lng) < 0.0001):
        return jsonify({"error": "Coordenadas inválidas para atualizar o local de busca."}), 400

    conn = get_db()
    cur = conn.cursor()
    pai = cur.execute("""
        SELECT id, autor_token, titulo, cidade, bairro, especie, porte, tipo, status_pet, ativo
        FROM alertas
        WHERE id = ? AND pet_pai_id IS NULL AND pilar = 'pet'
    """, (pet_id,)).fetchone()
    if not pai or not int(pai["ativo"] or 0):
        conn.close()
        return jsonify({"error": "Publicação não encontrada ou já encerrada."}), 404
    if not _autorizado_gestao_tutor_pet(cur, pai, token):
        conn.close()
        return jsonify({"error": "Apenas o tutor responsável (ou Co-Tutor autorizado) pode atualizar o local de busca deste animal."}), 403

    tp_pai = (pai["tipo"] or "").strip().lower()
    st_pai = (pai["status_pet"] or "").strip().lower()
    if tp_pai != "pet_perdido" and st_pai not in ("perdido", "desaparecido"):
        conn.close()
        return jsonify({"error": "A atualização de local de busca se aplica apenas a animais desaparecidos ativos."}), 400

    def _limpar_txt_tutor_rastro(txt, lim=220):
        s = re.sub(r"(\+?\d{1,3}[\s.\-]*)?(\(?\d{2}\)?[\s.\-]*)?(?:\b9[\s.\-]*)?\d{4,5}[\s.\-]*\d{4}\b", " ", str(txt or ""))
        s = re.sub(r"\b\d{10,13}\b", " ", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
        return s[:lim]

    bairro_limpo = _limpar_txt_tutor_rastro(data.get("bairro") or pai["bairro"] or "Cascavel", 80) or (pai["bairro"] or "Cascavel")
    ref_limpa = _limpar_txt_tutor_rastro(data.get("referencia") or "", 200)
    ult_tutor = cur.execute("""
        SELECT created_at FROM alertas
        WHERE pet_pai_id = ? AND subtipo_evento = 'atualizacao_tutor' AND ativo = 1
        ORDER BY id DESC LIMIT 1
    """, (pet_id,)).fetchone()
    if ult_tutor and ult_tutor["created_at"]:
        try:
            dt_u = datetime.strptime(ult_tutor["created_at"], "%Y-%m-%d %H:%M:%S")
            if (datetime.now() - dt_u).total_seconds() < 8.0:
                conn.close()
                return jsonify({"error": "Aguarde alguns segundos antes de enviar outra atualização."}), 429
        except Exception:
            pass

    cid_pai = (data.get("cidade") or pai["cidade"] or "Cascavel").strip()[:80]
    nome_pet_limpo = _limpar_titulo_pet_sem_raca(pai["titulo"] or "Pet")
    obs_ev = (
        f"Local de busca atualizado pelo tutor: {ref_limpa}"
        if ref_limpa
        else f"Local de busca atualizado pelo tutor para o bairro {bairro_limpo}."
    )[:380]
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cur.execute("""
        INSERT INTO alertas (
            tipo, pilar, cidade, cidade_norm, titulo, descricao, rua, bairro, lat, lng,
            peso, foto_url, autor_token, fonte_tipo, fonte_nome,
            especie, porte, status_pet, pet_pai_id, contato_avistador, avistador_nome,
            subtipo_evento, precisao_local, pendente_validacao_rastro, created_at
        )
        VALUES ('pet_avistado', 'pet', ?, ?, ?, ?, ?, ?, ?, ?, 2, '', ?, 'tutor_rastro', 'Atualização do Tutor', ?, ?, 'avistado', ?, '', '', 'atualizacao_tutor', 'exata', 0, ?)
    """, (
        cid_pai,
        normalizar_cidade_busca(cid_pai),
        f"Busca atualizada pelo tutor: {nome_pet_limpo}",
        obs_ev,
        ref_limpa[:120] or bairro_limpo,
        bairro_limpo,
        lat,
        lng,
        token,
        pai["especie"] or "",
        pai["porte"] or "",
        pet_id,
        agora,
    ))
    evento_id = cur.lastrowid
    _recalcular_ultimo_avistamento_pai_cur(cur, pet_id)

    # Grava registro publico no Chat de Transparencia avisando quem acompanha a busca
    u_row = cur.execute("SELECT nome, foto_url FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    nome_tut = (u_row["nome"] if u_row and u_row["nome"] else "Tutor responsável")
    foto_tut = (u_row["foto_url"] if u_row and u_row["foto_url"] else "")
    msg_chat = (
        f"Local de busca atualizado pelo tutor para {bairro_limpo}"
        + (f" ({ref_limpa})" if ref_limpa else "")
        + ". Quem estiver pela região e vir o animal agora, toque em Marcar Onde Vi."
    )[:580]
    cur.execute("""
        INSERT INTO comentarios_pets (
            alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto,
            foto_url, foto_risco_nivel, foto_risco_motivo, foto_meta_json, fixado, ativo, created_at
        )
        VALUES (?, ?, ?, ?, 'tutor', ?, '', 'normal', '', '', 0, 1, ?)
    """, (pet_id, token, nome_tut, foto_tut, msg_chat, agora))
    tot_com = cur.execute("SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1", (pet_id,)).fetchone()[0]
    cur.execute("UPDATE alertas SET total_comentarios = ? WHERE id = ?", (tot_com, pet_id))

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "status": "ok",
        "pet_id": pet_id,
        "evento_id": evento_id,
        "bairro": bairro_limpo,
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "total_comentarios": tot_com,
        "mensagem": f"Busca e Patinha Atenta direcionadas para {bairro_limpo}! O Ponto 0 inicial continua preservado no Mapa do Rastro.",
    })


def _resumo_trilha_pai_cur(cur, pet_pai_id):
    """Retorna contagem restante de pontos na trilha e último epicentro ativo do pet pai."""
    if not pet_pai_id:
        return {"pontos_restantes": 0, "novo_ultimo_lat": 0.0, "novo_ultimo_lng": 0.0, "novo_ultimo_bairro": ""}
    cnt = cur.execute("""
        SELECT COUNT(*) FROM alertas
        WHERE pet_pai_id = ? AND ativo = 1
          AND COALESCE(subtipo_evento, '') NOT IN ('reivindicacao_tutor', 'interesse_adocao')
          AND COALESCE(pendente_validacao_rastro, 0) = 0
    """, (int(pet_pai_id),)).fetchone()[0]
    pai_info = cur.execute(
        "SELECT COALESCE(ultimo_avistamento_lat, 0) AS lat, COALESCE(ultimo_avistamento_lng, 0) AS lng, COALESCE(ultimo_avistamento_bairro, '') AS bairro FROM alertas WHERE id = ?",
        (int(pet_pai_id),),
    ).fetchone()
    return {
        "pontos_restantes": int(cnt or 0),
        "novo_ultimo_lat": float(pai_info["lat"] or 0) if pai_info else 0.0,
        "novo_ultimo_lng": float(pai_info["lng"] or 0) if pai_info else 0.0,
        "novo_ultimo_bairro": (pai_info["bairro"] or "") if pai_info else "",
    }


@app.route("/api/avistamentos/<int:av_id>/descartar", methods=["POST"])
def descartar_avistamento_tutor(av_id):
    """
    Permite EXCLUSIVAMENTE ao tutor do pet pai não confirmar / descartar individualmente um avistamento,
    resgate ou atualização manual, preservando todos os demais pontos da trilha e recalculando o epicentro.
    Registra a não confirmação para análise estatística de reincidência na Mesa, sem punir nem bloquear ninguém automaticamente.
    """
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("""
        SELECT av.id, av.pet_pai_id, av.autor_token AS informante_token,
               COALESCE(av.subtipo_evento, '') AS subtipo_evento,
               pai.autor_token AS tutor_token
        FROM alertas av
        JOIN alertas pai ON pai.id = av.pet_pai_id
        WHERE av.id = ?
    """, (av_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Evento não encontrado"}), 404
    pai_stub = {"autor_token": row["tutor_token"]}
    if not _autorizado_gestao_tutor_pet(cur, pai_stub, token):
        conn.close()
        return jsonify({"error": "Apenas o tutor pode descartar este registro."}), 403

    cur.execute("UPDATE alertas SET ativo = 0, contato_avistador = '' WHERE id = ?", (av_id,))
    _recalcular_ultimo_avistamento_pai_cur(cur, row["pet_pai_id"])
    resumo = _resumo_trilha_pai_cur(cur, row["pet_pai_id"])

    informante_tok = (row["informante_token"] or "").strip()
    tutor_tok_row = (row["tutor_token"] or "").strip()
    if (
        row["subtipo_evento"] != "atualizacao_tutor"
        and informante_tok
        and informante_tok != tutor_tok_row
        and not _eh_conta_protegida_admin(cur, informante_tok)
    ):
        ja_reg = cur.execute(
            "SELECT 1 FROM avistamentos_denuncias WHERE avistamento_id = ? LIMIT 1",
            (av_id,),
        ).fetchone()
        if not ja_reg:
            cur.execute("""
                INSERT INTO avistamentos_denuncias
                    (avistamento_id, pet_pai_id, tutor_token, avistador_token, motivo, bloquear_informante, tipo_sinalizacao, status_analise)
                VALUES (?, ?, ?, ?, 'Informação não confirmada pelo tutor (Não é o meu pet)', 0, 'nao_confirmado_tutor', 'pendente')
            """, (av_id, row["pet_pai_id"], tutor_tok_row or token, informante_tok))

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "descartado": av_id, "pet_pai_id": row["pet_pai_id"], **resumo})


@app.route("/api/avistamentos/<int:av_id>/denunciar-trote", methods=["POST"])
def denunciar_trote_avistamento(av_id):
    """
    Permite ao tutor apenas invalidar o ponto e sinalizar informação errada/suspeita OU golpe/chantagem para a Mesa.
    REGRA DE OURO RIGO: Tutores NÃO têm poder de banir ou bloquear ninguém (nem automaticamente com 3 marcas,
    nem por conta própria, nem contra administradores). Toda decisão de banimento é exclusiva da Mesa Operacional.
    """
    data = request.json or {}
    tutor_token = (data.get("autor_token") or "").strip()
    tipo_denuncia = (data.get("tipo_denuncia") or "trote").strip().lower()
    eh_golpe = tipo_denuncia in ("golpe_chantagem", "golpe", "extorsao")
    tipo_sin = "golpe_chantagem" if eh_golpe else "informacao_errada"
    motivo = (data.get("motivo") or (
        "Tentativa de golpe / chantagem em resgate" if eh_golpe else "Informação não confirmada / errada sinalizada pelo tutor"
    )).strip()[:200]
    ip_origem = request.headers.get("X-Forwarded-For", request.remote_addr or "")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT a.id, a.autor_token as informante_token, a.pet_pai_id, a.descricao, a.bairro, a.cidade,
               a.lat, a.lng, a.foto_url, a.contato_avistador, a.avistador_nome,
               p.autor_token as pet_tutor_token, p.titulo as pet_titulo
        FROM alertas a
        JOIN alertas p ON a.pet_pai_id = p.id
        WHERE a.id = ?
    """, (av_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Avistamento não encontrado."}), 404

    pai_stub = {"autor_token": row["pet_tutor_token"]}
    if row["pet_tutor_token"] and not _autorizado_gestao_tutor_pet(cur, pai_stub, tutor_token):
        conn.close()
        return jsonify({"error": "Apenas o tutor deste animal pode sinalizar este avistamento."}), 403

    informante_token = (row["informante_token"] or "").strip()
    contato_suspeito = row["contato_avistador"] or ""
    nome_suspeito = row["avistador_nome"] or ""

    # Remove o avistamento da trilha e do mapa e sincroniza cache do pet pai
    cur.execute("UPDATE alertas SET ativo = 0, contato_avistador = '' WHERE id = ?", (av_id,))
    _recalcular_ultimo_avistamento_pai_cur(cur, row["pet_pai_id"])
    invalidar_cache_alertas()

    # Registra a sinalização para auditoria de reincidência na Mesa (SEM bloquear nem banir o usuário)
    if not _eh_conta_protegida_admin(cur, informante_token):
        cur.execute("""
            INSERT INTO avistamentos_denuncias
                (avistamento_id, pet_pai_id, tutor_token, avistador_token, motivo, bloquear_informante, tipo_sinalizacao, status_analise)
            VALUES (?, ?, ?, ?, ?, 0, ?, 'pendente')
        """, (av_id, row["pet_pai_id"], tutor_token, informante_token, motivo, tipo_sin))

    # Se for GOLPE/CHANTAGEM: gera Dossiê Sigiloso na Central de Denúncias da Mesa Operacional para decisão da equipe
    if eh_golpe and not _eh_conta_protegida_admin(cur, informante_token):
        tutor_nome = ""
        tutor_whats = ""
        if tutor_token:
            ut = cur.execute("SELECT nome, whatsapp FROM usuarios WHERE autor_token = ?", (tutor_token,)).fetchone()
            if ut:
                tutor_nome = ut["nome"] or ""
                tutor_whats = ut["whatsapp"] or ""
        email_suspeito = ""
        if informante_token:
            us = cur.execute("SELECT email FROM usuarios WHERE autor_token = ?", (informante_token,)).fetchone()
            if us and us["email"]:
                email_suspeito = us["email"]
        suspeito_info = f"{nome_suspeito or 'Não informado'} | Google: {email_suspeito or 'N/A'} | WhatsApp: {contato_suspeito or 'Oculto'} | Token: {informante_token or 'N/A'} | IP: {ip_origem}"
        agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cid_trote = row["cidade"] or "Cascavel"
        cur.execute("""
            INSERT INTO alertas (
                tipo, pilar, cidade, cidade_norm, titulo, descricao, rua, bairro, lat, lng,
                peso, foto_url, autor_token, autor_nome, fonte_tipo, fonte_nome,
                sigiloso, orgao_destino, denunciante_nome, denunciante_whatsapp,
                infrator_nome, status_denuncia, created_at
            )
            VALUES ('pet_denuncia_golpe', 'pet', ?, ?, ?, ?, ?, ?, ?, ?, 5, ?, ?, ?, 'escudo_antigolpe', 'Escudo Antigolpe',
                    1, 'Polícia Civil / Escudo Antigolpe (Aguarda Mesa)', ?, ?, ?, 'nova', ?)
        """, (
            cid_trote,
            normalizar_cidade_busca(cid_trote),
            f"DENÚNCIA ANTIGOLPE: {row['pet_titulo'] or 'Pet'}",
            f"{motivo}. Relato original do avistamento #{av_id}: {row['descricao'] or '-'}",
            row["bairro"] or "Cascavel",
            row["bairro"] or "Cascavel",
            row["lat"] or -24.9555,
            row["lng"] or -53.4552,
            row["foto_url"] or "",
            tutor_token,
            tutor_nome,
            tutor_nome,
            tutor_whats,
            suspeito_info[:250],
            agora,
        ))

    resumo_trote = _resumo_trilha_pai_cur(cur, row["pet_pai_id"])
    conn.commit()
    conn.close()
    return jsonify({
        "status": "ok",
        "message": (
            "Ponto removido do seu mapa e dossiê encaminhado à Mesa Operacional para análise de golpe."
            if eh_golpe
            else "Ponto removido e sinalização de informação não confirmada registrada para análise da Mesa."
        ),
        "avistamento_id": av_id,
        "pet_pai_id": row["pet_pai_id"],
        "golpe_registrado": eh_golpe,
        **resumo_trote,
    })


@app.route("/api/pets/<int:pet_id>/avistamento", methods=["POST"])
@app.route("/api/pets/<int:pet_id>/avistamentos", methods=["POST"])
def registrar_avistamento_pet(pet_id):
    """
    Registra um ponto de avistamento vinculado a um Pet Desaparecido com Governança Rígida Anti-Spam (Diretriz Rigo):
    - Trava de cooldown temporal por usuário para impedir flood e alarmes falsos.
    - Checagem de distância máxima do ponto de desaparecimento original.
    - Bloqueio imediato caso o informante tenha sido reportado pelo tutor.
    - Quem avista NUNCA recebe o WhatsApp do tutor.
    - Dispara notificação Push via Firebase para o tutor.
    """
    data = request.json or {}
    lat = data.get("lat")
    lng = data.get("lng")
    if lat is None or lng is None:
        return jsonify({"error": "Localização do avistamento é obrigatória."}), 400

    try:
        lat = float(lat)
        lng = float(lng)
    except Exception:
        return jsonify({"error": "Coordenadas inválidas."}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, titulo, bairro, cidade, especie, porte, foto_url, carrossel_fotos_json, foto_hash_dhash,
               autor_token, lat, lng, COALESCE(fonte_tipo, '') AS fonte_tipo
        FROM alertas
        WHERE id = ? AND pilar = 'pet' AND ativo = 1
    """, (pet_id,))
    pet_pai = cur.fetchone()
    if not pet_pai:
        conn.close()
        return jsonify({"error": "Pet não encontrado ou já encerrado."}), 404

    autor_token = (data.get("autor_token") or "").strip()[:100]
    eh_demo_pai = (pet_pai["fonte_tipo"] or "").strip().lower() == "demo_testador"

    # 1. Checagem de banimento global exclusiva da moderação da Mesa (contas admin protegidas)
    if autor_token and not _eh_conta_protegida_admin(cur, autor_token):
        cur.execute("SELECT motivo FROM usuarios_bloqueados WHERE token = ?", (autor_token,))
        bloq = cur.fetchone()
        if bloq:
            conn.close()
            return jsonify({"error": f"Perfil bloqueado pela moderação: {bloq[0]}"}), 403

    subtipo = (data.get("subtipo_evento") or "avistamento").strip().lower()
    if subtipo not in ("avistamento", "resgatado"):
        subtipo = "avistamento"
    eh_resgate = (subtipo == "resgatado")

    obs = (data.get("descricao") or (
        "Possível resgate: usuário segurou o animal e enviou foto para confirmação do tutor."
        if eh_resgate else "Pet avistado neste local por um usuário do Alerta Urbano."
    )).strip()[:400]
    foto_req = (data.get("foto_url") or "").strip()
    origem_captura = (data.get("origem_captura") or "").strip().lower()[:30]
    origem_localizacao = (data.get("origem_localizacao") or "").strip().lower()[:30]
    foto_meta_cli = data.get("foto_meta_cliente") if isinstance(data.get("foto_meta_cliente"), dict) else {}

    if not eh_demo_pai:
        if origem_localizacao in ("mapa", "mapa_manual", "endereco", "manual"):
            conn.close()
            return jsonify({
                "error": "Para proteger os tutores contra pontos falsos e emboscadas, o Mapa do Rastro exige GPS real ativado no local (alfinete manual e digitação de endereço desativados)."
            }), 400
        if abs(lat) < 0.0001 and abs(lng) < 0.0001:
            conn.close()
            return jsonify({"error": "Coordenadas de GPS real são obrigatórias para registrar este ponto."}), 400
        if foto_req and origem_captura == "galeria":
            conn.close()
            return jsonify({
                "error": "Envio pela galeria bloqueado contra fotos manipuladas ou geradas por IA. Use a câmera ao vivo no local."
            }), 400

    foto_avistamento = foto_req
    av_dhash = _resolver_dhash_foto(foto_avistamento) if foto_avistamento else (str(data.get("foto_dhash") or "").strip()[:16])
    if not eh_demo_pai and foto_avistamento:
        copiada, motivo_copia = _verificar_foto_copiada_anuncio(cur, pet_pai, foto_avistamento, av_dhash)
        if copiada:
            conn.close()
            return jsonify({
                "error": f"Foto recusada (Trava Anti-Cópia): {motivo_copia} Tire uma foto real e inédita com a câmera agora."
            }), 400

    risco_nivel, foto_meta_eval = _avaliar_risco_foto_avistamento(
        foto_avistamento,
        origem_captura=origem_captura,
        meta_cliente=foto_meta_cli,
    )
    foto_meta_json_ins = json.dumps(foto_meta_eval, ensure_ascii=False)
    bairro = (data.get("bairro") or pet_pai["bairro"] or "Cascavel").strip()

    # 3. Trava Rígida Anti-Emboscada de 24h por usuário no mesmo pet (e teto diário anti-flood)
    # Em pets fictícios de teste (demo_testador), permite testar livremente o Mapa do Rastro
    if autor_token and not eh_demo_pai:
        cur.execute("""
            SELECT id, lat, lng, created_at, foto_url
            FROM alertas
            WHERE pet_pai_id = ? AND autor_token = ? AND tipo = 'pet_avistado' AND ativo = 1
            ORDER BY id DESC LIMIT 1
        """, (pet_id, autor_token))
        ultimo_av = cur.fetchone()
        if ultimo_av:
            try:
                dt_ult = datetime.strptime(ultimo_av["created_at"], "%Y-%m-%d %H:%M:%S")
                horas_passadas = (datetime.now() - dt_ult).total_seconds() / 3600.0
            except Exception:
                horas_passadas = 999.0

            if horas_passadas < 24.0:
                faltam_h = max(1, int(round((24.0 - horas_passadas) + 0.499)))
                conn.close()
                return jsonify({
                    "error": f"Trava de segurança de 24 horas ativa: cada pessoa pode registrar apenas 1 avistamento a cada 24h neste animal (tente novamente em ~{faltam_h}h). Isso evita manipulação de trilha e risco de emboscada.",
                    "cooldown_24h": True,
                    "horas_restantes": faltam_h,
                }), 429

        from datetime import timedelta as _td
        limite_24h = (datetime.now() - _td(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        qtd_dia = cur.execute(
            """
            SELECT COUNT(*) FROM alertas
            WHERE autor_token = ? AND tipo = 'pet_avistado' AND ativo = 1
              AND COALESCE(fonte_tipo, '') != 'demo_testador'
              AND created_at >= ?
            """,
            (autor_token, limite_24h),
        ).fetchone()[0]
        if int(qtd_dia or 0) >= 8:
            conn.close()
            return jsonify({
                "error": "Limite diário de segurança atingido para marcações de avistamento (8 em 24h).",
                "cooldown_24h": True,
            }), 429

    # 4. Checagem de Sanidade de Distância (Regra Rigo 4 km: até 4 km move trilha na hora; > 4 km aguarda tutor; > 25 km exige foto)
    dist_do_pet_m = haversine_m(lat, lng, pet_pai["lat"], pet_pai["lng"]) if (pet_pai["lat"] is not None and pet_pai["lng"] is not None) else 0.0
    dist_do_pet_km = dist_do_pet_m / 1000.0
    pendente_rastro = 1 if (not eh_demo_pai and dist_do_pet_km > 4.0) else 0

    if not eh_demo_pai and dist_do_pet_km > 25.0 and not foto_avistamento:
        conn.close()
        return jsonify({
            "error": f"Este ponto fica a {dist_do_pet_km:.1f} km do local de desaparecimento. Para distâncias superiores a 25 km, é obrigatório anexar uma foto do animal para evitar alarmes falsos ao tutor."
        }), 400

    if pendente_rastro:
        obs = f"{obs} [Ponto a {dist_do_pet_km:.1f} km do local inicial — aguarda confirmação do tutor]"[:400]
    elif dist_do_pet_km >= 8.0:
        obs = f"{obs} [Aviso: Ponto a {dist_do_pet_km:.1f} km do local original]"[:400]

    # Regra C: Apenas 'Pet Resgatado' (subtipo == 'resgatado') coleta e compartilha WhatsApp privado; 'Apenas Avistei' NUNCA.
    permitir_contato = bool(data.get("permitir_contato_tutor")) if eh_resgate else False
    contato_av = normalizar_telefone(data.get("contato_avistador") or "") if permitir_contato else ""
    avistador_nome = (data.get("avistador_nome") or "").strip()[:60] if permitir_contato else ""
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    prec_av_ins = "aproximada_200m" if eh_resgate else "exata"
    cid_av_pai = pet_pai["cidade"] or "Cascavel"
    fonte_tipo_av = "demo_testador" if eh_demo_pai else "comunidade_pet"
    fonte_nome_av = "Experiência de Teste" if eh_demo_pai else "Comunidade"
    cur.execute("""
        INSERT INTO alertas (
            tipo, pilar, cidade, cidade_norm, titulo, descricao, rua, bairro, lat, lng,
            peso, foto_url, foto_hash_dhash, foto_meta_json, foto_risco_nivel, autor_token, fonte_tipo, fonte_nome,
            especie, porte, status_pet, pet_pai_id, contato_avistador, avistador_nome, subtipo_evento, precisao_local, created_at
        )
        VALUES ('pet_avistado', 'pet', ?, ?, ?, ?, ?, ?, ?, ?, 2, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'avistado', ?, ?, ?, ?, ?, ?)
    """, (
        cid_av_pai,
        normalizar_cidade_busca(cid_av_pai),
        f"{'Resgatado' if eh_resgate else 'Avistado'}: {pet_pai['titulo']}",
        obs,
        bairro,
        bairro,
        float(lat),
        float(lng),
        foto_avistamento,
        av_dhash,
        foto_meta_json_ins,
        risco_nivel,
        autor_token,
        fonte_tipo_av,
        fonte_nome_av,
        pet_pai["especie"] or "",
        pet_pai["porte"] or "",
        pet_id,
        contato_av,
        avistador_nome,
        subtipo,
        prec_av_ins,
        agora,
    ))
    avistamento_id = cur.lastrowid
    # REJUVENESCIMENTO POR AVISTAMENTO (DIRETRIZ CIENTÍFICA RIGO):
    # Até 4 km move o epicentro e entra direto no Rastro; acima de 4 km aguarda validação do tutor em Minhas Notificações.
    if pendente_rastro:
        cur.execute(
            "UPDATE alertas SET pendente_validacao_rastro = 1 WHERE id = ?",
            (avistamento_id,),
        )
    else:
        cur.execute("""
            UPDATE alertas 
            SET confirmacoes = confirmacoes + 1, 
                peso = peso + 1,
                ultimo_avistamento_at = ?,
                ultimo_avistamento_lat = ?,
                ultimo_avistamento_lng = ?,
                ultimo_avistamento_bairro = ?
            WHERE id = ?
        """, (agora, float(lat), float(lng), bairro, pet_id))

    # Busca token Firebase do tutor para disparar Push na tela bloqueada
    tutor_fcm = ""
    if pet_pai["autor_token"]:
        u_row = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (pet_pai["autor_token"],)).fetchone()
        if u_row and u_row["fcm_token"]:
            tutor_fcm = u_row["fcm_token"]

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    push_enviado = False
    if tutor_fcm:
        if pendente_rastro and not eh_resgate:
            push_titulo = f"Avistamento distante ({dist_do_pet_km:.1f} km): {pet_pai['titulo']}"
            push_corpo = (
                f"Alguém sinalizou um avistamento em {bairro} ({dist_do_pet_km:.1f} km do ponto inicial). "
                "Confirme em Minhas Notificações se deseja mover o Mapa do Rastro."
            )
        else:
            push_titulo = f"POSSÍVEL RESGATE: {pet_pai['titulo']}" if eh_resgate else f"Avistamento: {pet_pai['titulo']}"
            push_corpo = (
                f"Alguém segurou um animal parecido em {bairro} e enviou foto para você confirmar."
                if eh_resgate else f"Alguém marcou Visto Aqui agora em {bairro}. Toque para ver a trilha no mapa."
            )
        push_enviado = enviar_push_firebase(
            tutor_fcm,
            push_titulo,
            push_corpo,
            {"pet_id": pet_id, "avistamento_id": avistamento_id, "subtipo": subtipo, "lat": lat, "lng": lng},
        )

    return jsonify({
        "status": "ok",
        "avistamento_id": avistamento_id,
        "pet_pai_id": pet_id,
        "subtipo_evento": subtipo,
        "pendente_validacao_rastro": bool(pendente_rastro),
        "dist_origem_km": round(dist_do_pet_km, 2),
        "foto_risco_nivel": risco_nivel,
        "foto_meta": foto_meta_eval,
        "push_enviado": push_enviado,
    }), 201


@app.route("/api/avistamentos/<int:av_id>/auditar-ia", methods=["POST"])
def auditar_foto_avistamento_ia_sob_demanda(av_id):
    """
    Camada extra de auditoria visual sob demanda (estrutura preparada para futuro uso com GEMINI_API_KEY):
    roda somente quando foto de resgate/avistamento estiver marcada como risco (atencao/alto) ou force=True.
    """
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:120]
    forcar = bool(data.get("force"))

    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("""
        SELECT av.id, av.pet_pai_id, av.foto_url, av.foto_risco_nivel, av.foto_meta_json,
               pai.autor_token AS tutor_token, pai.foto_url AS pai_foto_url
        FROM alertas av
        JOIN alertas pai ON pai.id = av.pet_pai_id
        WHERE av.id = ? AND av.ativo = 1
    """, (av_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404

    if row["tutor_token"] and not _autorizado_gestao_tutor_pet(cur, {"autor_token": row["tutor_token"]}, autor_token):
        conn.close()
        return jsonify({"error": "Sem permissão para auditar este aviso."}), 403

    risco_atual = (row["foto_risco_nivel"] or "normal").strip().lower()
    try:
        meta_obj = json.loads(row["foto_meta_json"] or "{}") if row["foto_meta_json"] else {}
    except Exception:
        meta_obj = {}

    if risco_atual == "normal" and not forcar:
        conn.close()
        return jsonify({
            "ok": True,
            "executada": False,
            "risco_nivel": "normal",
            "motivo": "foto_sem_marcacao_de_risco",
            "alerta_preventivo": "",
        })

    if isinstance(meta_obj.get("gemini_auditoria"), dict):
        conn.close()
        ga = meta_obj["gemini_auditoria"]
        return jsonify({
            "ok": True,
            "executada": True,
            "cache": True,
            "risco_nivel": risco_atual,
            "gemini_auditoria": ga,
            "alerta_preventivo": ga.get("alerta_tutor") or "",
        })

    img_bytes = _ler_bytes_foto_local_ou_b64(row["foto_url"] or "")
    pai_bytes = _ler_bytes_foto_local_ou_b64(row["pai_foto_url"] or "")
    res_gem = _auditar_foto_risco_gemini(img_bytes, pai_bytes)
    if not res_gem:
        conn.close()
        return jsonify({
            "ok": True,
            "executada": False,
            "auditoria_ativa": False,
            "risco_nivel": risco_atual,
            "motivos_risco": meta_obj.get("motivos_risco") or [],
            "alerta_preventivo": (
                "Foto marcada como atenção/risco pelos metadados. Confira o animal somente em Ponto Seguro Parceiro "
                "(clínica, pet shop, ONG ou local público diurno) e jamais vá a endereço isolado."
            ),
        })

    meta_obj["gemini_auditoria"] = res_gem
    novo_risco = risco_atual
    if res_gem.get("suspeita_ia") or res_gem.get("foto_de_tela") or res_gem.get("risco_nivel") == "alto":
        novo_risco = "alto"
    cur.execute(
        "UPDATE alertas SET foto_meta_json = ?, foto_risco_nivel = ? WHERE id = ?",
        (json.dumps(meta_obj, ensure_ascii=False), novo_risco, av_id),
    )
    conn.commit()
    conn.close()
    return jsonify({
        "ok": True,
        "executada": True,
        "auditoria_ativa": True,
        "risco_nivel": novo_risco,
        "gemini_auditoria": res_gem,
        "alerta_preventivo": res_gem.get("alerta_tutor") or "",
    })


@app.route("/api/pets/<int:pet_id>/reivindicar-tutor", methods=["POST"])
def reivindicar_tutor_pet_resgatado(pet_id):
    """
    FLUXO UNIFICADO 'É O MEU ANIMAL' (DIRETRIZ RIGO):
    Permite que o tutor verdadeiro de um animal RESGATADO envie prova de posse,
    foto antiga opcional e vínculo com seu card PERDIDO diretamente para 'Minhas Notificações'
    de quem resgatou — usando a MESMA blindagem antifraude e privacidade de Perdidos.
    """
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()
    obs = (data.get("observacao") or data.get("descricao") or "").strip()[:1500]
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    pet_perdido_id = data.get("pet_perdido_id")
    pet_perdido_titulo = (data.get("pet_perdido_titulo") or "").strip()[:120]
    permitir_contato = bool(data.get("permitir_contato_tutor"))
    contato_tutor = normalizar_telefone(data.get("contato_tutor") or "") if permitir_contato else ""
    tutor_nome = (data.get("tutor_nome") or "").strip()[:60]

    if not obs:
        return jsonify({"error": "Descreva um detalhe que comprove que o animal é seu."}), 400

    conn = get_db()
    cur = conn.cursor()
    pet_pai = cur.execute("SELECT * FROM alertas WHERE id = ? AND pilar = 'pet' AND ativo = 1", (pet_id,)).fetchone()
    if not pet_pai:
        conn.close()
        return jsonify({"error": "Registro de animal resgatado não encontrado."}), 404
    if str(pet_pai["resgate_origem"] or "rua").strip().lower() == "maus_tratos":
        conn.close()
        return jsonify({"error": "Animal oriundo de resgate de maus-tratos / apreensão oficial. Devolução ao antigo tutor bloqueada por segurança."}), 403

    if autor_token:
        bloq_global = cur.execute("SELECT 1 FROM usuarios_bloqueados WHERE token = ?", (autor_token,)).fetchone()
        if bloq_global:
            conn.close()
            return jsonify({"error": "Sua conta está temporariamente suspensa para envios por violação das diretrizes de segurança."}), 403
        if pet_pai["autor_token"]:
            bloq_tutor = cur.execute(
                "SELECT 1 FROM informantes_bloqueados_tutor WHERE tutor_token = ? AND informante_token = ?",
                (pet_pai["autor_token"], autor_token),
            ).fetchone()
            if bloq_tutor:
                conn.close()
                return jsonify({"error": "Você não pode enviar mensagens para este responsável."}), 403

    desc_final = obs
    if pet_perdido_id:
        desc_final = f"[Vinculado ao alerta Perdido #{pet_perdido_id}{f' — {pet_perdido_titulo}' if pet_perdido_titulo else ''}] {obs}"[:1500]

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cid_reiv_pai = pet_pai["cidade"] or "Cascavel"
    cur.execute("""
        INSERT INTO alertas (
            tipo, pilar, cidade, cidade_norm, titulo, descricao, rua, bairro, lat, lng,
            peso, foto_url, autor_token, fonte_tipo, fonte_nome,
            especie, porte, status_pet, pet_pai_id, contato_avistador, avistador_nome,
            subtipo_evento, sigiloso, created_at
        )
        VALUES ('pet_reivindicacao_tutor', 'pet', ?, ?, ?, ?, ?, ?, ?, ?, 3, ?, ?, 'comunidade_pet', 'Tutor', ?, ?, 'reivindicacao', ?, ?, ?, 'reivindicacao_tutor', 1, ?)
    """, (
        cid_reiv_pai,
        normalizar_cidade_busca(cid_reiv_pai),
        f"Possível Tutor: {pet_pai['titulo']}",
        desc_final,
        pet_pai["rua"] or "",
        pet_pai["bairro"] or "",
        float(pet_pai["lat"] or 0),
        float(pet_pai["lng"] or 0),
        foto_url,
        autor_token,
        pet_pai["especie"] or "",
        pet_pai["porte"] or "",
        pet_id,
        contato_tutor,
        tutor_nome,
        agora,
    ))
    reiv_id = cur.lastrowid

    resgatador_fcm = ""
    if pet_pai["autor_token"]:
        u_row = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (pet_pai["autor_token"],)).fetchone()
        if u_row and u_row["fcm_token"]:
            resgatador_fcm = u_row["fcm_token"]

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    push_enviado = False
    if resgatador_fcm:
        push_enviado = enviar_push_firebase(
            resgatador_fcm,
            f"POSSÍVEL TUTOR ENCONTRADO: {pet_pai['titulo']}",
            "Alguém reconheceu o animal que você resgatou como sendo dele. Abra Minhas Notificações para conferir com segurança.",
            {"pet_id": pet_id, "avistamento_id": reiv_id, "subtipo": "reivindicacao_tutor"},
        )

    return jsonify({
        "status": "ok",
        "reivindicacao_id": reiv_id,
        "pet_pai_id": pet_id,
        "subtipo_evento": "reivindicacao_tutor",
        "push_enviado": push_enviado,
        "tem_usuario_notificavel": bool(pet_pai["autor_token"]),
    }), 201


@app.route("/api/alertas/<int:alerta_id>/confirmar", methods=["POST"])
def confirmar_alerta(alerta_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE alertas SET confirmacoes = confirmacoes + 1, peso = peso + 1 WHERE id = ?", (alerta_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@app.route("/api/alertas/<int:pet_id>/apoiar", methods=["POST"])
@app.route("/api/pets/<int:pet_id>/apoio", methods=["POST", "GET"])
def apoiar_pet(pet_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, total_apoios FROM alertas WHERE id = ?", (pet_id,))
    alerta = cur.fetchone()
    if not alerta:
        conn.close()
        return jsonify({"error": "Pet não encontrado."}), 404

    if request.method == "GET":
        autor_token = (request.args.get("autor_token") or request.headers.get("X-User-Token") or "").strip()
        apoiando = False
        tipo_busca = "normal"
        if autor_token:
            cur.execute("SELECT tipo_busca FROM apoios_pets WHERE pet_id = ? AND autor_token = ?", (pet_id, autor_token))
            row_ap = cur.fetchone()
            if row_ap:
                apoiando = True
                tipo_busca = row_ap["tipo_busca"] or "normal"
        cur.execute("SELECT COUNT(*) as total FROM apoios_pets WHERE pet_id = ?", (pet_id,))
        rc = cur.fetchone()
        tot = rc["total"] if rc else 0
        conn.close()
        return jsonify({"status": "ok", "pet_id": pet_id, "total_apoios": tot, "apoiando": apoiando, "tipo_busca": tipo_busca})

    data = request.json or {}
    autor_token = (data.get("autor_token") or request.headers.get("X-User-Token") or "").strip()
    tipo_busca = (data.get("tipo_busca") or "normal").strip()
    desapoiar = bool(data.get("desapoiar") or data.get("apoiando") is False or data.get("remover"))

    if desapoiar:
        if autor_token:
            cur.execute("DELETE FROM apoios_pets WHERE pet_id = ? AND autor_token = ?", (pet_id, autor_token))
        apoiando = False
    else:
        if autor_token:
            cur.execute("""
                INSERT INTO apoios_pets (pet_id, autor_token, tipo_busca)
                VALUES (?, ?, ?)
                ON CONFLICT(pet_id, autor_token) DO UPDATE SET tipo_busca = excluded.tipo_busca
            """, (pet_id, autor_token, tipo_busca))
        else:
            token_temp = f"anon_{uuid.uuid4().hex[:10]}"
            cur.execute("INSERT INTO apoios_pets (pet_id, autor_token, tipo_busca) VALUES (?, ?, ?)", (pet_id, token_temp, tipo_busca))
        apoiando = True

    cur.execute("SELECT COUNT(*) as total FROM apoios_pets WHERE pet_id = ?", (pet_id,))
    rc = cur.fetchone()
    tot = rc["total"] if rc else 0
    cur.execute("UPDATE alertas SET total_apoios = ? WHERE id = ?", (tot, pet_id))
    conn.commit()
    conn.close()

    return jsonify({
        "status": "ok",
        "pet_id": pet_id,
        "total_apoios": tot,
        "apoiando": apoiando,
        "tipo_busca": tipo_busca
    })


@app.route("/api/alertas/<int:alerta_id>/renovar", methods=["POST"])
def renovar_alerta(alerta_id):
    data = request.json or {}
    token = data.get("autor_token") or request.args.get("autor_token", "")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, pilar, autor_token FROM alertas WHERE id = ?", (alerta_id,))
    alerta = cur.fetchone()
    if not alerta:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404

    db_autor_token = alerta["autor_token"]
    if db_autor_token and token != db_autor_token and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Apenas o autor deste registro pode renová-lo."}), 403

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("UPDATE alertas SET created_at = ?, ativo = 1 WHERE id = ?", (agora, alerta_id))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "renovado": alerta_id, "novo_created_at": agora})


def _autor_pode_encerrar_alerta(cur, alerta, token):
    """Informa se o token pode encerrar o registro: autor, admin ou admin da ONG vinculada ao autor."""
    db_autor_token = alerta["autor_token"]
    if not db_autor_token or token == db_autor_token or token == ADMIN_TOKEN:
        return True
    if token:
        row_u = cur.execute("SELECT ong_id FROM usuarios WHERE autor_token = ?", (db_autor_token,)).fetchone()
        if row_u and row_u["ong_id"]:
            row_o = cur.execute("SELECT admin_token FROM ongs WHERE id = ?", (row_u["ong_id"],)).fetchone()
            if row_o and row_o["admin_token"] == token:
                return True
    return False


@app.route("/api/alertas/<int:alerta_id>/baixa-adocao", methods=["POST"])
def baixa_adocao_ninhada(alerta_id):
    """
    Botao "-1 adotado" de ninhadas: reduz quantidade_adocao em 1.
    Ao chegar a zero, encerra o registro como Adotado (Final Feliz) reutilizando desativar_alerta.
    """
    data = request.json or {}
    token = data.get("autor_token") or request.args.get("autor_token", "")
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute(
        "SELECT id, autor_token, tipo, status_pet, quantidade_adocao, ninhada_itens_json FROM alertas WHERE id = ?", (alerta_id,)
    ).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404
    if not _autor_pode_encerrar_alerta(cur, row, token):
        conn.close()
        return jsonify({"error": "Apenas o autor ou a ONG vinculada pode atualizar este registro."}), 403
    if row["tipo"] != "pet_adocao" or row["status_pet"] == "adotado":
        conn.close()
        return jsonify({"error": "Este registro não está disponível para adoção."}), 400
    itens_n = _parse_ninhada_itens(row["ninhada_itens_json"])
    if itens_n:
        for it in itens_n:
            if not it["adotado"]:
                it["adotado"] = True
                break
        restantes = max(0, sum(1 for it in itens_n if not it["adotado"]))
        agora_ninh = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "UPDATE alertas SET quantidade_adocao = ?, ninhada_itens_json = ?, ultima_atividade_at = ? WHERE id = ?",
            (restantes, json.dumps(itens_n, ensure_ascii=False), agora_ninh, alerta_id),
        )
    else:
        restantes = max(0, int(row["quantidade_adocao"] or 1) - 1)
        agora_ninh = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("UPDATE alertas SET quantidade_adocao = ?, ultima_atividade_at = ? WHERE id = ?", (restantes, agora_ninh, alerta_id))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    if restantes > 0:
        return jsonify({"status": "ok", "restantes": restantes, "finalizado": False})
    resp = desativar_alerta(alerta_id)
    if isinstance(resp, tuple) and resp[1] != 200:
        return resp
    return jsonify({"status": "ok", "restantes": 0, "finalizado": True})


@app.route("/api/alertas/<int:alerta_id>/ninhada-toggle", methods=["POST"])
def toggle_item_ninhada_adocao(alerta_id):
    """Marca/desmarca um animal específico (01, 02, ...) da ninhada como adotado/disponível e recalcula os restantes."""
    data = request.json or {}
    token = (data.get("autor_token") or request.args.get("autor_token", "")).strip()
    try:
        num_alvo = int(data.get("num") or 0)
    except (TypeError, ValueError):
        num_alvo = 0
    if num_alvo <= 0:
        return jsonify({"error": "Número do animal inválido."}), 400

    conn = get_db()
    cur = conn.cursor()
    row = cur.execute(
        "SELECT id, autor_token, tipo, status_pet, quantidade_adocao, ninhada_itens_json FROM alertas WHERE id = ?",
        (alerta_id,),
    ).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404
    if not _autor_pode_encerrar_alerta(cur, row, token):
        conn.close()
        return jsonify({"error": "Apenas o autor ou a ONG vinculada pode atualizar este registro."}), 403
    if row["tipo"] != "pet_adocao" or row["status_pet"] == "adotado":
        conn.close()
        return jsonify({"error": "Este registro não está mais ativo para adoção."}), 400

    itens_n = _parse_ninhada_itens(row["ninhada_itens_json"])
    if not itens_n:
        conn.close()
        return jsonify({"error": "Ninhada sem lista numerada cadastrada."}), 400

    encontrou = False
    for it in itens_n:
        if it["num"] == num_alvo:
            if "adotado" in data:
                it["adotado"] = bool(data.get("adotado"))
            else:
                it["adotado"] = not bool(it["adotado"])
            encontrou = True
            break
    if not encontrou:
        conn.close()
        return jsonify({"error": "Animal não encontrado nessa ninhada."}), 404

    restantes = max(0, sum(1 for it in itens_n if not it["adotado"]))
    agora_ninh_t = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute(
        "UPDATE alertas SET quantidade_adocao = ?, ninhada_itens_json = ?, ultima_atividade_at = ? WHERE id = ?",
        (restantes, json.dumps(itens_n, ensure_ascii=False), agora_ninh_t, alerta_id),
    )
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    if restantes == 0:
        resp = desativar_alerta(alerta_id)
        if isinstance(resp, tuple) and resp[1] != 200:
            return resp
        return jsonify({"status": "ok", "ninhada_itens": itens_n, "restantes": 0, "finalizado": True})
    return jsonify({"status": "ok", "ninhada_itens": itens_n, "restantes": restantes, "finalizado": False})


@app.route("/api/alertas/<int:alerta_id>/encontrado", methods=["POST"])
@app.route("/api/alertas/<int:alerta_id>/confirmar-reencontro", methods=["POST"])
@app.route("/api/alertas/<int:alerta_id>/reencontrado", methods=["POST"])
@app.route("/api/alertas/<int:alerta_id>/adotado", methods=["POST"])
@app.route("/api/alertas/<int:alerta_id>/desativar", methods=["POST"])
@app.route("/api/alertas/<int:alerta_id>", methods=["DELETE"])
def desativar_alerta(alerta_id):
    """
    Regra Suprema do Rigo + LGPD:
    - Somente o autor (autor_token) ou admin pode encerrar um registro de Pet.
    - Ao encerrar como reencontrado ou adotado, salva data_reencontro.
    - Limpa automaticamente o telefone/WhatsApp (contato = '') por LGPD.
    """
    data = request.json or {}
    token = data.get("autor_token") or request.args.get("autor_token", "")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, pilar, autor_token FROM alertas WHERE id = ?", (alerta_id,))
    alerta = cur.fetchone()
    if not alerta:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404

    if not _autor_pode_encerrar_alerta(cur, alerta, token):
        conn.close()
        return jsonify({
            "error": "Acesso negado. Apenas o autor ou a ONG vinculada tem permissão para encerrar este registro."
        }), 403

    eh_encontrado = request.path.endswith("/encontrado") or request.path.endswith("/reencontrado") or request.path.endswith("/confirmar-reencontro") or request.path.endswith("/adotado") or request.path.endswith("/baixa-adocao")
    eh_exclusao_definitiva = (request.method == "DELETE") or bool(data.get("permanente"))
    origem = data.get("origem_reencontro") or "app_alerta_pet"
    feedback = (data.get("feedback_reencontro") or "").strip()
    foto_reenc = (data.get("foto_reencontro") or data.get("foto_atual") or "").strip()[:350000]
    agora_iso = datetime.now().isoformat()

    if eh_encontrado:
        # Detecta se era pet para adoção ou perdido
        cur.execute("SELECT tipo, status_pet, foto_url, COALESCE(carrossel_fotos_json, '') AS carrossel_fotos_json FROM alertas WHERE id = ?", (alerta_id,))
        alerta_row = cur.fetchone()
        novo_status = 'adotado' if (alerta_row and (alerta_row['tipo'] == 'pet_adocao' or alerta_row['status_pet'] == 'adocao')) else 'reencontrado'
        tem_foto_reenc = bool(foto_reenc and (foto_reenc.startswith("/static/") or foto_reenc.startswith("http") or foto_reenc.startswith("data:image/")))

        if tem_foto_reenc:
            fotos_ant_al = _parse_carrossel_fotos(alerta_row["carrossel_fotos_json"], alerta_row["foto_url"], max_itens=4) if alerta_row else []
            f_re_capa, _, f_re_json = _normalizar_fotos_pet_payload({"foto_url": foto_reenc}, fotos_existentes=fotos_ant_al, limite=4)
            cur.execute("""
                UPDATE alertas 
                SET ativo = 1,
                    status_pet = ?, 
                    origem_reencontro = ?, 
                    feedback_reencontro = CASE WHEN ? != '' THEN ? ELSE feedback_reencontro END, 
                    data_reencontro = CASE WHEN status_pet IN ('reencontrado', 'adotado') AND COALESCE(data_reencontro, '') != '' THEN data_reencontro ELSE ? END, 
                    contato = '', 
                    contato_avistador = '',
                    foto_url = CASE WHEN id = ? THEN ? ELSE foto_url END,
                    carrossel_fotos_json = CASE WHEN id = ? THEN ? ELSE carrossel_fotos_json END
                WHERE id = ? OR pet_pai_id = ?
            """, (novo_status, origem, feedback, feedback, agora_iso, alerta_id, f_re_capa, alerta_id, f_re_json, alerta_id, alerta_id))
        else:
            cur.execute("""
                UPDATE alertas 
                SET ativo = 1,
                    status_pet = ?, 
                    origem_reencontro = ?, 
                    feedback_reencontro = CASE WHEN ? != '' THEN ? ELSE feedback_reencontro END, 
                    data_reencontro = CASE WHEN status_pet IN ('reencontrado', 'adotado') AND COALESCE(data_reencontro, '') != '' THEN data_reencontro ELSE ? END, 
                    contato = '', 
                    contato_avistador = '' 
                WHERE id = ? OR pet_pai_id = ?
            """, (novo_status, origem, feedback, feedback, agora_iso, alerta_id, alerta_id))
        comentario_fixado_txt = (data.get("comentario_fixado") or "").strip()[:400]
        if comentario_fixado_txt:
            _registrar_comentario_fixado_tutor(cur, alerta_id, token, comentario_fixado_txt)
    elif eh_exclusao_definitiva:
        # Exclusão definitiva do app, mapa, trilha e mesa operacional (Diretriz Rigo)
        try:
            cur.execute("DELETE FROM avistamentos_trilha WHERE pet_id = ?", (alerta_id,))
        except Exception:
            pass
        cur.execute("DELETE FROM alertas WHERE id = ? OR pet_pai_id = ?", (alerta_id, alerta_id))
    else:
        cur.execute("""
            UPDATE alertas 
            SET ativo = 0, 
                contato = '', 
                contato_avistador = '' 
            WHERE id = ? OR pet_pai_id = ?
        """, (alerta_id, alerta_id))

    try:
        if eh_encontrado and foto_reenc and (foto_reenc.startswith("/static/") or foto_reenc.startswith("http") or foto_reenc.startswith("data:image/")):
            mp_rows = cur.execute("SELECT id, foto_url, COALESCE(fotos_extras_json, '[]') AS fotos_extras_json FROM meus_pets WHERE alerta_ativo_id = ?", (alerta_id,)).fetchall()
            for mp_r in mp_rows:
                mp_capa, mp_extras_j, _ = _normalizar_fotos_pet_payload({"foto_url": foto_reenc}, fotos_existentes=_parse_carrossel_fotos(mp_r["fotos_extras_json"], mp_r["foto_url"], max_itens=4), limite=4)
                cur.execute("""
                    UPDATE meus_pets
                    SET status_ciclo = CASE WHEN status_ciclo IN ('perdido', 'adocao') THEN 'seguro' ELSE status_ciclo END,
                        alerta_ativo_id = NULL,
                        foto_url = ?,
                        fotos_extras_json = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (mp_capa, mp_extras_j, mp_r["id"]))
        else:
            cur.execute("""
                UPDATE meus_pets
                SET status_ciclo = CASE WHEN status_ciclo IN ('perdido', 'adocao') THEN 'seguro' ELSE status_ciclo END,
                    alerta_ativo_id = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE alerta_ativo_id = ?
            """, (alerta_id,))
    except Exception:
        pass

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "desativado": alerta_id, "excluido": eh_exclusao_definitiva, "encontrado": eh_encontrado, "origem": origem})


@app.route("/api/alertas/<int:alerta_id>/editar", methods=["POST", "PUT"])
def editar_alerta_usuario(alerta_id):
    """Permite ao autor editar informações completas do pet (título, espécie, raça, porte, sexo, bairro, rua, descrição, foto, contato)."""
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, autor_token, tipo, status_pet, foto_url, COALESCE(carrossel_fotos_json, '') AS carrossel_fotos_json, COALESCE(ficha_pet_json, '') AS ficha_pet_json FROM alertas WHERE id = ?", (alerta_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Registro não encontrado."}), 404
    if row["autor_token"] and token != row["autor_token"] and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Apenas o autor pode editar este registro."}), 403
    eh_doacao_edit = (row["tipo"] == "doacao_equipamento") or (row["status_pet"] in ("doacao", "doado"))
    updates = []
    params = []
    if "titulo" in data and (data.get("titulo") or "").strip():
        updates.append("titulo = ?")
        params.append((data.get("titulo") or "").strip()[:120])
    if eh_doacao_edit:
        updates.append("especie = 'equipamento'")
        updates.append("raca = ''")
        updates.append("porte = ''")
        updates.append("sexo = ''")
        updates.append("cor = ''")
        updates.append("faixa_etaria = ''")
    else:
        if "especie" in data and (data.get("especie") or "").strip():
            updates.append("especie = ?")
            params.append(normalizar_especie_pet(data.get("especie"), data.get("titulo", ""), data.get("descricao", "")))
        if "raca" in data:
            updates.append("raca = ?")
            params.append((data.get("raca") or "").strip()[:60])
        if "cor" in data:
            updates.append("cor = ?")
            params.append((data.get("cor") or "").strip()[:60])
        if "faixa_etaria" in data and (data.get("faixa_etaria") or "").strip():
            updates.append("faixa_etaria = ?")
            params.append((data.get("faixa_etaria") or "").strip()[:30])
    if "ficha_pet" in data:
        ficha_ed = _sanitizar_ficha_pet(data.get("ficha_pet"))
        ficha_ant = _sanitizar_ficha_pet(row["ficha_pet_json"])
        for pk_serv in ("origem_resgate_tutor", "dias_busca_tutor", "data_transicao_adocao"):
            if ficha_ant.get(pk_serv):
                ficha_ed[pk_serv] = ficha_ant[pk_serv]
        updates.append("ficha_pet_json = ?")
        params.append(json.dumps(ficha_ed, ensure_ascii=False) if ficha_ed else "")
        if "castrado" not in data and ficha_ed.get("castrado_status"):
            updates.append("castrado = ?")
            params.append(1 if ficha_ed.get("castrado_status") == "sim" else 0)
        if "vacinado" not in data and ficha_ed.get("vacinado_status"):
            updates.append("vacinado = ?")
            params.append(1 if ficha_ed.get("vacinado_status") in ("em_dia", "parcial") else 0)
    if "porte" in data and (data.get("porte") or "").strip():
        updates.append("porte = ?")
        params.append((data.get("porte") or "").strip()[:40])
    if "sexo" in data and (data.get("sexo") or "").strip():
        updates.append("sexo = ?")
        params.append((data.get("sexo") or "").strip()[:20])
    if "bairro" in data and (data.get("bairro") or "").strip():
        updates.append("bairro = ?")
        params.append((data.get("bairro") or "").strip()[:80])
    if "rua" in data:
        updates.append("rua = ?")
        params.append((data.get("rua") or "").strip()[:120])
    if "descricao" in data:
        updates.append("descricao = ?")
        params.append((data.get("descricao") or "").strip()[:800])
    sync_mp_fotos = None
    if "fotos" in data and isinstance(data.get("fotos"), list):
        lim_ed = 10 if row["tipo"] == "carrossel_passeio" else 4
        f_capa_ed, f_list_ed, f_json_ed = _normalizar_fotos_pet_payload(data, limite=lim_ed)
        updates.append("foto_url = ?")
        params.append(f_capa_ed)
        updates.append("carrossel_fotos_json = ?")
        params.append(f_json_ed)
        sync_mp_fotos = (f_capa_ed, f_json_ed)
    elif "foto_url" in data and (data.get("foto_url") or "").strip():
        fotos_ant_ed = _parse_carrossel_fotos(row["carrossel_fotos_json"], row["foto_url"], max_itens=(10 if row["tipo"] == "carrossel_passeio" else 4))
        f_capa_ed, f_list_ed, f_json_ed = _normalizar_fotos_pet_payload(data, fotos_existentes=fotos_ant_ed, limite=(10 if row["tipo"] == "carrossel_passeio" else 4))
        updates.append("foto_url = ?")
        params.append(f_capa_ed)
        updates.append("carrossel_fotos_json = ?")
        params.append(f_json_ed)
        sync_mp_fotos = (f_capa_ed, f_json_ed)
    if "contato" in data:
        updates.append("contato = ?")
        params.append(normalizar_telefone(data.get("contato") or ""))
    if "castrado" in data:
        updates.append("castrado = ?")
        params.append(1 if data.get("castrado") else 0)
    if "vacinado" in data:
        updates.append("vacinado = ?")
        params.append(1 if data.get("vacinado") else 0)
    if "ninhada_itens" in data and isinstance(data.get("ninhada_itens"), list):
        itens_ed = _normalizar_ninhada_itens(data.get("ninhada_itens"))
        updates.append("ninhada_itens_json = ?")
        params.append(json.dumps(itens_ed, ensure_ascii=False))
        if itens_ed:
            restantes_ed = max(0, sum(1 for it in itens_ed if not it["adotado"]))
            updates.append("quantidade_adocao = ?")
            params.append(restantes_ed)
    elif "quantidade_adocao" in data:
        try:
            updates.append("quantidade_adocao = ?")
            params.append(max(0, min(50, int(data.get("quantidade_adocao")))))
        except (TypeError, ValueError):
            updates.pop()
    if updates:
        params.append(alerta_id)
        cur.execute(f"UPDATE alertas SET {', '.join(updates)} WHERE id = ?", params)
        if sync_mp_fotos is not None:
            try:
                cur.execute(
                    "UPDATE meus_pets SET foto_url = ?, fotos_json = ? WHERE alerta_ativo_id = ?",
                    (sync_mp_fotos[0], sync_mp_fotos[1], alerta_id),
                )
            except Exception:
                pass
        conn.commit()
        invalidar_cache_alertas()
    conn.close()
    return jsonify({"status": "ok", "id": alerta_id})


# ==================== REDE DE PROTEÇÃO ANIMAL: ONGs, CÓDIGOS E PROTETORES ====================
EMAIL_SUPORTE_ONGS = os.environ.get("EMAIL_ONGS_SUPORTE", "ongs@vozdospets.com.br").strip() or "ongs@vozdospets.com.br"
EMAIL_CONTATO_GERAL = os.environ.get("EMAIL_CONTATO_GERAL", "contato@vozdospets.com.br").strip() or "contato@vozdospets.com.br"
ADMIN_EMAIL_ONGS = os.environ.get("ADMIN_EMAIL_ONGS", "").strip() or f"{EMAIL_SUPORTE_ONGS}, rigoberto.bocorni@gmail.com"


def _gerar_codigo_ong(nome):
    import re, secrets
    base = re.sub(r"[^A-Z0-9]", "", (nome or "ONG").upper())[:8] or "ONG"
    suf = secrets.token_hex(2).upper()
    return f"{base}-{suf}"


def _parse_float_coord(val, minimo, maximo):
    try:
        num = float(str(val).replace(",", ".").strip())
    except (TypeError, ValueError):
        return 0.0
    if num == 0.0 or num < minimo or num > maximo:
        return 0.0
    return num


def _geocodificar_endereco_ong(endereco, bairro, cidade, estado):
    """Geocodifica endereço/bairro de ONG garantindo correspondência com a cidade/UF."""
    import urllib.request, urllib.parse, ssl
    cid = (cidade or "Cascavel").strip()
    uf = (estado or "PR").strip().upper()[:2]
    cid_norm = _norm_cidade_rede(cid)
    consultas = []
    if (endereco or "").strip():
        consultas.append(", ".join([p for p in [endereco.strip(), (bairro or "").strip(), cid, uf, "Brasil"] if p]))
        consultas.append(", ".join([p for p in [endereco.strip(), cid, uf, "Brasil"] if p]))
    if (bairro or "").strip():
        consultas.append(", ".join([p for p in [bairro.strip(), cid, uf, "Brasil"] if p]))

    ctx = ssl.create_default_context()
    for q in consultas:
        try:
            url = (
                "https://nominatim.openstreetmap.org/search?format=json&addressdetails=1&countrycodes=br&limit=3&q="
                + urllib.parse.quote(q)
            )
            req = urllib.request.Request(url, headers={"User-Agent": "VozDosPetsBrasil/3.14 (contato@vozdospets.com.br)"})
            with urllib.request.urlopen(req, context=ctx, timeout=4) as resp:
                arr = json.loads(resp.read().decode("utf-8"))
            for item in (arr or []):
                disp = _norm_cidade_rede(item.get("display_name") or "")
                addr = item.get("address") or {}
                cid_item = _norm_cidade_rede(addr.get("city") or addr.get("town") or addr.get("municipality") or addr.get("village") or "")
                if (cid_norm and cid_norm in disp) or (cid_item and cid_item == cid_norm):
                    lat_f = _parse_float_coord(item.get("lat"), -90.0, 90.0)
                    lng_f = _parse_float_coord(item.get("lon"), -180.0, 180.0)
                    if lat_f and lng_f:
                        return lat_f, lng_f
        except Exception as e_geo:
            print(f"[ONG-GEO] Falha ao geocodificar '{q}': {e_geo}")
    return geocodificar_cidade_nominatim(cid, uf)


def _resolver_coords_ong(lat_raw, lng_raw, endereco, bairro, cidade, estado):
    lat_f = _parse_float_coord(lat_raw, -90.0, 90.0)
    lng_f = _parse_float_coord(lng_raw, -180.0, 180.0)
    if lat_f and lng_f:
        return lat_f, lng_f
    return _geocodificar_endereco_ong(endereco, bairro, cidade, estado)


def _enviar_email_smtp(destinatarios, assunto, corpo, reply_to=None):
    """Helper unificado de disparo SMTP com suporte a 587/STARTTLS e 465/SSL."""
    if isinstance(destinatarios, str):
        lista_bruta = [x.strip() for x in destinatarios.split(",")]
    else:
        lista_bruta = [str(x or "").strip() for x in (destinatarios or [])]
    vistos = set()
    lista_dest = []
    for d in lista_bruta:
        if d and "@" in d and d.lower() not in vistos:
            vistos.add(d.lower())
            lista_dest.append(d)
    if not lista_dest:
        return False, "sem_destinatario"

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587") or 587)
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or (f"Voz dos Pets Brasil <{smtp_user}>" if smtp_user else "")
    if not (smtp_host and smtp_user and smtp_pass):
        return False, "sem_smtp_configurado"

    try:
        import smtplib
        from email.mime.text import MIMEText
        msg = MIMEText(corpo, "plain", "utf-8")
        msg["Subject"] = assunto
        msg["From"] = smtp_from
        msg["To"] = ", ".join(lista_dest)
        msg["Reply-To"] = (reply_to or EMAIL_SUPORTE_ONGS).strip()
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as s:
                s.login(smtp_user, smtp_pass)
                s.sendmail(smtp_user, lista_dest, msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as s:
                s.starttls()
                s.login(smtp_user, smtp_pass)
                s.sendmail(smtp_user, lista_dest, msg.as_string())
        return True, "enviado"
    except Exception as e:
        print(f"[ONG-EMAIL] Falha SMTP: {e}")
        return False, str(e)


def _notificar_email_nova_ong(ong_dict, link_aprovar):
    """Envia e-mail de aprovação para a administração se SMTP estiver configurado."""
    corpo = (
        f"Nova solicitação de cadastro de ONG no Voz dos Pets Brasil:\n\n"
        f"ONG: {ong_dict['nome']}\n"
        f"CNPJ: {ong_dict.get('cnpj') or '-'}\n"
        f"Responsável: {ong_dict.get('responsavel_nome') or '-'}\n"
        f"WhatsApp: {ong_dict.get('whatsapp') or '-'}\n"
        f"E-mail: {ong_dict.get('email') or '-'}\n"
        f"Endereço: {ong_dict.get('endereco') or '-'} • {ong_dict.get('bairro') or '-'}\n"
        f"Cidade/UF: {ong_dict.get('cidade')}/{ong_dict.get('estado')}\n"
        f"Código reservado: {ong_dict['codigo_convite']}\n\n"
        f"Para APROVAR esta ONG e liberar o código para os protetores, clique no link:\n"
        f"{link_aprovar}\n"
    )
    ok, motivo = _enviar_email_smtp(ADMIN_EMAIL_ONGS, f"[Voz dos Pets] Aprovar ONG: {ong_dict['nome']}", corpo)
    if not ok and motivo == "sem_smtp_configurado":
        print(f"[ONG-APROVACAO] Nova ONG '{ong_dict['nome']}' pendente. Aprovar em: {link_aprovar}")
    return ok


def _notificar_email_solicitante_ong(ong_dict, link_convite):
    """Envia e-mail de protocolo para o solicitante/Presidente da ONG."""
    email_dest = (ong_dict.get("email") or "").strip()
    if not email_dest:
        return False
    corpo = (
        f"Olá, {ong_dict.get('responsavel_nome') or 'Presidente'}!\n\n"
        f"Sua solicitação de cadastro da instituição '{ong_dict['nome']}' foi recebida com sucesso no Voz dos Pets Brasil.\n\n"
        f"Status Atual: Em Análise na Mesa Operacional\n"
        f"Código Reservado: {ong_dict.get('codigo_convite')}\n\n"
        f"Assim que a diretoria homologar a instituição, você receberá a confirmação oficial por e-mail e em Minhas Notificações no aplicativo.\n"
        f"Dúvidas ou atualização cadastral: {EMAIL_SUPORTE_ONGS} | {EMAIL_CONTATO_GERAL}\n\n"
        f"Equipe Diretiva • Voz dos Pets Brasil"
    )
    ok, motivo = _enviar_email_smtp(email_dest, f"[Voz dos Pets] Solicitação Protocolada: {ong_dict['nome']}", corpo)
    if not ok and motivo == "sem_smtp_configurado":
        print(f"[ONG-EMAIL-SOLICITANTE] Protocolo para {email_dest} (sem SMTP configurado)")
    return ok


def _notificar_email_ong_aprovada(ong_row, codigo_registro="", link_convite=""):
    """Envia e-mail oficial com Registro, Código de Convite e canal de recuperação após homologação."""
    email_ong = (ong_row.get("email") or "").strip()
    uf_r = ((ong_row.get("estado") or "PR").strip().upper()[:2]) or "PR"
    cod_reg = (codigo_registro or ong_row.get("codigo_registro") or f"ONG-{uf_r}-{int(ong_row.get('id') or 0):04d}").strip()
    cod_conv = (ong_row.get("codigo_convite") or "").strip()
    dests = [email_ong] if email_ong else []
    for adm in ADMIN_EMAIL_ONGS.split(","):
        if adm.strip():
            dests.append(adm.strip())
    corpo = (
        f"Parabéns, {ong_row.get('responsavel_nome') or 'Presidente'}!\n\n"
        f"A sua instituição '{ong_row['nome']}' foi OFICIALMENTE HOMOLOGADA no Voz dos Pets Brasil!\n\n"
        f"Registro Oficial permanente: {cod_reg}\n"
        f"Código de Convite da Equipe: {cod_conv}\n"
        + (f"Link direto de afiliação:\n{link_convite}\n\n" if link_convite else "\n")
        + "Como sua equipe usa o código:\n"
        "• No aplicativo, o código também fica sempre visível em Perfil > Minhas Páginas > Painel de Gestão da sua ONG (com opção de renovar código quando precisar).\n"
        "• Envie o Código de Convite da Equipe para seus protetores e voluntários digitarem em Perfil > Minhas Páginas.\n\n"
        "Precisa de ajuda ou recuperar o código/acesso da presidência?\n"
        f"• Canal oficial das ONGs: {EMAIL_SUPORTE_ONGS}\n"
        f"• Contato geral: {EMAIL_CONTATO_GERAL}\n\n"
        "Equipe Diretiva • Voz dos Pets Brasil"
    )
    ok, motivo = _enviar_email_smtp(dests, f"[Voz dos Pets] Homologação Oficial Concluída: {ong_row['nome']}", corpo)
    if not ok and motivo == "sem_smtp_configurado":
        print(f"[ONG-EMAIL-APROVADA] Homologação para {dests}: Reg={cod_reg} Código={cod_conv} (sem SMTP configurado)")
    return ok, motivo


def _homologar_ong_e_notificar(ong_id, base_url=""):
    """Marca ONG como aprovada, vincula presidente, gera notificação no app, push e e-mail."""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("""
        SELECT id, nome, responsavel_nome, whatsapp, email, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, admin_token
        FROM ongs WHERE id = ?
    """, (ong_id,)).fetchone()
    if not row:
        conn.close()
        return None
    rd = dict(row)
    uf_reg = ((rd.get("estado") or "PR").strip().upper()[:2]) or "PR"
    codigo_registro = (rd.get("codigo_registro") or "").strip() or f"ONG-{uf_reg}-{int(rd['id']):04d}"

    lat_ok, lng_ok = _resolver_coords_ong(rd.get("lat"), rd.get("lng"), rd.get("endereco"), rd.get("bairro"), rd.get("cidade"), rd.get("estado"))
    cur.execute("UPDATE ongs SET status = 'aprovada', codigo_registro = ?, lat = ?, lng = ? WHERE id = ?", (codigo_registro, lat_ok, lng_ok, ong_id))
    rd["codigo_registro"] = codigo_registro
    rd["lat"] = lat_ok
    rd["lng"] = lng_ok

    pres_fcm = ""
    if rd.get("admin_token"):
        cur.execute("""
            UPDATE usuarios
            SET verificado = 1, verificado_ong = 1,
                tipo_perfil = CASE WHEN LOWER(COALESCE(tipo_perfil, 'tutor')) IN ('tutor', 'voluntario', 'aquarista') THEN 'protetor' ELSE tipo_perfil END,
                ong_id = ?, ong_nome = ?
            WHERE autor_token = ?
        """, (rd["id"], rd["nome"], rd["admin_token"]))
        carta_msg = (
            f"Parabéns, {rd.get('responsavel_nome') or 'Presidente'}! A instituição {rd['nome']} foi oficialmente homologada no Voz dos Pets Brasil. "
            f"Seu Registro Oficial permanente ({codigo_registro}) identifica a ONG na plataforma. "
            f"Compartilhe o Código de Convite da Equipe abaixo com seus protetores e voluntários.\n\n"
            f"Este código também fica salvo sempre em Perfil > Minhas Páginas. Se precisar recuperar acesso ou falar com a diretoria: {EMAIL_SUPORTE_ONGS}"
        )
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
            VALUES (?, 'ong_homologada', ?, ?, ?, ?, 0)
        """, (
            rd["admin_token"],
            f"ONG Homologada • {rd['nome']}",
            carta_msg,
            rd.get("codigo_convite") or "",
            codigo_registro,
        ))
        u_fcm = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (rd["admin_token"],)).fetchone()
        if u_fcm and u_fcm["fcm_token"]:
            pres_fcm = u_fcm["fcm_token"]

    conn.commit()
    conn.close()
    invalidar_cache_alertas()

    if pres_fcm:
        enviar_push_firebase(
            pres_fcm,
            f"ONG Homologada • {rd['nome']}",
            f"Registro Oficial {codigo_registro} liberado! Abra Minhas Notificações para copiar o código da sua equipe.",
            {"tipo": "ong_homologada", "ong_id": rd["id"], "codigo_convite": rd.get("codigo_convite"), "codigo_registro": codigo_registro},
        )

    link_convite = f"{base_url.rstrip('/')}/?ong_codigo={rd.get('codigo_convite')}" if base_url else ""
    email_ok, email_status = _notificar_email_ong_aprovada(rd, codigo_registro=codigo_registro, link_convite=link_convite)
    return {"ong": rd, "codigo_registro": codigo_registro, "email_enviado": email_ok, "email_status": email_status, "link_convite": link_convite}


@app.route("/api/ongs/<int:ong_id>/apoiar", methods=["POST"])
def api_apoiar_ong(ong_id):
    return _processar_apoio_rede("ong", ong_id)


@app.route("/api/ongs", methods=["GET"])
def api_listar_ongs():
    """Lista ONGs aprovadas com seus protetores verificados. Suporta filtro opcional ?cidade=<nome>."""
    cidade_param = (request.args.get("cidade") or "").strip()
    autor_token = (request.args.get("autor_token") or request.headers.get("X-User-Token") or "").strip()
    cidade_norm = _norm_cidade_rede(cidade_param) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               bio, instagram, chave_pix, foto_url, logo_url, codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, admin_token, status, created_at
        FROM ongs
        WHERE status = 'aprovada'
        ORDER BY id ASC
    """)
    ongs = [
        dict(r) for r in cur.fetchall()
        if (not cidade_norm) or (_norm_cidade_rede(r["cidade"] or "Cascavel") == cidade_norm)
    ]
    for o in ongs:
        o["instagram"] = ""
        o["chave_pix"] = ""
        _wa_ong = normalizar_telefone(o.get("whatsapp") or "")
        o["whatsapp"] = _wa_ong
        o["whatsapp_url"] = gerar_link_whatsapp(_wa_ong, f"Olá! Gostaria de apoiar a ONG {o.get('nome') or ''} no Voz dos Pets Brasil.") if _wa_ong else ""
        if not o.get("codigo_registro"):
            uf_r = ((o.get("estado") or "PR").strip().upper()[:2]) or "PR"
            o["codigo_registro"] = f"ONG-{uf_r}-{int(o['id']):04d}"
        cur.execute("""
            SELECT id, autor_token, nome, email, whatsapp, bairro, cidade, foto_url, bio, instagram, total_resgates, verificado_ong
            FROM usuarios
            WHERE ong_id = ? AND tipo_perfil IN ('protetor', 'ong')
            ORDER BY verificado_ong DESC, id ASC
        """, (o["id"],))
        o["protetores"] = [dict(p) for p in cur.fetchall()]
        o["total_protetores"] = len(o["protetores"])
        o["total_verificados"] = sum(1 for p in o["protetores"] if p.get("verificado_ong"))
    _anexar_apoios_rede(cur, ongs, "ong", autor_token)
    conn.close()
    return jsonify({"ongs": ongs})


@app.route("/api/ongs/solicitar", methods=["POST"])
def api_solicitar_ong():
    """Cadastra uma ONG com status pendente e gera link de aprovação para o Rigo."""
    import secrets
    data = request.json or {}
    nome = (data.get("nome") or "").strip()[:120]
    cnpj = (data.get("cnpj") or "").strip()[:30]
    responsavel = (data.get("responsavel_nome") or "").strip()[:100]
    email = (data.get("email") or "").strip()[:120]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    bairro = (data.get("bairro") or "Centro").strip()[:80]
    endereco = (data.get("endereco") or "").strip()[:180]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or "PR").strip()[:10]
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
    if not ok_ibge:
        return jsonify({"error": err_ibge}), 400
    cidade = cid_ibge
    estado = uf_ibge
    lat_ong, lng_ong = _resolver_coords_ong(data.get("lat"), data.get("lng"), endereco, bairro, cidade, estado)
    bio = (data.get("bio") or "").strip()[:600]
    instagram = ""
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    logo_url = (data.get("logo_url") or "").strip()
    chave_pix = ""  # REGRA SUPREMA BÍBLIA: O aplicativo NUNCA pede dinheiro nem opera com Pix
    admin_token = (data.get("autor_token") or "").strip()[:100]

    if not nome or not whatsapp:
        return jsonify({"error": "Informe o nome da ONG e o WhatsApp do responsável."}), 400

    conn = get_db()
    cur = conn.cursor()
    if admin_token:
        qtd_pend = int(cur.execute("SELECT COUNT(*) FROM ongs WHERE admin_token = ? AND LOWER(COALESCE(status, '')) = 'pendente'", (admin_token,)).fetchone()[0] or 0)
        if qtd_pend >= 1:
            conn.close()
            return jsonify({"error": "Você já possui uma solicitação de ONG em análise na Mesa. Aguarde a avaliação da nossa equipe antes de enviar outra."}), 409
        qtd_aprov = int(cur.execute("SELECT COUNT(*) FROM ongs WHERE admin_token = ? AND LOWER(COALESCE(status, '')) = 'aprovada'", (admin_token,)).fetchone()[0] or 0)
        if qtd_aprov >= 2:
            conn.close()
            return jsonify({"error": "Limite de Páginas de ONG atingido para esta conta."}), 409

    codigo = _gerar_codigo_ong(nome)
    approval_token = secrets.token_urlsafe(18)
    whatsapp_url_ong = gerar_link_whatsapp(whatsapp, f"Olá! Gostaria de apoiar a ONG {nome} no Voz dos Pets Brasil.")

    cur.execute("""
        INSERT INTO ongs (nome, cnpj, responsavel_nome, email, whatsapp, whatsapp_url, bairro, cidade, estado, endereco, lat, lng, bio, instagram, chave_pix, foto_url, logo_url, admin_token, codigo_convite, status, approval_token)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pendente', ?)
    """, (nome, cnpj, responsavel, email, whatsapp, whatsapp_url_ong, bairro, cidade, estado, endereco, lat_ong, lng_ong, bio, instagram, chave_pix, foto_url, logo_url, admin_token, codigo, approval_token))
    ong_id = cur.lastrowid
    if admin_token:
        cur.execute("""
            UPDATE usuarios SET tipo_perfil = CASE WHEN LOWER(COALESCE(tipo_perfil, 'tutor')) IN ('tutor', 'voluntario', 'aquarista') THEN 'protetor' ELSE tipo_perfil END, ong_id = ?, ong_nome = ? WHERE autor_token = ?
        """, (ong_id, nome, admin_token))
    conn.commit()
    conn.close()

    base_url = request.host_url.rstrip("/")
    link_convite = f"{base_url}/?ong_codigo={codigo}"
    link_aprovar = f"{base_url}/api/ongs/aprovar/{approval_token}"
    
    # Notificação por e-mail (se SMTP configurado)
    enviado_admin = _notificar_email_nova_ong({
        "nome": nome, "cnpj": cnpj, "responsavel_nome": responsavel,
        "whatsapp": whatsapp, "email": email, "endereco": endereco, "bairro": bairro,
        "cidade": cidade, "estado": estado, "codigo_convite": codigo
    }, link_aprovar)
    if email:
        _notificar_email_solicitante_ong({
            "nome": nome, "responsavel_nome": responsavel,
            "email": email, "codigo_convite": codigo
        }, link_convite)

    return jsonify({
        "status": "pendente",
        "ong_id": ong_id,
        "nome": nome,
        "codigo_convite": codigo,
        "link_convite": link_convite,
        "email_solicitante": email,
        "whatsapp": whatsapp,
        "mensagem": f"Solicitação da ONG '{nome}' protocolada com sucesso na Mesa Operacional! Assim que a diretoria homologar, o código oficial {codigo} e o link de convite da sua equipe estarão ativos."
    })


@app.route("/api/ongs/aprovar/<approval_token>", methods=["GET"])
def api_aprovar_ong(approval_token):
    """Aprovação com 1 clique via link oficial enviado por e-mail."""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id FROM ongs WHERE approval_token = ?", (approval_token,)).fetchone()
    conn.close()
    if not row:
        return "<h2>Link de aprovação inválido ou expirado.</h2>", 404
    base_url = request.host_url.rstrip("/")
    res = _homologar_ong_e_notificar(row["id"], base_url=base_url)
    if not res:
        return "<h2>ONG não encontrada.</h2>", 404
    ong_r = res["ong"]
    link_convite = res["link_convite"] or f"{base_url}/?ong_codigo={ong_r['codigo_convite']}"
    msg_wa_aprov = (
        f"Olá! A ONG {ong_r['nome']} foi aprovada no Voz dos Pets Brasil. "
        f"Registro: {res['codigo_registro']} Código: {ong_r['codigo_convite']}"
    )
    wa_aprov_href = gerar_link_whatsapp(ong_r.get("whatsapp") or "", msg_wa_aprov) or "#"
    return f"""
    <!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>ONG Aprovada • Voz dos Pets Brasil</title>
    <style>body{{font-family:system-ui,sans-serif;background:#EDE8DF;color:#2E2417;padding:24px;max-width:480px;margin:0 auto;}}
    .card{{background:#fff;border-radius:18px;padding:22px;box-shadow:0 8px 24px rgba(0,0,0,.08);}}
    .cod{{background:#E4D5BC;padding:12px;border-radius:12px;font-size:20px;font-weight:900;text-align:center;letter-spacing:1.5px;margin:12px 0;}}
    a.btn{{display:block;text-align:center;background:#009B3A;color:#fff;padding:12px;border-radius:12px;text-decoration:none;font-weight:800;margin-top:12px;}}</style></head>
    <body><div class="card">
      <h2 style="color:#009B3A;margin-top:0;">✓ ONG Aprovada!</h2>
      <p><b>{ong_r['nome']}</b> ({res['codigo_registro']}) agora está ativa no Voz dos Pets Brasil.</p>
      <p>Código oficial da ONG para enviar à equipe:</p>
      <div class="cod">{ong_r['codigo_convite']}</div>
      <p style="font-size:13px;">Suporte oficial das ONGs: <b>{EMAIL_SUPORTE_ONGS}</b></p>
      <a class="btn" href="{wa_aprov_href}">Enviar código no WhatsApp da ONG</a>
    </div></body></html>
    """


@app.route("/api/admin/ongs/pendentes", methods=["GET"])
@app.route("/api/ongs/pendentes", methods=["GET"])
def api_admin_ongs_pendentes():
    """Retorna todas as ONGs aguardando aprovação para visualização na Mesa Operacional."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               bio, instagram, foto_url, logo_url, codigo_convite, status, approval_token, created_at
        FROM ongs
        WHERE status = 'pendente'
        ORDER BY id DESC
    """)
    pendentes = [dict(r) for r in cur.fetchall()]
    conn.close()
    base_url = request.host_url.rstrip("/")
    for p in pendentes:
        p["link_aprovacao"] = f"{base_url}/api/ongs/aprovar/{p.get('approval_token', '')}"
    return jsonify({"pendentes": pendentes, "total": len(pendentes)})


@app.route("/api/admin/ongs/aprovar-direto", methods=["POST"])
def api_admin_aprovar_ong_direto():
    """Aprova a ONG diretamente da Mesa Operacional com notificação in-app e disparo de e-mail."""
    data = request.json or {}
    ong_id = data.get("ong_id")
    if not ong_id:
        return jsonify({"error": "ID da ONG ausente."}), 400
    base_url = request.host_url.rstrip("/")
    res = _homologar_ong_e_notificar(ong_id, base_url=base_url)
    if not res:
        return jsonify({"error": "ONG não encontrada."}), 404
    row = res["ong"]
    codigo_registro = res["codigo_registro"]
    msg_whats = (
        f"VOZ DOS PETS BRASIL — HOMOLOGAÇÃO OFICIAL DE ONG\n\n"
        f"Olá, {row.get('responsavel_nome') or 'Presidente'}! A sua instituição *{row['nome']}* foi oficialmente HOMOLOGADA no Voz dos Pets Brasil!\n\n"
        f"Registro Oficial da ONG: {codigo_registro}\n"
        f"Código de Convite da Equipe: {row['codigo_convite']}\n\n"
        f"Envie o Código de Convite da Equipe para seus protetores e voluntários digitarem no aplicativo. Suporte e recuperação: {EMAIL_SUPORTE_ONGS}"
    )
    return jsonify({
        "status": "ok",
        "mensagem": f"ONG '{row['nome']}' homologada com sucesso!",
        "ong": {
            "id": row["id"],
            "nome": row["nome"],
            "responsavel_nome": row.get("responsavel_nome"),
            "whatsapp": row.get("whatsapp"),
            "email": row.get("email"),
            "endereco": row.get("endereco") or "",
            "lat": row.get("lat") or 0,
            "lng": row.get("lng") or 0,
            "codigo_registro": codigo_registro,
            "codigo_convite": row["codigo_convite"],
        },
        "codigo_registro": codigo_registro,
        "codigo_convite": row["codigo_convite"],
        "email_enviado": res["email_enviado"],
        "email_status": res["email_status"],
        "mensagem_whatsapp": msg_whats,
    })


@app.route("/api/admin/ongs/recusar", methods=["POST"])
def api_admin_recusar_ong():
    """Recusa/remove uma solicitação pendente de ONG diretamente da Mesa Operacional."""
    data = request.json or {}
    ong_id = data.get("ong_id")
    if not ong_id:
        return jsonify({"error": "ID da ONG ausente."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM ongs WHERE id = ? AND LOWER(COALESCE(status, '')) != 'aprovada'", (ong_id,))
    removidas = cur.rowcount
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    if removidas <= 0:
        return jsonify({"error": "Solicitação pendente não encontrada."}), 404
    return jsonify({"status": "ok", "mensagem": "Solicitação de ONG recusada e removida."})


@app.route("/api/admin/ongs/criar", methods=["POST"])
def api_admin_criar_ong_direto():
    """Cria e homologa (ou cria pendente) uma ONG diretamente pela Mesa Operacional / Diretoria."""
    import secrets
    data = request.get_json(silent=True) or {}
    nome = (data.get("nome") or "").strip()[:120]
    cnpj = (data.get("cnpj") or "").strip()[:30]
    responsavel = (data.get("responsavel_nome") or "").strip()[:100]
    email = (data.get("email") or "").strip()[:120]
    email_pres_app = (data.get("email_presidente_app") or "").strip().lower()[:150]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    bairro = (data.get("bairro") or "Centro").strip()[:80]
    endereco = (data.get("endereco") or "").strip()[:180]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or "PR").strip()[:10]
    bio = (data.get("bio") or "").strip()[:600]
    instagram = ""
    aprovar_agora = bool(data.get("aprovar_agora", True))

    if not nome:
        return jsonify({"error": "Informe o nome da ONG."}), 400
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
    if not ok_ibge:
        return jsonify({"error": err_ibge}), 400
    cidade, estado = cid_ibge, uf_ibge
    lat_ong, lng_ong = _resolver_coords_ong(data.get("lat"), data.get("lng"), endereco, bairro, cidade, estado)

    codigo = _gerar_codigo_ong(nome)
    approval_token = secrets.token_urlsafe(18)

    conn = get_db()
    cur = conn.cursor()
    admin_token = ""
    if email_pres_app:
        u_row = cur.execute(
            "SELECT autor_token, nome FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ? ORDER BY id DESC LIMIT 1",
            (email_pres_app,),
        ).fetchone()
        if u_row:
            admin_token = u_row["autor_token"]
            if not responsavel and u_row["nome"]:
                responsavel = u_row["nome"]

    cur.execute("""
        INSERT INTO ongs (nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado, endereco, lat, lng, bio, instagram, chave_pix, foto_url, logo_url, admin_token, codigo_convite, status, approval_token)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', '', ?, ?, 'pendente', ?)
    """, (nome, cnpj, responsavel, email or email_pres_app, whatsapp, bairro, cidade, estado, endereco, lat_ong, lng_ong, bio, instagram, admin_token, codigo, approval_token))
    ong_id = cur.lastrowid
    codigo_registro = f"ONG-{(estado or 'PR').upper()[:2]}-{int(ong_id):04d}"
    cur.execute("UPDATE ongs SET codigo_registro = ? WHERE id = ?", (codigo_registro, ong_id))
    conn.commit()
    conn.close()

    email_enviado = False
    email_status = "pendente"
    status_final = "pendente"
    base_url = request.host_url.rstrip("/")
    if aprovar_agora:
        res_hom = _homologar_ong_e_notificar(ong_id, base_url=base_url)
        if res_hom:
            status_final = "aprovada"
            email_enviado = res_hom["email_enviado"]
            email_status = res_hom["email_status"]
            codigo_registro = res_hom["codigo_registro"]
    else:
        invalidar_cache_alertas()

    aviso_pres = ""
    if email_pres_app and not admin_token:
        aviso_pres = f" • Aviso: o e-mail '{email_pres_app}' ainda não está cadastrado no app."
    aviso_mail = " • E-mail oficial enviado" if email_enviado else (f" • E-mail não enviado ({email_status})" if (email or email_pres_app or aprovar_agora) else "")

    return jsonify({
        "ok": True,
        "email_enviado": email_enviado,
        "email_status": email_status,
        "ong": {
            "id": ong_id,
            "nome": nome,
            "responsavel_nome": responsavel,
            "cidade": cidade,
            "estado": estado,
            "bairro": bairro,
            "endereco": endereco,
            "lat": lat_ong,
            "lng": lng_ong,
            "status": status_final,
            "codigo_registro": codigo_registro,
            "codigo_convite": codigo,
            "vinculada_presidente": bool(admin_token),
        },
        "mensagem": f"ONG '{nome}' criada ({status_final.upper()})! Registro: {codigo_registro} • Código Equipe: {codigo}{aviso_pres}{aviso_mail}"
    })


@app.route("/api/admin/ongs/excluir", methods=["POST"])
@app.route("/api/admin/ongs/<int:ong_id>/excluir", methods=["POST", "DELETE"])
def api_admin_excluir_ong_definitivo(ong_id=None):
    """Exclui definitivamente uma ONG (pendente, aprovada ou suspensa) pela Mesa, desvinculando membros e limpando posts da esteira se solicitado."""
    data = request.get_json(silent=True) or {}
    alvo_id = ong_id if ong_id is not None else data.get("ong_id")
    excluir_posts = bool(data.get("excluir_posts", True))
    if not alvo_id:
        return jsonify({"error": "ID da ONG ausente."}), 400
    try:
        alvo_id_int = int(alvo_id)
    except (TypeError, ValueError):
        return jsonify({"error": "ID da ONG inválido."}), 400

    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, nome, admin_token FROM ongs WHERE id = ?", (alvo_id_int,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "ONG não encontrada."}), 404

    nome_ong = row["nome"] or "ONG"
    cur.execute("""
        UPDATE usuarios
        SET ong_id = NULL,
            ong_nome = '',
            verificado_ong = 0,
            tipo_perfil = CASE WHEN LOWER(COALESCE(tipo_perfil, '')) = 'ong' THEN 'protetor' ELSE tipo_perfil END
        WHERE ong_id = ? OR LOWER(TRIM(COALESCE(ong_nome, ''))) = LOWER(TRIM(?))
    """, (alvo_id_int, nome_ong))

    if excluir_posts:
        cur.execute("UPDATE alertas SET ativo = 0, contato = '' WHERE LOWER(COALESCE(entidade_tipo, '')) = 'ong' AND entidade_id = ?", (alvo_id_int,))
        cur.execute("DELETE FROM alertas WHERE LOWER(COALESCE(entidade_tipo, '')) = 'ong' AND entidade_id = ?", (alvo_id_int,))
        if row["admin_token"] and str(row["admin_token"]).startswith("seed_ong_"):
            cur.execute("UPDATE alertas SET ativo = 0, contato = '' WHERE autor_token = ?", (row["admin_token"],))
            cur.execute("DELETE FROM alertas WHERE autor_token = ?", (row["admin_token"],))

    try:
        cur.execute("DELETE FROM apoios_rede WHERE entidade_tipo = 'ong' AND entidade_id = ?", (alvo_id_int,))
    except Exception:
        pass
    cur.execute("DELETE FROM ongs WHERE id = ?", (alvo_id_int,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "id": alvo_id_int, "mensagem": f"ONG '{nome_ong}' excluída definitivamente da Mesa e do Aplicativo."})


@app.route("/api/protetor/vincular-ong", methods=["POST"])
def api_vincular_protetor_ong():
    """Vincula um usuário (tutor ou protetor) a uma ONG aprovada usando o código de convite."""
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    codigo = (data.get("codigo_convite") or "").strip().upper()
    if not token or not codigo:
        return jsonify({"error": "Informe o código de convite da ONG."}), 400
    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT id, nome, status FROM ongs WHERE UPPER(codigo_convite) = ?", (codigo,)).fetchone()
    if not ong:
        conn.close()
        return jsonify({"error": "Código de ONG não encontrado. Confira com a direção da ONG."}), 404
    if ong["status"] != "aprovada":
        conn.close()
        return jsonify({"error": "Esta ONG ainda aguarda aprovação da administração."}), 403
    cur.execute("""
        UPDATE usuarios
        SET tipo_perfil = 'protetor', ong_id = ?, ong_nome = ?, verificado_ong = 0, updated_at = CURRENT_TIMESTAMP
        WHERE autor_token = ?
    """, (ong["id"], ong["nome"], token))
    conn.commit()
    conn.close()
    return jsonify({
        "status": "ok",
        "ong_id": ong["id"],
        "ong_nome": ong["nome"],
        "verificado_ong": 0,
        "mensagem": f"Vinculado à {ong['nome']}! Assim que a ONG confirmar seu nome, seu selo Protetor Verificado será ativado."
    })


@app.route("/api/protetor/desvincular-ong", methods=["POST"])
def api_desvincular_protetor_ong():
    """Permite ao protetor sair da ONG atual mantendo seu perfil público (pode se filiar a outra ONG)."""
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    if not token:
        return jsonify({"error": "Token ausente."}), 400
    conn = get_db()
    conn.execute("""
        UPDATE usuarios
        SET ong_id = NULL, ong_nome = '', verificado_ong = 0, updated_at = CURRENT_TIMESTAMP
        WHERE autor_token = ?
    """, (token,))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "mensagem": "Você saiu da ONG. Seu perfil público continua ativo e você pode se filiar a outra ONG quando quiser."})


@app.route("/api/ong/minha-rede", methods=["GET"])
def api_ong_minha_rede():
    """Painel de gestão da ONG: Registro Oficial permanente, Código de Convite da Equipe e lista de protetores."""
    token = (request.args.get("autor_token") or "").strip()
    if not token:
        return jsonify({"ong": None, "protetores": []})
    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("""
        SELECT id, nome, cnpj, responsavel_nome, whatsapp, email, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               bio, COALESCE(foto_url, '') as foto_url, COALESCE(logo_url, '') as logo_url,
               codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, status
        FROM ongs WHERE admin_token = ? ORDER BY id DESC LIMIT 1
    """, (token,)).fetchone()
    if not ong:
        conn.close()
        return jsonify({"ong": None, "protetores": []})
    prots = cur.execute("""
        SELECT id, autor_token, nome, whatsapp, bairro, cidade, foto_url, verificado_ong, created_at
        FROM usuarios
        WHERE ong_id = ? AND autor_token != ?
        ORDER BY verificado_ong ASC, id DESC
    """, (ong["id"], token)).fetchall()
    ong_dict = dict(ong)
    if not ong_dict.get("codigo_registro"):
        uf_r = ((ong_dict.get("estado") or "PR").strip().upper()[:2]) or "PR"
        ong_dict["codigo_registro"] = f"ONG-{uf_r}-{int(ong_dict['id']):04d}"
        cur.execute("UPDATE ongs SET codigo_registro = ? WHERE id = ?", (ong_dict["codigo_registro"], ong_dict["id"]))
        conn.commit()
    conn.close()
    return jsonify({"ong": ong_dict, "protetores": [dict(p) for p in prots]})


@app.route("/api/ong/renovar-codigo", methods=["POST"])
def api_ong_renovar_codigo():
    """Gera novo Código de Convite da Equipe sem alterar o Registro Oficial (ONG-UF-XXXX) nem desvincular membros."""
    import secrets
    data = request.json or {}
    admin_tok = (data.get("autor_token") or "").strip()
    if not admin_tok:
        return jsonify({"error": "Sessão inválida."}), 400
    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT id, nome, status FROM ongs WHERE admin_token = ? ORDER BY id DESC LIMIT 1", (admin_tok,)).fetchone()
    if not ong:
        conn.close()
        return jsonify({"error": "Apenas o Presidente da ONG pode renovar o código da equipe."}), 403
    if ong["status"] != "aprovada":
        conn.close()
        return jsonify({"error": "A ONG precisa estar homologada para renovar o código."}), 400
    prefixo = re.sub(r"[^A-Z0-9]", "", (ong["nome"] or "ONG").upper())[:8] or "ONG"
    novo_codigo = f"{prefixo}-{secrets.token_hex(2).upper()}"
    cur.execute("UPDATE ongs SET codigo_convite = ? WHERE id = ?", (novo_codigo, ong["id"]))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "codigo_convite": novo_codigo, "mensagem": f"Novo Código de Convite da Equipe gerado: {novo_codigo}"})


def _atualizar_dados_ong(ong_id, data, autor_token="", eh_admin=False):
    """Helper compartilhado para atualização de Página da ONG pelo Presidente ou Mesa Operacional."""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("""
        SELECT id, nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               bio, COALESCE(foto_url, '') as foto_url, COALESCE(logo_url, '') as logo_url,
               admin_token, codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, status
        FROM ongs WHERE id = ?
    """, (ong_id,)).fetchone()
    if not row:
        conn.close()
        return None, ("ONG não encontrada.", 404)
    rd = dict(row)
    if not eh_admin:
        if not autor_token or (rd.get("admin_token") or "") != autor_token:
            conn.close()
            return None, ("Apenas o Presidente responsável pela ONG pode editar esta página.", 403)

    nome = (data.get("nome") if data.get("nome") is not None else rd["nome"] or "").strip()[:120]
    if not nome:
        conn.close()
        return None, ("Informe o nome oficial da ONG.", 400)
    cnpj = (data.get("cnpj") if data.get("cnpj") is not None else rd.get("cnpj") or "").strip()[:30]
    responsavel = (data.get("responsavel_nome") if data.get("responsavel_nome") is not None else rd.get("responsavel_nome") or "").strip()[:100]
    email = (data.get("email") if data.get("email") is not None else rd.get("email") or "").strip()[:120]
    whatsapp_raw = data.get("whatsapp") if data.get("whatsapp") is not None else rd.get("whatsapp") or ""
    whatsapp = normalizar_telefone(whatsapp_raw)
    if (not eh_admin) and (not whatsapp):
        conn.close()
        return None, ("Informe o WhatsApp oficial da ONG.", 400)
    bairro = (data.get("bairro") if data.get("bairro") is not None else rd.get("bairro") or "Centro").strip()[:80]
    endereco = (data.get("endereco") if data.get("endereco") is not None else rd.get("endereco") or "").strip()[:180]
    cidade = (data.get("cidade") if data.get("cidade") is not None else rd.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") if data.get("estado") is not None else rd.get("estado") or "PR").strip().upper()[:10]
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
    if not ok_ibge:
        conn.close()
        return None, (err_ibge, 400)
    cidade, estado = cid_ibge, uf_ibge

    # Se coordenada explícita foi enviada (>0 / != 0), usa; caso contrário, se endereço/bairro/cidade mudaram, re-geocodifica
    lat_in = _parse_float_coord(data.get("lat"), -90.0, 90.0)
    lng_in = _parse_float_coord(data.get("lng"), -180.0, 180.0)
    loc_mudou = (
        endereco != (rd.get("endereco") or "")
        or bairro != (rd.get("bairro") or "")
        or cidade != (rd.get("cidade") or "")
        or estado != (rd.get("estado") or "")
    )
    if lat_in and lng_in:
        lat_ok, lng_ok = lat_in, lng_in
    elif loc_mudou or not (_parse_float_coord(rd.get("lat"), -90.0, 90.0) and _parse_float_coord(rd.get("lng"), -180.0, 180.0)):
        lat_ok, lng_ok = _geocodificar_endereco_ong(endereco, bairro, cidade, estado)
    else:
        lat_ok, lng_ok = float(rd.get("lat") or 0), float(rd.get("lng") or 0)

    bio = (data.get("bio") if data.get("bio") is not None else rd.get("bio") or "").strip()[:600]
    foto_url = rd.get("foto_url") or ""
    if "foto_url" in data and data.get("foto_url") is not None:
        foto_norm, _lst, _cj = _normalizar_fotos_pet_payload(data, limite=4)
        foto_url = foto_norm
    logo_url = rd.get("logo_url") or ""
    if "logo_url" in data and data.get("logo_url") is not None:
        logo_url = (data.get("logo_url") or "").strip()

    whatsapp_url_ong_ed = gerar_link_whatsapp(whatsapp, f"Olá! Gostaria de apoiar a ONG {nome} no Voz dos Pets Brasil.")
    cur.execute("""
        UPDATE ongs
        SET nome = ?, cnpj = ?, responsavel_nome = ?, email = ?, whatsapp = ?, whatsapp_url = ?,
            bairro = ?, cidade = ?, estado = ?, endereco = ?, lat = ?, lng = ?,
            bio = ?, foto_url = ?, logo_url = ?, instagram = '', chave_pix = ''
        WHERE id = ?
    """, (nome, cnpj, responsavel, email, whatsapp, whatsapp_url_ong_ed, bairro, cidade, estado, endereco, lat_ok, lng_ok, bio, foto_url, logo_url, ong_id))
    cur.execute("UPDATE usuarios SET ong_nome = ? WHERE ong_id = ?", (nome, ong_id))
    cur.execute("UPDATE alertas SET autor_nome = ? WHERE LOWER(COALESCE(entidade_tipo, '')) = 'ong' AND entidade_id = ?", (nome, ong_id))
    conn.commit()
    atualizado = dict(cur.execute("""
        SELECT id, nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade, estado,
               COALESCE(endereco, '') as endereco, COALESCE(lat, 0) as lat, COALESCE(lng, 0) as lng,
               bio, COALESCE(foto_url, '') as foto_url, COALESCE(logo_url, '') as logo_url,
               codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, status
        FROM ongs WHERE id = ?
    """, (ong_id,)).fetchone())
    conn.close()
    invalidar_cache_alertas()
    return atualizado, None


@app.route("/api/ong/atualizar", methods=["POST"])
def api_ong_atualizar():
    """Permite ao Presidente da ONG atualizar capa, logotipo, nome, bio, contatos e endereço/alfinete."""
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or request.headers.get("X-User-Token") or "").strip()[:100]
    try:
        ong_id = int(data.get("ong_id") or 0)
    except (TypeError, ValueError):
        ong_id = 0
    if not ong_id:
        return jsonify({"error": "ID da ONG inválido."}), 400
    atualizado, erro = _atualizar_dados_ong(ong_id, data, autor_token=autor_token, eh_admin=False)
    if erro:
        return jsonify({"error": erro[0]}), erro[1]
    return jsonify({"ok": True, "ong": atualizado, "mensagem": "Página da ONG atualizada com sucesso!"})


@app.route("/api/admin/ongs/<int:ong_id>/atualizar", methods=["POST"])
def api_admin_atualizar_ong(ong_id):
    """Atualiza dados, endereço e coordenadas reais de uma ONG diretamente pela Mesa Operacional."""
    data = request.get_json(silent=True) or {}
    atualizado, erro = _atualizar_dados_ong(ong_id, data, eh_admin=True)
    if erro:
        return jsonify({"error": erro[0]}), erro[1]
    return jsonify({"ok": True, "ong": atualizado, "mensagem": f"ONG '{atualizado['nome']}' atualizada com sucesso!"})


@app.route("/api/ong/gerenciar-protetor", methods=["POST"])
def api_ong_gerenciar_protetor():
    """A ONG marca um protetor como 'Protetor Verificado' ou remove/desvincula alguém fora da rede."""
    data = request.json or {}
    admin_tok = (data.get("autor_token") or "").strip()
    alvo_tok = (data.get("protetor_token") or "").strip()
    acao = (data.get("acao") or "").strip()
    if not admin_tok or not alvo_tok:
        return jsonify({"error": "Dados incompletos."}), 400
    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT id, nome FROM ongs WHERE admin_token = ?", (admin_tok,)).fetchone()
    if not ong and admin_tok != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Apenas a direção da ONG pode gerenciar protetores."}), 403
    if acao == "verificar":
        cur.execute("UPDATE usuarios SET verificado_ong = 1, verificado = 1 WHERE autor_token = ?", (alvo_tok,))
    elif acao == "remover_verificacao":
        cur.execute("UPDATE usuarios SET verificado_ong = 0, verificado = 0 WHERE autor_token = ?", (alvo_tok,))
    elif acao == "expulsar":
        cur.execute("UPDATE usuarios SET ong_id = NULL, ong_nome = '', verificado_ong = 0, verificado = 0 WHERE autor_token = ?", (alvo_tok,))
    else:
        conn.close()
        return jsonify({"error": "Ação inválida."}), 400
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "acao": acao})


@app.route("/api/ong/transferir-presidencia", methods=["POST"])
def api_ong_transferir_presidencia():
    """Troca amigável da presidência realizada pelo próprio presidente atual no painel da ONG (Modelo B)."""
    data = request.json or {}
    admin_tok = (data.get("autor_token") or "").strip()
    novo_admin_tok = (data.get("novo_presidente_token") or "").strip()

    if not admin_tok or not novo_admin_tok:
        return jsonify({"error": "Informe o token atual e o do novo presidente."}), 400
    if admin_tok == novo_admin_tok:
        return jsonify({"error": "Você já é o presidente atual desta ONG."}), 400

    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT id, nome, estado, COALESCE(codigo_registro, '') as codigo_registro FROM ongs WHERE admin_token = ?", (admin_tok,)).fetchone()
    if not ong:
        conn.close()
        return jsonify({"error": "Apenas o atual presidente pode transferir a liderança da ONG."}), 403

    novo_pres = cur.execute("SELECT id, nome, autor_token FROM usuarios WHERE autor_token = ? AND ong_id = ? AND verificado_ong = 1", (novo_admin_tok, ong["id"])).fetchone()
    if not novo_pres:
        conn.close()
        return jsonify({"error": "O novo presidente deve ser um protetor já aprovado da equipe da ONG."}), 400

    uf_r = ((ong["estado"] or "PR").strip().upper()[:2]) or "PR"
    cod_reg = (ong["codigo_registro"] or "").strip() or f"ONG-{uf_r}-{int(ong['id']):04d}"

    cur.execute("UPDATE ongs SET admin_token = ?, responsavel_nome = ?, codigo_registro = ? WHERE id = ?", (novo_admin_tok, novo_pres["nome"], cod_reg, ong["id"]))
    cur.execute("UPDATE alertas SET autor_token = ?, autor_nome = ? WHERE autor_token = ? AND ativo = 1", (novo_admin_tok, ong["nome"], f"ong_custodia_{int(ong['id'])}"))
    cur.execute("UPDATE usuarios SET tipo_perfil = 'protetor', verificado_ong = 1, verificado = 1, ong_id = ?, ong_nome = ? WHERE autor_token = ?", (ong["id"], ong["nome"], novo_admin_tok))
    cur.execute("UPDATE usuarios SET tipo_perfil = 'protetor', verificado_ong = 1, verificado = 1, ong_id = ?, ong_nome = ? WHERE autor_token = ?", (ong["id"], ong["nome"], admin_tok))

    # Notifica ambos em Minhas Notificações com o Registro Oficial da ONG
    cur.execute("""
        INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
        VALUES (?, 'sistema', ?, ?, '', ?, 0)
    """, (
        novo_admin_tok,
        f"Nova Presidência • {ong['nome']}",
        f"Você assumiu oficialmente a presidência da ONG {ong['nome']} (Registro Oficial {cod_reg}). O Painel de Gestão da ONG já está liberado no seu perfil em Rede de Proteção & ONGs.",
        cod_reg,
    ))
    cur.execute("""
        INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
        VALUES (?, 'sistema', ?, ?, '', ?, 0)
    """, (
        admin_tok,
        f"Presidência Transferida • {ong['nome']}",
        f"A presidência oficial da ONG {ong['nome']} ({cod_reg}) foi transferida para {novo_pres['nome']}. Seu perfil continua ativo como Protetor Verificado da mesma equipe.",
        cod_reg,
    ))

    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "mensagem": f"Presidência da {ong['nome']} transferida com sucesso para {novo_pres['nome']}."})


@app.route("/api/ong/intervencao-presidencia", methods=["POST"])
def api_ong_intervencao_presidencia():
    """Intervenção administrativa pela Mesa Operacional mediante Ata de Eleição ou Ordem Judicial."""
    data = request.json or {}
    admin_master = (data.get("admin_master_token") or "").strip()
    ong_id = data.get("ong_id")
    novo_admin_tok = (data.get("novo_presidente_token") or "").strip()
    novo_admin_email = (data.get("novo_presidente_email") or "").strip().lower()
    doc_comprobatorio = (data.get("documento_referencia") or "").strip()
    motivo = (data.get("motivo") or "").strip()
    desvincular_anterior = bool(data.get("desvincular_anterior", False))

    if admin_master and admin_master != ADMIN_TOKEN:
        return jsonify({"error": "Acesso negado. Apenas a administração central do Alerta Pet Brasil pode realizar intervenções."}), 403
    if not ong_id or (not novo_admin_tok and not novo_admin_email) or not doc_comprobatorio:
        return jsonify({"error": "Obrigatório informar a ONG, o novo presidente (membro ou e-mail Google cadastrado) e o documento legal comprobatório (Ata de eleição ou Ordem Judicial)."}), 400

    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT id, nome, estado, admin_token, COALESCE(codigo_registro, '') as codigo_registro FROM ongs WHERE id = ?", (ong_id,)).fetchone()
    if not ong:
        conn.close()
        return jsonify({"error": "ONG não encontrada."}), 404

    if novo_admin_tok:
        novo_pres = cur.execute("SELECT id, nome, email, autor_token FROM usuarios WHERE autor_token = ?", (novo_admin_tok,)).fetchone()
    else:
        novo_pres = cur.execute("SELECT id, nome, email, autor_token FROM usuarios WHERE LOWER(COALESCE(email, '')) = ? ORDER BY id DESC LIMIT 1", (novo_admin_email,)).fetchone()

    if not novo_pres:
        conn.close()
        return jsonify({"error": "Novo presidente não localizado no app. Peça para ele entrar com a Conta Google no aplicativo primeiro."}), 404

    ex_admin_tok = (ong["admin_token"] or "").strip()
    uf_r = ((ong["estado"] or "PR").strip().upper()[:2]) or "PR"
    cod_reg = (ong["codigo_registro"] or "").strip() or f"ONG-{uf_r}-{int(ong['id']):04d}"

    cur.execute("UPDATE ongs SET admin_token = ?, responsavel_nome = ?, codigo_registro = ? WHERE id = ?", (novo_pres["autor_token"], novo_pres["nome"], cod_reg, ong["id"]))
    cur.execute("UPDATE alertas SET autor_token = ?, autor_nome = ? WHERE autor_token = ? AND ativo = 1", (novo_pres["autor_token"], ong["nome"], f"ong_custodia_{int(ong['id'])}"))
    cur.execute("UPDATE usuarios SET ong_id = ?, ong_nome = ?, verificado_ong = 1, verificado = 1, tipo_perfil = 'protetor' WHERE autor_token = ?", (ong["id"], ong["nome"], novo_pres["autor_token"]))

    if ex_admin_tok and ex_admin_tok != novo_pres["autor_token"]:
        if desvincular_anterior:
            cur.execute("UPDATE usuarios SET ong_id = NULL, ong_nome = '', verificado_ong = 0, verificado = 0, tipo_perfil = 'protetor' WHERE autor_token = ?", (ex_admin_tok,))
        else:
            cur.execute("UPDATE usuarios SET tipo_perfil = 'protetor', ong_id = ?, ong_nome = ?, verificado_ong = 1 WHERE autor_token = ?", (ong["id"], ong["nome"], ex_admin_tok))
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
            VALUES (?, 'sistema', ?, ?, '', ?, 0)
        """, (
            ex_admin_tok,
            f"Alteração Administrativa • {ong['nome']}",
            f"A titularidade da presidência da ONG {ong['nome']} ({cod_reg}) foi transferida administrativamente mediante documento comprobatório ({doc_comprobatorio}).",
            cod_reg,
        ))

    cur.execute("""
        INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
        VALUES (?, 'sistema', ?, ?, '', ?, 0)
    """, (
        novo_pres["autor_token"],
        f"Titularidade Oficial • {ong['nome']}",
        f"Você foi homologado(a) administrativamente como Presidente da ONG {ong['nome']} (Registro Oficial {cod_reg}) com base no documento {doc_comprobatorio}.",
        cod_reg,
    ))

    conn.commit()
    conn.close()
    print(f"[INTERVENCAO ONG] ONG {ong['id']} ({ong['nome']} / {cod_reg}) transferida para {novo_pres['nome']} via doc: {doc_comprobatorio}. Motivo: {motivo}")
    return jsonify({"status": "ok", "codigo_registro": cod_reg, "mensagem": f"Titularidade da {ong['nome']} ({cod_reg}) transferida oficialmente para {novo_pres['nome']}."})


@app.route("/api/perfil/minhas-postagens", methods=["GET"])
def api_minhas_postagens():
    """Lista todas as postagens (ativas e concluídas), com separação limpa entre Perfil Pessoal (CPF) e Página (CNPJ)."""
    token = (request.args.get("autor_token") or "").strip()
    filtro_ent_tipo = (request.args.get("entidade_tipo") or "").strip().lower()
    try:
        filtro_ent_id = int(request.args.get("entidade_id") or 0)
    except (TypeError, ValueError):
        filtro_ent_id = 0
    if not token:
        return jsonify({"postagens": []})
    conn = get_db()
    _garantir_notificacoes_resgate_15d(conn, token)
    cur = conn.cursor()
    cols_mp = (
        "id, pilar, autor_token, autor_nome, titulo, descricao, tipo, status_pet, subtipo_evento, foto_url, "
        "COALESCE(carrossel_fotos_json, '') AS carrossel_fotos_json, especie, raca, cor, porte, sexo, faixa_etaria, "
        "castrado, vacinado, ficha_pet_json, bairro, rua, cidade, estado, created_at, ativo, recompensa, contato, "
        "quantidade_adocao, ninhada_itens_json, lat, lng, COALESCE(sigiloso, 0) AS sigiloso, "
        "COALESCE(resgate_origem, 'rua') AS resgate_origem, COALESCE(maus_tratos_bo, '') AS maus_tratos_bo, "
        "COALESCE(maus_tratos_validado, 0) AS maus_tratos_validado, "
        "COALESCE(entidade_tipo, '') AS entidade_tipo, COALESCE(entidade_id, 0) AS entidade_id"
    )
    if filtro_ent_tipo in ("ong", "estetica", "empresa") and filtro_ent_id > 0:
        pags_u, pends_u, _ = _listar_paginas_do_usuario(cur, token)
        autorizado_pag = any(
            str(pg.get("entidade_tipo") or "").lower() == filtro_ent_tipo and int(pg.get("entidade_id") or 0) == filtro_ent_id
            for pg in (pags_u + pends_u)
        )
        if not autorizado_pag:
            conn.close()
            return jsonify({"postagens": []})
        cur.execute(f"""
            SELECT {cols_mp}
            FROM alertas
            WHERE LOWER(COALESCE(entidade_tipo, '')) = ?
              AND COALESCE(entidade_id, 0) = ?
              AND pet_pai_id IS NULL
              AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
            ORDER BY id DESC
        """, (filtro_ent_tipo, filtro_ent_id))
    elif filtro_ent_tipo == "pessoal":
        cur.execute(f"""
            SELECT {cols_mp}
            FROM alertas
            WHERE autor_token = ?
              AND COALESCE(entidade_tipo, '') IN ('', 'protetor')
              AND pet_pai_id IS NULL
              AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
            ORDER BY id DESC
        """, (token,))
    else:
        cur.execute(f"""
            SELECT {cols_mp}
            FROM alertas
            WHERE autor_token = ?
              AND pet_pai_id IS NULL
              AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
            ORDER BY id DESC
        """, (token,))
    rows = [dict(r) for r in cur.fetchall()]
    autor_verif = 0
    try:
        urow_v = cur.execute(
            "SELECT COALESCE(verificado, 0) AS verificado, COALESCE(verificado_ong, 0) AS verificado_ong FROM usuarios WHERE autor_token = ?",
            (token,)
        ).fetchone()
        if urow_v and (int(urow_v["verificado"] or 0) == 1 or int(urow_v["verificado_ong"] or 0) == 1):
            autor_verif = 1
    except Exception:
        pass
    for r in rows:
        r["pilar"] = r.get("pilar") or "pet"
        r["ninhada_itens"] = _parse_ninhada_itens(r.get("ninhada_itens_json"))
        fotos_mp_post = _parse_carrossel_fotos(r.get("carrossel_fotos_json"), r.get("foto_url"), max_itens=(10 if r.get("tipo") == "carrossel_passeio" else 4))
        r["fotos"] = fotos_mp_post
        r["carrossel_fotos"] = fotos_mp_post if (r.get("tipo") == "carrossel_passeio" or len(fotos_mp_post) > 1) else []
        r["autor_verificado"] = autor_verif
        eh_dono_linha = bool(token and r.get("autor_token") and r.get("autor_token") == token)
        r["ficha_pet"] = _parse_ficha_pet(r.get("ficha_pet_json"), incluir_privados=eh_dono_linha)
        if not eh_dono_linha:
            r.pop("ficha_pet_json", None)
    conn.close()
    return jsonify({"postagens": rows})


@app.route("/api/perfil/postagem/status", methods=["POST"])
def api_alterar_status_minha_postagem():
    """Permite ao autor marcar sua postagem como Encontrado, Adotado ou Excluir."""
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    alerta_id = data.get("alerta_id")
    acao = (data.get("acao") or "").strip().lower()
    
    if not token or not alerta_id or not acao:
        return jsonify({"error": "Parâmetros incompletos."}), 400

    conn = get_db()
    cur = conn.cursor()
    post = cur.execute("SELECT id, autor_token, tipo, status_pet, foto_url, COALESCE(carrossel_fotos_json, '') AS carrossel_fotos_json, COALESCE(ficha_pet_json, '') AS ficha_pet_json, COALESCE(resgate_origem, 'rua') AS resgate_origem, COALESCE(maus_tratos_bo, '') AS maus_tratos_bo, COALESCE(maus_tratos_validado, 0) AS maus_tratos_validado, created_at FROM alertas WHERE id = ?", (alerta_id,)).fetchone()
    if not post:
        conn.close()
        return jsonify({"error": "Postagem não encontrada."}), 404
        
    if post["autor_token"] != token and token != ADMIN_TOKEN:
        conn.close()
        return jsonify({"error": "Você só pode alterar suas próprias postagens."}), 403

    agora_iso = datetime.now().isoformat()
    foto_re_post = (data.get("foto_reencontro") or data.get("foto_atual") or "").strip()[:350000]
    if not (foto_re_post.startswith("/static/") or foto_re_post.startswith("http") or foto_re_post.startswith("data:image/")):
        foto_re_post = ""
    if acao == "encontrado":
        if foto_re_post:
            fotos_ex_f = _parse_carrossel_fotos(post["carrossel_fotos_json"], post["foto_url"], max_itens=4)
            f_cp_f, _, f_js_f = _normalizar_fotos_pet_payload({"foto_url": foto_re_post}, fotos_existentes=fotos_ex_f, limite=4)
            cur.execute("""
                UPDATE alertas
                SET status_pet = 'reencontrado', ativo = 1, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                    contato = '', contato_avistador = '',
                    foto_url = CASE WHEN id = ? THEN ? ELSE foto_url END,
                    carrossel_fotos_json = CASE WHEN id = ? THEN ? ELSE carrossel_fotos_json END
                WHERE id = ? OR pet_pai_id = ?
            """, (agora_iso, alerta_id, f_cp_f, alerta_id, f_js_f, alerta_id, alerta_id))
        else:
            cur.execute("""
                UPDATE alertas
                SET status_pet = 'reencontrado', ativo = 1, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                    contato = '', contato_avistador = ''
                WHERE id = ? OR pet_pai_id = ?
            """, (agora_iso, alerta_id, alerta_id))
    elif acao == "adotado":
        eh_ainda_resgate_adot = (post["tipo"] == "pet_resgatado" or str(post["status_pet"] or "").lower() == "resgatado")
        if eh_ainda_resgate_adot:
            eh_mt_ad = (str(post["resgate_origem"] or "rua").strip().lower() == "maus_tratos")
            q_ok_ad, _, q_rest_ad = _verificar_quarentena_resgate_dias(post["created_at"], QUARENTENA_RESGATADO_DIAS)
            conn.close()
            if not q_ok_ad:
                return jsonify({
                    "error": (
                        f"Prazo legal de busca pelo tutor ativo: faltam {q_rest_ad} dia(s). "
                        f"Animal resgatado{' (inclusive maus-tratos)' if eh_mt_ad else ''} NÃO pode ir para Adoção antes dos {QUARENTENA_RESGATADO_DIAS} dias (Art. 169 CP)."
                    ),
                    "quarentena_bloqueada": True,
                    "dias_restantes": q_rest_ad,
                    "minimo_dias": QUARENTENA_RESGATADO_DIAS,
                }), 403
            return jsonify({
                "error": "Este registro ainda está como Resgatado. Primeiro encaminhe o animal para 'Para Adoção' após os 15 dias e só então marque como Adotado."
            }), 403
        if foto_re_post:
            fotos_ex_a = _parse_carrossel_fotos(post["carrossel_fotos_json"], post["foto_url"], max_itens=4)
            f_cp_ad, _, f_js_ad = _normalizar_fotos_pet_payload({"foto_url": foto_re_post}, fotos_existentes=fotos_ex_a, limite=4)
            cur.execute("""
                UPDATE alertas
                SET status_pet = 'adotado', ativo = 1, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                    contato = '', contato_avistador = '',
                    foto_url = CASE WHEN id = ? THEN ? ELSE foto_url END,
                    carrossel_fotos_json = CASE WHEN id = ? THEN ? ELSE carrossel_fotos_json END
                WHERE id = ? OR pet_pai_id = ?
            """, (agora_iso, alerta_id, f_cp_ad, alerta_id, f_js_ad, alerta_id, alerta_id))
        else:
            cur.execute("""
                UPDATE alertas
                SET status_pet = 'adotado', ativo = 1, data_reencontro = ?, origem_reencontro = 'app_alerta_pet',
                    contato = '', contato_avistador = ''
                WHERE id = ? OR pet_pai_id = ?
            """, (agora_iso, alerta_id, alerta_id))
    elif acao == "doado":
        cur.execute("UPDATE alertas SET status_pet = 'doado', ativo = 0 WHERE id = ?", (alerta_id,))
    elif acao == "adocao":
        eh_origem_resgate = (post["tipo"] == "pet_resgatado" or str(post["status_pet"] or "").lower() == "resgatado")
        ficha_trans_json = post["ficha_pet_json"] or ""
        if eh_origem_resgate:
            eh_mt_al = (str(post["resgate_origem"] or "rua").strip().lower() == "maus_tratos")
            # Regra unificada Rigo: quarentena de 15 dias vale para TODOS os resgates (rua e maus-tratos, inclusive ONGs) sem validacao manual da Mesa
            if token != ADMIN_TOKEN:
                q_ok_al, q_pass_al, q_rest_al = _verificar_quarentena_resgate_dias(post["created_at"], QUARENTENA_RESGATADO_DIAS)
                if not q_ok_al:
                    conn.close()
                    return jsonify({
                        "error": (
                            f"Prazo legal de busca pelo tutor ativo: faltam {q_rest_al} dia(s). "
                            f"É obrigatório manter o animal resgatado divulgado por no mínimo {QUARENTENA_RESGATADO_DIAS} dias antes da Adoção (Art. 169 CP)."
                        ),
                        "quarentena_bloqueada": True,
                        "dias_passados": q_pass_al,
                        "dias_restantes": q_rest_al,
                        "minimo_dias": QUARENTENA_RESGATADO_DIAS,
                    }), 403
            else:
                _, q_pass_al, _ = _verificar_quarentena_resgate_dias(post["created_at"], QUARENTENA_RESGATADO_DIAS)
            ficha_tr = _sanitizar_ficha_pet(ficha_trans_json)
            if eh_mt_al:
                ficha_tr["origem_maus_tratos"] = "sim"
                if post["maus_tratos_bo"]:
                    ficha_tr["maus_tratos_bo"] = str(post["maus_tratos_bo"])
            else:
                ficha_tr["origem_resgate_tutor"] = "sim"
            ficha_tr["dias_busca_tutor"] = str(max(QUARENTENA_RESGATADO_DIAS if token != ADMIN_TOKEN else 0, q_pass_al))
            ficha_tr["data_transicao_adocao"] = agora_iso[:10]
            ficha_trans_json = json.dumps(ficha_tr, ensure_ascii=False)
        fotos_exist_ado = _parse_carrossel_fotos(post["carrossel_fotos_json"], post["foto_url"], max_itens=4)
        foto_nova_ado = (data.get("foto_atual") or data.get("foto_url") or "").strip()[:350000]
        if foto_nova_ado and (foto_nova_ado.startswith("/static/") or foto_nova_ado.startswith("http") or foto_nova_ado.startswith("data:image/")):
            f_capa_a, _, f_json_a = _normalizar_fotos_pet_payload({"foto_url": foto_nova_ado}, fotos_existentes=fotos_exist_ado, limite=4)
            cur.execute("UPDATE alertas SET tipo = 'pet_adocao', status_pet = 'adocao', ativo = 1, sigiloso = 0, foto_url = ?, carrossel_fotos_json = ?, ficha_pet_json = ? WHERE id = ?", (f_capa_a, f_json_a, ficha_trans_json, alerta_id))
        else:
            cur.execute("UPDATE alertas SET tipo = 'pet_adocao', status_pet = 'adocao', ativo = 1, sigiloso = 0, ficha_pet_json = ? WHERE id = ?", (ficha_trans_json, alerta_id))
    elif acao == "resgatado":
        cur.execute("UPDATE alertas SET tipo = 'pet_resgatado', status_pet = 'resgatado', ativo = 1, sigiloso = 0 WHERE id = ?", (alerta_id,))
    elif acao == "memorial":
        desc_mem = (data.get("descricao") or data.get("observacoes") or "").strip()[:600]
        foto_mem = (data.get("foto_url") or "").strip()[:350000]
        if foto_mem and not (foto_mem.startswith("/static/") or foto_mem.startswith("http") or foto_mem.startswith("data:image/")):
            foto_mem = ""
        cur.execute("""
            UPDATE alertas
            SET tipo = 'pet_memorial', status_pet = 'memorial', ativo = 1, data_reencontro = ?,
                origem_reencontro = 'app_alerta_pet', contato = '', contato_avistador = '',
                descricao = CASE WHEN ? != '' THEN ? ELSE descricao END,
                foto_url = CASE WHEN ? != '' THEN ? ELSE foto_url END
            WHERE id = ?
        """, (agora_iso, desc_mem, desc_mem, foto_mem, foto_mem, alerta_id))
    elif acao == "excluir":
        cur.execute("UPDATE alertas SET ativo = 0 WHERE id = ?", (alerta_id,))
    elif acao == "reativar":
        cur.execute("UPDATE alertas SET ativo = 1 WHERE id = ?", (alerta_id,))
    else:
        conn.close()
        return jsonify({"error": "Ação inválida."}), 400

    if acao == "memorial":
        desc_mem_sync = (data.get("descricao") or data.get("observacoes") or "").strip()[:600]
        foto_mem_sync = (data.get("foto_url") or "").strip()[:350000]
        if foto_mem_sync and not (foto_mem_sync.startswith("/static/") or foto_mem_sync.startswith("http") or foto_mem_sync.startswith("data:image/")):
            foto_mem_sync = ""
        try:
            cur.execute("""
                UPDATE meus_pets
                SET status_ciclo = 'memorial', alerta_ativo_id = ?,
                    observacoes = CASE WHEN ? != '' THEN ? ELSE observacoes END,
                    foto_url = CASE WHEN ? != '' THEN ? ELSE foto_url END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE alerta_ativo_id = ?
            """, (alerta_id, desc_mem_sync, desc_mem_sync, foto_mem_sync, foto_mem_sync, alerta_id))
        except Exception:
            pass
    elif acao in ("encontrado", "adotado", "excluir"):
        try:
            cur.execute("""
                UPDATE meus_pets
                SET status_ciclo = CASE WHEN status_ciclo IN ('perdido', 'adocao') THEN 'seguro' ELSE status_ciclo END,
                    alerta_ativo_id = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE alerta_ativo_id = ?
            """, (alerta_id,))
        except Exception:
            pass

    comentario_fixado_id = None
    if acao in ("encontrado", "adotado") and (data.get("comentario_fixado") or "").strip():
        comentario_fixado_id = _registrar_comentario_fixado_tutor(cur, int(alerta_id), token, data.get("comentario_fixado"))

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"status": "ok", "alerta_id": alerta_id, "acao": acao, "comentario_fixado_id": comentario_fixado_id})


@app.route("/api/admin/alertas/<int:alerta_id>/validar-maus-tratos", methods=["POST"])
def api_admin_validar_maus_tratos(alerta_id):
    """Mesa Operacional (Setor 4): valida B.O./apreensao oficial de resgate de maus-tratos para liberar Adocao sem 15d."""
    data = request.get_json(silent=True) or {}
    val_req = 1 if data.get("validado", True) else 0
    conn = get_db()
    cur = conn.cursor()
    post = cur.execute("SELECT id, titulo, autor_token, entidade_tipo, entidade_id, resgate_origem, maus_tratos_bo, maus_tratos_validado FROM alertas WHERE id = ?", (alerta_id,)).fetchone()
    if not post:
        conn.close()
        return jsonify({"ok": False, "error": "Alerta não encontrado."}), 404
    if str(post["resgate_origem"] or "rua").strip().lower() != "maus_tratos":
        conn.close()
        return jsonify({"ok": False, "error": "Este alerta não é um resgate de maus-tratos."}), 400
    cur.execute("UPDATE alertas SET maus_tratos_validado = ? WHERE id = ?", (val_req, alerta_id))
    tok_dest = (post["autor_token"] or "").strip()
    if not tok_dest and post["entidade_tipo"] == "ong" and int(post["entidade_id"] or 0) > 0:
        o_r = cur.execute("SELECT admin_token FROM ongs WHERE id = ?", (int(post["entidade_id"]),)).fetchone()
        if o_r:
            tok_dest = (o_r["admin_token"] or "").strip()
    if val_req == 1 and tok_dest:
        try:
            agora_n = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            tit_m = f"B.O. Validado pela Mesa • {(post['titulo'] or 'Resgate Oficial').split('•')[0].strip()}"
            msg_m = (
                f"O registro oficial ({post['maus_tratos_bo'] or 'B.O.'}) foi conferido pela Mesa Operacional. "
                "Agora você já pode encaminhar o animal diretamente para Adoção Responsável em Minhas Publicações."
            )
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'maus_tratos_bo_validado', ?, ?, ?, ?, 0, ?)
            """, (tok_dest, tit_m, msg_m, f"mt_val:{alerta_id}", str(alerta_id), agora_n))
        except Exception:
            pass
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "alerta_id": alerta_id, "maus_tratos_validado": val_req})


@app.route("/api/reencontros/metricas", methods=["GET"])
def obter_metricas_reencontros():
    """
    Retorna o placar consolidado de vidas salvas e reuniões de famílias em Cascavel.
    Alimenta o marketing, slogans e a Mesa Operacional.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as total FROM alertas WHERE status_pet IN ('reencontrado', 'encontrado')")
    row_total = cur.fetchone()
    total = row_total["total"] if row_total else 0

    cur.execute("SELECT COUNT(*) as total_app FROM alertas WHERE status_pet IN ('reencontrado', 'encontrado') AND (origem_reencontro = 'app_alerta_pet' OR origem_reencontro = '')")
    row_app = cur.fetchone()
    total_app = row_app["total_app"] if row_app else 0

    cur.execute("""
        SELECT id, titulo, especie, bairro, feedback_reencontro, data_reencontro, foto_url 
        FROM alertas 
        WHERE status_pet IN ('reencontrado', 'encontrado')
        ORDER BY data_reencontro DESC, id DESC LIMIT 15
    """)
    depoimentos = [dict(r) for r in cur.fetchall()]
    conn.close()

    taxa = round((total_app / total * 100), 1) if total > 0 else 100.0
    return jsonify({
        "total_reencontrados": total,
        "taxa_app": taxa,
        "depoimentos": depoimentos
    })


@app.route("/api/pets/<int:pet_id>/adotar", methods=["GET"])
def obter_contato_adocao(pet_id):
    import urllib.parse
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, titulo, contato, consentimento_contato, bairro, cidade, tipo, status_pet FROM alertas WHERE id = ? AND ativo = 1", (pet_id,))
    pet = cur.fetchone()
    conn.close()
    if not pet:
        return jsonify({"error": "Pet não encontrado ou já adotado."}), 404
    p = dict(pet)
    # Fallback inteligente para demonstracao / Central Oficial Rigo Alerta Pet Brasil
    contato_num = (p.get("contato") or "").strip()
    if not contato_num or not p.get("consentimento_contato"):
        contato_num = "554598143263"
    msg = urllib.parse.quote(f"Olá! Vi o pet '{p.get('titulo')}' anunciado para adoção responsável no Alerta Pet Brasil. Gostaria de saber se ainda está disponível e como funciona o processo de adoção. 🐾")
    wa_url = f"https://wa.me/{contato_num}?text={msg}"
    return jsonify({"status": "ok", "whatsapp_url": wa_url, "titulo": p.get("titulo")})


@app.route("/api/pets/<int:pet_id>/status", methods=["POST"])
def atualizar_status_pet(pet_id):
    """Atualiza o ciclo de vida do pet (desaparecido -> avistado -> encontrado) em tempo real."""
    data = request.json or {}
    novo_status = data.get("status_pet", "desaparecido")
    subtipo = data.get("subtipo_evento", "")
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE alertas 
        SET status_pet = ?, subtipo_evento = ?
        WHERE id = ?
    """, (novo_status, subtipo, pet_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "pet_id": pet_id, "status_pet": novo_status})


@app.route("/api/testadores", methods=["GET"])
def listar_testadores():
    """Retorna a escala e rotas dos testadores de campo oficiais de Cascavel (Equipe Real)."""
    testadores = [
        {
            "id": "testador_01_rigo",
            "nome": "Rigo",
            "codigo": "TESTADOR-01",
            "funcao": "Direção Geral & Operações de Campo",
            "status": "online",
            "bairro_base": "Centro",
            "lat": -24.9570,
            "lng": -53.4580,
            "foto_url": "/static/testadores/rigo.png",
            "whatsapp": "554598143263",
            "rotas_frequentes": ["Av. Brasil", "Rua Paraná", "Rua Rio de Janeiro", "Centro"]
        },
        {
            "id": "testador_02_andre",
            "nome": "André",
            "codigo": "TESTADOR-02",
            "funcao": "Coordenação de Campo & Monitoramento",
            "status": "online",
            "bairro_base": "Coqueiral",
            "lat": -24.9490,
            "lng": -53.4760,
            "foto_url": "/static/testadores/andre.png",
            "whatsapp": "554598143263",
            "rotas_frequentes": ["Av. Brasil Oeste", "Presidente Kennedy", "Coqueiral", "Cancelli"]
        },
        {
            "id": "testador_03_irmao",
            "nome": "Irmão do Rigo",
            "codigo": "TESTADOR-03",
            "funcao": "Apoio Tático & Resposta Rápida",
            "status": "online",
            "bairro_base": "São Cristóvão",
            "lat": -24.9460,
            "lng": -53.4350,
            "foto_url": "/static/testadores/irmao.png",
            "whatsapp": "554598143263",
            "rotas_frequentes": ["Av. Brasil Leste", "São Cristóvão", "Pacaembu", "Região Leste"]
        }
    ]
    return jsonify({"ok": True, "testadores": testadores})


_DEMO_TARGET_POR_CIDADE = 24
_DEMO_MIN_UPGRADE_CIDADE = 20
_DEMO_TETO_POR_CIDADE = 42

_DEMO_TESTADOR_TUTORES = [
    ("Carlos Mendes (Teste)", "Região Central"),
    ("Mariana Costa (Teste)", "Bairro Próximo"),
    ("Rodrigo Alves (Teste)", "Vila Nova"),
    ("Beatriz Lima (Teste)", "Área Comercial"),
    ("Fernando Silva (Teste)", "Jardim Sul"),
    ("Camila Prado (Teste)", "Parque Central"),
    ("Lucas Ferreira (Teste)", "Centro Leste"),
    ("Patrícia Duarte (Teste)", "Av. Principal"),
    ("Gustavo Rocha (Teste)", "Praça Central"),
    ("Juliana Ribeiro (Teste)", "Setor Residencial"),
    ("Henrique Castro (Teste)", "Setor Norte"),
    ("Larissa Gomes (Teste)", "Jardim América"),
    ("Marcelo Nunes (Teste)", "Parque das Flores"),
    ("Renata Tavares (Teste)", "Zona Leste"),
    ("Eduardo Moreira (Teste)", "Jardim Paulista"),
    ("Vanessa Lopes (Teste)", "Vila Esperança"),
    ("Thiago Azevedo (Teste)", "Setor Oeste"),
    ("Tatiana Borges (Teste)", "Alameda Verde"),
    ("Bruno Cardoso (Teste)", "Bairro Universitário"),
    ("Aline Monteiro (Teste)", "Jardim Primavera"),
    ("Rafael Teixeira (Teste)", "Setor Sul"),
    ("Priscila Freitas (Teste)", "Parque Ecológico"),
    ("Diego Santana (Teste)", "Vila Horizonte"),
    ("Natália Barbosa (Teste)", "Mirante Sul"),
]

_CIDADES_DEMO_COORD_CACHE = {}

_DEMO_RING_DIST_ANG = [
    # Anel 1 (0..5): < 1 km ao redor do centro ou GPS do testador (Patinha Atenta imediata)
    (220, 25), (340, 110), (470, 195), (590, 285), (410, 65), (710, 240),
    # Anel 2 (6..13): 1.4 km - 3.2 km por regioes e bairros vizinhos
    (1450, 15), (2100, 60), (1750, 105), (2850, 150), (1600, 195), (2450, 240), (3150, 285), (1950, 330),
    # Anel 3 (14..23): 3.8 km - 7.4 km espalhados pela cidade inteira (Asa Sul <-> Asa Norte / outros setores)
    (4100, 0), (5600, 36), (4800, 72), (6900, 108), (4300, 144), (6200, 180), (7400, 216), (5100, 252), (6500, 288), (5400, 324),
    # Extra (24..29): Preenchimento intermediario para ate 30 pets na Mesa / micro-lote
    (3500, 22), (7100, 82), (2600, 142), (5900, 202), (4500, 262), (6700, 322),
]

_DEMO_TESTADOR_CATALOGO = [
    {
        "nome": "Thor",
        "especie": "Cachorro",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "Vira-lata Caramelo (SRD)",
        "cor": "Caramelo",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_01_caramelo_macho.jpg",
        "detalhes": "Muito dócil e esperto, usa gravatinha escura. Animal fictício criado perto de você para testar Mapa do Rastro, Marcar Onde Vi e Patinha Atenta.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "10 a 20 kg", "idade_faixa": "Adulto", "cor": "Caramelo", "pelagem": "Curta", "orelhas": "Semidobradas", "cauda": "Longa", "acessorio": "Gravata / lenço"},
        "rastro": [
            (210, 45, "Ponto de teste: Thor foi visto caminhando calmo próximo à esquina."),
            (430, 110, "Avistamento recente de teste seguindo na direção do bairro vizinho."),
        ],
    },
    {
        "nome": "Luna",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Siamês",
        "cor": "Creme",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gata_01_siamesa.jpg",
        "detalhes": "Gatinha de olhos azuis com lacinho rosa na orelha. Animal fictício de teste — clique em Mapa do Rastro ou Marcar Onde Vi para experimentar.",
        "ficha": {"raca_sel": "Siamês", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Creme", "cor_secundaria": "Marrom", "padrao_cor": "Pontas escuras", "pelagem": "Curta", "olhos": "Azuis", "acessorio": "Laço / fita"},
        "rastro": [
            (260, 215, "Avistamento de teste: Luna vista perto de um muro nesta rua."),
        ],
    },
    {
        "nome": "Mel",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Shih Tzu",
        "cor": "Branco",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_01_shih_tzu.jpg",
        "detalhes": "Cadelinha pequena branca e dourada com lacinho rosa no topete. Animal fictício para você testar avisos da Patinha Atenta na sua cidade.",
        "ficha": {"raca_sel": "Shih Tzu", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Branco", "cor_secundaria": "Caramelo", "padrao_cor": "Malhado", "pelagem": "Longa", "orelhas": "Caídas"},
        "rastro": [],
    },
    {
        "nome": "Chico",
        "especie": "Ave",
        "porte": "Pequeno",
        "sexo": "Macho",
        "raca": "Calopsita",
        "cor": "Amarelo",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/ave_01_calopsita_amarela.jpg",
        "detalhes": "Calopsita amarela mansa, costuma assobiar. Registro fictício para demonstrar o filtro Farejar e avisos por proximidade.",
        "ficha": {"raca_sel": "Calopsita", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Amarelo", "cor_secundaria": "Laranja", "padrao_cor": "Bicolor"},
        "rastro": [],
    },
    {
        "nome": "Pipoca",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Beagle",
        "cor": "Tricolor",
        "tipo": "pet_adocao",
        "status": "adocao",
        "foto": "/static/darkplanner_pets/cachorra_07_beagle.jpg",
        "detalhes": "Muito carinhosa e brincalhona, pronta para adoção responsável. Perfil fictício para testar o botão Quero Adotar.",
        "ficha": {"raca_sel": "Beagle", "peso_faixa": "5 a 10 kg", "idade_faixa": "Jovem", "cor": "Marrom", "cor_secundaria": "Branco", "padrao_cor": "Tricolor", "pelagem": "Curta", "orelhas": "Caídas", "castrado_status": "Castrado", "vacinado_status": "Vacinado"},
        "rastro": [],
    },
    {
        "nome": "Nina",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Dachshund",
        "cor": "Marrom",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_09_dachshund.jpg",
        "detalhes": "Dachshund chocolate de orelhas compridas. Animal fictício para ampliar sua experiência de teste no mapa.",
        "ficha": {"raca_sel": "Dachshund (Salsicha)", "peso_faixa": "5 a 10 kg", "idade_faixa": "Adulto", "cor": "Marrom", "pelagem": "Curta", "orelhas": "Caídas"},
        "rastro": [],
    },
    {
        "nome": "Amora",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Persa",
        "cor": "Creme",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gata_06_persa_creme.jpg",
        "detalhes": "Gatinha persa creme com lacinho amarelo. Registro fictício para teste do radar de proximidade.",
        "ficha": {"raca_sel": "Persa", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Creme", "pelagem": "Longa"},
        "rastro": [],
    },
    {
        "nome": "Max",
        "especie": "Cachorro",
        "porte": "Grande",
        "sexo": "Macho",
        "raca": "Pastor Alemão",
        "cor": "Preto e Caramelo",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_02_pastor_alemao.jpg",
        "detalhes": "Cão pastor dócil de porte grande com coleira escura. Animal fictício de teste espalhado nos bairros da cidade.",
        "ficha": {"raca_sel": "Pastor Alemão", "peso_faixa": "Acima de 20 kg", "idade_faixa": "Adulto", "cor": "Preto", "cor_secundaria": "Caramelo", "padrao_cor": "Bicolor", "pelagem": "Média", "orelhas": "Eretas"},
        "rastro": [
            (240, 30, "Avistamento de teste: Max visto próximo à avenida principal."),
            (510, 115, "Novo ponto de teste: Max seguiu sentido praça do bairro."),
        ],
    },
    {
        "nome": "Frajola",
        "especie": "Gato",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "SRD",
        "cor": "Preto",
        "tipo": "pet_adocao",
        "status": "adocao",
        "foto": "/static/darkplanner_pets/gato_01_frajola.jpg",
        "detalhes": "Gato preto e branco super dócil de gravatinha borboleta. Registro fictício para você simular interesse em adoção responsável.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Preto", "cor_secundaria": "Branco", "padrao_cor": "Bicolor", "pelagem": "Curta", "castrado_status": "Castrado", "vacinado_status": "Vacinado"},
        "rastro": [],
    },
    {
        "nome": "Mia",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "SRD",
        "cor": "Branco",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gata_02_branca.jpg",
        "detalhes": "Gata branca carinhosa de olhos claros. Perfil fictício para testar avisos por proximidade em vários pontos da cidade.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Branco", "pelagem": "Curta"},
        "rastro": [],
    },
    {
        "nome": "Bob",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Macho",
        "raca": "Pug",
        "cor": "Bege",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_06_pug.jpg",
        "detalhes": "Pug bege de focinho escuro, muito sociável. Animal fictício criado para testes de deslocamento com a Patinha Atenta.",
        "ficha": {"raca_sel": "Pug", "peso_faixa": "5 a 10 kg", "idade_faixa": "Adulto", "cor": "Caramelo", "pelagem": "Curta", "orelhas": "Semidobradas"},
        "rastro": [],
    },
    {
        "nome": "Bento",
        "especie": "Cachorro",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "Border Collie",
        "cor": "Preto",
        "tipo": "pet_adocao",
        "status": "adocao",
        "foto": "/static/darkplanner_pets/cachorro_04_border_collie.jpg",
        "detalhes": "Cão jovem muito inteligente e dócil. Registro fictício de demonstração para testes na plataforma.",
        "ficha": {"raca_sel": "Border Collie", "peso_faixa": "10 a 20 kg", "idade_faixa": "Jovem", "cor": "Preto", "cor_secundaria": "Branco", "padrao_cor": "Bicolor", "pelagem": "Média", "castrado_status": "Castrado"},
        "rastro": [],
    },
    {
        "nome": "Lola",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Poodle",
        "cor": "Branco",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_04_poodle.jpg",
        "detalhes": "Poodle branca tosada e muito mansa. Animal fictício posicionado na área urbana para testar alertas e o filtro Farejar.",
        "ficha": {"raca_sel": "Poodle", "peso_faixa": "5 a 10 kg", "idade_faixa": "Adulto", "cor": "Branco", "pelagem": "Cacheada", "orelhas": "Caídas"},
        "rastro": [],
    },
    {
        "nome": "Tom",
        "especie": "Gato",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "Azul Russo",
        "cor": "Cinza",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gato_03_russian_blue.jpg",
        "detalhes": "Gato cinza-azulado de pelo curto brilhante. Registro fictício para testar Mapa do Rastro nos setores intermediários.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Cinza", "pelagem": "Curta"},
        "rastro": [
            (250, 140, "Avistamento de teste: Tom visto descansando perto do portão."),
        ],
    },
    {
        "nome": "Zeus",
        "especie": "Cachorro",
        "porte": "Grande",
        "sexo": "Macho",
        "raca": "Husky Siberiano",
        "cor": "Cinza e Branco",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_07_husky_siberiano.jpg",
        "detalhes": "Husky de olhos claros e porte atlético. Animal fictício espalhado em bairros mais amplos para testar a Patinha em movimento.",
        "ficha": {"raca_sel": "Husky Siberiano", "peso_faixa": "Acima de 20 kg", "idade_faixa": "Adulto", "cor": "Cinza", "cor_secundaria": "Branco", "padrao_cor": "Bicolor", "pelagem": "Média", "orelhas": "Eretas", "olhos": "Azuis"},
        "rastro": [
            (280, 260, "Ponto de teste: Zeus foi avistado atravessando a via comercial."),
            (540, 320, "Ponto recente de teste: Zeus seguiu próximo ao parque do setor."),
        ],
    },
    {
        "nome": "Fred",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Macho",
        "raca": "Buldogue Francês",
        "cor": "Creme e Preto",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_03_buldogue_frances.jpg",
        "detalhes": "Buldogue francês simpático de orelhas eretas. Perfil fictício de teste espalhado pela cidade.",
        "ficha": {"raca_sel": "Buldogue Francês", "peso_faixa": "10 a 20 kg", "idade_faixa": "Adulto", "cor": "Creme", "pelagem": "Curta", "orelhas": "Eretas"},
        "rastro": [],
    },
    {
        "nome": "Theo",
        "especie": "Gato",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "SRD",
        "cor": "Laranja",
        "tipo": "pet_adocao",
        "status": "adocao",
        "foto": "/static/darkplanner_pets/gato_02_laranjinha.jpg",
        "detalhes": "Gato laranja simpático aguardando adoção responsável. Registro fictício de teste no aplicativo.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Laranja", "padrao_cor": "Rajado / Tigrado", "pelagem": "Curta", "castrado_status": "Castrado"},
        "rastro": [],
    },
    {
        "nome": "Bela",
        "especie": "Cachorro",
        "porte": "Grande",
        "sexo": "Fêmea",
        "raca": "Labrador",
        "cor": "Marrom",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_10_labradora_chocolate.jpg",
        "detalhes": "Labradora chocolate muito dócil que atende pelo nome. Animal fictício para experimentar busca e navegação pelo mapa.",
        "ficha": {"raca_sel": "Labrador", "peso_faixa": "Acima de 20 kg", "idade_faixa": "Adulto", "cor": "Marrom", "pelagem": "Curta", "orelhas": "Caídas"},
        "rastro": [],
    },
    {
        "nome": "Louro",
        "especie": "Ave",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "Papagaio",
        "cor": "Verde",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/ave_10_papagaio_domestico.jpg",
        "detalhes": "Papagaio verde falante e dócil. Registro fictício distribuído na cidade para testes de filtro e mapa.",
        "ficha": {"raca_sel": "Papagaio", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Verde", "cor_secundaria": "Amarelo"},
        "rastro": [],
    },
    {
        "nome": "Belinha",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "Spitz Alemão",
        "cor": "Branco",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_08_spitz_alemao.jpg",
        "detalhes": "Spitz alemão clarinha bem peluda e alegre. Registro fictício distribuído em outro setor da cidade para testes.",
        "ficha": {"raca_sel": "Spitz Alemão (Lulu)", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Branco", "pelagem": "Longa", "orelhas": "Eretas"},
        "rastro": [],
    },
    {
        "nome": "Ninhada Caramelo (4 Filhotes)",
        "especie": "Cachorro",
        "porte": "Pequeno",
        "sexo": "Misto",
        "raca": "SRD (Vira-lata)",
        "cor": "Caramelo",
        "tipo": "pet_adocao",
        "status": "adocao",
        "quantidade_adocao": 4,
        "foto": "/static/darkplanner_pets/ninhada_caes_01_gramado.jpg",
        "detalhes": "4 filhotinhos saudáveis vacinados aguardando adoção responsável. Ninhada fictícia para testar o fluxo de adoção.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Filhote", "cor": "Caramelo", "pelagem": "Curta", "vacinado_status": "Vacinado"},
        "rastro": [],
    },
    {
        "nome": "Toby",
        "especie": "Gato",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "SRD",
        "cor": "Marrom Rajado",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gato_05_tigrado_marrom.jpg",
        "detalhes": "Gato rajado marrom muito esperto com listras escuras. Animal fictício espalhado na cidade para testes da Patinha.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Marrom", "padrao_cor": "Rajado / Tigrado", "pelagem": "Curta"},
        "rastro": [],
    },
    {
        "nome": "Kiko",
        "especie": "Ave",
        "porte": "Pequeno",
        "sexo": "Macho",
        "raca": "Periquito",
        "cor": "Verde",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/ave_03_periquito_verde.jpg",
        "detalhes": "Periquito verde e amarelo acostumado com pessoas. Registro fictício para completar o mapa de testes na cidade.",
        "ficha": {"raca_sel": "Periquito", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Verde", "cor_secundaria": "Amarelo"},
        "rastro": [],
    },
    {
        "nome": "Ninhada Gatinhos (4 Filhotes)",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Misto",
        "raca": "SRD",
        "cor": "Tricolor",
        "tipo": "pet_adocao",
        "status": "adocao",
        "quantidade_adocao": 4,
        "foto": "/static/darkplanner_pets/ninhada_gatos_01_cesto.jpg",
        "detalhes": "4 gatinhos filhotes carinhosos prontos para ganhar um lar. Registro fictício de demonstração para testes.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Filhote", "cor": "Cinza", "padrao_cor": "Rajado / Tigrado", "pelagem": "Curta"},
        "rastro": [],
    },
    {
        "nome": "Sunny",
        "especie": "Cachorro",
        "porte": "Grande",
        "sexo": "Fêmea",
        "raca": "Golden Retriever",
        "cor": "Dourado",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorra_03_golden_retriever.jpg",
        "detalhes": "Golden retriever dourada super dócil. Animal fictício adicional para reforçar o radar local em diferentes bairros.",
        "ficha": {"raca_sel": "Golden Retriever", "peso_faixa": "Acima de 20 kg", "idade_faixa": "Adulto", "cor": "Dourado", "pelagem": "Longa", "orelhas": "Caídas"},
        "rastro": [],
    },
    {
        "nome": "Otto",
        "especie": "Cachorro",
        "porte": "Médio",
        "sexo": "Macho",
        "raca": "Schnauzer",
        "cor": "Cinza",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/cachorro_08_schnauzer.jpg",
        "detalhes": "Schnauzer cinza de barba clara e focinho aparado. Animal fictício para cobertura de bairros no aplicativo.",
        "ficha": {"raca_sel": "Schnauzer", "peso_faixa": "10 a 20 kg", "idade_faixa": "Adulto", "cor": "Cinza", "pelagem": "Média"},
        "rastro": [
            (240, 85, "Avistamento de teste: Otto visto próximo ao comércio local."),
        ],
    },
    {
        "nome": "Maju",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "SRD",
        "cor": "Tricolor",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gata_03_calico_tricolor.jpg",
        "detalhes": "Gata tricolor branca, preta e laranja bem mansa. Animal fictício adicional de cobertura por bairro.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Adulto", "cor": "Branco", "padrao_cor": "Tricolor", "pelagem": "Curta"},
        "rastro": [],
    },
    {
        "nome": "Nuvem",
        "especie": "Gato",
        "porte": "Pequeno",
        "sexo": "Fêmea",
        "raca": "SRD",
        "cor": "Cinza Rajado",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gata_08_cinza_tigrada.jpg",
        "detalhes": "Gata cinza rajada curiosa e dócil. Registro fictício complementar para testes de proximidade.",
        "ficha": {"raca_sel": "SRD (Vira-lata)", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Cinza", "padrao_cor": "Rajado / Tigrado", "pelagem": "Curta"},
        "rastro": [],
    },
    {
        "nome": "Simba",
        "especie": "Gato",
        "porte": "Grande",
        "sexo": "Macho",
        "raca": "Maine Coon",
        "cor": "Dourado Rajado",
        "tipo": "pet_perdido",
        "status": "desaparecido",
        "foto": "/static/darkplanner_pets/gato_09_maine_coon.jpg",
        "detalhes": "Gato peludo de porte grande e cauda fofa. Registro fictício para reforçar alertas em bairros afastados.",
        "ficha": {"raca_sel": "Maine Coon", "peso_faixa": "5 a 10 kg", "idade_faixa": "Adulto", "cor": "Caramelo", "padrao_cor": "Rajado / Tigrado", "pelagem": "Longa"},
        "rastro": [],
    },
    {
        "nome": "Zeca",
        "especie": "Ave",
        "porte": "Pequeno",
        "sexo": "Macho",
        "raca": "Agapornis",
        "cor": "Verde e Laranja",
        "tipo": "pet_adocao",
        "status": "adocao",
        "foto": "/static/darkplanner_pets/ave_07_agapornis_fisher.jpg",
        "detalhes": "Agapornis colorido bem ativo aguardando adoção responsável. Perfil fictício complementar no mapa de testes.",
        "ficha": {"raca_sel": "Agapornis", "peso_faixa": "Até 5 kg", "idade_faixa": "Jovem", "cor": "Verde", "cor_secundaria": "Laranja"},
        "rastro": [],
    },
]


def _get_sistema_flag(cur, chave, default=""):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sistema_flags (
            chave TEXT PRIMARY KEY,
            valor TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    row = cur.execute("SELECT valor FROM sistema_flags WHERE chave = ?", (chave,)).fetchone()
    return (row[0] if row and row[0] is not None else default)


def _set_sistema_flag(cur, chave, valor):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sistema_flags (
            chave TEXT PRIMARY KEY,
            valor TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        INSERT INTO sistema_flags (chave, valor)
        VALUES (?, ?)
        ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor
    """, (chave, str(valor)))


def _deslocar_coord_metros(lat_c, lng_c, dist_m, ang_graus):
    import math
    rad = math.radians(ang_graus)
    d_lat = (float(dist_m) / 111320.0) * math.sin(rad)
    cos_lat = max(0.3, math.cos(math.radians(float(lat_c))))
    d_lng = (float(dist_m) / (111320.0 * cos_lat)) * math.cos(rad)
    return round(float(lat_c) + d_lat, 6), round(float(lng_c) + d_lng, 6)


def _limpar_demo_ids_relacionados(cur, demo_ids):
    """Remove registros filhos/interacoes vinculados a alertas ficticios de testadores sem deixar orfaos."""
    if not demo_ids:
        return
    ph = ",".join("?" for _ in demo_ids)
    # Remove avistamentos denunciados ligados aos pais ou filhos demo
    child_ids = [
        r[0] for r in cur.execute(
            f"SELECT id FROM alertas WHERE pet_pai_id IN ({ph})",
            tuple(demo_ids),
        ).fetchall()
    ]
    all_ids = list(set(demo_ids + child_ids))
    ph_all = ",".join("?" for _ in all_ids)
    for tbl, col in (
        ("avistamentos_denuncias", "avistamento_id"),
        ("comentarios_pets", "alerta_id"),
        ("apoios_pets", "pet_id"),
        ("adocao_aceites", "pet_id"),
    ):
        try:
            cur.execute(f"DELETE FROM {tbl} WHERE {col} IN ({ph_all})", tuple(all_ids))
        except Exception:
            pass
    cur.execute(f"DELETE FROM alertas WHERE pet_pai_id IN ({ph})", tuple(demo_ids))
    cur.execute(f"DELETE FROM alertas WHERE id IN ({ph})", tuple(demo_ids))


def _inserir_lote_demo_testador(
    cur,
    cidade,
    estado,
    lat_centro,
    lng_centro,
    quantidade=24,
    tag_origem="gps",
    incluir_rastros=True,
    excluir_fotos=None,
    modo_anel="cidade",
):
    """Cria lote limpo de pets ficticios em aneis concentricos (de <1km ate ~7.4km) ou micro-anel GPS local (<900m)."""
    import random
    base_ts = int(time.time())
    agora_dt = datetime.now()
    cidade_limpa = (cidade or "Cascavel").strip()[:80] or "Cascavel"
    cidade_norm_val = normalizar_cidade_busca(cidade_limpa)
    uf_limpa = (estado or "BR").strip().upper()[:2] or "BR"
    criados = 0
    excluir_set = set(excluir_fotos or [])

    candidatos_idx = [
        idx for idx, item in enumerate(_DEMO_TESTADOR_CATALOGO)
        if item["foto"] not in excluir_set
    ]
    if modo_anel == "local_gps":
        # Para micro-lote GPS em outro bairro da cidade, prioriza reservas 24..29 antes de qualquer repeticao
        extras_livres = [idx for idx in candidatos_idx if idx >= 24]
        perdidos_livres = [idx for idx in candidatos_idx if idx < 24 and _DEMO_TESTADOR_CATALOGO[idx]["tipo"] == "pet_perdido"]
        demais = [idx for idx in range(len(_DEMO_TESTADOR_CATALOGO)) if idx not in candidatos_idx and _DEMO_TESTADOR_CATALOGO[idx]["tipo"] == "pet_perdido"]
        selecionados_idx = (extras_livres + perdidos_livres + demais)[:quantidade]
    else:
        if len(candidatos_idx) < quantidade:
            restante = [idx for idx in range(len(_DEMO_TESTADOR_CATALOGO)) if idx not in candidatos_idx]
            candidatos_idx.extend(restante)
        selecionados_idx = candidatos_idx[:quantidade]

    dists_local = [210, 340, 470, 580, 710, 820]
    angs_local = [15, 75, 135, 195, 255, 315]

    for pos, cat_idx in enumerate(selecionados_idx):
        tutor = _DEMO_TESTADOR_TUTORES[cat_idx % len(_DEMO_TESTADOR_TUTORES)]
        pet = _DEMO_TESTADOR_CATALOGO[cat_idx]
        token_tutor = f"demo_testador_{tag_origem}_{base_ts}_{cat_idx}_{random.randint(100, 999)}"
        dt_pet = (agora_dt - timedelta(minutes=max(5, (len(selecionados_idx) - pos) * 22))).strftime("%Y-%m-%d %H:%M:%S")

        cur.execute("""
            INSERT OR REPLACE INTO usuarios (autor_token, nome, whatsapp, bairro, cidade, estado, uf, tipo_perfil, created_at, updated_at)
            VALUES (?, ?, '', ?, ?, ?, ?, 'tutor', ?, ?)
        """, (token_tutor, tutor[0], f"{tutor[1]} • {cidade_limpa}", cidade_limpa, uf_limpa, uf_limpa, dt_pet, dt_pet))

        if modo_anel == "local_gps":
            dist_base = dists_local[pos % len(dists_local)]
            ang_base = angs_local[pos % len(angs_local)]
            jitter_d = random.randint(-30, 30)
        else:
            dist_base, ang_base = _DEMO_RING_DIST_ANG[cat_idx % len(_DEMO_RING_DIST_ANG)]
            jitter_d = random.randint(-45, 45) if dist_base < 1000 else random.randint(-180, 180)
        dist_m = max(140, dist_base + jitter_d)
        ang = ang_base + random.randint(-10, 10)
        p_lat, p_lng = _deslocar_coord_metros(lat_centro, lng_centro, dist_m, ang)

        titulo_alerta = f"{pet['nome']} • {pet['especie']}"
        desc = f"{pet['detalhes']} [EXPERIÊNCIA DE TESTE • ANIMAL FICTÍCIO]"
        ficha_str = json.dumps(pet.get("ficha") or {}, ensure_ascii=False)
        bairro_lbl = f"{tutor[1]} ({cidade_limpa})"
        prec_local = _resolver_precisao_local(pet["tipo"], pet["status"], "", None)

        cur.execute("""
            INSERT INTO alertas (
                tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
                peso, foto_url, contato, recompensa, consentimento_contato, autor_token, autor_nome,
                fonte_tipo, fonte_nome, especie, raca, cor, porte, status_pet, sexo, faixa_etaria,
                ficha_pet_json, precisao_local, ativo, created_at
            ) VALUES (?, 'pet', ?, ?, ?, ?, ?, ?, '', ?, ?, ?, 1, ?, '', '', 0, ?, ?, 'demo_testador', 'Experiência de Teste', ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """, (
            pet["tipo"], cidade_limpa, cidade_norm_val, uf_limpa, uf_limpa,
            titulo_alerta, desc, bairro_lbl, p_lat, p_lng,
            pet["foto"], token_tutor, tutor[0],
            pet["especie"], pet["raca"], pet["cor"], pet["porte"], pet["status"], pet["sexo"],
            (pet.get("ficha") or {}).get("idade_faixa", "Adulto"),
            ficha_str, prec_local, dt_pet
        ))
        novo_id = cur.lastrowid

        if pet.get("quantidade_adocao"):
            try:
                cur.execute("UPDATE alertas SET quantidade_adocao = ? WHERE id = ?", (int(pet["quantidade_adocao"]), novo_id))
            except Exception:
                pass

        if incluir_rastros and pet.get("rastro"):
            for r_idx, (r_dist, r_ang, r_obs) in enumerate(pet["rastro"], start=1):
                av_lat, av_lng = _deslocar_coord_metros(p_lat, p_lng, r_dist, r_ang)
                dt_av = (agora_dt - timedelta(minutes=max(4, (len(pet["rastro"]) - r_idx + 1) * 10))).strftime("%Y-%m-%d %H:%M:%S")
                av_tok = f"demo_testador_av_{tag_origem}_{base_ts}_{novo_id}_{r_idx}"
                cur.execute("""
                    INSERT INTO alertas (
                        tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
                        peso, foto_url, autor_token, fonte_tipo, fonte_nome,
                        especie, porte, status_pet, pet_pai_id, subtipo_evento, precisao_local, ativo, created_at
                    ) VALUES ('pet_avistado', 'pet', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 2, ?, ?, 'demo_testador', 'Experiência de Teste', ?, ?, 'avistado', ?, 'avistamento', 'exata', 1, ?)
                """, (
                    cidade_limpa, cidade_norm_val, uf_limpa, uf_limpa,
                    f"Avistado: {titulo_alerta}", f"{r_obs} [SIMULAÇÃO TESTE]", bairro_lbl, bairro_lbl,
                    av_lat, av_lng, pet["foto"], av_tok,
                    pet["especie"], pet["porte"], novo_id, dt_av
                ))
            _recalcular_ultimo_avistamento_pai_cur(cur, novo_id)

        criados += 1
    return criados


def _resolver_coord_demo_segura(cidade, estado="", f_clat=None, f_clng=None):
    cid_norm = normalizar_cidade_busca(cidade)
    est_limpo = (estado or "").strip().upper()[:2]
    cache_geo_k = f"{cid_norm}|{est_limpo}"
    if cache_geo_k in _CIDADES_DEMO_COORD_CACHE:
        return _CIDADES_DEMO_COORD_CACHE[cache_geo_k]

    lat_fb, lng_fb, cid_res, uf_res, _ = _resolver_coord_por_cidade(cidade, est_limpo)
    cid_lat, cid_lng = float(lat_fb), float(lng_fb)
    uf_res_cid = (uf_res or est_limpo or "BR").upper()[:2]
    coord_cidade_real_ok = not (cid_norm != "cascavel" and abs(cid_lat + 24.9555) < 0.02 and abs(cid_lng + 53.4550) < 0.02)
    if not coord_cidade_real_ok and f_clat not in (None, "") and f_clng not in (None, ""):
        try:
            fc_lat = float(f_clat or 0)
            fc_lng = float(f_clng or 0)
            if (-35.0 <= fc_lat <= 6.0) and (-75.0 <= fc_lng <= -30.0) and not (abs(fc_lat + 24.9555) < 0.02 and abs(fc_lng + 53.4550) < 0.02):
                cid_lat, cid_lng = fc_lat, fc_lng
                coord_cidade_real_ok = True
        except (TypeError, ValueError):
            pass
    if coord_cidade_real_ok:
        _CIDADES_DEMO_COORD_CACHE[cache_geo_k] = (cid_lat, cid_lng, uf_res_cid, True)
    return cid_lat, cid_lng, uf_res_cid, coord_cidade_real_ok


@app.route("/api/testador/experiencia_cidade", methods=["POST"])
def api_experiencia_cidade():
    """
    Ativa automaticamente a experiencia demonstrativa com pets ficticios espalhados pelos bairros da cidade
    (iniciando em <1km ate ~7.4km) apenas em cidades fora da cidade-piloto e sem alertas reais ativos.
    """
    data = request.json or {}
    cidade = (data.get("cidade") or "").strip()[:80]
    estado = (data.get("estado") or data.get("uf") or "").strip().upper()[:2]
    if not cidade:
        return jsonify({"ok": False, "error": "Cidade obrigatória."}), 400

    cid_norm = normalizar_cidade_busca(cidade)
    if not cid_norm or cid_norm == "cascavel":
        return jsonify({"ok": True, "status": "cidade_piloto", "criados": 0, "modo_demo": False})

    conn = get_db()
    cur = conn.cursor()

    if _get_sistema_flag(cur, "demo_testadores_desativado", "0") == "1":
        conn.close()
        return jsonify({"ok": True, "status": "desativado_producao", "criados": 0, "modo_demo": False})

    # 1. Se cidade estiver homologada/liberada ou ja tiver ao menos 1 pet REAL ativo, nunca injeta dados demo
    cid_lib = cur.execute(
        "SELECT 1 FROM cidades_liberadas WHERE cidade_norm = ? AND ativa = 1 LIMIT 1",
        (cid_norm,),
    ).fetchone()
    real_cnt = cur.execute("""
        SELECT COUNT(*) FROM alertas
        WHERE ativo = 1 AND pilar = 'pet' AND pet_pai_id IS NULL
          AND cidade_norm = ?
          AND COALESCE(fonte_tipo, '') != 'demo_testador'
          AND COALESCE(tipo, '') NOT IN ('pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
    """, (cid_norm,)).fetchone()[0]
    if cid_lib or int(real_cnt or 0) > 0:
        conn.close()
        return jsonify({"ok": True, "status": "cidade_com_dados_reais", "criados": 0, "modo_demo": False})

    # 2. Resolve coordenada real da cidade escolhida
    cid_lat, cid_lng, uf_res_cid, coord_cidade_real_ok = _resolver_coord_demo_segura(
        cidade, estado, data.get("cidade_lat"), data.get("cidade_lng")
    )
    uf_final = (estado or uf_res_cid or "BR").upper()[:2]

    # 3. Avalia se o GPS real pertence a mesma regiao da cidade selecionada (<= 45 km)
    tem_gps_req = bool(data.get("tem_gps"))
    try:
        lat_req = float(data.get("lat") or 0)
        lng_req = float(data.get("lng") or 0)
    except (TypeError, ValueError):
        lat_req, lng_req = 0.0, 0.0

    gps_valido = tem_gps_req and (-35.0 <= lat_req <= 6.0) and (-75.0 <= lng_req <= -30.0) and (abs(lat_req) > 0.01 or abs(lng_req) > 0.01)
    usar_gps_usuario = False
    if gps_valido:
        if coord_cidade_real_ok:
            dist_gps_cidade_m = haversine_m(lat_req, lng_req, cid_lat, cid_lng)
            if dist_gps_cidade_m <= 45000.0:
                usar_gps_usuario = True
                lat_c, lng_c = lat_req, lng_req
            else:
                usar_gps_usuario = False
                lat_c, lng_c = cid_lat, cid_lng
        else:
            usar_gps_usuario = True
            lat_c, lng_c = lat_req, lng_req
    else:
        lat_c, lng_c = cid_lat, cid_lng

    # 4. Carrega demo pets existentes e limpa inconsistencias >45km do centro real
    existentes = cur.execute("""
        SELECT id, tipo, status_pet, lat, lng, autor_token, foto_url
        FROM alertas
        WHERE ativo = 1 AND pilar = 'pet' AND pet_pai_id IS NULL
          AND fonte_tipo = 'demo_testador' AND cidade_norm = ?
        ORDER BY id DESC
    """, (cid_norm,)).fetchall()

    if coord_cidade_real_ok and existentes:
        mismatched_ids = [
            int(r["id"]) for r in existentes
            if haversine_m(cid_lat, cid_lng, float(r["lat"] or 0), float(r["lng"] or 0)) > 45000.0
        ]
        if mismatched_ids:
            _limpar_demo_ids_relacionados(cur, mismatched_ids)
            existentes = [r for r in existentes if int(r["id"]) not in set(mismatched_ids)]

    total_existentes = len(existentes)
    fotos_usadas = {str(r["foto_url"] or "") for r in existentes if r["foto_url"]}
    qtd_inserir = 0
    modo_anel_usar = "cidade"
    lat_insercao, lng_insercao = lat_c, lng_c

    if usar_gps_usuario:
        perdidos_no_raio = [
            r for r in existentes
            if (r["tipo"] == "pet_perdido" or r["status_pet"] == "desaparecido")
            and haversine_m(lat_c, lng_c, float(r["lat"] or 0), float(r["lng"] or 0)) <= 950.0
        ]

        # Se havia apenas um mini-lote antigo sem GPS e sem interacao (<10 pets) longe do GPS real, substitui para centralizar os 24 no GPS
        if data.get("substituir_sem_gps") and total_existentes < 10 and len(perdidos_no_raio) < 2:
            semgps_ids = [
                int(r["id"]) for r in existentes
                if str(r["autor_token"] or "").startswith("demo_testador_semgps_") or str(r["autor_token"] or "").startswith("demo_testador_cid_")
            ]
            if semgps_ids:
                ph_sg = ",".join("?" for _ in semgps_ids)
                com_interacao = set(
                    int(cr[0]) for cr in cur.execute(
                        f"SELECT DISTINCT alerta_id FROM comentarios_pets WHERE alerta_id IN ({ph_sg})",
                        tuple(semgps_ids),
                    ).fetchall()
                )
                semgps_limpar = [did for did in semgps_ids if did not in com_interacao]
                if semgps_limpar:
                    _limpar_demo_ids_relacionados(cur, semgps_limpar)
                    existentes = [r for r in existentes if int(r["id"]) not in set(semgps_limpar)]
                    total_existentes = len(existentes)
                    fotos_usadas = {str(r["foto_url"] or "") for r in existentes if r["foto_url"]}
                    perdidos_no_raio = [
                        r for r in existentes
                        if (r["tipo"] == "pet_perdido" or r["status_pet"] == "desaparecido")
                        and haversine_m(lat_c, lng_c, float(r["lat"] or 0), float(r["lng"] or 0)) <= 950.0
                    ]

        if total_existentes < _DEMO_MIN_UPGRADE_CIDADE:
            qtd_inserir = max(1, _DEMO_TARGET_POR_CIDADE - total_existentes)
            modo_anel_usar = "cidade"
            lat_insercao, lng_insercao = (lat_c, lng_c) if total_existentes == 0 else (cid_lat, cid_lng)
        elif len(perdidos_no_raio) >= 2:
            conn.commit()
            conn.close()
            return jsonify({"ok": True, "status": "ja_ativo_no_raio", "criados": 0, "total_cidade": total_existentes, "modo_demo": True, "usou_gps": True})
        elif total_existentes < _DEMO_TETO_POR_CIDADE:
            qtd_inserir = min(6, _DEMO_TETO_POR_CIDADE - total_existentes)
            modo_anel_usar = "local_gps"
            lat_insercao, lng_insercao = lat_c, lng_c
        else:
            conn.commit()
            conn.close()
            return jsonify({"ok": True, "status": "ja_ativo_cidade", "criados": 0, "total_cidade": total_existentes, "modo_demo": True, "usou_gps": True})

        tag_orig = "gps"
    else:
        if total_existentes >= _DEMO_MIN_UPGRADE_CIDADE:
            conn.commit()
            conn.close()
            return jsonify({"ok": True, "status": "ja_ativo_cidade", "criados": 0, "total_cidade": total_existentes, "modo_demo": True, "usou_gps": False})
        qtd_inserir = max(1, _DEMO_TARGET_POR_CIDADE - total_existentes)
        modo_anel_usar = "cidade"
        lat_insercao, lng_insercao = cid_lat, cid_lng
        tag_orig = "cid" if gps_valido else "semgps"

    criados = _inserir_lote_demo_testador(
        cur,
        cidade,
        uf_final,
        lat_insercao,
        lng_insercao,
        quantidade=qtd_inserir,
        tag_origem=tag_orig,
        incluir_rastros=True,
        excluir_fotos=fotos_usadas,
        modo_anel=modo_anel_usar,
    )
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "ok": True,
        "status": "criado",
        "criados": criados,
        "total_cidade": total_existentes + criados,
        "modo_demo": True,
        "usou_gps": usar_gps_usuario,
        "cidade": cidade,
        "uf": uf_final,
        "lat": lat_insercao,
        "lng": lng_insercao,
    })


def semear_todas_cidades_visitantes_demo(target_qtd=_DEMO_TARGET_POR_CIDADE, resetar_flag_desativado=False):
    """Garante ao menos 20-24 pets ficticios espalhados em todas as cidades nao-piloto com testadores/visitantes."""
    conn = get_db()
    cur = conn.cursor()
    if resetar_flag_desativado:
        _set_sistema_flag(cur, "demo_testadores_desativado", "0")
    elif _get_sistema_flag(cur, "demo_testadores_desativado", "0") == "1":
        conn.close()
        return {"ok": True, "pulado": True, "cidades_processadas": 0, "total_criados": 0, "detalhes": []}

    rows = cur.execute("""
        SELECT TRIM(cidade) AS cidade, TRIM(COALESCE(estado, '')) AS estado
        FROM dispositivos_visitantes
        WHERE COALESCE(TRIM(cidade), '') NOT IN ('', 'Tela Inicial', 'Tela Inicial (sem cidade)')
        UNION
        SELECT TRIM(cidade) AS cidade, TRIM(COALESCE(estado, uf, '')) AS estado
        FROM alertas
        WHERE ativo = 1 AND pilar = 'pet' AND fonte_tipo = 'demo_testador'
          AND COALESCE(TRIM(cidade), '') != ''
    """).fetchall()

    por_cid = {}
    for r in rows:
        cid_txt = str(r["cidade"] or "").strip()[:80]
        uf_txt = str(r["estado"] or "").strip().upper()[:2]
        cnorm = normalizar_cidade_busca(cid_txt)
        if not cnorm or cnorm == "cascavel" or cnorm == "tela inicial":
            continue
        if cnorm not in por_cid or (uf_txt and not por_cid[cnorm][1]):
            por_cid[cnorm] = (cid_txt, uf_txt)

    total_criados = 0
    detalhes = []
    for cnorm, (cid_txt, uf_txt) in sorted(por_cid.items()):
        cid_lib = cur.execute(
            "SELECT 1 FROM cidades_liberadas WHERE cidade_norm = ? AND ativa = 1 LIMIT 1",
            (cnorm,),
        ).fetchone()
        real_cnt = cur.execute("""
            SELECT COUNT(*) FROM alertas
            WHERE ativo = 1 AND pilar = 'pet' AND pet_pai_id IS NULL
              AND cidade_norm = ?
              AND COALESCE(fonte_tipo, '') != 'demo_testador'
              AND COALESCE(tipo, '') NOT IN ('pet_avistado', 'pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
        """, (cnorm,)).fetchone()[0]
        if cid_lib or int(real_cnt or 0) > 0:
            continue

        cid_lat, cid_lng, uf_res, coord_ok = _resolver_coord_demo_segura(cid_txt, uf_txt)
        if not coord_ok:
            continue

        existentes = cur.execute("""
            SELECT id, lat, lng, foto_url
            FROM alertas
            WHERE ativo = 1 AND pilar = 'pet' AND pet_pai_id IS NULL
              AND fonte_tipo = 'demo_testador' AND cidade_norm = ?
            ORDER BY id DESC
        """, (cnorm,)).fetchall()
        mismatched = [
            int(r["id"]) for r in existentes
            if haversine_m(cid_lat, cid_lng, float(r["lat"] or 0), float(r["lng"] or 0)) > 45000.0
        ]
        if mismatched:
            _limpar_demo_ids_relacionados(cur, mismatched)
            existentes = [r for r in existentes if int(r["id"]) not in set(mismatched)]

        if len(existentes) >= _DEMO_MIN_UPGRADE_CIDADE:
            continue

        faltam = max(1, int(target_qtd) - len(existentes))
        fotos_usadas = {str(r["foto_url"] or "") for r in existentes if r["foto_url"]}
        uf_final = (uf_txt or uf_res or "BR").upper()[:2]
        criados = _inserir_lote_demo_testador(
            cur,
            cid_txt,
            uf_final,
            cid_lat,
            cid_lng,
            quantidade=faltam,
            tag_origem="auto",
            incluir_rastros=True,
            excluir_fotos=fotos_usadas,
            modo_anel="cidade",
        )
        conn.commit()
        total_criados += criados
        detalhes.append({"cidade": cid_txt, "uf": uf_final, "criados": criados, "total": len(existentes) + criados})
        time.sleep(0.12)

    conn.close()
    if total_criados > 0:
        invalidar_cache_alertas()
    return {"ok": True, "cidades_processadas": len(detalhes), "total_criados": total_criados, "detalhes": detalhes}


def _agendar_aquecimento_demo_testadores():
    """Executa 1x em background apos boot do servidor para expandir cidades ativas de testadores para 24 pets."""
    import threading

    def _run():
        try:
            conn = get_db()
            cur = conn.cursor()
            if _get_sistema_flag(cur, "demo_testadores_desativado", "0") == "1":
                conn.close()
                return
            _ = _get_sistema_flag(cur, "demo_warmup_24_v1", "")
            cur.execute(
                "INSERT OR IGNORE INTO sistema_flags (chave, valor) VALUES ('demo_warmup_24_v1', 'running')"
            )
            claimed = cur.rowcount > 0
            conn.commit()
            conn.close()
            if not claimed:
                return
            res = semear_todas_cidades_visitantes_demo(target_qtd=_DEMO_TARGET_POR_CIDADE, resetar_flag_desativado=False)
            conn2 = get_db()
            cur2 = conn2.cursor()
            _set_sistema_flag(cur2, "demo_warmup_24_v1", f"done:{res.get('total_criados', 0)}")
            conn2.commit()
            conn2.close()
            if res.get("total_criados"):
                print(f"[DEMO TESTADORES] Warm-up concluido: +{res['total_criados']} pets em {res['cidades_processadas']} cidades.")
        except Exception as e:
            print("[DEMO TESTADORES] Warm-up ign:", e)

    t = threading.Timer(5.0, _run)
    t.daemon = True
    t.start()


@app.route("/api/testador/semear_cidades_visitantes", methods=["POST"])
def api_semear_cidades_visitantes():
    """Endpoint administrativo (Mesa TI) para semear/completar 24 pets em todas as cidades com testadores ativos."""
    res = semear_todas_cidades_visitantes_demo(target_qtd=_DEMO_TARGET_POR_CIDADE, resetar_flag_desativado=True)
    return jsonify(res)


@app.route("/api/testador/semear_cidade", methods=["POST"])
def api_semear_cidade():
    """
    Semeador Inteligente de Pets & Perfis Ficticios para Testadores (Mesa TI):
    Gera ate 30 ocorrencias ficticias em aneis pela cidade selecionada/geocodificada.
    """
    data = request.json or {}
    cidade = (data.get("cidade") or "Cascavel").strip()
    estado = (data.get("estado") or "").strip().upper()[:2]
    lat_raw = data.get("lat")
    lng_raw = data.get("lng")
    if lat_raw not in (None, "") and lng_raw not in (None, ""):
        lat_centro = float(lat_raw)
        lng_centro = float(lng_raw)
        uf_final = estado or "PR"
    else:
        lat_fb, lng_fb, cid_res, uf_res, _ = _resolver_coord_por_cidade(cidade, estado)
        lat_centro, lng_centro = float(lat_fb), float(lng_fb)
        uf_final = (estado or uf_res or "BR").upper()[:2]
        if cid_res:
            cidade = cid_res
    qtd = min(max(int(data.get("quantidade") or _DEMO_TARGET_POR_CIDADE), 1), 30)

    conn = get_db()
    cur = conn.cursor()
    _set_sistema_flag(cur, "demo_testadores_desativado", "0")
    existentes_fotos = {
        str(r[0] or "") for r in cur.execute(
            "SELECT foto_url FROM alertas WHERE ativo = 1 AND pilar = 'pet' AND pet_pai_id IS NULL AND fonte_tipo = 'demo_testador' AND cidade_norm = ?",
            (normalizar_cidade_busca(cidade),),
        ).fetchall() if r[0]
    }
    criados = _inserir_lote_demo_testador(
        cur,
        cidade,
        uf_final,
        lat_centro,
        lng_centro,
        quantidade=qtd,
        tag_origem="mesa",
        incluir_rastros=True,
        excluir_fotos=existentes_fotos,
        modo_anel="cidade",
    )
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "criados": criados, "cidade": cidade, "uf": uf_final, "lat": lat_centro, "lng": lng_centro})


@app.route("/api/testador/limpar_semeados", methods=["POST"])
def api_limpar_semeados():
    """Expurga todas as ocorrencias, rastros de teste e perfis ficticios gerados para testadores."""
    conn = get_db()
    cur = conn.cursor()
    _set_sistema_flag(cur, "demo_testadores_desativado", "1")
    demo_ids = [
        int(r[0]) for r in cur.execute(
            "SELECT id FROM alertas WHERE fonte_tipo = 'demo_testador' OR autor_token LIKE 'demo_testador_%'"
        ).fetchall()
    ]
    total_alertas = len(demo_ids)
    _limpar_demo_ids_relacionados(cur, demo_ids)
    cur.execute("DELETE FROM alertas WHERE fonte_tipo = 'demo_testador' OR autor_token LIKE 'demo_testador_%'")
    total_alertas += max(0, cur.rowcount)
    try:
        cur.execute("DELETE FROM notificacoes_usuario WHERE autor_token LIKE 'demo_testador_%'")
    except Exception:
        pass
    cur.execute("DELETE FROM usuarios WHERE autor_token LIKE 'demo_testador_%'")
    total_usuarios = cur.rowcount
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "alertas_removidos": total_alertas, "usuarios_removidos": total_usuarios})




@app.route("/api/denuncias/<int:alerta_id>/dossie", methods=["GET"])
def gerar_dossie_denuncia(alerta_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM alertas WHERE id = ?", (alerta_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Registro não encontrado"}), 404
    a = dict(row)
    dossie_texto = (
        f"🚨 DOSSIÊ DE REGISTRO — BEM-ESTAR ANIMAL (CASCAVEL/PR)\n"
        f"--------------------------------------------------\n"
        f"Tipo de Ocorrência: {a.get('titulo')}\n"
        f"Data/Hora: {a.get('created_at')}\n"
        f"Bairro: {a.get('bairro', 'Cascavel')}\n"
        f"Localização GPS: {a.get('lat')}, {a.get('lng')}\n"
        f"Localização Maps: https://maps.google.com/?q={a.get('lat')},{a.get('lng')}\n"
        f"Espécie/Porte: {a.get('especie', '')} ({a.get('porte', '')})\n"
        f"Relato dos Fatos:\n{a.get('descricao', 'Sem descrição adicional.')}\n"
        f"{'Foto registrada: ' + a.get('foto_url') if a.get('foto_url') else ''}\n"
        f"--------------------------------------------------\n"
        f"Órgãos Oficiais de Cascavel:\n"
        f"• SEMA / Bem-Estar Animal: Ouvidoria 156 / Atende.net\n"
        f"• Polícia Civil do Paraná (15ª SDP / Delegacia Cidadã): policiacivil.pr.gov.br\n"
        f"• Polícia Militar Ambiental (Força Verde): 190 ou 181"
    )
    return jsonify({
        "status": "ok",
        "id": alerta_id,
        "dossie_texto": dossie_texto,
        "links_oficiais": {
            "sema_ouvidoria": "https://cascavel.atende.net",
            "delegacia_cidada": "https://www.policiacivil.pr.gov.br",
            "pm_ambiental": "tel:190"
        }
    })


@app.route("/cartaz/<int:alerta_id>")
def ver_cartaz(alerta_id):
    """
    Cartaz Oficial de Utilidade Pública — Alerta Pet Brasil.
    Visualmente otimizado para abertura imediata no WhatsApp e redes sociais.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM alertas WHERE id = ? AND COALESCE(ativo, 1) = 1", (alerta_id,))
    row = cur.fetchone()
    conn.close()

    if not row:
        return """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Alerta Pet Brasil</title>
  <style>
    body { font-family: -apple-system, sans-serif; background: #09090b; color: #fff; text-align: center; padding: 40px 20px; }
    .card { background: #18181b; max-width: 420px; margin: 0 auto; padding: 30px; border-radius: 20px; border: 2px solid #27272a; }
    .btn { display: inline-block; background: #FED700; color: #000; font-weight: 800; padding: 12px 24px; border-radius: 999px; text-decoration: none; margin-top: 16px; }
    .btn-sec { display: inline-block; background: transparent; color: #E2E8F0; border: 1.5px solid #475569; font-weight: 700; padding: 10px 20px; border-radius: 999px; text-decoration: none; margin-top: 10px; font-size: 13px; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Alerta Concluído</h2>
    <p style="margin-top:10px; color:#a1a1aa;">Este registro foi marcado como localizado ou encerrado.</p>
    <a href="/" class="btn">Abrir Radar no Navegador</a><br>
    <a href="/baixar" class="btn-sec">Baixar Aplicativo Android</a>
  </div>
</body>
</html>""", 404

    a = dict(row)
    def _limpar_fone_cartaz(txt):
        s = re.sub(r"(\+?\d{1,3}[\s.\-]*)?(\(?\d{2}\)?[\s.\-]*)?(?:\b9[\s.\-]*)?\d{4,5}[\s.\-]*\d{4}\b", " ", str(txt or ""))
        s = re.sub(r"\b\d{10,13}\b", " ", s)
        s = re.sub(r"\b(?:whats(?:app)?|wpp|zap|fone|telefone|celular)\b\s*[:\-]?\s*", " ", s, flags=re.I)
        s = re.sub(r"\s{2,}", " ", s).strip()
        return re.sub(r"^[.,;:\-\s]+", "", s).strip()

    titulo_raw = _limpar_fone_cartaz(a.get("titulo") or "Alerta Pet") or "Alerta Pet"
    bairro_raw = _limpar_fone_cartaz(a.get("bairro") or "Cascavel") or "Cascavel"
    descricao_raw = _limpar_fone_cartaz(a.get("descricao") or "") or "Sem detalhes adicionais informados."
    titulo = html.escape(titulo_raw)
    bairro = html.escape(bairro_raw)
    descricao = html.escape(descricao_raw)
    status_pet = (a.get("status_pet") or "").lower()
    tipo = (a.get("tipo") or "").lower()
    foto_bruta = (a.get("foto_url") or "/static/logo_bolha_pura.png?v=60").strip()
    foto_url = foto_bruta if foto_bruta.startswith("http") else f"https://alerta-urbano-cascavel.onrender.com/{foto_bruta.lstrip('/')}"
    especie = html.escape(a.get("especie") or "")
    porte = html.escape(a.get("porte") or "")

    if status_pet == "desaparecido" or "perdido" in tipo:
        badge_bg = "#DC2626"
        badge_txt = "#FFFFFF"
        badge_label = "PET DESAPARECIDO"
        og_status = "Desaparecido"
    elif status_pet == "avistado" or "avistad" in tipo or "resgatado" in status_pet or "resgatado" in tipo:
        badge_bg = "#FED700"
        badge_txt = "#000000"
        badge_label = "ANIMAL AVISTADO / RESGATADO"
        og_status = "Resgatado / Avistado"
    elif "adocao" in tipo:
        badge_bg = "#009B3A"
        badge_txt = "#FFFFFF"
        badge_label = "ADOÇÃO RESPONSÁVEL"
        og_status = "Para Adoção"
    else:
        badge_bg = "#FED700"
        badge_txt = "#000000"
        badge_label = "COMUNICADO CÍVICO"
        og_status = "Alerta"

    og_title = f"{titulo} ({og_status} em Cascavel/PR)"
    og_desc = f"Bairro: {bairro}. Toque para ver a foto e avisar se você viu este animal no Alerta Pet Brasil."
    web_pet_url = f"https://alerta-urbano-cascavel.onrender.com/?ref_pet={alerta_id}"
    baixar_app_url = "https://alerta-urbano-cascavel.onrender.com/baixar"
    cartaz_url = f"https://alerta-urbano-cascavel.onrender.com/cartaz/{alerta_id}"

    porte_raw = (a.get("porte") or "").strip()
    especie_raw = (a.get("especie") or "").strip()
    linha_porte_especie = f"• Porte/Espécie: {porte_raw} • {especie_raw}\n" if (porte_raw or especie_raw) else ""

    # Mensagem WhatsApp limpa, profissional e funcionando em qualquer celular via web
    badge_label_limpa = badge_label
    msg_whatsapp = (
        f"*ALERTA PET BRASIL — CASCAVEL*\n"
        f"*{badge_label_limpa}*\n\n"
        f"• Pet: *{titulo_raw}*\n"
        f"• Bairro: {bairro_raw} (Cascavel/PR)\n"
        f"{linha_porte_especie}"
        f"• Informações: {descricao_raw}\n\n"
        f"Veja foto completa e avise no mapa pelo navegador:\n"
        f"{cartaz_url}"
    )
    msg_wa_encoded = urllib.parse.quote(msg_whatsapp)

    # Nenhum folder ou cartaz expõe número de telefone/WhatsApp: contato e avistamento 100% pelo aplicativo por segurança e transparência.
    btn_contato_html = f"""
    <div style="background:#FFFFFF; border:1.5px solid #15803D; border-radius:12px; padding:11px 12px; font-size:12px; line-height:1.45; color:#0F172A; font-weight:700; text-align:center;">
      <strong style="color:#15803D;">Sem telefone ou WhatsApp no folder:</strong> por segurança e transparência contra golpes, todo avistamento, encontro e conversa acontece exclusivamente por dentro do aplicativo.
    </div>
    <a href="{web_pet_url}" class="btn-action btn-tutor">
      Avise no Mapa ou Chat pelo Aplicativo
    </a>
    """

    tag_porte_html = f'<span class="tag-pill">{porte}</span>' if porte else ''
    tag_especie_html = f'<span class="tag-pill">{especie}</span>' if especie else ''
    tag_recompensa_html = ''

    html_content = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>{og_title}</title>
  
  <!-- OpenGraph WhatsApp & Redes Sociais -->
  <meta property="og:type" content="article">
  <meta property="og:title" content="{og_title}">
  <meta property="og:description" content="{og_desc}">
  <meta property="og:image" content="{foto_url}">
  <meta property="og:url" content="{cartaz_url}">
  <meta property="og:site_name" content="Alerta Pet Brasil">
  
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{og_title}">
  <meta name="twitter:description" content="{og_desc}">
  <meta name="twitter:image" content="{foto_url}">

  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: #0f172a;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: #0f172a;
      display: flex;
      flex-direction: column;
      align-items: center;
      min-height: 100vh;
      padding: 0 0 40px;
    }}
    .topbar {{
      width: 100%;
      background: #009B3A;
      padding: 12px 16px;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      color: #ffffff;
      box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }}
    .topbar img {{
      width: 32px;
      height: 32px;
      border-radius: 50%;
      border: 2px solid #FED700;
    }}
    .topbar-text {{
      display: flex;
      flex-direction: column;
      line-height: 1.15;
    }}
    .topbar-title {{ font-size: 15px; font-weight: 900; letter-spacing: 0.5px; }}
    .topbar-sub {{ font-size: 11px; font-weight: 700; color: #FED700; letter-spacing: 0.8px; }}

    .container {{
      width: 100%;
      max-width: 440px;
      padding: 16px 14px;
    }}
    
    .cartaz-box {{
      background: #FED700;
      border: 2.5px solid #000000;
      border-radius: 20px;
      overflow: hidden;
      box-shadow: 0 16px 40px rgba(0,0,0,0.5);
    }}
    .badge-status {{
      background: {badge_bg};
      color: {badge_txt};
      font-size: 13.5px;
      font-weight: 900;
      text-align: center;
      padding: 10px 14px;
      letter-spacing: 1px;
      border-bottom: 2px solid #000000;
    }}
    .photo-wrap {{
      width: 100%;
      height: 280px;
      background: #0F172A;
      overflow: hidden;
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .photo-wrap .blur-bg {{
      position: absolute;
      inset: -18px;
      background-image: url("{foto_url}");
      background-size: cover;
      background-position: center;
      filter: blur(26px) saturate(1.15) brightness(0.88);
      transform: scale(1.16);
      z-index: 1;
      display: none;
    }}
    .photo-wrap.is-contain .blur-bg {{
      display: block;
    }}
    .photo-wrap img {{
      position: relative;
      z-index: 2;
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: center 20%;
      display: block;
    }}
    .photo-wrap.is-contain img {{
      object-fit: contain;
      object-position: center center;
    }}
    .cartaz-body {{
      padding: 16px 16px 18px;
    }}
    .pet-name {{
      font-size: 24px;
      font-weight: 900;
      color: #000000;
      line-height: 1.15;
      text-align: center;
      margin-bottom: 4px;
    }}
    .pet-bairro {{
      font-size: 13px;
      font-weight: 800;
      color: #000000;
      text-align: center;
      opacity: 0.9;
      margin-bottom: 12px;
      letter-spacing: 0.6px;
    }}
    .tags-grid {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 6px;
      margin-bottom: 12px;
    }}
    .tag-pill {{
      background: #000000;
      color: #FED700;
      font-size: 11px;
      font-weight: 800;
      padding: 5px 10px;
      border-radius: 999px;
    }}
    .desc-box {{
      background: #FFFFFF;
      border: 1.5px solid #000000;
      border-radius: 12px;
      padding: 12px;
      font-size: 13px;
      line-height: 1.45;
      color: #0f172a;
      margin-bottom: 14px;
      font-weight: 500;
    }}

    .actions-wrap {{
      display: flex;
      flex-direction: column;
      gap: 9px;
    }}
    .btn-action {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      padding: 13px 18px;
      border-radius: 14px;
      text-decoration: none;
      font-size: 14px;
      font-weight: 900;
      border: 2px solid #000000;
      cursor: pointer;
      text-align: center;
      box-shadow: 0 4px 12px rgba(0,0,0,0.2);
      transition: transform 0.1s ease;
    }}
    .btn-action:active {{ transform: scale(0.98); }}
    .btn-tutor {{
      background: #22c55e;
      color: #FFFFFF;
      border-color: #15803d;
    }}
    .btn-whatsapp {{
      background: #000000;
      color: #FFFFFF;
    }}
    .btn-download {{
      background: #009B3A;
      color: #FFFFFF;
      border-color: #007028;
    }}
    
    .app-promo-card {{
      margin-top: 18px;
      background: #1e293b;
      border: 1px solid rgba(255,255,255,0.12);
      border-radius: 16px;
      padding: 16px;
      color: #ffffff;
      text-align: center;
    }}
    .app-promo-card h4 {{
      font-size: 14px;
      font-weight: 800;
      color: #FED700;
      margin-bottom: 6px;
    }}
    .app-promo-card p {{
      font-size: 12px;
      color: #cbd5e1;
      line-height: 1.4;
      margin-bottom: 12px;
    }}
    .btn-promo {{
      display: block;
      width: 100%;
      background: #FED700;
      color: #000000;
      font-size: 13.5px;
      font-weight: 900;
      padding: 12px 18px;
      border-radius: 12px;
      text-decoration: none;
      margin-bottom: 8px;
    }}
    .btn-promo-app {{
      display: block;
      width: 100%;
      background: #009B3A;
      color: #FFFFFF;
      font-size: 13px;
      font-weight: 800;
      padding: 11px 18px;
      border-radius: 12px;
      text-decoration: none;
    }}
  </style>
</head>
<body>

  <header class="topbar">
    <img src="/static/logo_bolha_pura.png?v=60" alt="Alerta Pet Brasil">
    <div class="topbar-text">
      <span class="topbar-title">ALERTA PET BRASIL</span>
      <span class="topbar-sub">CASCAVEL • PARANÁ</span>
    </div>
  </header>

  <main class="container">
    <article class="cartaz-box">
      <div class="badge-status">{badge_label}</div>
      <div class="photo-wrap" id="cartaz-photo-wrap">
        <div class="blur-bg"></div>
        <img src="{foto_url}" alt="{titulo}" onload="ajustarFotoCartaz(this)">
      </div>
      <script>
        function ajustarFotoCartaz(img) {{
          try {{
            if (!img || !img.naturalWidth || !img.naturalHeight) return;
            var wrap = document.getElementById('cartaz-photo-wrap');
            if (!wrap) return;
            var w = wrap.clientWidth || 380;
            var r = img.naturalWidth / img.naturalHeight;
            var h = 280;
            if (r < 0.88) h = Math.min(400, Math.max(280, Math.round(w / Math.max(r, 0.78))));
            else if (r <= 1.25) h = Math.min(350, Math.max(280, Math.round(w / Math.max(r, 0.96))));
            wrap.style.height = h + 'px';
            var boxR = w / h;
            if ((r < 0.92 && (boxR / r) > 1.12) || (r > 2.02 && (r / boxR) > 1.32)) {{
              wrap.classList.add('is-contain');
            }} else {{
              wrap.classList.remove('is-contain');
            }}
          }} catch (e) {{}}
        }}
      </script>
      <div class="cartaz-body">
        <h1 class="pet-name">{titulo}</h1>
        <div class="pet-bairro">BAIRRO {bairro.upper()} • CASCAVEL</div>

        <div class="tags-grid">
          {tag_porte_html}
          {tag_especie_html}
          {tag_recompensa_html}
        </div>

        <div class="desc-box">
          {descricao}
        </div>

        <div class="actions-wrap">
          {btn_contato_html}
          <a href="https://api.whatsapp.com/send?text={msg_wa_encoded}" class="btn-action btn-whatsapp">
            Compartilhar este Cartaz no WhatsApp
          </a>
        </div>
      </div>
    </article>

    <section class="app-promo-card">
      <h4>ALERTA PET BRASIL</h4>
      <p>Abra este caso direto no navegador (funciona em iPhone e Android sem instalar nada) ou baixe o aplicativo Android para receber alertas da Patinha Atenta na rua.</p>
      <a href="{web_pet_url}" class="btn-promo">Abrir Caso no Navegador (Sem Instalar)</a>
      <a href="{baixar_app_url}" class="btn-promo-app">Baixar Aplicativo Android (com a Patinha)</a>
    </section>
  </main>

</body>
</html>"""
    return html_content


# Inicializa/migra banco ao importar (compatível com Gunicorn no Render)


@app.route("/api/pets/<int:pet_id>/aceite-adocao", methods=["POST"])
def registrar_aceite_adocao(pet_id):
    """
    Registra o Aceite Digital Vinculante de Adoção Responsável:
    - Vincula adotante, pet, timestamp e hash cívico.
    - Suporte à Lei Federal 9.605/98 (Art. 32, §1º-A - Lei Sansão).
    """
    data = request.json or {}
    token = (data.get("autor_token") or "").strip()
    nome = (data.get("nome") or "Adotante Consciente").strip()[:100]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    ip_origem = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    
    conn = get_db()
    pet = conn.execute("SELECT * FROM alertas WHERE id = ? AND pilar = 'pet'", (pet_id,)).fetchone()
    if not pet:
        conn.close()
        return jsonify({"error": "Pet não encontrado"}), 404

    eh_resg_prot = (pet["tipo"] == "pet_resgatado") or (str(pet["status_pet"] or "").lower() == "resgatado")
    if eh_resg_prot:
        q_ok_prot, _, q_rest_prot = _verificar_quarentena_resgate_dias(pet["created_at"], QUARENTENA_RESGATADO_DIAS)
        conn.close()
        if not q_ok_prot:
            return jsonify({
                "error": (
                    f"Animal em busca prioritária pelo tutor (Art. 169 CP): faltam {q_rest_prot} dia(s) dos "
                    f"{QUARENTENA_RESGATADO_DIAS} dias obrigatórios antes de liberar pedidos de adoção."
                ),
                "quarentena_bloqueada": True,
                "dias_restantes": q_rest_prot,
                "minimo_dias": QUARENTENA_RESGATADO_DIAS,
            }), 403
        return jsonify({
            "error": "Este animal ainda está registrado como Resgatado. Aguarde o responsável encaminhá-lo para Adoção antes de enviar solicitação."
        }), 403

    eh_doacao_item = (pet["tipo"] == "doacao_equipamento") or (pet["status_pet"] in ("doacao", "doado"))

    import hashlib
    raw_str = f"{pet_id}-{token}-{datetime.now().isoformat()}-{ip_origem}"
    hash_curto = hashlib.sha256(raw_str.encode('utf-8')).hexdigest()[:8].upper()
    protocolo = f"AP-DOA-{hash_curto}" if eh_doacao_item else f"AP-CAND-{hash_curto}"

    if eh_doacao_item:
        tipo_moradia = (data.get("tipo_moradia") or "Doação Solidária").strip()[:80]
        seguranca_imovel = (data.get("seguranca_imovel") or "Retirada em local combinado").strip()[:80]
        criancas_casa = (data.get("criancas_casa") or "Não se aplica").strip()[:60]
        qtd_moradores = (data.get("qtd_moradores") or "Não se aplica").strip()[:60]
        outros_pets = (data.get("outros_pets") or "Não se aplica").strip()[:80]
        pets_castrados = "Não se aplica"
        pets_sociaveis = "Não se aplica"
        consenso_familiar = 1
    else:
        tipo_moradia = (data.get("tipo_moradia") or "").strip()[:80]
        seguranca_imovel = (data.get("seguranca_imovel") or "").strip()[:80]
        criancas_casa = (data.get("criancas_casa") or "").strip()[:60]
        qtd_moradores = (data.get("qtd_moradores") or "").strip()[:60]
        outros_pets = (data.get("outros_pets") or "").strip()[:80]
        pets_castrados = (data.get("pets_castrados") or "Não se aplica").strip()[:80]
        pets_sociaveis = (data.get("pets_sociaveis") or "Não se aplica").strip()[:80]
        consenso_familiar = 1 if data.get("consenso_familiar") else 0
        if not all([tipo_moradia, seguranca_imovel, criancas_casa, qtd_moradores, outros_pets]) or not consenso_familiar:
            conn.close()
            return jsonify({"error": "Preencha todas as informações do lar e confirme os 4 pilares da guarda responsável."}), 400

    cur = conn.cursor()
    cur.execute("""
        INSERT INTO adocao_aceites (
            pet_id, adotante_token, adotante_nome, adotante_whatsapp, ip_origem, protocolo_hash,
            tipo_moradia, seguranca_imovel, criancas_casa, qtd_moradores, outros_pets,
            pets_castrados, pets_sociaveis, consenso_familiar
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (pet_id, token, nome, whatsapp, ip_origem, protocolo, tipo_moradia, seguranca_imovel, criancas_casa, qtd_moradores, outros_pets, pets_castrados, pets_sociaveis, consenso_familiar))

    # FLUXO UNIFICADO NACIONAL (LGPD + ESCUDO ANTIGOLPE):
    # Envia o interesse diretamente para 'Minhas Notificações' do responsável!
    if eh_doacao_item:
        resumo_lar = (
            f"Interessado(a): {nome} • Protocolo: {protocolo}. "
            f"Combinou retirada solidária do item sem taxas, cobrança ou Pix antecipado."
        )[:1500]
        tit_evt = f"Interesse na Doação: {pet['titulo']}"
        fonte_evt = "Interessado na Doação"
        st_evt = "doacao_interesse"
        sub_evt = "interesse_doacao"
    else:
        esp_raw = str(pet["especie"] or "").lower()
        eh_cao_ou_gato = any(k in esp_raw for k in ("cachorr", "cão", "cao", "dog", "gato", "felin", "cat"))
        tem_detalhe_residente = (
            outros_pets.lower() not in ("nenhum outro animal", "não se aplica", "nao se aplica")
            and pets_castrados.lower() not in ("não se aplica", "nao se aplica", "")
        )
        clausula_txt = (
            "Assinou ciência da Lei Sansão nº 14.064/2020 (guarda responsável)."
            if eh_cao_ou_gato
            else "Assinou ciência da Lei Federal nº 9.605/98, Art. 32 (guarda responsável)."
        )
        resumo_lar = (
            f"Candidato(a): {nome} • Protocolo: {protocolo}. "
            f"Ambiente/Lar: {tipo_moradia} ({seguranca_imovel}). "
            f"Perfil: {qtd_moradores} ({criancas_casa}). "
            f"Outros animais: {outros_pets}"
            + (f" (Castrados: {pets_castrados} | Sociáveis: {pets_sociaveis})" if tem_detalhe_residente else "")
            + f". {clausula_txt}"
        )[:1500]
        tit_evt = f"Quero Adotar: {pet['titulo']}"
        fonte_evt = "Interessado em Adotar"
        st_evt = "adocao_interesse"
        sub_evt = "interesse_adocao"
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        INSERT INTO alertas (
            tipo, pilar, cidade, titulo, descricao, rua, bairro, lat, lng,
            peso, foto_url, autor_token, fonte_tipo, fonte_nome,
            especie, porte, status_pet, pet_pai_id, contato_avistador, avistador_nome,
            subtipo_evento, sigiloso, created_at
        )
        VALUES ('pet_interesse_adocao', 'pet', ?, ?, ?, ?, ?, ?, ?, 3, ?, ?, 'comunidade_pet', ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
    """, (
        pet["cidade"] or "Cascavel",
        tit_evt,
        resumo_lar,
        pet["rua"] or "",
        pet["bairro"] or "",
        float(pet["lat"] or 0),
        float(pet["lng"] or 0),
        pet["foto_url"] or "",
        token,
        fonte_evt,
        pet["especie"] or "",
        pet["porte"] or "",
        st_evt,
        pet_id,
        whatsapp,
        nome,
        sub_evt,
        agora,
    ))
    conn.commit()
    conn.close()
    
    return jsonify({
        "status": "ok",
        "protocolo": protocolo,
        "pet_id": pet_id,
        "pet_titulo": pet["titulo"]
    })


@app.route("/api/denuncias", methods=["GET", "POST"])
def gerenciar_denuncias_publicacoes():
    """
    Registra e lista denúncias de publicações no Alerta Pet Brasil
    para fiscalização imediata pela moderação/mesa do Rigo.
    """
    arquivo_denuncias = os.path.join(os.path.dirname(__file__), "denuncias_moderacao.json")
    if request.method == "POST":
        try:
            data = request.get_json(force=True) or {}
            pet_id = int(data.get("pet_id", 0))
            motivo = str(data.get("motivo", "")).strip()[:1000]
            autor_nome = str(data.get("autor_nome", "Anônimo")).strip()[:100]
            autor_tipo = str(data.get("autor_tipo", "Tutor")).strip()[:30]
            den_autor_tok = str(data.get("autor_token") or "").strip()[:120]
            tipo_den = str(data.get("tipo_denuncia") or "geral").strip().lower()[:40]
            try:
                alerta_orig_id = int(data.get("alerta_original_id") or 0)
            except (TypeError, ValueError):
                alerta_orig_id = 0
            if not pet_id or not motivo:
                return jsonify({"status": "error", "message": "ID do animal e motivo são obrigatórios."}), 400
            
            # Buscar dados completos do pet denunciado e lastro do anunciante para eventual auditoria/polícia
            ip_den = _obter_ip_cliente()
            conn = get_db()
            cur = conn.cursor()
            cur.execute("""
                SELECT id, titulo, autor_nome, autor_token, bairro, cidade, estado, uf, especie, lat, lng,
                       COALESCE(ip_criacao, '') AS ip_criacao
                FROM alertas WHERE id = ?
            """, (pet_id,))
            row = cur.fetchone()
            pet_titulo = row["titulo"] if row else f"Pet #{pet_id}"
            pet_autor = row["autor_nome"] if row else "Desconhecido"
            pet_autor_tok = (row["autor_token"] if row else "") or ""
            pet_bairro = row["bairro"] if row else "Cascavel"
            pet_cidade = row["cidade"] if row else "Cascavel"
            pet_estado = row["estado"] if row else "PR"
            pet_especie = row["especie"] if row else ""
            susp_ip = (row["ip_criacao"] if row else "") or ""
            susp_email = ""
            if pet_autor_tok:
                ur_s = cur.execute(
                    "SELECT COALESCE(email, '') AS email, COALESCE(ip_cadastro, '') AS ip_cad, COALESCE(ip_ultimo_acesso, '') AS ip_ult FROM usuarios WHERE autor_token = ?",
                    (pet_autor_tok,),
                ).fetchone()
                if ur_s:
                    susp_email = (ur_s["email"] or "").strip()
                    susp_ip = susp_ip or (ur_s["ip_ult"] or ur_s["ip_cad"] or "")

            tipo_alerta_den = "pet_denuncia_golpe" if tipo_den == "clone_falso_tutor" else "pet_denuncia_moderacao"
            tit_den_al = f"Denúncia Anúncio Clonado #{pet_id}: {pet_titulo}" if tipo_den == "clone_falso_tutor" else f"Denúncia Card #{pet_id}: {pet_titulo}"
            desc_den_al = (
                f"{motivo}"
                + (f" | Anúncio original do tutor: #{alerta_orig_id}" if alerta_orig_id else "")
                + (f" | Conta suspeita IP: {susp_ip}" if susp_ip else "")
            )[:600]
            agora_den = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.execute("""
                INSERT INTO alertas (
                    tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
                    peso, foto_url, contato, recompensa, link_noticia, autor_token, autor_nome,
                    fonte_tipo, fonte_nome, severidade, consentimento_contato, sigiloso, orgao_destino,
                    denunciante_nome, denunciante_whatsapp, infrator_nome, status_denuncia,
                    ip_criacao, clone_alerta_ref_id, created_at
                )
                VALUES (?, 'pet', ?, ?, ?, ?, ?, ?, '', ?, ?, ?, 1, '', '', '', '', ?, ?, 'denuncia_app', 'Denúncia App', 'alta', 0, 1, 'Moderacao', ?, '', ?, 'nova', ?, ?, ?)
            """, (
                tipo_alerta_den, pet_cidade, normalizar_cidade_busca(pet_cidade), pet_estado, pet_estado,
                tit_den_al[:120], desc_den_al, pet_bairro,
                float(row["lat"] or -24.9555) if row else -24.9555,
                float(row["lng"] or -53.4550) if row else -53.4550,
                den_autor_tok, autor_nome, autor_nome, pet_autor, ip_den, alerta_orig_id, agora_den,
            ))
            if tipo_den == "clone_falso_tutor":
                _registrar_log_clonagem(
                    cur,
                    "denuncia_clone",
                    alerta_original_id=alerta_orig_id,
                    alerta_suspeito_id=pet_id,
                    autor_token=pet_autor_tok,
                    autor_nome=pet_autor,
                    autor_email=susp_email,
                    autor_ip=susp_ip,
                    motivo=motivo,
                    titulo_tentado=pet_titulo,
                    especie=pet_especie,
                    cidade=pet_cidade,
                    payload_resumo=json.dumps({
                        "denunciante_token": den_autor_tok,
                        "denunciante_nome": autor_nome,
                        "denunciante_ip": ip_den,
                        "alerta_original_id": alerta_orig_id,
                    }, ensure_ascii=False),
                )
            conn.commit()
            conn.close()
            invalidar_cache_alertas()

            registro = {
                "id": int(time.time() * 1000),
                "pet_id": pet_id,
                "tipo_denuncia": tipo_den,
                "alerta_original_id": alerta_orig_id,
                "pet_titulo": pet_titulo,
                "pet_autor": pet_autor,
                "pet_bairro": pet_bairro,
                "autor_suspeito_ip": susp_ip,
                "autor_suspeito_email": susp_email,
                "motivo": motivo,
                "denunciante_nome": autor_nome,
                "denunciante_tipo": autor_tipo,
                "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "status": "pendente"
            }

            lista = []
            if os.path.exists(arquivo_denuncias):
                try:
                    with open(arquivo_denuncias, "r", encoding="utf-8") as f:
                        lista = json.load(f)
                except Exception:
                    lista = []
            lista.insert(0, registro)
            with open(arquivo_denuncias, "w", encoding="utf-8") as f:
                json.dump(lista, f, ensure_ascii=False, indent=2)

            return jsonify({"status": "ok", "message": "Denúncia registrada com sucesso para análise da moderação."})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500
    else:
        # GET: Retorna denúncias para a mesa
        if os.path.exists(arquivo_denuncias):
            try:
                with open(arquivo_denuncias, "r", encoding="utf-8") as f:
                    lista = json.load(f)
                return jsonify({"status": "ok", "denuncias": lista})
            except Exception:
                pass
        return jsonify({"status": "ok", "denuncias": []})


init_db()
_agendar_aquecimento_demo_testadores()



# =============================================================================
# EXPANSÃO NACIONAL (DIRETRIZ 19 RIGO): CIDADES LIBERADAS, LEADS E DENÚNCIAS MESA
# =============================================================================
def normalizar_chave_cidade(texto):
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.split())


_IBGE_POR_UF_CACHE = None


def _carregar_base_ibge():
    global _IBGE_POR_UF_CACHE
    if _IBGE_POR_UF_CACHE is not None:
        return _IBGE_POR_UF_CACHE
    ibge_path = os.path.join(BASE_DIR, "static", "municipios_ibge.json")
    mapa = {}
    try:
        with open(ibge_path, "r", encoding="utf-8") as f:
            bruto = json.load(f)
        for uf, lista in (bruto or {}).items():
            uf_up = str(uf or "").strip().upper()
            mapa[uf_up] = {normalizar_chave_cidade(c): str(c).strip() for c in (lista or []) if str(c).strip()}
    except Exception:
        mapa = {}
    _IBGE_POR_UF_CACHE = mapa
    return _IBGE_POR_UF_CACHE


def validar_cidade_uf_ibge(cidade, uf):
    """Valida se cidade e UF correspondem exatamente a um município oficial brasileiro segundo o IBGE."""
    base = _carregar_base_ibge()
    uf_limpo = str(uf or "").strip().upper()
    cid_raw = " ".join(str(cidade or "").strip().split())
    if not uf_limpo or uf_limpo not in base:
        return False, None, None, "Estado (UF) inválido. Selecione uma das 27 unidades federativas oficiais do Brasil."
    if not cid_raw:
        return False, None, None, "Informe o nome da cidade."
    cid_norm = normalizar_chave_cidade(cid_raw)
    oficial = base[uf_limpo].get(cid_norm)
    if not oficial:
        return False, None, None, f'A cidade "{cid_raw}" não existe no estado {uf_limpo} segundo o cadastro oficial do IBGE. Escolha uma cidade válida deste estado.'
    return True, oficial, uf_limpo, None


_CASCAVEL_GRAFO_CACHE = None


def _carregar_grafo_cascavel():
    global _CASCAVEL_GRAFO_CACHE
    if _CASCAVEL_GRAFO_CACHE is not None:
        return _CASCAVEL_GRAFO_CACHE
    import gzip
    path_gz = os.path.join(BASE_DIR, "static", "cascavel_ruas.json.gz")
    if not os.path.exists(path_gz):
        _CASCAVEL_GRAFO_CACHE = {}
        return _CASCAVEL_GRAFO_CACHE
    with gzip.open(path_gz, "rb") as f:
        raw = json.loads(f.read().decode("utf-8"))
    nodes = {int(k): v for k, v in (raw.get("nodes") or {}).items()}
    ways = raw.get("ways") or []
    node_streets = {}
    street_adj = {}
    segments = []
    for w in ways:
        nome = (w.get("n") or "").strip()
        sn = normalizar_chave_cidade(nome)
        nd = w.get("nd") or []
        for i, nid in enumerate(nd):
            node_streets.setdefault(nid, {})[sn] = nome
            if i > 0:
                u, v = nd[i - 1], nid
                street_adj.setdefault((sn, u), set()).add(v)
                street_adj.setdefault((sn, v), set()).add(u)
                if u in nodes and v in nodes:
                    segments.append((u, v, nome, sn))
    # Grade espacial simples (celulas ~300m) para busca O(1) instantânea por segmento mais próximo
    grid = {}
    for idx, (u, v, _, _) in enumerate(segments):
        lat1, lng1 = nodes[u]
        lat2, lng2 = nodes[v]
        cy1, cy2 = int(round(min(lat1, lat2) / 0.003)), int(round(max(lat1, lat2) / 0.003))
        cx1, cx2 = int(round(min(lng1, lng2) / 0.003)), int(round(max(lng1, lng2) / 0.003))
        for cy in range(cy1, cy2 + 1):
            for cx in range(cx1, cx2 + 1):
                grid.setdefault((cy, cx), []).append(idx)
    _CASCAVEL_GRAFO_CACHE = {
        "nodes": nodes,
        "node_streets": node_streets,
        "street_adj": street_adj,
        "segments": segments,
        "grid": grid,
    }
    return _CASCAVEL_GRAFO_CACHE


def _formatar_texto_cruzamento_ruas(c1, c2=None):
    if c1 and c2:
        c1s, c2s = c1.strip(), c2.strip()
        if c1s.lower().startswith("rua ") and c2s.lower().startswith("rua "):
            return f"entre as ruas {c1s[4:].strip()} e {c2s[4:].strip()}"
        return f"entre {c1s} e {c2s}"
    if c1:
        return f"cruzamento com {c1.strip()}"
    return ""


def resolver_quadra_cascavel(lat, lng):
    """Dado (lat, lng) em Cascavel-PR, identifica exatamente a rua e os 2 cruzamentos laterais da quadra."""
    import math
    from collections import deque
    grafo = _carregar_grafo_cascavel()
    if not grafo or not grafo.get("segments"):
        return None
    nodes = grafo["nodes"]
    node_streets = grafo["node_streets"]
    street_adj = grafo["street_adj"]
    segments = grafo["segments"]
    grid = grafo["grid"]

    coslat = math.cos(math.radians(lat))
    def _dist_m(lat1, lng1, lat2, lng2):
        return math.hypot((lat2 - lat1) * 111320.0, (lng2 - lng1) * 111320.0 * coslat)

    def _seg_dist(u, v):
        lat1, lng1 = nodes[u]
        lat2, lng2 = nodes[v]
        px = (lng - lng1) * 111320.0 * coslat
        py = (lat - lat1) * 111320.0
        ax = (lng2 - lng1) * 111320.0 * coslat
        ay = (lat2 - lat1) * 111320.0
        l2 = ax * ax + ay * ay
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, (px * ax + py * ay) / l2))
        return math.hypot(t * ax - px, t * ay - py), ax, ay

    cy0 = int(round(lat / 0.003))
    cx0 = int(round(lng / 0.003))
    cand_idxs = set()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cand_idxs.update(grid.get((cy0 + dy, cx0 + dx), ()))
    if not cand_idxs:
        return None

    best = None
    for idx in cand_idxs:
        u, v, nome, sn = segments[idx]
        d, ax, ay = _seg_dist(u, v)
        if best is None or d < best[0]:
            best = (d, nome, sn, u, v, ax, ay)
    if not best or best[0] > 180.0:
        return None

    _, rua, rua_norm, u, v, ax, ay = best

    def _buscar_lado(start_nid, blocked_nid):
        q = deque([(start_nid, 0.0)])
        vis = {blocked_nid, start_nid}
        while q:
            cur, acc = q.popleft()
            st_map = node_streets.get(cur, {})
            outras = [nm for s_key, nm in st_map.items() if s_key != rua_norm]
            if outras:
                return outras[0], acc
            if acc > 550.0:
                continue
            for nxt in street_adj.get((rua_norm, cur), ()):
                if nxt not in vis and nxt in nodes:
                    vis.add(nxt)
                    step = _dist_m(nodes[cur][0], nodes[cur][1], nodes[nxt][0], nodes[nxt][1])
                    q.append((nxt, acc + step))
        return None, 9999.0

    c1, _ = _buscar_lado(u, v)
    c2, _ = _buscar_lado(v, u)

    # Fallback complementar para avenidas de pista dupla se um lado terminou em retorno sem no compartilhado
    if (not c1 or not c2) and (ax or ay):
        mag = math.hypot(ax, ay) or 1.0
        tx, ty = ax / mag, ay / mag
        pos_list, neg_list = [], []
        for idx in cand_idxs:
            su, sv, snome, ssn = segments[idx]
            if ssn == rua_norm:
                continue
            for nid in (su, sv):
                nlat, nlng = nodes[nid]
                vx = (nlng - lng) * 111320.0 * coslat
                vy = (nlat - lat) * 111320.0
                proj = vx * tx + vy * ty
                perp = abs(-vx * ty + vy * tx)
                dist = math.hypot(vx, vy)
                if perp <= 35.0 and dist <= 450.0:
                    if proj < -5.0:
                        neg_list.append((dist, snome))
                    elif proj > 5.0:
                        pos_list.append((dist, snome))
        if not c1 and neg_list:
            neg_list.sort(key=lambda x: x[0])
            c1 = neg_list[0][1]
        if not c2 and pos_list:
            pos_list.sort(key=lambda x: x[0])
            for _, cand_n in pos_list:
                if not c1 or normalizar_chave_cidade(cand_n) != normalizar_chave_cidade(c1):
                    c2 = cand_n
                    break

    if c1 and c2 and normalizar_chave_cidade(c1) == normalizar_chave_cidade(c2):
        c2 = None
    cruzamento = _formatar_texto_cruzamento_ruas(c1, c2)
    return {"rua": rua, "cruzamento": cruzamento, "cruzamento_1": c1 or "", "cruzamento_2": c2 or ""}


@app.route("/api/geo/quadra-urbana", methods=["GET"])
def api_geo_quadra_urbana():
    """Retorna rua e cruzamento entre transversais exatos da quadra em Cascavel-PR via grafo local OSM."""
    try:
        lat = float(request.args.get("lat") or 0)
        lng = float(request.args.get("lng") or 0)
    except Exception:
        return jsonify({"ok": False, "error": "Coordenadas inválidas."}), 400
    if not lat or not lng:
        return jsonify({"ok": False, "error": "GPS não informado."}), 400
    res = resolver_quadra_cascavel(lat, lng)
    if not res:
        return jsonify({"ok": False}), 200
    return jsonify({"ok": True, **res})


def geocodificar_cidade_nominatim(cidade, uf=""):
    import urllib.request, urllib.parse
    try:
        q = f"{cidade}, {uf}, Brasil" if uf else f"{cidade}, Brasil"
        url = "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" + urllib.parse.quote(q)
        req = urllib.request.Request(url, headers={"User-Agent": "AlertaPetBrasil/3.0 (contato@alertapetbrasil.com.br)"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            arr = json.loads(resp.read().decode("utf-8"))
            if arr and len(arr) > 0:
                return float(arr[0]["lat"]), float(arr[0]["lon"])
    except Exception:
        pass
    return -24.9555, -53.4552


@app.route("/api/cidades/liberadas", methods=["GET"])
def api_listar_cidades_liberadas():
    conn = get_db()
    cur = conn.cursor()
    apenas_ativas = request.args.get("todas", "") != "1"
    if apenas_ativas:
        cur.execute("SELECT * FROM cidades_liberadas WHERE ativa = 1 ORDER BY id ASC")
    else:
        cur.execute("SELECT * FROM cidades_liberadas ORDER BY ativa DESC, id ASC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({"status": "ok", "cidades": rows})


@app.route("/api/cidades/status", methods=["GET"])
def api_status_cidade():
    cidade = (request.args.get("cidade") or "Cascavel").strip()
    uf = (request.args.get("uf") or "").strip().upper()
    cid_norm = normalizar_chave_cidade(cidade)

    conn = get_db()
    cur = conn.cursor()
    if uf:
        cur.execute("SELECT * FROM cidades_liberadas WHERE cidade_norm = ? AND UPPER(uf) = ? AND ativa = 1", (cid_norm, uf))
    else:
        cur.execute("SELECT * FROM cidades_liberadas WHERE cidade_norm = ? AND ativa = 1", (cid_norm,))
    row = cur.fetchone()
    if not row:
        cur.execute("SELECT * FROM cidades_liberadas WHERE cidade_norm = ? AND ativa = 1", (cid_norm,))
        row = cur.fetchone()

    # Contar quantos pets ativos existem nessa cidade
    cur.execute("SELECT cidade FROM alertas WHERE ativo = 1 AND pilar = 'pet' AND COALESCE(sigiloso, 0) = 0")
    total_pets_cidade = sum(1 for r in cur.fetchall() if normalizar_chave_cidade(r["cidade"] or "Cascavel") == cid_norm)
    conn.close()

    if row:
        d = dict(row)
        return jsonify({
            "status": "ok",
            "liberada": True,
            "modo": "completa",
            "cidade": d["cidade"],
            "uf": d["uf"],
            "regiao": d.get("regiao") or "",
            "lat": d["lat"],
            "lng": d["lng"],
            "modulo_rede": bool(d["modulo_rede"]),
            "modulo_parceiros": bool(d["modulo_parceiros"]),
            "modulo_denuncias": bool(d["modulo_denuncias"]),
            "total_pets_cidade": total_pets_cidade,
        })

    return jsonify({
        "status": "ok",
        "liberada": False,
        "modo": "pioneiro",
        "cidade": cidade,
        "uf": uf,
        "modulo_rede": False,
        "modulo_parceiros": False,
        "modulo_denuncias": True,
        "total_pets_cidade": total_pets_cidade,
    })


@app.route("/api/mesa/cidades/liberar", methods=["POST"])
def api_mesa_liberar_cidade():
    data = request.json or {}
    cidade = (data.get("cidade") or "").strip()[:80]
    uf = (data.get("uf") or "PR").strip().upper()[:4]
    regiao = (data.get("regiao") or "").strip()[:120]
    regiao_metropolitana = (data.get("regiao_metropolitana") or "").strip()[:140]
    observacoes = (data.get("observacoes") or "").strip()[:300]
    if not cidade:
        return jsonify({"error": "Informe o nome da cidade."}), 400

    cid_norm = normalizar_chave_cidade(cidade)
    lat = data.get("lat")
    lng = data.get("lng")
    if lat in (None, "", 0) or lng in (None, "", 0):
        lat, lng = geocodificar_cidade_nominatim(cidade, uf)
    else:
        lat, lng = float(lat), float(lng)

    mod_rede = 1 if data.get("modulo_rede", True) else 0
    mod_parc = 1 if data.get("modulo_parceiros", True) else 0
    mod_den = 1 if data.get("modulo_denuncias", True) else 0

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO cidades_liberadas
            (cidade, cidade_norm, uf, regiao, regiao_metropolitana, observacoes, lat, lng, modulo_rede, modulo_parceiros, modulo_denuncias, ativa)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        ON CONFLICT(cidade_norm, uf) DO UPDATE SET
            cidade=excluded.cidade,
            regiao=excluded.regiao,
            regiao_metropolitana=excluded.regiao_metropolitana,
            observacoes=excluded.observacoes,
            lat=excluded.lat,
            lng=excluded.lng,
            modulo_rede=excluded.modulo_rede,
            modulo_parceiros=excluded.modulo_parceiros,
            modulo_denuncias=excluded.modulo_denuncias,
            ativa=1
    """, (cidade, cid_norm, uf, regiao, regiao_metropolitana, observacoes, lat, lng, mod_rede, mod_parc, mod_den))
    conn.commit()
    cur.execute("SELECT * FROM cidades_liberadas WHERE cidade_norm = ? AND uf = ?", (cid_norm, uf))
    saved = dict(cur.fetchone())
    conn.close()
    return jsonify({"status": "ok", "cidade": saved})




@app.route("/api/mesa/cidades/<int:cid_id>/editar", methods=["POST"])
def api_mesa_editar_cidade(cid_id):
    data = request.json or {}
    cidade = (data.get("cidade") or "").strip()[:80]
    uf = (data.get("uf") or "PR").strip().upper()[:4]
    regiao = (data.get("regiao") or "").strip()[:120]
    regiao_metropolitana = (data.get("regiao_metropolitana") or "").strip()[:140]
    observacoes = (data.get("observacoes") or "").strip()[:300]
    if not cidade:
        return jsonify({"error": "Informe o nome da cidade."}), 400

    cid_norm = normalizar_chave_cidade(cidade)
    mod_rede = 1 if data.get("modulo_rede", True) else 0
    mod_parc = 1 if data.get("modulo_parceiros", True) else 0
    mod_den = 1 if data.get("modulo_denuncias", True) else 0

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM cidades_liberadas WHERE id = ?", (cid_id,))
    atual = cur.fetchone()
    if not atual:
        conn.close()
        return jsonify({"error": "Cidade não encontrada."}), 404

    lat = atual["lat"]
    lng = atual["lng"]
    if normalizar_chave_cidade(atual["cidade"]) != cid_norm or (atual["uf"] or "").upper() != uf:
        lat, lng = geocodificar_cidade_nominatim(cidade, uf)

    try:
        cur.execute("""
            UPDATE cidades_liberadas
            SET cidade = ?, cidade_norm = ?, uf = ?, regiao = ?,
                regiao_metropolitana = ?, observacoes = ?,
                lat = ?, lng = ?,
                modulo_rede = ?, modulo_parceiros = ?, modulo_denuncias = ?
            WHERE id = ?
        """, (cidade, cid_norm, uf, regiao, regiao_metropolitana, observacoes, lat, lng, mod_rede, mod_parc, mod_den, cid_id))
        conn.commit()
    except Exception as e:
        conn.close()
        return jsonify({"error": f"Já existe outra cidade com esse nome/UF ou erro ao salvar: {e}"}), 400

    cur.execute("SELECT * FROM cidades_liberadas WHERE id = ?", (cid_id,))
    saved = dict(cur.fetchone())
    conn.close()
    return jsonify({"status": "ok", "cidade": saved})


@app.route("/api/mesa/cidades/<int:cid_id>/toggle", methods=["POST"])
def api_mesa_toggle_cidade(cid_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, cidade_norm, ativa FROM cidades_liberadas WHERE id = ?", (cid_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Cidade não encontrada."}), 404
    novo = 0 if row["ativa"] else 1
    cur.execute("UPDATE cidades_liberadas SET ativa = ? WHERE id = ?", (novo, cid_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "id": cid_id, "ativa": bool(novo)})


@app.route("/api/mesa/cidades/<int:cid_id>", methods=["DELETE"])
def api_mesa_excluir_cidade(cid_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT cidade_norm FROM cidades_liberadas WHERE id = ?", (cid_id,))
    row = cur.fetchone()
    if row and row["cidade_norm"] == "cascavel":
        conn.close()
        return jsonify({"error": "Cascavel (Cidade-Piloto) não pode ser removida."}), 400
    cur.execute("DELETE FROM cidades_liberadas WHERE id = ?", (cid_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@app.route("/api/cidades/leads", methods=["POST"])
def api_registrar_lead_cidade():
    data = request.json or {}
    cidade = (data.get("cidade") or "").strip()[:80]
    uf = (data.get("uf") or "").strip().upper()[:4]
    tipo = (data.get("tipo_interesse") or "ong").strip().lower()[:30]
    nome = (data.get("nome") or "").strip()[:100]
    whatsapp = (data.get("whatsapp") or "").strip()[:40]
    email = (data.get("email") or "").strip()[:120]
    entidade = (data.get("entidade") or "").strip()[:120]
    obs = (data.get("observacao") or "").strip()[:300]
    autor_token = (data.get("autor_token") or "").strip()[:100]

    if not cidade or not nome or not whatsapp:
        return jsonify({"error": "Informe cidade, seu nome e WhatsApp para entrarmos em contato."}), 400
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, uf)
    if not ok_ibge:
        return jsonify({"error": err_ibge}), 400
    cidade = cid_ibge
    uf = uf_ibge

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO leads_cidades (cidade, cidade_norm, uf, tipo_interesse, nome, whatsapp, email, entidade, observacao, autor_token)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (cidade, normalizar_chave_cidade(cidade), uf, tipo, nome, whatsapp, email, entidade, obs, autor_token))
    lead_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "id": lead_id}), 201


@app.route("/api/mesa/cidades/leads", methods=["GET"])
def api_mesa_listar_leads_cidades():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM leads_cidades ORDER BY created_at DESC LIMIT 300")
    leads = [dict(r) for r in cur.fetchall()]
    cur.execute("""
        SELECT cidade, uf, cidade_norm,
               COUNT(*) as total,
               SUM(CASE WHEN tipo_interesse = 'ong' THEN 1 ELSE 0 END) as ongs,
               SUM(CASE WHEN tipo_interesse = 'protetor' THEN 1 ELSE 0 END) as protetores,
               SUM(CASE WHEN tipo_interesse IN ('parceiro', 'empresa') THEN 1 ELSE 0 END) as parceiros
        FROM leads_cidades
        GROUP BY cidade_norm, uf
        ORDER BY total DESC
    """)
    ranking = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({"status": "ok", "leads": leads, "ranking": ranking})


@app.route("/api/ping-dispositivo", methods=["POST"])
def api_ping_dispositivo():
    """Registra acesso anônimo e tempo real de uso em primeiro plano (sem nome/WhatsApp/IP — 100% LGPD)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        try:
            raw_body = request.get_data(as_text=True) or ""
            data = json.loads(raw_body) if raw_body.strip().startswith("{") else {}
        except Exception:
            data = {}
    device_id = re.sub(r"[^a-zA-Z0-9_\-]", "", str(data.get("device_id") or "").strip())[:64]
    if not device_id:
        return jsonify({"ok": False}), 400
    cadastrado = 1 if data.get("cadastrado") else 0
    autor_token_in = (data.get("autor_token") or "").strip()[:100]
    raw_etapa = (data.get("etapa_acesso") or "").strip().lower()[:30]
    etapa_acesso = (
        "cadastrado"
        if cadastrado
        else (raw_etapa if raw_etapa in ("tela_inicial", "visitante", "navegando", "cadastrado") else "navegando")
    )
    cidade_padrao = "Tela Inicial" if etapa_acesso == "tela_inicial" else "Cascavel"
    estado_padrao = "BR" if etapa_acesso == "tela_inicial" else "PR"
    cidade = (data.get("cidade") or cidade_padrao).strip()[:80] or cidade_padrao
    estado = (data.get("estado") or data.get("uf") or estado_padrao).strip().upper()[:2] or estado_padrao
    ua_req = (request.headers.get("User-Agent") or "").lower()
    plat_in = (data.get("plataforma") or "").strip()[:30]
    plataforma = "Android App" if ("alertaurbanoapp" in ua_req or "android" in plat_in.lower()) else "Web"
    try:
        duracao_in = int(float(data.get("duracao_segundos") or 0))
    except Exception:
        duracao_in = 0
    # Trava anti-hibernação/fraude: máx 120s por batimento individual
    duracao_seg = max(0, min(duracao_in, 120))
    agora_dt = datetime.utcnow()
    agora = agora_dt.strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    if duracao_seg > 0:
        row_prev = conn.execute(
            "SELECT ultimo_batimento FROM dispositivos_visitantes WHERE device_id = ?",
            (device_id,),
        ).fetchone()
        if row_prev and row_prev[0]:
            try:
                dt_prev = datetime.strptime(str(row_prev[0])[:19], "%Y-%m-%d %H:%M:%S")
                elapsed = max(0, int((agora_dt - dt_prev).total_seconds()))
                duracao_seg = min(duracao_seg, elapsed + 5)
            except Exception:
                pass
    conn.execute("""
        INSERT INTO dispositivos_visitantes (device_id, cidade, estado, plataforma, cadastrado, etapa_acesso, tempo_uso_segundos, ultimo_batimento, autor_token, primeiro_acesso, ultimo_acesso)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            cidade = CASE
                WHEN excluded.etapa_acesso = 'tela_inicial'
                     AND COALESCE(TRIM(dispositivos_visitantes.cidade), '') NOT IN ('', 'Tela Inicial')
                THEN dispositivos_visitantes.cidade
                ELSE excluded.cidade
            END,
            estado = CASE
                WHEN excluded.etapa_acesso = 'tela_inicial'
                     AND COALESCE(TRIM(dispositivos_visitantes.cidade), '') NOT IN ('', 'Tela Inicial')
                THEN dispositivos_visitantes.estado
                ELSE excluded.estado
            END,
            plataforma = CASE
                WHEN dispositivos_visitantes.plataforma = 'Android App' OR excluded.plataforma = 'Android App'
                THEN 'Android App'
                ELSE excluded.plataforma
            END,
            cadastrado = MAX(dispositivos_visitantes.cadastrado, excluded.cadastrado),
            etapa_acesso = CASE
                WHEN MAX(dispositivos_visitantes.cadastrado, excluded.cadastrado) = 1 THEN 'cadastrado'
                WHEN excluded.etapa_acesso = 'tela_inicial'
                     AND COALESCE(dispositivos_visitantes.etapa_acesso, '') IN ('visitante', 'navegando')
                THEN dispositivos_visitantes.etapa_acesso
                ELSE excluded.etapa_acesso
            END,
            autor_token = CASE
                WHEN COALESCE(TRIM(excluded.autor_token), '') != '' THEN excluded.autor_token
                ELSE COALESCE(dispositivos_visitantes.autor_token, '')
            END,
            tempo_uso_segundos = COALESCE(dispositivos_visitantes.tempo_uso_segundos, 0) + excluded.tempo_uso_segundos,
            ultimo_batimento = excluded.ultimo_batimento,
            ultimo_acesso = excluded.ultimo_acesso
    """, (device_id, cidade, estado, plataforma, cadastrado, etapa_acesso, duracao_seg, agora, autor_token_in, agora, agora))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/mesa/diretoria/resumo", methods=["GET"])
def api_mesa_diretoria_resumo():
    """Painel confidencial da Diretoria Executiva: visão completa unificada (todos animais, perfis, ONGs, estéticas, cidade e Brasil)."""
    f_cid = (request.args.get("cidade") or "").strip()
    f_uf = (request.args.get("uf") or "").strip().upper()[:2]
    f_cid_norm = _norm_cidade_rede(f_cid) if f_cid else ""

    def bate_local(cid_val, uf_val):
        if f_cid_norm and f_cid_norm not in _norm_cidade_rede(cid_val or "Cascavel"):
            return False
        if f_uf and (uf_val or "PR").strip().upper()[:2] != f_uf:
            return False
        return True

    conn = get_db()
    cur = conn.cursor()

    # Contagens por usuário de Meus Pets e Posts publicados
    pets_por_tok = {}
    posts_por_tok = {}
    try:
        for pr in cur.execute("SELECT autor_token, COUNT(*) AS q FROM meus_pets GROUP BY autor_token").fetchall():
            if pr["autor_token"]:
                pets_por_tok[pr["autor_token"]] = int(pr["q"] or 0)
        for ar in cur.execute("SELECT autor_token, COUNT(*) AS q FROM alertas WHERE ativo = 1 AND pilar = 'pet' GROUP BY autor_token").fetchall():
            if ar["autor_token"]:
                posts_por_tok[ar["autor_token"]] = int(ar["q"] or 0)
    except Exception:
        pass

    usuarios_pessoas = [dict(r) for r in cur.execute("""
        SELECT id, autor_token, nome, tipo_perfil, cidade, COALESCE(estado, uf, 'PR') as uf,
               bairro, email, whatsapp, ong_nome, created_at
        FROM usuarios
        WHERE autor_token != 'alerta_pet_brasil_oficial'
          AND LOWER(COALESCE(tipo_perfil, 'tutor')) IN ('tutor', 'voluntario', 'protetor')
        ORDER BY id DESC
    """).fetchall()]

    usuarios_todos_validacao = []
    for ur in cur.execute("""
        SELECT id, autor_token, nome, tipo_perfil, COALESCE(categorias_perfil, '') as categorias_perfil,
               cidade, COALESCE(estado, uf, 'PR') as uf,
               bairro, email, whatsapp, ong_nome,
               COALESCE(verificado, 0) as verificado,
               COALESCE(verificado_ong, 0) as verificado_ong,
               created_at
        FROM usuarios
        WHERE autor_token != 'alerta_pet_brasil_oficial'
        ORDER BY id DESC
    """).fetchall():
        du = dict(ur)
        du["qtd_pets"] = pets_por_tok.get(du.get("autor_token") or "", 0)
        du["qtd_posts"] = posts_por_tok.get(du.get("autor_token") or "", 0)
        usuarios_todos_validacao.append(du)

    presidentes_ong_all = [dict(r) for r in cur.execute("""
        SELECT id, autor_token, nome, tipo_perfil, cidade, COALESCE(estado, uf, 'PR') as uf
        FROM usuarios
        WHERE LOWER(COALESCE(tipo_perfil, '')) = 'ong'
    """).fetchall()]

    ongs_todas = []
    try:
        membros_ong_cnt = {}
        for mr in cur.execute("SELECT ong_id, COUNT(*) AS q FROM usuarios WHERE ong_id IS NOT NULL GROUP BY ong_id").fetchall():
            membros_ong_cnt[int(mr["ong_id"])] = int(mr["q"] or 0)
        for orow in cur.execute("""
            SELECT id, nome, cnpj, responsavel_nome, email, whatsapp, bairro, cidade,
                   COALESCE(estado, 'PR') as uf, status, codigo_convite,
                   COALESCE(codigo_registro, '') as codigo_registro, admin_token, created_at
            FROM ongs
            ORDER BY CASE LOWER(COALESCE(status, '')) WHEN 'pendente' THEN 0 WHEN 'aprovada' THEN 1 ELSE 2 END, id DESC
        """).fetchall():
            do = dict(orow)
            if not do.get("codigo_registro"):
                do["codigo_registro"] = f"ONG-{(do.get('uf') or 'PR').upper()[:2]}-{int(do['id']):04d}"
            do["total_membros"] = membros_ong_cnt.get(int(do["id"]), 0)
            ongs_todas.append(do)
    except Exception:
        ongs_todas = []
    ongs_all = [o for o in ongs_todas if str(o.get("status") or "").lower() == "aprovada"]

    esteticas_todas = []
    try:
        esteticas_todas = [dict(r) for r in cur.execute("""
            SELECT id, nome, responsavel_nome, COALESCE(cnpj_mei, '') AS cnpj, whatsapp, bairro, cidade,
                   COALESCE(estado, 'PR') as uf, status, codigo_convite, created_at
            FROM esteticas_pet
            ORDER BY CASE LOWER(COALESCE(status, '')) WHEN 'pendente' THEN 0 WHEN 'aprovada' THEN 1 ELSE 2 END, id DESC
        """).fetchall()]
    except Exception as _eest:
        print("WARN esteticas_todas diretoria:", _eest)
        esteticas_todas = []

    parceiros_all = [dict(r) for r in cur.execute("""
        SELECT id, nome, categoria, bairro, cidade, 'PR' as uf
        FROM parceiros
        WHERE ativo = 1
    """).fetchall()]

    alertas_all = [dict(r) for r in cur.execute("""
        SELECT id, titulo, especie, raca, cor, porte, sexo, bairro, rua, cidade,
               COALESCE(estado, uf, 'PR') as uf, tipo, status_pet, pilar, ativo,
               autor_nome, autor_token, entidade_tipo, entidade_id, fonte_nome,
               COALESCE(fonte_tipo, '') as fonte_tipo,
               foto_url, sigiloso, created_at, data_reencontro,
               COALESCE(status_moderacao, 'ativo') as status_moderacao
        FROM alertas
        WHERE ativo = 1 AND pilar = 'pet'
          AND pet_pai_id IS NULL
          AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
        ORDER BY CASE WHEN COALESCE(fonte_tipo, '') = 'demo_testador' THEN 1 ELSE 0 END ASC, id DESC
        LIMIT 3500
    """).fetchall()]

    meus_pets_all = []
    try:
        meus_pets_all = [dict(r) for r in cur.execute("""
            SELECT id, autor_token, nome, especie, raca, cor, porte, sexo,
                   bairro, cidade, COALESCE(estado, 'PR') as uf, status_ciclo, alerta_ativo_id,
                   foto_url, COALESCE(visibilidade, 'publico') as visibilidade, created_at
            FROM meus_pets
            ORDER BY id DESC
            LIMIT 1200
        """).fetchall()]
    except Exception as _emp:
        print("WARN meus_pets_all diretoria:", _emp)
        meus_pets_all = []

    visitantes_all = [dict(r) for r in cur.execute("""
        SELECT device_id, cidade, estado as uf, plataforma, cadastrado,
               COALESCE(etapa_acesso, 'navegando') as etapa_acesso,
               COALESCE(tempo_uso_segundos, 0) as tempo_uso_segundos,
               COALESCE(autor_token, '') as autor_token,
               primeiro_acesso, ultimo_acesso, ultimo_batimento
        FROM dispositivos_visitantes
        ORDER BY ultimo_acesso DESC
        LIMIT 1000
    """).fetchall()]

    tempo_por_tok = {}
    for _dv in visitantes_all:
        _tk = (_dv.get("autor_token") or "").strip()
        if _tk:
            tempo_por_tok[_tk] = tempo_por_tok.get(_tk, 0) + max(0, int(_dv.get("tempo_uso_segundos") or 0))
    for _u in usuarios_todos_validacao:
        _u["tempo_uso_segundos"] = tempo_por_tok.get((_u.get("autor_token") or "").strip(), 0)

    patrocinadores_all = []
    try:
        patrocinadores_all = [dict(r) for r in cur.execute("""
            SELECT id, nome, cidade, COALESCE(estado, 'PR') as uf, COALESCE(ativo, 1) as ativo
            FROM patrocinadores_campanhas
            WHERE COALESCE(ativo, 1) = 1
        """).fetchall()]
    except Exception:
        patrocinadores_all = []

    alertas_setores = {
        "comercial": 0, "financeiro": 0, "operacao": 0,
        "ti": 0, "expansao": 0, "denuncias": 0, "urbano": 0,
    }
    try:
        alertas_setores["comercial"] = cur.execute("SELECT COUNT(*) FROM leads_parceiros WHERE COALESCE(status, 'novo') = 'novo'").fetchone()[0]
    except Exception:
        pass
    esteticas_pendentes_cnt = sum(1 for e in esteticas_todas if str(e.get("status") or "").lower() == "pendente")
    ongs_pend_cnt = sum(1 for o in ongs_todas if str(o.get("status") or "").lower() == "pendente")
    carrosseis_den_cnt = 0
    try:
        carrosseis_den_cnt = cur.execute("SELECT COUNT(*) FROM alertas WHERE tipo = 'carrossel_passeio' AND COALESCE(status_moderacao, 'ativo') = 'suspenso_denuncia'").fetchone()[0]
    except Exception:
        carrosseis_den_cnt = 0
    alertas_setores["operacao"] = int(ongs_pend_cnt) + int(esteticas_pendentes_cnt) + int(carrosseis_den_cnt or 0)
    try:
        alertas_setores["expansao"] = cur.execute("""
            SELECT COUNT(*) FROM leads_cidades lc
            WHERE NOT EXISTS (
                SELECT 1 FROM cidades_liberadas cl
                WHERE cl.cidade_norm = lc.cidade_norm AND UPPER(cl.uf) = UPPER(lc.uf) AND cl.ativa = 1
            )
        """).fetchone()[0]
    except Exception:
        pass
    try:
        alertas_setores["denuncias"] = cur.execute("""
            SELECT COUNT(*) FROM alertas
            WHERE ativo = 1
              AND (tipo IN ('pet_denuncia_maustratos', 'pet_denuncia_golpe', 'denuncia') OR status_pet = 'denuncia')
              AND COALESCE(status_denuncia, 'nova') = 'nova'
        """).fetchone()[0]
    except Exception:
        pass
    try:
        alertas_setores["ti"] = cur.execute("SELECT COUNT(*) FROM alertas WHERE ativo = 1 AND tipo = 'pet_denuncia_moderacao' AND COALESCE(status_denuncia, 'nova') = 'nova'").fetchone()[0]
    except Exception:
        pass
    try:
        alertas_setores["urbano"] = cur.execute("SELECT COUNT(*) FROM alertas_comunidade WHERE ativo = 1 AND expira_em > datetime('now')").fetchone()[0]
    except Exception:
        pass
    conn.close()

    def _classificar_alerta_mesa(a):
        st = (a.get("status_pet") or "").lower()
        tp = (a.get("tipo") or "").lower()
        if bool(a.get("sigiloso")) or "denuncia" in tp or st == "denuncia":
            return "denuncia", "DENÚNCIA"
        if tp == "carrossel_passeio" or st == "carrossel":
            return "carrossel", "CARROSSEL PASSEIO"
        if tp == "doacao_equipamento" or st == "doacao":
            return "doacao", "DOAÇÃO"
        if tp == "animal_comunitario" or st == "comunitario":
            return "comunitario", "COMUNITÁRIO"
        if tp == "pet_memorial" or st == "memorial":
            return "memorial", "MEMORIAL"
        if st in ("encontrado", "reencontrado", "reencontro", "adotado"):
            return "encontrado", ("ADOTADO" if st == "adotado" else "REENCONTRADO")
        if tp == "pet_adocao" or st == "adocao":
            return "adocao", "PARA ADOÇÃO"
        if st == "resgatado" or tp == "pet_resgatado":
            return "resgatado", "RESGATADO"
        if st == "avistado" or tp == "pet_avistado":
            return "avistado", "AVISTADO"
        return "perdido", "PERDIDO"

    # Monta lista unificada completa de animais (Alertas + Meus Pets sem duplicar alerta ativo)
    nome_tutor_por_tok = {u.get("autor_token"): (u.get("nome") or "Tutor") for u in usuarios_todos_validacao if u.get("autor_token")}
    alertas_ids_ativos = {int(a["id"]) for a in alertas_all if a.get("id")}
    animais_unificados_all = []
    for a in alertas_all:
        sk, sl = _classificar_alerta_mesa(a)
        animais_unificados_all.append({
            "uid": f"al_{a['id']}",
            "origem": "alerta",
            "id": int(a["id"]),
            "created_at": a.get("created_at") or "",
            "cidade": a.get("cidade") or "Cascavel",
            "uf": (a.get("uf") or "PR").upper()[:2],
            "bairro": a.get("bairro") or "-",
            "rua": a.get("rua") or "",
            "especie": a.get("especie") or "Pet",
            "raca": a.get("raca") or "",
            "cor": a.get("cor") or "",
            "porte": a.get("porte") or "",
            "titulo": a.get("titulo") or "Sem nome",
            "autor_nome": a.get("autor_nome") or a.get("fonte_nome") or "Tutor",
            "entidade_tipo": a.get("entidade_tipo") or "",
            "fonte_tipo": a.get("fonte_tipo") or "",
            "foto_url": a.get("foto_url") or "",
            "status_chave": sk,
            "status_label": sl,
        })

    for mp in meus_pets_all:
        al_vinc = mp.get("alerta_ativo_id")
        if al_vinc and int(al_vinc) in alertas_ids_ativos:
            continue
        cyc = str(mp.get("status_ciclo") or "seguro").lower()
        if cyc == "memorial":
            sk, sl = "memorial", "MEMORIAL"
        elif cyc == "perdido":
            sk, sl = "perdido", "PERDIDO (MEUS PETS)"
        elif cyc == "adocao":
            sk, sl = "adocao", "PARA ADOÇÃO"
        elif cyc == "resgatado":
            sk, sl = "resgatado", "RESGATADO"
        else:
            sk, sl = "seguro", "COM A FAMÍLIA"
        animais_unificados_all.append({
            "uid": f"mp_{mp['id']}",
            "origem": "meu_pet",
            "id": int(mp["id"]),
            "created_at": mp.get("created_at") or "",
            "cidade": mp.get("cidade") or "Cascavel",
            "uf": (mp.get("uf") or "PR").upper()[:2],
            "bairro": mp.get("bairro") or "-",
            "rua": "",
            "especie": mp.get("especie") or "Pet",
            "raca": mp.get("raca") or "",
            "cor": mp.get("cor") or "",
            "porte": mp.get("porte") or "",
            "titulo": mp.get("nome") or "Pet",
            "autor_nome": nome_tutor_por_tok.get(mp.get("autor_token") or "", "") or "Tutor",
            "entidade_tipo": "meus_pets",
            "foto_url": mp.get("foto_url") or "",
            "status_chave": sk,
            "status_label": sl,
        })

    def _contar_kpis(lista_ani, lista_usr, lista_vis, lista_ongs_t, lista_est_t, lista_parc):
        agora_utc_k = datetime.utcnow()
        def _eh_24h(ts_val):
            s = str(ts_val or "").strip().replace("T", " ")[:19]
            if not s:
                return False
            try:
                dt_v = datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
                return 0 <= (agora_utc_k - dt_v).total_seconds() <= 86400
            except Exception:
                return False
        cnt = {
            "perdido": 0, "resgatado": 0, "adocao": 0, "seguro": 0,
            "comunitario": 0, "doacao": 0, "carrossel": 0, "memorial": 0,
            "encontrado": 0, "denuncia": 0, "avistado": 0,
        }
        novos_24h_cnt = 0
        for item in lista_ani:
            k = item["status_chave"]
            if k in cnt:
                cnt[k] += 1
            if _eh_24h(item.get("created_at")):
                novos_24h_cnt += 1
        ongs_at = [o for o in lista_ongs_t if str(o.get("status") or "").lower() == "aprovada"]
        ongs_pd = [o for o in lista_ongs_t if str(o.get("status") or "").lower() == "pendente"]
        est_at = [e for e in lista_est_t if str(e.get("status") or "").lower() == "aprovada"]
        est_pd = [e for e in lista_est_t if str(e.get("status") or "").lower() == "pendente"]
        tempo_tot_seg = sum(max(0, int(v.get("tempo_uso_segundos") or 0)) for v in lista_vis)
        medidos_cnt = sum(1 for v in lista_vis if int(v.get("tempo_uso_segundos") or 0) > 0)
        return {
            "perfis_cadastrados": len(lista_usr),
            "perfis_reais_novos": sum(1 for u in lista_usr if not (str(u.get("autor_token") or "").startswith("seed_") or str(u.get("autor_token") or "").startswith("demo_testador_"))),
            "perfis_seed_demo": sum(1 for u in lista_usr if (str(u.get("autor_token") or "").startswith("seed_") or str(u.get("autor_token") or "").startswith("demo_testador_"))),
            "aparelhos_anonimos": sum(1 for v in lista_vis if not v.get("cadastrado")),
            "aparelhos_total": len(lista_vis),
            "aparelhos_cadastrados": sum(1 for v in lista_vis if v.get("cadastrado")),
            "aparelhos_android": sum(1 for v in lista_vis if "android" in str(v.get("plataforma") or "").lower()),
            "aparelhos_android_anonimos": sum(1 for v in lista_vis if (not v.get("cadastrado")) and "android" in str(v.get("plataforma") or "").lower()),
            "aparelhos_web": sum(1 for v in lista_vis if "android" not in str(v.get("plataforma") or "").lower()),
            "aparelhos_web_anonimos": sum(1 for v in lista_vis if (not v.get("cadastrado")) and "android" not in str(v.get("plataforma") or "").lower()),
            "aparelhos_tela_inicial": sum(1 for v in lista_vis if _norm_cidade_rede(v.get("cidade") or "") == "tela inicial"),
            "tempo_total_segundos": tempo_tot_seg,
            "aparelhos_medidos": medidos_cnt,
            "tempo_media_segundos": int(round(tempo_tot_seg / medidos_cnt)) if medidos_cnt else 0,
            "animais_perdidos": cnt["perdido"],
            "animais_resgatados": cnt["resgatado"],
            "para_adocao": cnt["adocao"],
            "em_casa_seguro": cnt["seguro"],
            "posts_novos_24h": novos_24h_cnt,
            "comunitarios": cnt["comunitario"],
            "doacoes": cnt["doacao"],
            "carrosseis": cnt["carrossel"],
            "memorial": cnt["memorial"],
            "reencontrados": cnt["encontrado"],
            "denuncias": cnt["denuncia"],
            "ongs_ativas": len(ongs_at),
            "ongs_pendentes": len(ongs_pd),
            "esteticas_ativas": len(est_at),
            "esteticas_pendentes": len(est_pd),
            "empresas_parceiras": len(lista_parc),
            "ocorrencias_totais": len(lista_ani),
        }

    # Ranking completo por cidade e por estado (UF)
    ranking_map = {}
    def get_bucket(cid, uf):
        c_limpa = (cid or "Cascavel").strip() or "Cascavel"
        u_limpa = (uf or "PR").strip().upper()[:2] or "PR"
        chave = f"{_norm_cidade_rede(c_limpa)}|{u_limpa}"
        if chave not in ranking_map:
            ranking_map[chave] = {
                "cidade": c_limpa, "uf": u_limpa,
                "cadastrados": 0, "anonimos": 0, "anonimos_android": 0, "anonimos_web": 0,
                "aparelhos_cadastrados": 0, "aparelhos_total": 0, "aparelhos_android": 0, "aparelhos_web": 0,
                "aparelhos_medidos": 0, "tempo_total_segundos": 0, "tempo_media_segundos": 0,
                "tutores": 0, "voluntarios": 0, "protetores": 0, "presidentes": 0,
                "ongs": 0, "esteticas": 0, "empresas": 0, "patrocinios": 0,
                "animais_total": 0, "perdidos": 0, "resgatados": 0, "adocao": 0, "seguros": 0,
            }
        return ranking_map[chave]

    for u in usuarios_todos_validacao:
        b = get_bucket(u.get("cidade"), u.get("uf"))
        b["cadastrados"] += 1
        tp = (u.get("tipo_perfil") or "tutor").lower()
        if tp == "ong":
            b["presidentes"] += 1
        elif tp == "protetor":
            b["protetores"] += 1
        elif tp == "voluntario":
            b["voluntarios"] += 1
        else:
            b["tutores"] += 1

    for o in ongs_all:
        b = get_bucket(o.get("cidade"), o.get("uf"))
        b["ongs"] += 1

    for est in esteticas_todas:
        if str(est.get("status") or "").lower() == "aprovada":
            b = get_bucket(est.get("cidade"), est.get("uf"))
            b["esteticas"] += 1

    for emp in parceiros_all:
        b = get_bucket(emp.get("cidade"), emp.get("uf"))
        b["empresas"] += 1

    for pat in patrocinadores_all:
        b = get_bucket(pat.get("cidade"), pat.get("uf"))
        b["patrocinios"] += 1

    for v in visitantes_all:
        if _norm_cidade_rede(v.get("cidade") or "") == "tela inicial":
            continue
        b = get_bucket(v.get("cidade"), v.get("uf"))
        t_v = max(0, int(v.get("tempo_uso_segundos") or 0))
        eh_and = "android" in str(v.get("plataforma") or "").lower()
        b["aparelhos_total"] += 1
        if eh_and:
            b["aparelhos_android"] += 1
        else:
            b["aparelhos_web"] += 1
        b["tempo_total_segundos"] += t_v
        if t_v > 0:
            b["aparelhos_medidos"] += 1
        if v.get("cadastrado"):
            b["aparelhos_cadastrados"] += 1
        else:
            b["anonimos"] += 1
            if eh_and:
                b["anonimos_android"] += 1
            else:
                b["anonimos_web"] += 1

    for ani in animais_unificados_all:
        b = get_bucket(ani.get("cidade"), ani.get("uf"))
        b["animais_total"] += 1
        if ani["status_chave"] == "perdido":
            b["perdidos"] += 1
        elif ani["status_chave"] == "resgatado":
            b["resgatados"] += 1
        elif ani["status_chave"] == "adocao":
            b["adocao"] += 1
        elif ani["status_chave"] == "seguro":
            b["seguros"] += 1

    for b in ranking_map.values():
        b["tempo_media_segundos"] = int(round(b["tempo_total_segundos"] / b["aparelhos_medidos"])) if b["aparelhos_medidos"] else 0

    def _agrupar_estados(lista_cidades):
        est_map = {}
        for c in lista_cidades:
            uf_c = (c.get("uf") or "BR").upper()[:2] or "BR"
            if uf_c not in est_map:
                est_map[uf_c] = {
                    "uf": uf_c, "cidades_count": 0,
                    "cadastrados": 0, "anonimos": 0, "anonimos_android": 0, "anonimos_web": 0,
                    "aparelhos_cadastrados": 0, "aparelhos_total": 0, "aparelhos_android": 0, "aparelhos_web": 0,
                    "aparelhos_medidos": 0, "tempo_total_segundos": 0, "tempo_media_segundos": 0,
                    "tutores": 0, "voluntarios": 0, "protetores": 0, "presidentes": 0,
                    "ongs": 0, "esteticas": 0, "empresas": 0, "patrocinios": 0,
                    "animais_total": 0, "perdidos": 0, "resgatados": 0, "adocao": 0, "seguros": 0,
                }
            e = est_map[uf_c]
            e["cidades_count"] += 1
            for campo in (
                "cadastrados", "anonimos", "anonimos_android", "anonimos_web",
                "aparelhos_cadastrados", "aparelhos_total", "aparelhos_android", "aparelhos_web",
                "aparelhos_medidos", "tempo_total_segundos",
                "tutores", "voluntarios", "protetores", "presidentes",
                "ongs", "esteticas", "empresas", "patrocinios",
                "animais_total", "perdidos", "resgatados", "adocao", "seguros",
            ):
                e[campo] += int(c.get(campo) or 0)
        res = list(est_map.values())
        for e in res:
            e["tempo_media_segundos"] = int(round(e["tempo_total_segundos"] / e["aparelhos_medidos"])) if e["aparelhos_medidos"] else 0
        res.sort(key=lambda x: (x["tempo_total_segundos"], x["cadastrados"] + x["animais_total"] + x["anonimos"]), reverse=True)
        return res

    def _resumo_tempo(lista_vis):
        tot_seg = sum(max(0, int(v.get("tempo_uso_segundos") or 0)) for v in lista_vis)
        med = sum(1 for v in lista_vis if int(v.get("tempo_uso_segundos") or 0) > 0)
        cad_seg = sum(max(0, int(v.get("tempo_uso_segundos") or 0)) for v in lista_vis if v.get("cadastrado"))
        anon_seg = tot_seg - cad_seg
        and_seg = sum(max(0, int(v.get("tempo_uso_segundos") or 0)) for v in lista_vis if "android" in str(v.get("plataforma") or "").lower())
        web_seg = tot_seg - and_seg
        ini_list = [v for v in lista_vis if _norm_cidade_rede(v.get("cidade") or "") == "tela inicial"]
        ini_seg = sum(max(0, int(v.get("tempo_uso_segundos") or 0)) for v in ini_list)
        return {
            "tempo_total_segundos": tot_seg,
            "aparelhos_total": len(lista_vis),
            "aparelhos_medidos": med,
            "tempo_media_segundos": int(round(tot_seg / med)) if med else 0,
            "tempo_cad_segundos": cad_seg,
            "tempo_anon_segundos": anon_seg,
            "tempo_android_segundos": and_seg,
            "tempo_web_segundos": web_seg,
            "tela_inicial_count": len(ini_list),
            "tela_inicial_segundos": ini_seg,
        }

    # Filtrados pela região selecionada na Diretoria
    usuarios_filt = [u for u in usuarios_pessoas if bate_local(u.get("cidade"), u.get("uf"))]
    usuarios_todos_filt = [u for u in usuarios_todos_validacao if bate_local(u.get("cidade"), u.get("uf"))]
    ongs_todas_filt = [o for o in ongs_todas if bate_local(o.get("cidade"), o.get("uf"))]
    esteticas_todas_filt = [e for e in esteticas_todas if bate_local(e.get("cidade"), e.get("uf"))]
    parceiros_filt = [emp for emp in parceiros_all if bate_local(emp.get("cidade"), emp.get("uf"))]
    animais_filt = [a for a in animais_unificados_all if bate_local(a.get("cidade"), a.get("uf"))]
    visitantes_vis_filt = [v for v in visitantes_all if bate_local(v.get("cidade"), v.get("uf"))]

    visitantes_anon_filt = []
    dispositivos_todos_filt = []
    for v in visitantes_vis_filt:
        h = hashlib.sha256((v["device_id"] + "_apb_anon").encode("utf-8")).hexdigest()[:6].upper()
        cad_flag = 1 if v.get("cadastrado") else 0
        etapa_v = (v.get("etapa_acesso") or ("cadastrado" if cad_flag else "navegando")).strip().lower()
        tok_v = (v.get("autor_token") or "").strip()
        item_dev = {
            "codigo_anonimo": f"DEV-{h}",
            "cidade": v.get("cidade") or "Cascavel",
            "uf": (v.get("uf") or "PR").upper(),
            "plataforma": v.get("plataforma") or "Web",
            "cadastrado": cad_flag,
            "etapa_acesso": etapa_v,
            "tempo_uso_segundos": int(v.get("tempo_uso_segundos") or 0),
            "qtd_posts": int(posts_por_tok.get(tok_v, 0)) if tok_v else 0,
            "qtd_pets": int(pets_por_tok.get(tok_v, 0)) if tok_v else 0,
            "primeiro_acesso": v.get("primeiro_acesso") or "",
            "ultimo_acesso": v.get("ultimo_acesso") or "",
            "ultimo_batimento": v.get("ultimo_batimento") or v.get("ultimo_acesso") or "",
        }
        dispositivos_todos_filt.append(item_dev)
        if not cad_flag:
            visitantes_anon_filt.append(item_dev)

    ranking_lista = [b for b in ranking_map.values() if bate_local(b["cidade"], b["uf"])]
    ranking_lista.sort(key=lambda x: (x["cadastrados"] + x["animais_total"] + x["anonimos"], x["tempo_total_segundos"], x["ongs"]), reverse=True)
    ranking_estados_brasil = _agrupar_estados(list(ranking_map.values()))
    ranking_estados_filt = _agrupar_estados(ranking_lista)

    kpis_br_final = _contar_kpis(animais_unificados_all, usuarios_todos_validacao, visitantes_all, ongs_todas, esteticas_todas, parceiros_all)
    kpis_filt_final = _contar_kpis(animais_filt, usuarios_todos_filt, visitantes_vis_filt, ongs_todas_filt, esteticas_todas_filt, parceiros_filt)
    alertas_setores["posts_24h"] = int(kpis_br_final.get("posts_novos_24h") or 0)

    return jsonify({
        "server_now_utc": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        "filtro": {"cidade": f_cid, "uf": f_uf},
        "total_cidades_brasil": len(ranking_map),
        "total_estados_brasil": len(ranking_estados_brasil),
        "kpis_brasil": kpis_br_final,
        "kpis": kpis_filt_final,
        "tempo_resumo_brasil": _resumo_tempo(visitantes_all),
        "tempo_resumo": _resumo_tempo(visitantes_vis_filt),
        "ranking_estados_brasil": ranking_estados_brasil,
        "ranking_estados": ranking_estados_filt,
        "ranking_cidades": ranking_lista,
        "usuarios": usuarios_filt[:500],
        "usuarios_todos": usuarios_todos_filt[:800],
        "animais_todos": animais_filt[:1000],
        "ongs_lista": ongs_todas_filt,
        "esteticas_lista": esteticas_todas_filt,
        "parceiros_lista": parceiros_filt,
        "visitantes": visitantes_anon_filt[:500],
        "dispositivos_todos": dispositivos_todos_filt[:500],
        "alertas_setores": alertas_setores,
    })


@app.route("/api/mesa/diretoria/meus-pets/<int:mp_id>/excluir", methods=["POST", "DELETE"])
def api_mesa_diretoria_excluir_meu_pet(mp_id):
    """Remove um animal da carteira Meus Pets diretamente pela Diretoria."""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, alerta_ativo_id, nome FROM meus_pets WHERE id = ?", (mp_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Registro não encontrado em Meus Pets."}), 404
    if row["alerta_ativo_id"]:
        cur.execute("UPDATE alertas SET ativo = 0, contato = '' WHERE id = ?", (row["alerta_ativo_id"],))
        cur.execute("DELETE FROM alertas WHERE id = ?", (row["alerta_ativo_id"],))
    cur.execute("DELETE FROM meus_pets WHERE id = ?", (mp_id,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "mensagem": f"Registro '{row['nome']}' removido de Meus Pets."})


@app.route("/api/mesa/diretoria/usuarios/<int:user_id>/excluir", methods=["POST", "DELETE"])
def api_mesa_diretoria_excluir_usuario(user_id):
    """Exclui um perfil cadastrado diretamente pela Diretoria e limpa suas postagens/pets associados."""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, autor_token, nome FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Usuário não encontrado."}), 404
    tok = row["autor_token"] or ""
    if _eh_conta_protegida_admin(cur, tok):
        conn.close()
        return jsonify({"error": "Perfil institucional ou de administrador protegido."}), 403
    if tok:
        pais_afetados = [
            int(r_p["pet_pai_id"]) for r_p in cur.execute(
                "SELECT DISTINCT pet_pai_id FROM alertas WHERE autor_token = ? AND pet_pai_id IS NOT NULL", (tok,)
            ).fetchall() if r_p["pet_pai_id"]
        ]
        cur.execute("UPDATE alertas SET ativo = 0, contato = '', autor_nome = 'Conta excluída' WHERE autor_token = ?", (tok,))
        for pid_af in pais_afetados:
            _recalcular_ultimo_avistamento_pai_cur(cur, pid_af)
        cur.execute("DELETE FROM meus_pets WHERE autor_token = ?", (tok,))
        cur.execute("UPDATE comentarios_pets SET ativo = 0, autor_foto = '', autor_nome = 'Conta excluída' WHERE autor_token = ?", (tok,))
        cur.execute("UPDATE alertas_comunidade SET ativo = 0, autor_foto = '', autor_nome = 'Conta excluída' WHERE autor_token = ?", (tok,))
    cur.execute("DELETE FROM usuarios WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "mensagem": f"Perfil '{row['nome']}' excluído com limpeza LGPD."})


@app.route("/api/mesa/diretoria/usuarios/verificar", methods=["POST"])
def api_mesa_diretoria_verificar_usuario():
    """Permite à Diretoria ativar/desativar o selo oficial Patinha Amarela com tique verde para qualquer perfil cadastrado."""
    data = request.json or {}
    autor_token = (data.get("autor_token") or "").strip()[:120]
    user_id = data.get("user_id")
    verificado = 1 if int(bool(data.get("verificado"))) else 0

    if not autor_token and user_id in (None, ""):
        return jsonify({"error": "Identificação do usuário ausente."}), 400
    if autor_token == "alerta_pet_brasil_oficial":
        return jsonify({"error": "O perfil institucional oficial permanece sempre autenticado."}), 400

    conn = get_db()
    cur = conn.cursor()
    if autor_token:
        row = cur.execute("SELECT id, autor_token, nome FROM usuarios WHERE autor_token = ?", (autor_token,)).fetchone()
    else:
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"error": "ID de usuário inválido."}), 400
        row = cur.execute("SELECT id, autor_token, nome FROM usuarios WHERE id = ?", (uid,)).fetchone()

    if not row:
        conn.close()
        return jsonify({"error": "Perfil não encontrado."}), 404

    cur.execute("UPDATE usuarios SET verificado = ? WHERE id = ?", (verificado, row["id"]))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "user_id": row["id"], "autor_token": row["autor_token"], "nome": row["nome"], "verificado": verificado})


@app.route("/api/mesa/denuncias", methods=["GET"])
def api_mesa_listar_denuncias():
    """
    Lista TODAS as denúncias sigilosas de maus-tratos (Cascavel e Brasil)
    com dados completos do denunciante, infrator, endereço e foto — acesso exclusivo da Mesa Operacional.
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, tipo, titulo, descricao, rua, bairro, cidade, estado, uf, lat, lng,
               foto_url, orgao_destino, autor_token, autor_nome,
               denunciante_nome, denunciante_whatsapp, infrator_nome,
               COALESCE(consentimento_contato, 0) as consentimento_contato,
               COALESCE(status_denuncia, 'nova') as status_denuncia,
               created_at
        FROM alertas
        WHERE ativo = 1
          AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao')
          AND (tipo IN ('pet_denuncia_maustratos', 'pet_denuncia_golpe', 'pet_denuncia_moderacao') OR COALESCE(sigiloso, 0) = 1)
        ORDER BY created_at DESC
        LIMIT 200
    """)
    denuncias = [dict(r) for r in cur.fetchall()]
    conn.close()

    # BLINDAGEM LGPD + INTELIGÊNCIA ANTI-TROTE (Diretriz Rigo):
    # - Respeita 100% quando o denunciante marcou "Não autorizo contato" (ZERO vazamento de WhatsApp/nome)
    # - Calcula reincidência por conta (tanto em identificadas quanto em anônimas via código hash sigiloso)
    import hashlib
    contagem_por_token = {}
    for d in denuncias:
        tok = (d.get("autor_token") or "").strip()
        if tok:
            contagem_por_token[tok] = contagem_por_token.get(tok, 0) + 1

    qtd_anonimas = 0
    qtd_identificadas = 0
    qtd_reincidentes = 0
    for d in denuncias:
        tok = (d.get("autor_token") or "").strip()
        wa_clean = (d.get("denunciante_whatsapp") or "").strip()
        eh_maus_tratos = (d.get("tipo") or "") == "pet_denuncia_maustratos"
        consentiu = bool(d.get("consentimento_contato"))
        eh_identificada = bool(wa_clean) and (consentiu if eh_maus_tratos else True)
        d["modo_identificacao"] = "identificada" if eh_identificada else "anonima"
        d["total_denuncias_mesmo_autor"] = contagem_por_token.get(tok, 1) if tok else 1
        d["codigo_sigilo_conta"] = ("SIG-" + hashlib.sha256(tok.encode("utf-8")).hexdigest()[:6].upper()) if tok else "SIG-EXT"

        if eh_identificada:
            qtd_identificadas += 1
        else:
            qtd_anonimas += 1
            d["denunciante_whatsapp"] = ""
            if eh_maus_tratos:
                d["denunciante_nome"] = "Denunciante Sigiloso (Não autorizou contato)"
                d["autor_nome"] = "Denunciante Sigiloso"
        if d["total_denuncias_mesmo_autor"] >= 2:
            qtd_reincidentes += 1

    return jsonify({
        "status": "ok",
        "denuncias": denuncias,
        "resumo": {
            "total": len(denuncias),
            "anonimas": qtd_anonimas,
            "identificadas": qtd_identificadas,
            "reincidentes": qtd_reincidentes,
        },
    })


@app.route("/api/mesa/denuncias/<int:den_id>/status", methods=["POST"])
def api_mesa_atualizar_status_denuncia(den_id):
    data = request.json or {}
    novo_status = (data.get("status_denuncia") or "encaminhada_ong").strip()[:40]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE alertas SET status_denuncia = ? WHERE id = ?", (novo_status, den_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "id": den_id, "status_denuncia": novo_status})


@app.route("/api/mesa/anti-clonagem", methods=["GET"])
def api_mesa_listar_clonagens():
    """Auditoria interna da Mesa: lista bloqueios automáticos de fotos clonadas, radar silencioso e denúncias de falsos tutores com lastro de IP."""
    conn = get_db()
    cur = conn.cursor()
    rows = [
        dict(r)
        for r in cur.execute(
            """
            SELECT id, data_hora, tipo_evento, alerta_original_id, alerta_suspeito_id,
                   autor_tentativa_token, autor_tentativa_nome, autor_tentativa_email, autor_tentativa_ip,
                   distancia_dhash, distancia_miolo, motivo, titulo_tentado, especie, cidade, payload_resumo
            FROM tentativas_clonagem_log
            ORDER BY id DESC
            LIMIT 150
            """
        ).fetchall()
    ]
    conn.close()
    resumo = {
        "total": len(rows),
        "bloqueios_foto": sum(1 for x in rows if x.get("tipo_evento") == "bloqueio_foto"),
        "alertas_semelhantes": sum(1 for x in rows if x.get("tipo_evento") == "alerta_semelhante_silencioso"),
        "denuncias_clone": sum(1 for x in rows if x.get("tipo_evento") == "denuncia_clone"),
    }
    return jsonify({"status": "ok", "logs": rows, "resumo": resumo})


# ==============================================================================
# SISTEMA DE COMENTÁRIOS DOS CARDS & SUPER CARDS (REDE SOCIAL ALERTA PET BRASIL)
# - Escalável: tabela indexada + paginação (20/página) + contador em cache
# - Regras Rigo: somente cadastrados comentam, fixado no topo pelo Tutor/ONG,
#   mantém aberto em Encontrado/Adotado, anti-spam 10s, denúncia e moderação.
# ==============================================================================

@app.route("/api/alertas/<int:alerta_id>/comentarios", methods=["GET"])
def api_listar_comentarios_pet(alerta_id):
    try:
        limit = max(1, min(50, int(request.args.get("limit", 20))))
        offset = max(0, int(request.args.get("offset", 0)))
    except Exception:
        limit, offset = 20, 0

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1", (alerta_id,))
    total = cur.fetchone()[0]

    cur.execute("""
        SELECT id, alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto,
               COALESCE(foto_url, '') AS foto_url,
               COALESCE(foto_risco_nivel, 'normal') AS foto_risco_nivel,
               COALESCE(foto_risco_motivo, '') AS foto_risco_motivo,
               COALESCE(denunciado, 0) AS denunciado,
               CAST((strftime('%s', 'now') - strftime('%s', created_at)) AS INTEGER) AS idade_segundos,
               fixado, created_at
        FROM comentarios_pets
        WHERE alerta_id = ? AND ativo = 1
        ORDER BY id DESC
        LIMIT ? OFFSET ?
    """, (alerta_id, limit, offset))
    itens = [dict(r) for r in cur.fetchall()]
    itens.reverse()
    fotos_u = {}
    nomes_u = {}
    try:
        for ur in cur.execute("SELECT autor_token, nome, foto_url FROM usuarios WHERE COALESCE(autor_token, '') != ''").fetchall():
            nv = (ur["nome"] or "").strip()
            if nv:
                nomes_u[ur["autor_token"]] = nv
            fv = (ur["foto_url"] or "").strip()
            if fv and not (fv.startswith("data:image/") and len(fv) <= 350):
                fotos_u[ur["autor_token"]] = fv
    except Exception:
        pass
    for it in itens:
        tok_c = it.get("autor_token") or ""
        if tok_c in nomes_u:
            it["autor_nome"] = nomes_u[tok_c]
        if tok_c in fotos_u:
            it["autor_foto"] = fotos_u[tok_c]
        idade_s = int(it.get("idade_segundos") or 0)
        den_flag = int(it.get("denunciado") or 0)
        it["pode_excluir_tempo"] = (den_flag == 0 and idade_s <= 600)
    conn.close()

    return jsonify({
        "ok": True,
        "alerta_id": alerta_id,
        "total": total,
        "has_more": (offset + len(itens)) < total,
        "comentarios": itens
    })


def _normalizar_num_extenso_sequencial(texto_limpo):
    """
    Converte sequencias de palavras numericas por extenso (inclusive 1 palavra por linha) apenas quando
    formarem cadeia suspeita (>= 6 algarismos), preservando frases comuns como 'vi dois cachorros'.
    """
    mapa_dig = {
        "zero": "0", "oh": "0",
        "um": "1", "uma": "1", "hum": "1",
        "dois": "2", "duas": "2",
        "tres": "3",
        "quatro": "4",
        "cinco": "5",
        "seis": "6", "meia": "6",
        "sete": "7",
        "oito": "8",
        "nove": "9",
    }
    tokens = re.findall(r"[a-z0-9]+", texto_limpo)
    cadeias_digitos = []
    buf = []
    for tk in tokens:
        if tk in mapa_dig:
            buf.append(mapa_dig[tk])
        elif tk.isdigit():
            buf.extend(list(tk))
        elif tk in ("e", "traco", "barra", "ponto", "ddd", "zap", "whats"):
            continue
        else:
            if len(buf) >= 6:
                cadeias_digitos.append("".join(buf))
            buf = []
    if len(buf) >= 6:
        cadeias_digitos.append("".join(buf))
    return cadeias_digitos


def _contem_contato_ou_pix(texto, textos_recentes=None):
    """
    Filtro equilibrado antigolpe para Chat de Transparencia:
    - Achata quebras de linha (inclusive 1 palavra/numero por linha);
    - Detecta sequencias >= 8 digitos juntas ou em cadeias por extenso, chaves Pix e contatos externos;
    - Nao bloqueia horarios ('14h', '14:30'), pesos ('12 kg') nem quantidades pequenas ('2 caes', 'rua 7').
    """
    import unicodedata

    def _norm(s):
        n = unicodedata.normalize("NFD", str(s or "").lower())
        n = "".join(ch for ch in n if unicodedata.category(ch) != "Mn")
        return re.sub(r"[\r\n\t]+", " ", n).strip()

    def _checar_bloco(s_raw):
        norm = _norm(s_raw)
        if not norm:
            return None

        # Remove horarios, datas e medidas legitimas antes de somar digitos contiguos
        sem_leg = re.sub(r"\b\d{1,2}\s*:\s*\d{2}\b", " ", norm)
        sem_leg = re.sub(r"\b\d{1,2}\s*(?:h|hs|hrs|hora|horas)\b", " ", sem_leg)
        sem_leg = re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", " ", sem_leg)
        sem_leg = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:kg|quilos?|g|km|metros?|anos?|meses?|dias?)\b", " ", sem_leg)

        # 1) Sequencia de 8+ digitos separados por espacos/pontos/hifens/barras/parenteses (inclusive 1 por linha)
        for m_sep in re.finditer(r"(?:\d[\s.\-/()*_•|]*){8,}", sem_leg):
            so_digs = re.sub(r"\D", "", m_sep.group(0))
            if len(so_digs) >= 8:
                return "telefone_ou_cpf"

        # 2) Numeros por extenso sequenciais (inclusive escritos em linhas separadas)
        for cad in _normalizar_num_extenso_sequencial(sem_leg):
            if len(cad) >= 8:
                return "numero_por_extenso"

        # 3) E-mail / arroba / mensageiros / handles externos
        if re.search(r"[a-z0-9._%+-]+\s*@\s*[a-z0-9.-]+\.[a-z]{2,}", norm):
            return "email_contato"
        if re.search(r"\barroba\b.{0,28}\b(gmail|hotmail|outlook|yahoo|uol|terra|live|icloud)\b", norm):
            return "email_disfarcado"
        if re.search(r"\b(wa\.me|whatsapp|wpp|zapzap|zap|telegram|t\.me|instagram|insta|direct|chama\s+pv|me\s+liga)\b", norm):
            return "canal_externo"
        if re.search(r"(?:^|\s)@[a-z0-9._]{3,}", norm):
            return "arroba_perfil"

        # 4) Pix (5 tipos: chave aleatoria UUID, palavra pix/disfarces e pedidos financeiros)
        if re.search(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", norm):
            return "chave_pix_aleatoria"
        if re.search(r"\b(p[\W_]*[i1l][\W_]*x|chave\s+pix|chave\s+aleat[oó]ria|copia\s+e\s+cola|picpay|recompensa|gratifica[cç][aã]o)\b", norm):
            return "pix_ou_recompensa"
        if re.search(r"r\$\s*\d{2,}|\b\d{2,}\s*(?:reais|conto)\b", norm):
            return "valor_monetario"

        return None

    motivo = _checar_bloco(texto)
    if motivo:
        return motivo

    # 5) Anti-fatiamento sequencial: soma fragmentos numericos nao-temporais entre envios recentes
    if textos_recentes:
        def _extrair_frag_digs(txt_frag):
            f_n = _norm(txt_frag)
            f_n = re.sub(r"\b\d{1,2}\s*:\s*\d{2}\b", " ", f_n)
            f_n = re.sub(r"\b\d{1,2}\s*(?:h|hs|hrs|hora|horas)\b", " ", f_n)
            f_n = re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", " ", f_n)
            f_n = re.sub(r"\b\d+(?:[.,]\d+)?\s*(?:kg|quilos?|g|km|metros?|anos?|meses?|dias?)\b", " ", f_n)
            return "".join(re.findall(r"\d+", f_n))

        frag_atual = _extrair_frag_digs(texto)
        if frag_atual:
            frags_rec = [_extrair_frag_digs(t) for t in list(textos_recentes)[-3:]]
            frags_rec = [f for f in frags_rec if f]
            if frags_rec and len("".join(frags_rec + [frag_atual])) >= 9:
                return "fatiamento_contato"
        comb_norm = _norm(" ".join(list(textos_recentes)[-2:] + [texto]))
        if re.search(r"[a-z0-9._%+-]+\s*@\s*[a-z0-9.-]+\.[a-z]{2,}", comb_norm):
            return "fatiamento_email"

    return None


def analisar_moderacao_comentario(texto, textos_recentes=None):
    """
    MODERAÇÃO PREVENTIVA EM 4 CAMADAS (DIRETRIZ JURÍDICA RIGO):
    Analisa INTENÇÃO/CONTEXTO (não palavra solta!), evitando falsos positivos em alertas legítimos
    como 'está tendo envenenamento no bairro Lago Azul, a polícia tem que investigar'.
    Retorna: (bloqueado: bool, nivel: str, titulo: str, mensagem: str)
    """
    import unicodedata
    norm = unicodedata.normalize("NFD", str(texto or "").lower())
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    norm = re.sub(r"\s+", " ", norm).strip()

    # 1. INCITAÇÃO / APOLOGIA / AMEAÇA CONTRA ANIMAIS (Arts. 286, 287 e 147 CP c/c Lei Sansão 14.064/2020)
    padroes_incitacao = [
        r"\b(tem que|tinha que|deveria|devia|precisa|vamos|bora|vou|quero|bom|melhor)\b.{0,28}\b(envenenar|envenena|dar chumbinho|meter chumbinho|botar chumbinho|jogar chumbinho|dar veneno|botar veneno|jogar veneno|matar|morrer|atropelar|espancar|queimar|tocar fogo|botar fogo|meter fogo|dar paulada|dar tiro|sacrificar|sumir com)\b",
        r"\b(bem feito|mereceu|merece|tomara que|que bom que|menos um|ja vai tarde)\b.{0,28}\b(morreu|morra|atropelad|envenenad|bicho|cachorr|cadela|cao|caes|gat[oa]|animal|pet)\b",
        r"\b(se|quando)\b.{0,32}\b(eu mato|eu atropelo|eu enveneno|dou veneno|dou chumbinho|meto chumbinho|passo por cima|acabo com ele|acabo com ela|acabo com esse)\b",
        r"\b(envenenar|matar|atropelar|espancar|queimar)\b.{0,20}\b(esses?|essas?|esse|essa|todo|todos|todas)\b.{0,20}\b(bicho|cachorr|cadela|cao|caes|gat[oa]|animal|animais|pet|pets)\b",
        r"\b(mete|joga|bota|da|coloca)\s+(chumbinho|veneno|fogo)\b.{0,22}\b(nel[ea]|bicho|cachorr|cadela|gat[oa]|animal|pet)\b",
    ]
    for pat in padroes_incitacao:
        if re.search(pat, norm):
            return (
                True,
                "incitacao_violencia_animal",
                "Comentário Bloqueado",
                "Comentário bloqueado pelas Diretrizes do Voz dos Pets Brasil. Incitação, apologia ou ameaça de maus-tratos contra animais (Arts. 286, 287 e 147 do Código Penal c/c Lei Sansão nº 14.064/2020) é crime. Esta tentativa não foi publicada e o registro foi preservado para análise da moderação e eventual encaminhamento às autoridades."
            )

    # 2. PALAVRÕES PESADOS E HOSTILIDADE CONTRA TUTORES / PROTETORES (Diretrizes da Comunidade)
    padroes_ofensa = [
        r"\b(filh[oa]\s+da\s+puta|fdp|vai\s+tomar\s+no\s+cu|vtnc|vai\s+se\s+f[uo]der|arrombad[oa]|desgracad[oa]|cuzao|babaca|vagabund[oa]|otari[oa]|imbecil|idiota|cala\s+a\s+boca)\b",
        r"\b(lixo\s+de\s+(dono|dona|tutor|tutora|gente|pessoa)|(dono|dona|tutor|tutora)\s+(lixo|irresponsavel\s+de\s+merda|imbecil|idiota|burr[oa]))\b",
        r"\b(burr[oa]\s+demais|gente\s+burra|tutor\s+burro|dono\s+burro)\b",
    ]
    for pat in padroes_ofensa:
        if re.search(pat, norm):
            return (
                True,
                "ofensa_hostilidade",
                "Diretrizes da Comunidade",
                "Comentário não publicado. O Voz dos Pets Brasil é um espaço exclusivo de apoio, busca e proteção animal — ofensas, palavrões e ataques a tutores ou protetores violam as Diretrizes da Comunidade e podem resultar em suspensão da conta."
            )

    # 4. BLOQUEIO ANTIGOLPE NO CHAT DE TRANSPARÊNCIA (TELEFONE, PIX, LINKS DE CONTATO E RECOMPENSA)
    motivo_contato = _contem_contato_ou_pix(texto, textos_recentes=textos_recentes)
    if motivo_contato:
        return (
            True,
            "antigolpe_contato_pix",
            "Proteção Antigolpe",
            "Para proteger sua família contra golpes e emboscadas, não é permitido enviar números de telefone, WhatsApp, e-mail, @perfil, chaves Pix ou recompensa/dinheiro no Chat de Transparência. Combine usando a Mediação por ONG."
        )

    return (False, "", "", "")


@app.route("/api/alertas/<int:alerta_id>/comentarios", methods=["POST"])
def api_criar_comentario_pet(alerta_id):
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:120]
    autor_nome = (data.get("autor_nome") or "").strip()[:80]
    autor_foto = (data.get("autor_foto") or "").strip()[:250000]
    if autor_foto and not (autor_foto.startswith("data:image/") or autor_foto.startswith("/static/") or autor_foto.startswith("http")):
        autor_foto = ""
    texto = (data.get("texto") or "").strip()
    foto_chat = (data.get("foto_url") or "").strip()[:500000]
    if foto_chat and not (foto_chat.startswith("data:image/") or foto_chat.startswith("/static/") or foto_chat.startswith("http")):
        foto_chat = ""
    origem_captura = (data.get("origem_captura") or "").strip().lower()
    if foto_chat and origem_captura and origem_captura != "camera_ao_vivo":
        return jsonify({"ok": False, "error": "No Chat de Transparência envie apenas foto tirada na hora pela Câmera ao Vivo."}), 400
    meta_foto_cli = data.get("meta_foto_cliente") if isinstance(data.get("meta_foto_cliente"), dict) else {}

    # Regra Rigo: somente usuários com cadastro preenchido podem comentar
    if not autor_token or not autor_nome or len(autor_nome) < 2:
        return jsonify({
            "ok": False,
            "code": "CADASTRO_OBRIGATORIO",
            "error": "Complete seu cadastro no Perfil para participar do Chat de Transparência."
        }), 403

    if not texto and not foto_chat:
        return jsonify({"ok": False, "error": "Escreva uma mensagem ou tire uma foto ao vivo antes de enviar."}), 400
    if foto_chat and not texto:
        texto = "Foto ao vivo enviada no Chat de Transparência."
    if len(texto) > 600:
        texto = texto[:600]

    conn = get_db()
    cur = conn.cursor()

    # Checa se o usuário foi bloqueado pela moderação da Mesa (contas admin protegidas)
    if not _eh_conta_protegida_admin(cur, autor_token):
        bloq = cur.execute("SELECT motivo FROM usuarios_bloqueados WHERE token = ?", (autor_token,)).fetchone()
        if bloq:
            conn.close()
            return jsonify({"ok": False, "error": "Sua conta está suspensa por violação das diretrizes de segurança."}), 403

    cur.execute("SELECT * FROM alertas WHERE id = ?", (alerta_id,))
    alerta = cur.fetchone()
    if not alerta:
        conn.close()
        return jsonify({"ok": False, "error": "Publicação não encontrada."}), 404

    # Busca fragmentos recentes do mesmo autor no mesmo card (ultima 10 min) contra envio em partes
    recentes_rows = cur.execute("""
        SELECT texto FROM comentarios_pets
        WHERE alerta_id = ? AND autor_token = ? AND ativo = 1
          AND created_at >= datetime('now', '-10 minutes')
        ORDER BY id DESC LIMIT 3
    """, (alerta_id, autor_token)).fetchall()
    textos_rec = [r["texto"] for r in reversed(recentes_rows) if r["texto"]]

    # CAMADA 1..4 — MODERAÇÃO PREVENTIVA & ANTIGOLPE CONTEXTUAL
    bloqueado, nivel_mod, titulo_alerta, msg_bloqueio = analisar_moderacao_comentario(texto, textos_recentes=textos_rec)
    if bloqueado:
        if nivel_mod == "incitacao_violencia_animal":
            ip_req = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()
            u_info = cur.execute("SELECT email, whatsapp, nome FROM usuarios WHERE autor_token = ?", (autor_token,)).fetchone()
            email_usr = (u_info["email"] if u_info and u_info["email"] else "")
            wa_usr = (u_info["whatsapp"] if u_info and u_info["whatsapp"] else "")
            agora_mod = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.execute("""
                INSERT INTO alertas (
                    tipo, pilar, cidade, titulo, descricao, rua, bairro, lat, lng,
                    peso, autor_token, autor_nome, fonte_tipo, fonte_nome,
                    denunciante_nome, denunciante_whatsapp, infrator_nome,
                    orgao_destino, sigiloso, status_denuncia, created_at
                )
                VALUES ('pet_denuncia_moderacao', 'pet', ?, ?, ?, '', ?, 0, 0, 5, ?, ?, 'moderacao_automatica', 'Filtro Preventivo Alerta Pet', ?, ?, ?, 'Ministério Público / Delegacia de Proteção Animal', 1, 'nova', ?)
            """, (
                alerta["cidade"] or "Cascavel",
                f"MODERAÇÃO PREVENTIVA (Art. 286/287 CP): Mensagem bloqueada em #{alerta_id}",
                f"Tentativa bloqueada ANTES da publicação na ocorrência #{alerta_id} ({alerta['titulo'] or 'Pet'}).\nTexto digitado: \"{texto}\"\nAutor: {autor_nome} | E-mail Google: {email_usr or '-'} | Token: {autor_token} | IP: {ip_req} | Data/Hora: {agora_mod}",
                alerta["bairro"] or "",
                autor_token,
                autor_nome,
                "Moderação Automática Voz dos Pets",
                wa_usr,
                f"{autor_nome} ({email_usr or autor_token})",
                agora_mod,
            ))
            conn.commit()
        conn.close()
        return jsonify({
            "ok": False,
            "code": "MODERACAO_BLOQUEADA",
            "nivel": nivel_mod,
            "titulo_alerta": titulo_alerta,
            "error": msg_bloqueio
        }), 422

    # Validacao Anti-Copia e Anti-Tela / Anti-IA quando houver foto ao vivo no chat
    risco_chat_lvl = "normal"
    risco_chat_motivo = ""
    meta_chat_json = ""
    if foto_chat:
        chat_dhash = _resolver_dhash_foto(foto_chat) or str(data.get("foto_dhash") or "").strip()[:16]
        copiada_c, motivo_cop_c = _verificar_foto_copiada_anuncio(cur, alerta, foto_chat, chat_dhash)
        if copiada_c:
            conn.close()
            return jsonify({
                "ok": False,
                "error": f"Foto recusada (Trava Anti-Cópia): {motivo_cop_c} Tire uma foto real pela câmera agora."
            }), 400
        risco_chat_lvl, meta_chat_eval = _avaliar_risco_foto_avistamento(
            foto_chat,
            origem_captura=origem_captura or "camera_ao_vivo",
            meta_cliente=meta_foto_cli,
        )
        risco_chat_motivo = ",".join(meta_chat_eval.get("motivos_risco") or [])[:220]
        meta_chat_json = json.dumps(meta_chat_eval, ensure_ascii=False)[:1800]

    # Proteção anti-spam: mínimo 6 segundos entre mensagens do mesmo usuário
    cur.execute("""
        SELECT (strftime('%s', 'now') - strftime('%s', created_at)) AS segs
        FROM comentarios_pets
        WHERE autor_token = ? AND ativo = 1
        ORDER BY id DESC LIMIT 1
    """, (autor_token,))
    ult = cur.fetchone()
    if ult and ult["segs"] is not None and ult["segs"] < 6:
        conn.close()
        return jsonify({"ok": False, "error": "Aguarde alguns segundos antes de enviar outra mensagem."}), 429

    # Descobre papel institucional do autor (Tutor do post / ONG / Protetor / Usuário)
    autor_papel = "usuario"
    if alerta["autor_token"] and alerta["autor_token"] == autor_token:
        autor_papel = "tutor"
    else:
        cur.execute("SELECT tipo_perfil, foto_url, nome FROM usuarios WHERE autor_token = ?", (autor_token,))
        u = cur.fetchone()
        if u:
            if not autor_foto and u["foto_url"]:
                autor_foto = u["foto_url"]
            tp = (u["tipo_perfil"] or "").lower()
            if tp in ("ong", "protetor"):
                autor_papel = tp

    cur.execute("""
        INSERT INTO comentarios_pets (
            alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto,
            foto_url, foto_risco_nivel, foto_risco_motivo, foto_meta_json, fixado, ativo
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1)
    """, (
        alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto,
        foto_chat, risco_chat_lvl, risco_chat_motivo, meta_chat_json
    ))
    novo_id = cur.lastrowid

    cur.execute("SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1", (alerta_id,))
    total = cur.fetchone()[0]
    cur.execute("UPDATE alertas SET total_comentarios = ? WHERE id = ?", (total, alerta_id))

    cur.execute("""
        SELECT id, alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto,
               COALESCE(foto_url, '') AS foto_url,
               COALESCE(foto_risco_nivel, 'normal') AS foto_risco_nivel,
               COALESCE(foto_risco_motivo, '') AS foto_risco_motivo,
               COALESCE(denunciado, 0) AS denunciado,
               CAST((strftime('%s', 'now') - strftime('%s', created_at)) AS INTEGER) AS idade_segundos,
               fixado, created_at
        FROM comentarios_pets WHERE id = ?
    """, (novo_id,))
    criado = dict(cur.fetchone())
    criado["pode_excluir_tempo"] = True

    conn.commit()
    conn.close()
    return jsonify({"ok": True, "comentario": criado, "total": total}), 201


@app.route("/api/comentarios/<int:comentario_id>/fixar", methods=["POST"])
def api_fixar_comentario_pet(comentario_id):
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, alerta_id, fixado FROM comentarios_pets WHERE id = ? AND ativo = 1", (comentario_id,))
    com = cur.fetchone()
    if not com:
        conn.close()
        return jsonify({"ok": False, "error": "Comentário não encontrado."}), 404

    cur.execute("SELECT autor_token FROM alertas WHERE id = ?", (com["alerta_id"],))
    alerta = cur.fetchone()
    eh_dono = bool(alerta and alerta["autor_token"] and alerta["autor_token"] == autor_token)
    eh_admin = autor_token in ("token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "tutor_rodrigo", "alerta_pet_brasil_oficial")

    if not (eh_dono or eh_admin):
        conn.close()
        return jsonify({"ok": False, "error": "Apenas o tutor da publicação ou administração pode fixar comentários."}), 403

    novo_estado = 0 if com["fixado"] else 1
    if novo_estado == 1:
        # Garante no máximo 1 comentário fixado por animal
        cur.execute("UPDATE comentarios_pets SET fixado = 0 WHERE alerta_id = ?", (com["alerta_id"],))
    cur.execute("UPDATE comentarios_pets SET fixado = ? WHERE id = ?", (novo_estado, comentario_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": comentario_id, "fixado": novo_estado})


@app.route("/api/comentarios/<int:comentario_id>", methods=["DELETE"])
def api_excluir_comentario_pet(comentario_id):
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or request.args.get("autor_token") or "").strip()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, alerta_id, autor_token,
               COALESCE(denunciado, 0) AS denunciado,
               CAST((strftime('%s', 'now') - strftime('%s', created_at)) AS INTEGER) AS idade_segundos
        FROM comentarios_pets WHERE id = ? AND ativo = 1
    """, (comentario_id,))
    com = cur.fetchone()
    if not com:
        conn.close()
        return jsonify({"ok": False, "error": "Comentário não encontrado."}), 404

    eh_autor_com = bool(com["autor_token"] and com["autor_token"] == autor_token)
    eh_admin = autor_token in ("token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "tutor_rodrigo", "alerta_pet_brasil_oficial")

    if not (eh_autor_com or eh_admin):
        conn.close()
        return jsonify({"ok": False, "error": "Apenas quem enviou esta mensagem ou a moderação pode excluí-la."}), 403

    if not eh_admin:
        if int(com["denunciado"] or 0) == 1:
            conn.close()
            return jsonify({"ok": False, "error": "Esta mensagem foi denunciada para análise e não pode mais ser apagada."}), 403
        if int(com["idade_segundos"] or 0) > 600:
            conn.close()
            return jsonify({"ok": False, "error": "O prazo de 10 minutos para apagar esta mensagem já expirou. O registro permanece público por transparência."}), 403

    cur.execute("UPDATE comentarios_pets SET ativo = 0, fixado = 0 WHERE id = ?", (comentario_id,))
    cur.execute("SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1", (com["alerta_id"],))
    total = cur.fetchone()[0]
    cur.execute("UPDATE alertas SET total_comentarios = ? WHERE id = ?", (total, com["alerta_id"]))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": comentario_id, "total": total})


@app.route("/api/comentarios/<int:comentario_id>/denunciar", methods=["POST"])
def api_denunciar_comentario_pet(comentario_id):
    data = request.get_json(silent=True) or {}
    motivo = (data.get("motivo") or "Conteúdo impróprio / spam").strip()[:200]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE comentarios_pets SET denunciado = 1, motivo_denuncia = ? WHERE id = ?", (motivo, comentario_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": comentario_id})


# ==============================================================================
# ESTEIRA DE MEDIAÇÃO PRESENCIAL (ONG / PROTETOR VERIFICADO + PONTO SEGURO PARCEIRO)
# ==============================================================================

@app.route("/api/mediacoes", methods=["POST"])
def api_solicitar_mediacao_pet():
    """Registra pedido de mediação presencial, notifica ONGs/Protetores da cidade e grava registro auditável no Chat."""
    data = request.get_json(silent=True) or {}
    alerta_id = int(data.get("alerta_id") or 0)
    solicitante_token = (data.get("autor_token") or data.get("solicitante_token") or "").strip()[:120]
    solicitante_nome = (data.get("solicitante_nome") or data.get("autor_nome") or "Tutor / Usuário").strip()[:80]
    ponto_seguro_nome = (data.get("ponto_seguro_nome") or "Ponto Seguro Parceiro / Sede de ONG").strip()[:160]
    tipo_mediacao = (data.get("tipo_mediacao") or "entrega_segura").strip()[:40]
    observacao = (data.get("observacao") or "").strip()[:240]

    if not alerta_id or not solicitante_token or len(solicitante_nome) < 2:
        return jsonify({"ok": False, "error": "Complete seu cadastro oficial para solicitar mediação presencial."}), 400

    conn = get_db()
    cur = conn.cursor()
    pet = cur.execute("SELECT id, titulo, raca, cidade, bairro, autor_token FROM alertas WHERE id = ? AND ativo = 1", (alerta_id,)).fetchone()
    if not pet:
        conn.close()
        return jsonify({"ok": False, "error": "Ocorrência não encontrada ou já encerrada."}), 404

    ja_aberta = cur.execute(
        "SELECT id, status, mediador_nome FROM mediacoes_pets WHERE alerta_id = ? AND status IN ('aberta', 'aceita') ORDER BY id DESC LIMIT 1",
        (alerta_id,),
    ).fetchone()
    if ja_aberta:
        conn.close()
        return jsonify({
            "ok": False,
            "error": "Já existe uma solicitação de mediação ativa para este animal."
        }), 409

    nome_pet_limpo = _limpar_titulo_pet_sem_raca(pet["titulo"], pet["raca"] or "") or "Pet"
    cidade_pet = (pet["cidade"] or "Cascavel").strip() or "Cascavel"
    papel_sol = "tutor" if (pet["autor_token"] == solicitante_token) else "usuario"
    agora_m = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        INSERT INTO mediacoes_pets (
            alerta_id, solicitante_token, solicitante_nome, solicitante_papel,
            cidade, tipo_mediacao, ponto_seguro_nome, observacao, status, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'aberta', ?)
    """, (alerta_id, solicitante_token, solicitante_nome, papel_sol, cidade_pet, tipo_mediacao, ponto_seguro_nome, observacao, agora_m))
    med_id = cur.lastrowid

    # Notifica ONGs homologadas e protetores verificados da mesma cidade
    cid_norm = _norm_cidade_rede(cidade_pet)
    dests = set()
    for r_o in cur.execute("SELECT admin_token, cidade FROM ongs WHERE status = 'aprovada' AND COALESCE(admin_token, '') != ''").fetchall():
        if _norm_cidade_rede(r_o["cidade"] or "Cascavel") == cid_norm and r_o["admin_token"] != solicitante_token:
            dests.add(r_o["admin_token"])
    for r_u in cur.execute("""
        SELECT autor_token, cidade FROM usuarios
        WHERE LOWER(COALESCE(tipo_perfil, '')) IN ('ong', 'protetor')
          AND (COALESCE(verificado, 0) = 1 OR COALESCE(verificado_ong, 0) = 1)
          AND COALESCE(autor_token, '') != ''
    """).fetchall():
        if _norm_cidade_rede(r_u["cidade"] or "Cascavel") == cid_norm and r_u["autor_token"] != solicitante_token:
            dests.add(r_u["autor_token"])

    tit_notif = f"Mediação Solicitada: {nome_pet_limpo}"
    msg_notif = (
        f"{solicitante_nome} solicitou mediação presencial de ONG/Protetor para entrega segura de {nome_pet_limpo} em {cidade_pet}. "
        f"Local indicado: {ponto_seguro_nome}."
    )
    notificados = 0
    for tok_d in dests:
        try:
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'mediacao_solicitada', ?, ?, ?, ?, 0, ?)
            """, (tok_d, tit_notif, msg_notif, f"mediacao:{med_id}", str(alerta_id), agora_m))
            notificados += 1
        except Exception:
            pass

    # Registra mensagem publica oficial no Chat de Transparencia sem expor telefone/Pix
    txt_chat = f"Mediação presencial solicitada na rede de {cidade_pet}. Ponto indicado: {ponto_seguro_nome}."
    if any(k in ponto_seguro_nome.lower() for k in ("clínica", "clinica", "vet", "microchip", "hospital", "24h", "delegacia", "polícia", "guarda")):
        txt_chat += " Na clínica parceira, peça sempre a leitura do microchip no momento da conferência."
    cur.execute("""
        INSERT INTO comentarios_pets (alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto, fixado, ativo)
        VALUES (?, ?, 'Mediação Ponto Seguro', '', 'ong', ?, 0, 1)
    """, (alerta_id, solicitante_token, txt_chat[:390]))
    cur.execute("UPDATE alertas SET total_comentarios = (SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1) WHERE id = ?", (alerta_id, alerta_id))

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "ok": True,
        "mediacao_id": med_id,
        "notificados": notificados,
        "mensagem": f"Solicitação enviada na mediação de {cidade_pet}! {notificados} ONG(s)/Protetor(es) notificado(s)."
    }), 201


@app.route("/api/mediacoes/pendentes", methods=["GET"])
def api_listar_mediacoes_pendentes():
    autor_token = (request.args.get("autor_token") or "").strip()[:120]
    cidade = (request.args.get("cidade") or "").strip()
    try:
        alerta_id_filtro = int(request.args.get("alerta_id") or 0)
    except (TypeError, ValueError):
        alerta_id_filtro = 0
    cid_norm = _norm_cidade_rede(cidade) if cidade else ""

    conn = get_db()
    cur = conn.cursor()
    eh_mediador = False
    if autor_token:
        eh_ong = cur.execute("SELECT 1 FROM ongs WHERE admin_token = ? AND status = 'aprovada' LIMIT 1", (autor_token,)).fetchone()
        eh_usr = cur.execute("""
            SELECT 1 FROM usuarios
            WHERE autor_token = ? AND LOWER(COALESCE(tipo_perfil, '')) IN ('ong', 'protetor')
              AND (COALESCE(verificado, 0) = 1 OR COALESCE(verificado_ong, 0) = 1)
            LIMIT 1
        """, (autor_token,)).fetchone()
        eh_mediador = bool(eh_ong or eh_usr)

    rows = cur.execute("""
        SELECT m.*, COALESCE(a.titulo, '') AS pet_titulo, COALESCE(a.raca, '') AS pet_raca, COALESCE(a.foto_url, '') AS pet_foto_url
        FROM mediacoes_pets m
        LEFT JOIN alertas a ON a.id = m.alerta_id
        WHERE m.status IN ('aberta', 'aceita')
        ORDER BY m.id DESC LIMIT 100
    """).fetchall()
    conn.close()

    itens = []
    for r in rows:
        d = dict(r)
        if cid_norm and _norm_cidade_rede(d.get("cidade") or "") != cid_norm:
            continue
        d["pet_titulo"] = _limpar_titulo_pet_sem_raca(d.get("pet_titulo"), d.get("pet_raca") or "")
        eh_dono_sol = bool(autor_token and (d.get("solicitante_token") == autor_token or d.get("mediador_token") == autor_token))
        if alerta_id_filtro > 0 and int(d.get("alerta_id") or 0) != alerta_id_filtro and not eh_mediador:
            continue
        d["pode_aceitar"] = bool(eh_mediador and d.get("status") == "aberta" and d.get("solicitante_token") != autor_token)
        if eh_mediador or eh_dono_sol or (alerta_id_filtro > 0 and int(d.get("alerta_id") or 0) == alerta_id_filtro):
            itens.append(d)
    return jsonify({"ok": True, "eh_mediador": eh_mediador, "mediacoes": itens})


@app.route("/api/mediacoes/<int:med_id>/aceitar", methods=["POST"])
def api_aceitar_mediacao_pet(med_id):
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:120]
    if not autor_token:
        return jsonify({"ok": False, "error": "Identificação obrigatória."}), 401

    conn = get_db()
    cur = conn.cursor()
    ong = cur.execute("SELECT nome FROM ongs WHERE admin_token = ? AND status = 'aprovada' LIMIT 1", (autor_token,)).fetchone()
    usr = cur.execute("""
        SELECT nome, tipo_perfil, COALESCE(verificado, 0) AS v, COALESCE(verificado_ong, 0) AS vo
        FROM usuarios WHERE autor_token = ? LIMIT 1
    """, (autor_token,)).fetchone()

    if ong:
        med_nome, med_tipo = ong["nome"], "ong"
    elif usr and (usr["tipo_perfil"] or "").lower() in ("ong", "protetor") and (int(usr["v"] or 0) == 1 or int(usr["vo"] or 0) == 1):
        med_nome, med_tipo = (usr["nome"] or "Protetor Homologado"), "protetor"
    else:
        conn.close()
        return jsonify({"ok": False, "error": "Apenas ONGs homologadas ou Protetores verificados podem assumir uma mediação."}), 403

    med = cur.execute("SELECT * FROM mediacoes_pets WHERE id = ?", (med_id,)).fetchone()
    if not med or med["status"] != "aberta":
        conn.close()
        return jsonify({"ok": False, "error": "Mediação já assumida ou encerrada."}), 409
    if med["solicitante_token"] and med["solicitante_token"] == autor_token:
        conn.close()
        return jsonify({"ok": False, "error": "Você não pode assumir a mediação de um pedido aberto pela sua própria conta."}), 403

    agora_a = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        UPDATE mediacoes_pets
        SET status = 'aceita', mediador_token = ?, mediador_nome = ?, mediador_tipo = ?, accepted_at = ?
        WHERE id = ?
    """, (autor_token, med_nome, med_tipo, agora_a, med_id))

    if med["solicitante_token"]:
        try:
            cur.execute("""
                INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                VALUES (?, 'mediacao_aceita', ?, ?, ?, ?, 0, ?)
            """, (
                med["solicitante_token"],
                f"Mediação Assumida: {med_nome}",
                f"{med_nome} aceitou acompanhar sua entrega segura no local: {med['ponto_seguro_nome']}. Acesse o Chat de Transparência no card do animal.",
                f"mediacao_ok:{med_id}",
                str(med["alerta_id"]),
                agora_a,
            ))
        except Exception:
            pass

    txt_ok = f"{med_nome} ({'ONG Oficial' if med_tipo == 'ong' else 'Protetor Verificado'}) aceitou acompanhar presencialmente a entrega em: {med['ponto_seguro_nome']}."
    cur.execute("""
        INSERT INTO comentarios_pets (alerta_id, autor_token, autor_nome, autor_foto, autor_papel, texto, fixado, ativo)
        VALUES (?, ?, ?, '', ?, ?, 0, 1)
    """, (int(med["alerta_id"]), autor_token, med_nome, med_tipo, txt_ok[:390]))
    cur.execute("UPDATE alertas SET total_comentarios = (SELECT COUNT(*) FROM comentarios_pets WHERE alerta_id = ? AND ativo = 1) WHERE id = ?", (int(med["alerta_id"]), int(med["alerta_id"])))

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "mediacao_id": med_id, "mediador_nome": med_nome, "mediador_tipo": med_tipo})


@app.route("/api/mediacoes/<int:med_id>/concluir", methods=["POST"])
def api_concluir_mediacao_pet(med_id):
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:120]
    conn = get_db()
    cur = conn.cursor()
    med = cur.execute("SELECT * FROM mediacoes_pets WHERE id = ?", (med_id,)).fetchone()
    if not med:
        conn.close()
        return jsonify({"ok": False, "error": "Mediação não encontrada."}), 404
    if autor_token not in (med["solicitante_token"], med["mediador_token"]):
        conn.close()
        return jsonify({"ok": False, "error": "Sem permissão."}), 403
    agora_c = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("UPDATE mediacoes_pets SET status = 'concluida', concluded_at = ? WHERE id = ?", (agora_c, med_id))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "mediacao_id": med_id})


_RENDER_MIRROR_CACHE = {"ts": 0.0, "data": None}


def _consultar_espelho_render_api():
    """Espelho ao vivo da API oficial do Render (cache 120s em RAM) quando RENDER_API_KEY estiver configurada."""
    api_key = (os.environ.get("RENDER_API_KEY") or "").strip()
    service_id = (os.environ.get("RENDER_SERVICE_ID") or "srv-dbuoi59srm7s73fh8f60").strip()
    if not api_key:
        return {
            "conectada": False,
            "service_id": service_id,
            "plano_atual": "starter",
            "banda_mes_gb": None,
            "banda_projetada_mes_gb": None,
            "cpu_atual": None,
            "ram_atual_mb": None,
            "erro": None,
        }

    agora_ts = time.time()
    if _RENDER_MIRROR_CACHE["data"] and (agora_ts - _RENDER_MIRROR_CACHE["ts"]) < 120:
        return _RENDER_MIRROR_CACHE["data"]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "AlertaPetBrasil-Mesa/1.0",
    }

    def _get_json(url):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    res = {
        "conectada": True,
        "service_id": service_id,
        "plano_atual": "starter",
        "banda_mes_gb": None,
        "banda_app_gb": None,
        "banda_projetada_mes_gb": None,
        "servicos_detalhe": [],
        "cpu_atual": None,
        "ram_atual_mb": None,
        "erro": None,
        "atualizado_em": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    }

    try:
        svc = _get_json(f"https://api.render.com/v1/services/{urllib.parse.quote(service_id)}")
        svc_details = svc.get("serviceDetails") or svc.get("service", {}).get("serviceDetails") or {}
        if svc_details.get("plan"):
            res["plano_atual"] = str(svc_details.get("plan")).lower()
    except Exception as _e_svc:
        res["erro"] = f"Falha ao ler serviço Render: {_e_svc}"

    try:
        # Lista todos os serviços do Workspace para somar a banda real da fatura (que soma o workspace inteiro)
        all_ids = [service_id]
        nomes_map = {service_id: "alerta-urbano-cascavel"}
        try:
            svcs_list = _get_json("https://api.render.com/v1/services?limit=25")
            if isinstance(svcs_list, list) and svcs_list:
                all_ids = []
                for item in svcs_list:
                    s = item.get("service", item) if isinstance(item, dict) else {}
                    if s.get("id"):
                        all_ids.append(s["id"])
                        nomes_map[s["id"]] = s.get("name") or s["id"]
                if service_id not in all_ids:
                    all_ids.append(service_id)
        except Exception:
            pass

        now_utc = datetime.utcnow()
        inicio_mes = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        qs = urllib.parse.urlencode({
            "resource": ",".join(all_ids),
            "startTime": inicio_mes.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endTime": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "resolutionSeconds": 3600,
        })
        bw = _get_json(f"https://api.render.com/v1/metrics/bandwidth?{qs}")
        total_gb = 0.0
        app_gb = 0.0
        detalhes = []
        series = bw if isinstance(bw, list) else (bw.get("data") or bw.get("values") or [])
        for item in series:
            if not isinstance(item, dict):
                continue
            unit = (item.get("unit") or "mb").strip().lower()
            vals = item.get("values") or []
            soma = 0.0
            for pt in vals:
                if isinstance(pt, dict) and pt.get("value") is not None:
                    soma += float(pt["value"])
                elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    soma += float(pt[1])
            if unit == "mb":
                gb_item = soma / 1024.0
            elif unit == "gb":
                gb_item = soma
            elif unit == "kb":
                gb_item = soma / (1024.0 ** 2)
            else:
                gb_item = soma / (1024.0 ** 3)
            rid = service_id
            for lb in (item.get("labels") or []):
                if isinstance(lb, dict) and lb.get("field") in ("resource", "service") and lb.get("value"):
                    rid = lb["value"]
                    break
            total_gb += gb_item
            if rid == service_id:
                app_gb += gb_item
            detalhes.append({"id": rid, "nome": nomes_map.get(rid, rid), "gb": round(gb_item, 3)})

        gb_mes = round(total_gb, 3)
        res["banda_mes_gb"] = gb_mes
        res["banda_app_gb"] = round(app_gb, 3)
        res["servicos_detalhe"] = sorted(detalhes, key=lambda x: x["gb"], reverse=True)
        dias_decorridos = max(now_utc.day - 1 + (now_utc.hour / 24.0), 0.5)
        res["banda_projetada_mes_gb"] = round((gb_mes / dias_decorridos) * 30.0, 2)
    except Exception as _e_bw:
        if not res["erro"]:
            res["erro"] = f"Banda Render indisponível: {_e_bw}"

    try:
        now_utc = datetime.utcnow()
        start_1h = datetime.utcfromtimestamp(time.time() - 3600)
        qs_m = urllib.parse.urlencode({
            "resource": service_id,
            "startTime": start_1h.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endTime": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "resolutionSeconds": 300,
        })
        mem = _get_json(f"https://api.render.com/v1/metrics/memory?{qs_m}")
        last_mem = None
        for item in (mem if isinstance(mem, list) else []):
            vals = item.get("values") or []
            if vals:
                v = vals[-1]
                last_mem = float(v["value"]) if isinstance(v, dict) else float(v[1])
        if last_mem is not None:
            res["ram_atual_mb"] = round(last_mem / (1024 ** 2), 1)
    except Exception:
        pass

    _RENDER_MIRROR_CACHE["ts"] = agora_ts
    _RENDER_MIRROR_CACHE["data"] = res
    return res


@app.route("/api/mesa/diretoria/projecao-real", methods=["GET"])
def api_mesa_diretoria_projecao_real():
    """Telemetria real do servidor + banco + fotos + Espelho Render API vs Projeção 12 Meses."""
    conn = get_db()
    cur = conn.cursor()
    perfis_total = cur.execute("""
        SELECT COUNT(*) FROM usuarios
        WHERE autor_token != 'alerta_pet_brasil_oficial'
    """).fetchone()[0]
    perfis_reais_novos = cur.execute("""
        SELECT COUNT(*) FROM usuarios
        WHERE autor_token != 'alerta_pet_brasil_oficial'
          AND autor_token NOT LIKE 'seed_%'
    """).fetchone()[0]
    visitantes_total = 0
    visitantes_sem_cadastro = 0
    patinhas_24h = 0
    try:
        visitantes_total = cur.execute("SELECT COUNT(*) FROM dispositivos_visitantes").fetchone()[0]
        visitantes_sem_cadastro = cur.execute(
            "SELECT COUNT(*) FROM dispositivos_visitantes WHERE COALESCE(cadastrado, 0) = 0"
        ).fetchone()[0]
        patinhas_24h = cur.execute(
            "SELECT COUNT(*) FROM dispositivos_visitantes WHERE ultimo_acesso >= datetime('now', '-1 day')"
        ).fetchone()[0]
    except Exception:
        pass
    alertas_ativos = cur.execute(
        "SELECT COUNT(*) FROM alertas WHERE ativo = 1 AND pilar = 'pet' "
        "AND COALESCE(tipo, '') NOT IN ('pet_reivindicacao_tutor', 'pet_interesse_adocao', 'pet_denuncia_golpe', 'pet_denuncia_moderacao', 'pet_denuncia_maustratos')"
    ).fetchone()[0]
    ongs_ativas = cur.execute("SELECT COUNT(*) FROM ongs WHERE status = 'aprovada'").fetchone()[0]
    conn.close()

    # Fotos reais e tamanho em disco
    fotos_qtd = 0
    fotos_bytes = 0
    try:
        for fn in os.listdir(UPLOAD_FOLDER):
            fp = os.path.join(UPLOAD_FOLDER, fn)
            if os.path.isfile(fp):
                fotos_qtd += 1
                fotos_bytes += os.path.getsize(fp)
    except Exception:
        pass

    db_bytes = 0
    for suffix in ("", "-wal", "-shm"):
        p = DB_PATH + suffix
        if os.path.exists(p):
            try:
                db_bytes += os.path.getsize(p)
            except Exception:
                pass

    disco_path = PERSISTENT_DATA_DIR if USE_PERSISTENT_DISK else BASE_DIR
    disco_total_gb = 0.0
    disco_usado_gb = 0.0
    disco_livre_gb = 0.0
    disco_pct = 0.0
    try:
        du = shutil.disk_usage(disco_path)
        disco_total_gb = round(du.total / (1024 ** 3), 2)
        disco_usado_gb = round(du.used / (1024 ** 3), 2)
        disco_livre_gb = round(du.free / (1024 ** 3), 2)
        disco_pct = round((du.used / du.total) * 100.0, 1) if du.total else 0.0
    except Exception:
        pass

    render_mirror = _consultar_espelho_render_api()

    # Cálculo real de custos (Base: Dólar+IOF = R$ 6,00 | Hobby 5GB grátis | Extra US$ 0,15/GB = R$ 0,90/GB)
    plano = (render_mirror.get("plano_atual") or "starter").lower()
    custo_base_usd = 7.0 if "starter" in plano else (25.0 if "standard" in plano else (85.0 if "pro" in plano else 0.0))
    custo_disco_usd = 0.25 if USE_PERSISTENT_DISK else 0.25  # 1 GB previsto no Starter
    custo_fixo_brl = round((custo_base_usd + custo_disco_usd) * 6.0, 2)
    cota_gratis_gb = 5.0

    bw_real = render_mirror.get("banda_mes_gb")
    bw_proj = render_mirror.get("banda_projetada_mes_gb")
    extra_gb_real = round(max(0.0, (bw_real or 0.0) - cota_gratis_gb), 2) if bw_real is not None else 0.0
    extra_brl_real = round(extra_gb_real * 0.90, 2)
    extra_gb_proj = round(max(0.0, (bw_proj or 0.0) - cota_gratis_gb), 2) if bw_proj is not None else 0.0
    extra_brl_proj = round(extra_gb_proj * 0.90, 2)

    fatura_atual_brl = round(custo_fixo_brl + extra_brl_real, 2)
    fatura_projetada_fim_mes_brl = round(custo_fixo_brl + extra_brl_proj, 2)

    base_real = perfis_total + visitantes_sem_cadastro
    fotos_mb = round(fotos_bytes / (1024 ** 2), 2)
    db_mb = round(db_bytes / (1024 ** 2), 2)

    # Semáforo automático do bolso
    nivel = "verde"
    titulo_veredito = "TUDO DENTRO DO PLANO BASE — SEM CUSTO EXTRA DE UPGRADE"
    detalhe_veredito = (
        f"Base atual de {base_real} usuários/dispositivos e {fotos_qtd} fotos ({fotos_mb} MB). "
        f"Mantenha o Render Starter + Disco 1 GB (~R$ {custo_fixo_brl:.2f}/mês). "
        "Os valores extras da tabela (R$ 1,80 / R$ 5,40 / R$ 9,90) SÓ são cobrados se a banda passar de 5 GB no mês."
    )

    if bw_real is not None and bw_real > cota_gratis_gb:
        nivel = "vermelho" if extra_brl_proj >= 25.0 else "amarelo"
        titulo_veredito = (
            f"BANDA PASSOU DOS 5 GB GRÁTIS ({bw_real:.2f} GB) — EXTRA ATUAL: +R$ {extra_brl_real:.2f}"
        )
        detalhe_veredito = (
            f"Previsão de fechamento no dia 01 no Visa 4833: ~R$ {fatura_projetada_fim_mes_brl:.2f} "
            f"(fixo R$ {custo_fixo_brl:.2f} + projeção extra R$ {extra_brl_proj:.2f} para ~{bw_proj:.1f} GB/mês). "
            "Ativar Cloudflare R2 zera 100% da banda de fotos."
        )
    elif USE_PERSISTENT_DISK and disco_pct >= 75.0:
        nivel = "vermelho"
        titulo_veredito = f"ATENÇÃO: DISCO /var/data EM {disco_pct}% — HORA DE SUBIR PARA 2 GB OU LIGAR R2"
        detalhe_veredito = (
            f"O disco permanente está com {disco_usado_gb} GB usados de {disco_total_gb} GB. "
            "Subir para 2 GB custa só +R$ 1,50/mês ou mover fotos para Cloudflare R2 (10 GB grátis)."
        )
    elif base_real >= 7500 and "starter" in plano:
        nivel = "vermelho"
        titulo_veredito = "GATILHO DE CRESCIMENTO ATINGIDO: PREPARAR UPGRADE PARA RENDER STANDARD (2 GB RAM)"
        detalhe_veredito = "Base real acima de 7.500 usuários — recomenda-se migrar de Starter (512 MB RAM) para Standard (2 GB RAM)."

    return jsonify({
        "ok": True,
        "base_real": {
            "perfis_cadastrados": perfis_total,
            "perfis_reais_novos": perfis_reais_novos,
            "dispositivos_visitantes": visitantes_total,
            "visitantes_sem_cadastro": visitantes_sem_cadastro,
            "total_alcance_real": base_real,
            "patinhas_ativas_24h": patinhas_24h,
            "alertas_ativos": alertas_ativos,
            "ongs_ativas": ongs_ativas,
        },
        "armazenamento": {
            "disco_persistente_ativo": USE_PERSISTENT_DISK,
            "disco_path": disco_path,
            "fotos_qtd": fotos_qtd,
            "fotos_mb": fotos_mb,
            "db_mb": db_mb,
            "disco_total_gb": disco_total_gb,
            "disco_usado_gb": disco_usado_gb,
            "disco_livre_gb": disco_livre_gb,
            "disco_pct": disco_pct,
            "r2_ativo": bool((os.environ.get("R2_BUCKET_NAME") or "").strip()),
        },
        "render": render_mirror,
        "financeiro_mes": {
            "custo_fixo_brl": custo_fixo_brl,
            "cota_banda_gratis_gb": cota_gratis_gb,
            "banda_extra_gb": extra_gb_real,
            "custo_extra_banda_brl": extra_brl_real,
            "fatura_atual_brl": fatura_atual_brl,
            "fatura_projetada_fim_mes_brl": fatura_projetada_fim_mes_brl,
            "cartao_ref": "Visa final 4833 (Vencimento todo dia 01)",
        },
        "veredito": {
            "nivel": nivel,
            "titulo": titulo_veredito,
            "detalhe": detalhe_veredito,
        },
    })


def _ensure_cofre_diretoria_table(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cofre_diretoria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plataforma TEXT NOT NULL,
            projeto TEXT DEFAULT '',
            email_login TEXT DEFAULT '',
            telefone TEXT DEFAULT '',
            usuario TEXT DEFAULT '',
            senha_nota TEXT DEFAULT '',
            observacao TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


@app.route("/api/mesa/diretoria/cofre", methods=["GET", "POST"])
def api_mesa_diretoria_cofre():
    """Cofre privado exclusivo da Diretoria (salvo apenas no disco /var/data, nunca no GitHub)."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_cofre_diretoria_table(cur)
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        plataforma = (data.get("plataforma") or "").strip()[:120]
        if not plataforma:
            conn.close()
            return jsonify({"ok": False, "error": "Informe o nome da plataforma ou serviço."}), 400
        cur.execute("""
            INSERT INTO cofre_diretoria (plataforma, projeto, email_login, telefone, usuario, senha_nota, observacao)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            plataforma,
            (data.get("projeto") or "").strip()[:140],
            (data.get("email_login") or "").strip()[:160],
            (data.get("telefone") or "").strip()[:60],
            (data.get("usuario") or "").strip()[:120],
            (data.get("senha_nota") or "").strip()[:160],
            (data.get("observacao") or "").strip()[:400],
        ))
        conn.commit()
    rows = [dict(r) for r in cur.execute("SELECT * FROM cofre_diretoria ORDER BY id DESC").fetchall()]
    conn.close()
    return jsonify({"ok": True, "itens": rows})


@app.route("/api/mesa/diretoria/cofre/<int:item_id>", methods=["DELETE"])
def api_mesa_diretoria_cofre_delete(item_id):
    conn = get_db()
    cur = conn.cursor()
    _ensure_cofre_diretoria_table(cur)
    cur.execute("DELETE FROM cofre_diretoria WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": item_id})


COMUNIDADE_CATEGORIAS = {
    "falta_luz": {"label": "Falta de Energia", "horas": 4, "minutos": 240, "cor": "#1E3A8A", "raio_audio_m": 2000},
    "falta_agua": {"label": "Falta de Água", "horas": 6, "minutos": 360, "cor": "#2563EB", "raio_audio_m": 2000},
    "transito": {"label": "Trânsito", "horas": 1, "minutos": 45, "cor": "#7C3AED", "raio_audio_m": 800},
    "iluminacao": {"label": "Sem Iluminação", "horas": 72, "minutos": 4320, "cor": "#5B21B6", "raio_audio_m": 1500},
    "alagamento_via": {"label": "Problemas na Via", "horas": 24, "minutos": 1440, "cor": "#A21CAF", "raio_audio_m": 700},
    "lixo_dengue": {"label": "Acúmulo de Lixo", "horas": 72, "minutos": 4320, "cor": "#C026D3", "raio_audio_m": 1000},
    "meio_ambiente": {"label": "Meio Ambiente", "horas": 72, "minutos": 4320, "cor": "#065F46", "raio_audio_m": 1200},
    "vazamento_bueiro": {"label": "Problemas na Via", "horas": 24, "minutos": 1440, "cor": "#A21CAF", "raio_audio_m": 700},
}

COMUNIDADE_SUBTIPOS_OFICIAIS = {
    "falta_luz": {
        "oscilacao_meia_fase": "Oscilação de energia / meia-fase",
        "transformador_defeito": "Transformador com defeito ou estalo",
        "rompimento_rede": "Rompimento na rede ou fio caído",
        "acidente_poste": "Acidente com dano em poste",
        "sem_energia_total": "Sem energia elétrica na rua ou quadra",
    },
    "falta_agua": {
        "sem_abastecimento": "Rede sem abastecimento de água",
        "pressao_baixa": "Pressão muito baixa na rede",
        "agua_turva": "Água saindo turva ou suja",
        "abastecimento_interrompido": "Abastecimento interrompido / manutenção",
        "vazamento_rede_rua": "Vazamento visível na rede de água da rua",
    },
    "transito": {
        "acidente_colisao": "Acidente ou colisão na via",
        "congestionamento_bloqueio": "Congestionamento ou via bloqueada",
        "semaforo_defeito": "Semáforo apagado ou com defeito",
        "bloqueio_acesso": "Veículo bloqueando passagem ou garagem",
        "obra_desvio_via": "Obra, interdição ou desvio no trânsito",
    },
    "iluminacao": {
        "poste_apagado": "Poste com lâmpada apagada",
        "rua_trecho_escuro": "Rua ou trecho inteiro no escuro",
        "ponto_onibus_escuro": "Ponto de ônibus sem iluminação",
        "praca_faixa_escura": "Praça ou faixa de pedestres no escuro",
        "luz_piscando_intermitente": "Lâmpada piscando ou luz fraca no poste",
    },
    "alagamento_via": {
        "via_alagada": "Via alagada com acúmulo de água",
        "asfalto_cratera": "Asfalto danificado ou cratera na via",
        "bueiro_vazamento": "Bueiro entupido ou vazamento na via",
        "arvore_caida": "Árvore caída bloqueando a pista",
        "calcada_ponte_danificada": "Calçada, meio-fio ou passarela danificada",
    },
    "vazamento_bueiro": {
        "bueiro_vazamento": "Bueiro entupido ou vazamento na via",
        "vazamento_agua": "Vazamento de água na via pública",
        "esgoto_vazando": "Vazamento de esgoto a céu aberto",
        "boca_lobo_quebrada": "Boca de lobo danificada ou sem tampa",
    },
    "lixo_dengue": {
        "descarte_irregular": "Sacos e lixo doméstico acumulados na rua",
        "agua_parada_dengue": "Água parada / possível foco de dengue",
        "terreno_mato_lixo": "Terreno baldio com mato alto e lixo",
        "lixeira_transbordando": "Lixeira ou contêiner transbordando",
        "residuo_volumoso_entulho": "Móveis, restos de obra ou entulho na calçada",
    },
    "meio_ambiente": {
        "queimada_fumaca": "Queimada urbana ou fumaça tóxica no bairro",
        "esgoto_poluicao_corrego": "Poluição de córrego, rio ou nascente",
        "desmatamento_area_verde": "Desmatamento, corte ilegal ou invasão de área verde",
        "contaminacao_odor_quimico": "Despejo de óleo, produto químico ou mau cheiro",
        "fauna_silvestre_risco": "Animal silvestre ferido ou em área urbana",
    },
}

_SUBTIPO_URBANO_LEGADO = {
    "sem_energia_local": "rompimento_rede",
    "oscilando": "oscilacao_meia_fase",
    "fio_transformador": "transformador_defeito",
    "sem_agua": "sem_abastecimento",
    "pressao_fraca": "pressao_baixa",
    "manutencao_corte": "abastecimento_interrompido",
    "rua_alagada": "via_alagada",
    "deslizamento_buraco": "asfalto_cratera",
    "bueiro_entupido": "bueiro_vazamento",
    "via_interditada": "arvore_caida",
    "varios_postes": "rua_trecho_escuro",
    "luz_piscando": "poste_apagado",
    "praca_escura": "praca_faixa_escura",
    "entulho_calcada": "descarte_irregular",
    "foco_dengue": "agua_parada_dengue",
    "terreno_baldio": "terreno_mato_lixo",
    "lixo_acumulado": "lixeira_transbordando",
    "veiculo_calcada": "bloqueio_acesso",
    "via_bloqueada_garagem": "bloqueio_acesso",
    "transito_congestionado": "congestionamento_bloqueio",
    "descarte_entulho": "residuo_volumoso_entulho",
    "arvore_risco_poda": "desmatamento_area_verde",
    "area_verde_degradada": "desmatamento_area_verde",
}

_COMUNIDADE_BLOQUEIO_RE = re.compile(
    r"\b(ladr[aã]o|ladroes|bandid[oa]s?|assaltant\w*|assalt\w*|estupr\w*|pedofil\w*|matar|linch\w*|roubou|roubando|traficant\w*|meliant\w*|suspeit[oa]\s+de|criminos[oa]|vagabund[oa]|espanc\w*|fuzil\w*|tiroteio)\b",
    re.IGNORECASE,
)


def _montar_frase_padrao_urbano(cat, subtipo, bairro, rua, numero=""):
    meta = COMUNIDADE_CATEGORIAS.get(cat, {"label": "Utilidade Pública"})
    subs = COMUNIDADE_SUBTIPOS_OFICIAIS.get(cat, {})
    detalhe = subs.get(subtipo) or (next(iter(subs.values())) if subs else "Registro de utilidade pública")
    b = (bairro or "").strip()
    r = (rua or "").strip()
    num = (numero or "").strip()
    if r and num:
        if num.lower().startswith(("entre ", "cruzamento ")):
            linha_local = f"{r}, {num}"
        else:
            linha_local = f"{r}, próx. ao nº {num}"
    elif r:
        linha_local = r
    else:
        linha_local = "Localização marcada pelo GPS"
    linhas = [meta["label"].upper(), detalhe]
    if b:
        linhas.append(b if b.lower().startswith("bairro") else f"Bairro {b}")
    linhas.append(linha_local)
    return "\n".join(linhas)


@app.route("/api/comunidade/alertas", methods=["GET", "POST"])
def api_comunidade_alertas():
    """Alertas colaborativos Alerta Urbano (100% checklist fechado, GPS, cooldown 2h e auto-expiração)."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_comunidade_tables(cur)

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        cat = (data.get("categoria") or "").strip().lower()
        if cat == "vazamento_bueiro":
            cat = "alagamento_via"
        if cat not in COMUNIDADE_CATEGORIAS:
            conn.close()
            return jsonify({"ok": False, "error": "Categoria de utilidade pública inválida."}), 400
        meta = COMUNIDADE_CATEGORIAS[cat]
        subs = COMUNIDADE_SUBTIPOS_OFICIAIS.get(cat, {})
        subtipo = (data.get("subtipo") or "").strip().lower()
        if subtipo not in subs:
            subtipo = _SUBTIPO_URBANO_LEGADO.get(subtipo, subtipo)
        if subtipo not in subs:
            subtipo = next(iter(subs.keys())) if subs else ""

        bairro = (data.get("bairro") or "").strip()[:100]
        rua = (data.get("rua") or "").strip()[:140]
        cidade = (data.get("cidade") or "Cascavel").strip()[:100] or "Cascavel"
        estado = (data.get("estado") or "PR").strip().upper()[:2] or "PR"
        autor_nome = (data.get("autor_nome") or "Morador").strip()[:80] or "Morador"
        autor_foto = (data.get("autor_foto") or "").strip()[:120000]
        if autor_foto and not (autor_foto.startswith("data:image/") or autor_foto.startswith("/static/") or autor_foto.startswith("http")):
            autor_foto = ""
        autor_token = (data.get("autor_token") or "").strip()[:120]
        raw_desc = (data.get("descricao") or "").strip()[:320]
        try:
            lat = float(data.get("lat") or 0)
            lng = float(data.get("lng") or 0)
        except Exception:
            lat, lng = 0.0, 0.0

        # Blindagem jurídica (mesmo com checklist fechado, protege qualquer campo enviado)
        texto_check = f"{raw_desc} {rua} {bairro}"
        if _COMUNIDADE_BLOQUEIO_RE.search(texto_check):
            conn.close()
            return jsonify({
                "ok": False,
                "error": "O Alerta Urbano é exclusivo para utilidade pública e infraestrutura do bairro. Acusações criminais ou exposição de pessoas não são permitidas."
            }), 400

        # Trava Anti-Malandro (Cooldown 2h por CATEGORIA e conta — permite avisar Luz e Água juntos, mas impede spam da mesma categoria!)
        eh_fundador = autor_token in ("token_teste_rigo_presidente", "au_ycb93xuab4cmx0l046g", "alerta_pet_brasil_oficial") or ("rigoberto" in autor_nome.lower())
        if autor_token and not eh_fundador and not data.get("ignorar_cooldown_teste"):
            recente = cur.execute("""
                SELECT id FROM alertas_comunidade
                WHERE autor_token = ? AND categoria = ? AND ativo = 1 AND created_at >= datetime('now', '-2 hours')
                LIMIT 1
            """, (autor_token, cat)).fetchone()
            if recente:
                conn.close()
                return jsonify({
                    "ok": False,
                    "error": f"Você já registrou {meta['label']} nas últimas 2 horas. Você pode registrar outra categoria ou confirmar avisos de outros moradores!"
                }), 429

        # Monta texto estruturado em 4 linhas limpas 100% pelo checklist + GPS (com número aproximado ou cruzamento da quadra!)
        numero = (data.get("numero") or "").strip()[:140]
        frase_padrao = _montar_frase_padrao_urbano(cat, subtipo, bairro, rua, numero)
        titulo = meta["label"]
        horas = int(meta["horas"])
        minutos = int(meta.get("minutos") or (horas * 60))
        expira_em = cur.execute(f"SELECT datetime('now', '+{minutos} minutes')").fetchone()[0]
        cidade_norm_urb = normalizar_cidade_busca(cidade)
        cur.execute("""
            INSERT INTO alertas_comunidade
                (categoria, subtipo, titulo, descricao, bairro, rua, cidade, cidade_norm, estado, lat, lng, autor_nome, autor_foto, autor_token, confirmacoes, resolvidos, status_gestao, expira_em, ativo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 'aberto', ?, 1)
        """, (cat, subtipo, titulo, frase_padrao, bairro, rua, cidade, cidade_norm_urb, estado, lat, lng, autor_nome, autor_foto, autor_token, expira_em))
        novo_id = cur.lastrowid
        conn.commit()
        row = dict(cur.execute("SELECT * FROM alertas_comunidade WHERE id = ?", (novo_id,)).fetchone())
        conn.close()
        row["categoria_label"] = meta["label"]
        row["cor"] = meta["cor"]
        row["horas_prazo"] = horas
        return jsonify({"ok": True, "alerta": row}), 201

    # GET: retorna somente alertas ativos e ainda não expirados (filtrados no SQL antes do LIMIT)
    f_cid = (request.args.get("cidade") or "").strip()
    f_cat = (request.args.get("categoria") or "").strip().lower()
    f_cid_norm = normalizar_cidade_busca(f_cid) if (f_cid and f_cid.lower() not in ("todas", "global", "brasil", "all", "todas as cidades", "todas_as_cidades")) else ""

    # Remove cards órfãos de contas usr_* que já foram excluídas permanentemente
    try:
        cur.execute("""
            UPDATE alertas_comunidade
            SET ativo = 0, autor_foto = '', autor_nome = 'Conta excluída'
            WHERE ativo = 1
              AND COALESCE(autor_token, '') LIKE 'usr_%'
              AND autor_token NOT IN (SELECT autor_token FROM usuarios WHERE COALESCE(autor_token, '') != '')
        """)
        if cur.rowcount > 0:
            conn.commit()
    except Exception:
        pass

    com_params = []
    cid_sql_clause = ""
    if f_cid_norm:
        cid_sql_clause = " AND cidade_norm = ?"
        com_params.append(f_cid_norm)
    cat_sql_clause = ""
    if f_cat and f_cat != "todos":
        cat_sql_clause = " AND categoria = ?"
        com_params.append(f_cat)

    rows = cur.execute(f"""
        SELECT *,
               CAST((julianday(expira_em) - julianday('now')) * 1440 AS INTEGER) AS minutos_restantes
        FROM alertas_comunidade
        WHERE ativo = 1 AND expira_em > datetime('now')
          {cid_sql_clause}
          {cat_sql_clause}
        ORDER BY id DESC
        LIMIT 500
    """, com_params).fetchall()
    fotos_usuarios = {}
    nomes_usuarios = {}
    try:
        for ur in cur.execute("SELECT autor_token, nome, foto_url FROM usuarios WHERE COALESCE(autor_token, '') != ''").fetchall():
            nv = (ur["nome"] or "").strip()
            if nv:
                nomes_usuarios[ur["autor_token"]] = nv
            fv = (ur["foto_url"] or "").strip()
            if fv and not (fv.startswith("data:image/") and len(fv) <= 350):
                fotos_usuarios[ur["autor_token"]] = fv
    except Exception:
        pass
    conn.close()

    out = []
    for r in rows:
        d = dict(r)
        if f_cat and f_cat != "todos" and d.get("categoria") != f_cat:
            continue
        tok_autor = (d.get("autor_token") or "").strip()
        if tok_autor and tok_autor in nomes_usuarios:
            d["autor_nome"] = nomes_usuarios[tok_autor]
        if tok_autor and tok_autor in fotos_usuarios:
            d["autor_foto"] = fotos_usuarios[tok_autor]
        meta = COMUNIDADE_CATEGORIAS.get(d.get("categoria"), {"label": "Utilidade Pública", "horas": 12, "cor": "#7A6343"})
        d["categoria_label"] = meta["label"]
        d["cor"] = meta["cor"]
        d["horas_prazo"] = meta["horas"]
        mins = max(0, int(d.get("minutos_restantes") or 0))
        if mins >= 1440:
            d["tempo_restante_label"] = f"Ativo por +{mins // 1440}d {(mins % 1440) // 60}h"
        elif mins >= 60:
            d["tempo_restante_label"] = f"Ativo por +{mins // 60}h {mins % 60}m"
        else:
            d["tempo_restante_label"] = f"Ativo por +{mins} min"
        out.append(d)

    payload_com = json.dumps({"ok": True, "alertas": out, "categorias": COMUNIDADE_CATEGORIAS, "subtipos": COMUNIDADE_SUBTIPOS_OFICIAIS}, ensure_ascii=False)
    etag_com = f'W/"com-{hashlib.md5(payload_com.encode("utf-8")).hexdigest()[:12]}"'
    if request.headers.get("If-None-Match") == etag_com:
        r304_com = make_response("", 304)
        r304_com.headers["ETag"] = etag_com
        r304_com.headers["Cache-Control"] = "no-cache"
        return r304_com
    resp_com = make_response(payload_com, 200)
    resp_com.headers["Content-Type"] = "application/json; charset=utf-8"
    resp_com.headers["ETag"] = etag_com
    resp_com.headers["Cache-Control"] = "no-cache"
    return resp_com


@app.route("/api/mesa/diretoria/urbano", methods=["GET"])
def api_mesa_diretoria_urbano():
    """Painel Alerta Urbano na Mesa Operacional (agrupado por confirmações para repasse a lideranças/prefeitura)."""
    conn = get_db()
    cur = conn.cursor()
    _ensure_comunidade_tables(cur)
    rows = [dict(r) for r in cur.execute("""
        SELECT *,
               CAST((julianday(expira_em) - julianday('now')) * 1440 AS INTEGER) AS minutos_restantes
        FROM alertas_comunidade
        ORDER BY ativo DESC, confirmacoes DESC, id DESC
        LIMIT 300
    """).fetchall()]
    conn.close()

    ativos = [r for r in rows if int(r.get("ativo") or 0) == 1 and int(r.get("minutos_restantes") or 0) > 0]
    total_conf = sum(int(r.get("confirmacoes") or 1) for r in ativos)
    por_bairro = {}
    for r in ativos:
        b = (r.get("bairro") or "Sem bairro").strip()
        por_bairro[b] = por_bairro.get(b, 0) + int(r.get("confirmacoes") or 1)
    ranking_bairros = sorted([{"bairro": k, "confirmacoes": v} for k, v in por_bairro.items()], key=lambda x: x["confirmacoes"], reverse=True)

    for r in rows:
        meta = COMUNIDADE_CATEGORIAS.get(r.get("categoria"), {"label": r.get("categoria"), "cor": "#7A6343"})
        r["categoria_label"] = meta["label"]
        r["cor"] = meta["cor"]
        r["expirado"] = int(r.get("minutos_restantes") or 0) <= 0

    return jsonify({
        "ok": True,
        "kpis": {
            "ativos": len(ativos),
            "confirmacoes_ativas": total_conf,
            "encaminhados": sum(1 for r in rows if (r.get("status_gestao") or "") == "encaminhado"),
            "resolvidos": sum(1 for r in rows if (r.get("status_gestao") or "") == "resolvido" or int(r.get("ativo") or 0) == 0),
        },
        "ranking_bairros": ranking_bairros[:15],
        "itens": rows,
    })


@app.route("/api/mesa/diretoria/urbano/<int:alerta_id>/status", methods=["POST"])
def api_mesa_diretoria_urbano_status(alerta_id):
    data = request.get_json(silent=True) or {}
    st = (data.get("status_gestao") or "aberto").strip().lower()
    if st not in ("aberto", "encaminhado", "resolvido"):
        return jsonify({"ok": False, "error": "Status inválido."}), 400
    conn = get_db()
    cur = conn.cursor()
    _ensure_comunidade_tables(cur)
    if st == "resolvido":
        cur.execute("UPDATE alertas_comunidade SET status_gestao = ?, ativo = 0 WHERE id = ?", (st, alerta_id))
    else:
        cur.execute("UPDATE alertas_comunidade SET status_gestao = ?, ativo = 1 WHERE id = ?", (st, alerta_id))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": alerta_id, "status_gestao": st})


@app.route("/api/comunidade/alertas/<int:alerta_id>/confirmar", methods=["POST"])
def api_comunidade_confirmar(alerta_id):
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or request.remote_addr or "anon").strip()[:120]
    conn = get_db()
    cur = conn.cursor()
    _ensure_comunidade_tables(cur)
    cur.execute("SELECT id, confirmacoes FROM alertas_comunidade WHERE id = ? AND ativo = 1", (alerta_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "Aviso não encontrado ou já encerrado."}), 404
    ja_votou = False
    try:
        cur.execute(
            "INSERT INTO alertas_comunidade_votos (alerta_id, autor_token, acao) VALUES (?, ?, 'confirmar')",
            (alerta_id, token),
        )
        cur.execute("UPDATE alertas_comunidade SET confirmacoes = confirmacoes + 1 WHERE id = ?", (alerta_id,))
        conn.commit()
    except sqlite3.IntegrityError:
        ja_votou = True
    total = cur.execute("SELECT confirmacoes FROM alertas_comunidade WHERE id = ?", (alerta_id,)).fetchone()[0]
    conn.close()
    return jsonify({"ok": True, "id": alerta_id, "confirmacoes": total, "ja_votou": ja_votou})


@app.route("/api/comunidade/alertas/<int:alerta_id>/resolver", methods=["POST"])
def api_comunidade_resolver(alerta_id):
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or request.remote_addr or "anon").strip()[:120]
    conn = get_db()
    cur = conn.cursor()
    _ensure_comunidade_tables(cur)
    cur.execute("SELECT id, autor_token, resolvidos FROM alertas_comunidade WHERE id = ? AND ativo = 1", (alerta_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "Aviso já encerrado."}), 404

    eh_autor = bool(row["autor_token"] and row["autor_token"] == token)
    try:
        cur.execute(
            "INSERT INTO alertas_comunidade_votos (alerta_id, autor_token, acao) VALUES (?, ?, 'resolver')",
            (alerta_id, token),
        )
        cur.execute("UPDATE alertas_comunidade SET resolvidos = resolvidos + 1 WHERE id = ?", (alerta_id,))
    except sqlite3.IntegrityError:
        pass

    novos_res = cur.execute("SELECT resolvidos FROM alertas_comunidade WHERE id = ?", (alerta_id,)).fetchone()[0]
    encerrado = bool(eh_autor or novos_res >= 2)
    if encerrado:
        cur.execute("UPDATE alertas_comunidade SET ativo = 0 WHERE id = ?", (alerta_id,))
    else:
        # Modelo agil (estilo Waze): 1a confirmacao de 'Ja Normalizou' reduz validade restante para no maximo 15 min
        cur.execute("""
            UPDATE alertas_comunidade
            SET expira_em = MIN(expira_em, datetime('now', '+15 minutes'))
            WHERE id = ? AND ativo = 1
        """, (alerta_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "id": alerta_id, "resolvidos": novos_res, "encerrado": encerrado})


_FRASES_AUDIO_TRANSITO = {
    "acidente_colisao": "Acidente ou colisão à frente",
    "congestionamento_bloqueio": "Lentidão ou via bloqueada à frente",
    "semaforo_defeito": "Semáforo com defeito ou apagado à frente",
    "bloqueio_acesso": "Obstrução na via à frente",
}


_URBANO_AUDIO_CACHE = {}


@app.route("/api/copiloto/urbano-audio", methods=["GET"])
def api_copiloto_urbano_audio():
    """Retorna somente alertas de TRÂNSITO agrupados por proximidade estilo Waze (com cache RAM + ETag 304 + rate limit)."""
    import math
    ok_ua, _ = _verificar_rate_limit_geral("urbano_audio_ip", _obter_ip_cliente(), 60, 60, registrar=True)
    if not ok_ua:
        return jsonify({"error": "Limite de consultas excedido. Aguarde alguns segundos."}), 429
    cidade_param = (request.args.get("cidade") or "Cascavel").strip()
    cidade_norm = _norm_cidade_rede(cidade_param)
    cache_hit = _URBANO_AUDIO_CACHE.get(cidade_norm)
    if cache_hit and (time.time() - cache_hit[0]) < 30:
        body_ua, etag_ua = cache_hit[1], cache_hit[2]
        if request.headers.get("If-None-Match") == etag_ua:
            r304 = make_response("", 304)
            r304.headers["ETag"] = etag_ua
            r304.headers["Cache-Control"] = "no-cache"
            return r304
        r200 = make_response(body_ua, 200)
        r200.headers["Content-Type"] = "application/json; charset=utf-8"
        r200.headers["ETag"] = etag_ua
        r200.headers["Cache-Control"] = "no-cache"
        return r200
    conn = get_db()
    cur = conn.cursor()
    escassez = _calcular_escassez_mercado(cur)
    base_usuarios = int(escassez.get("base_usuarios") or 0)
    if base_usuarios < 2000:
        quorum_min = 3
    elif base_usuarios < 10000:
        quorum_min = 6
    else:
        quorum_min = 10

    rows = [dict(r) for r in cur.execute("""
        SELECT id, categoria, subtipo, bairro, rua, cidade, lat, lng, confirmacoes, created_at
        FROM alertas_comunidade
        WHERE ativo = 1 AND categoria = 'transito' AND expira_em > datetime('now')
        ORDER BY confirmacoes DESC, id DESC
        LIMIT 200
    """).fetchall()]
    conn.close()

    def _dist_m(lat1, lng1, lat2, lng2):
        r = 6371000.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lng2 - lng1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))

    clusters = []
    for row in rows:
        if cidade_norm and cidade_norm not in _norm_cidade_rede(row.get("cidade") or "Cascavel"):
            continue
        rlat = float(row.get("lat") or 0)
        rlng = float(row.get("lng") or 0)
        if not rlat or not rlng:
            continue
        cat = row.get("categoria") or ""
        if cat != "transito":
            continue
        conf = max(1, int(row.get("confirmacoes") or 1))
        pareado = None
        for cl in clusters:
            if _dist_m(cl["lat"], cl["lng"], rlat, rlng) <= 750.0:
                pareado = cl
                break
        if pareado:
            pareado["confirmacoes_total"] += conf
            pareado["relatos"] += 1
        else:
            meta = COMUNIDADE_CATEGORIAS[cat]
            sub_key = _SUBTIPO_URBANO_LEGADO.get(row.get("subtipo") or "", row.get("subtipo") or "")
            base_waze = _FRASES_AUDIO_TRANSITO.get(sub_key, "Ocorrência de trânsito à frente")
            rua_txt = (row.get("rua") or "").strip()
            bairro_txt = (row.get("bairro") or "").strip()
            onde = f" na {rua_txt}" if rua_txt else (f" no bairro {bairro_txt}" if bairro_txt else " na sua região")
            clusters.append({
                "id": int(row["id"]),
                "categoria": cat,
                "categoria_label": meta["label"],
                "bairro": bairro_txt or "Cascavel",
                "lat": rlat,
                "lng": rlng,
                "raio_m": int(meta.get("raio_audio_m") or 800),
                "confirmacoes_total": conf,
                "relatos": 1,
                "frase_audio": f"{base_waze}{onde}. Reduza a velocidade.",
            })

    validados = [c for c in clusters if c["confirmacoes_total"] >= quorum_min]
    payload_ua = json.dumps({
        "ok": True,
        "quorum_minimo": quorum_min,
        "base_usuarios": base_usuarios,
        "alertas": validados,
    }, ensure_ascii=False)
    etag_ua = f'W/"urb-aud-{hashlib.md5(payload_ua.encode("utf-8")).hexdigest()[:12]}"'
    _URBANO_AUDIO_CACHE[cidade_norm] = (time.time(), payload_ua, etag_ua)
    if request.headers.get("If-None-Match") == etag_ua:
        r304 = make_response("", 304)
        r304.headers["ETag"] = etag_ua
        r304.headers["Cache-Control"] = "no-cache"
        return r304
    r200 = make_response(payload_ua, 200)
    r200.headers["Content-Type"] = "application/json; charset=utf-8"
    r200.headers["ETag"] = etag_ua
    r200.headers["Cache-Control"] = "no-cache"
    return r200


@app.route("/api/health", methods=["GET"])
def api_health_check():
    """Health check ultraleve para Zero-Downtime Deploy do Render (evita Erro 520)."""
    return jsonify({"ok": True, "service": "alerta-pet-brasil"}), 200


# =========================================================================
# MÓDULO PÁGINAS (ONG / ESTÉTICA ANIMAL / EMPRESA) + CHAVINHA + CARROSSEL
# =========================================================================
import secrets as _apb_secrets

_TERMOS_PRECO_ESTETICA_RE = re.compile(
    r"(\br\$\s*\d|\bpix\b|\bvalor(?:es)?\b|\bpre[çc]o|\bpromo[çc][aã]o|\bdesconto|\bcombo\b|\bparcel|\bpagamento|\bcobra[nr]|\btaxa\s+de\b|\bapenas\s*\d+\s*reais|\bpor\s+\d+(?:,\d{2})?\s*reais)",
    re.IGNORECASE,
)


def _gerar_codigo_estetica(nome):
    prefixo = re.sub(r"[^A-Z0-9]", "", (nome or "EST").upper())[:6] or "EST"
    return f"EST-{prefixo}-{_apb_secrets.token_hex(2).upper()}"


def _listar_paginas_do_usuario(cur, token):
    """Lista todas as páginas (ONG, Estética Animal, Empresa Parceira) administradas/acessíveis pelo token."""
    if not token:
        return [], [], False
    paginas = []
    pendentes = []

    # 1. Páginas de ONG onde é Presidente
    for o in cur.execute("""
        SELECT id, nome, bairro, cidade, estado, cnpj, logo_url, foto_url, bio, instagram,
               whatsapp, codigo_convite, COALESCE(codigo_registro, '') as codigo_registro, status
        FROM ongs
        WHERE admin_token = ?
        ORDER BY id DESC
    """, (token,)).fetchall():
        od = dict(o)
        item = {
            "entidade_tipo": "ong",
            "entidade_id": int(od["id"]),
            "nome": od["nome"],
            "papel": "Presidente",
            "cidade": od.get("cidade") or "Cascavel",
            "estado": od.get("estado") or "PR",
            "bairro": od.get("bairro") or "",
            "foto_url": od.get("logo_url") or od.get("foto_url") or "",
            "capa_url": od.get("foto_url") or "",
            "codigo_convite": od.get("codigo_convite") or "",
            "codigo_registro": od.get("codigo_registro") or "",
            "status": od.get("status") or "pendente",
            "pode_carrossel": od.get("status") == "aprovada",
        }
        if od.get("status") == "aprovada":
            paginas.append(item)
        else:
            pendentes.append(item)

    # 2. Páginas de Estética Animal / Banho & Tosa (Admin ou membro autorizado)
    vistos_est = set()
    for e in cur.execute("""
        SELECT e.*, 1 as eh_admin
        FROM esteticas_pet e
        WHERE e.admin_token = ?
        UNION ALL
        SELECT e.*, 0 as eh_admin
        FROM esteticas_pet e
        JOIN estetica_membros em ON em.estetica_id = e.id AND em.autor_token = ? AND em.status = 'ativo'
        WHERE e.admin_token != ?
    """, (token, token, token)).fetchall():
        ed = dict(e)
        eid = int(ed["id"])
        if eid in vistos_est:
            continue
        vistos_est.add(eid)
        item_e = {
            "entidade_tipo": "estetica",
            "entidade_id": eid,
            "nome": ed["nome"],
            "papel": "Responsável" if ed.get("eh_admin") else "Equipe Banho & Tosa",
            "cidade": ed.get("cidade") or "Cascavel",
            "estado": ed.get("estado") or "PR",
            "bairro": ed.get("bairro") or "",
            "foto_url": ed.get("foto_url") or "",
            "capa_url": ed.get("capa_url") or "",
            "codigo_convite": ed.get("codigo_convite") or "" if ed.get("eh_admin") else "",
            "codigo_registro": ed.get("codigo_registro") or "",
            "status": ed.get("status") or "pendente",
            "pode_carrossel": ed.get("status") == "aprovada",
        }
        if ed.get("status") == "aprovada":
            paginas.append(item_e)
        else:
            pendentes.append(item_e)

    # 3. Empresas Parceiras / Patrocinadoras Comerciais vinculadas ao usuário
    try:
        for pr in cur.execute("""
            SELECT id, nome, categoria, bairro, cidade, logo_url, foto_capa, ativo
            FROM parceiros
            WHERE COALESCE(admin_token, '') = ? AND ativo = 1
            ORDER BY id DESC
        """, (token,)).fetchall():
            prd = dict(pr)
            paginas.append({
                "entidade_tipo": "empresa",
                "entidade_id": int(prd["id"]),
                "nome": prd["nome"],
                "papel": "Empresa Parceira",
                "cidade": prd.get("cidade") or "Cascavel",
                "estado": "PR",
                "bairro": prd.get("bairro") or "",
                "foto_url": prd.get("logo_url") or "",
                "capa_url": prd.get("foto_capa") or "",
                "codigo_convite": "",
                "codigo_registro": "",
                "status": "aprovada",
                "pode_carrossel": True,
            })
    except Exception:
        pass

    u_row = cur.execute("""
        SELECT tipo_perfil, COALESCE(verificado, 0) as verificado, COALESCE(verificado_ong, 0) as verificado_ong, COALESCE(ong_id, 0) as ong_id, COALESCE(ong_nome, '') as ong_nome
        FROM usuarios WHERE autor_token = ? LIMIT 1
    """, (token,)).fetchone()
    eh_prot_verif = False
    if u_row:
        tp_u = (u_row["tipo_perfil"] or "").lower()
        eh_prot_verif = bool(
            (tp_u in ("protetor", "ong") and (int(u_row["verificado"] or 0) == 1 or int(u_row["verificado_ong"] or 0) == 1))
            or int(u_row["verificado"] or 0) == 1
        )
    return paginas, pendentes, eh_prot_verif


@app.route("/api/paginas/minhas", methods=["GET"])
def api_paginas_minhas():
    token = (request.args.get("autor_token") or request.headers.get("X-User-Token") or "").strip()[:100]
    if not token:
        return jsonify({"paginas": [], "pendentes": [], "eh_protetor_verificado": False, "pode_publicar_carrossel": False})
    conn = get_db()
    cur = conn.cursor()
    paginas, pendentes, eh_prot_verif = _listar_paginas_do_usuario(cur, token)
    conn.close()
    pode_car = bool(any(p.get("entidade_tipo") == "estetica" and p.get("pode_carrossel") for p in paginas))
    return jsonify({
        "ok": True,
        "paginas": paginas,
        "pendentes": pendentes,
        "eh_protetor_verificado": eh_prot_verif,
        "pode_publicar_carrossel": pode_car,
    })


@app.route("/api/esteticas/solicitar", methods=["POST"])
def api_solicitar_estetica():
    """Solicitação gratuita de Página Estética Animal / Banho & Tosa (sem arquivo de RG/CNH; validação pela Mesa)."""
    data = request.get_json(silent=True) or {}
    nome = (data.get("nome") or "").strip()[:120]
    cnpj_mei = (data.get("cnpj_mei") or data.get("cnpj") or "").strip()[:30]
    responsavel = (data.get("responsavel_nome") or "").strip()[:100]
    whatsapp = normalizar_telefone(data.get("whatsapp") or "")
    email = (data.get("email") or "").strip()[:120]
    instagram = ""
    bairro = (data.get("bairro") or "Centro").strip()[:80]
    cidade = (data.get("cidade") or "Cascavel").strip()[:80]
    estado = (data.get("estado") or "PR").strip()[:10]
    bio = (data.get("bio") or "").strip()[:500]
    foto_url, _fotos_cad_list, carrossel_fotos_json_ins = _normalizar_fotos_pet_payload(data, limite=4)
    capa_url = (data.get("capa_url") or "").strip()
    admin_token = (data.get("autor_token") or "").strip()[:100]

    if not nome or not whatsapp or not admin_token:
        return jsonify({"error": "Informe o nome do espaço, WhatsApp e esteja com cadastro ativo no app."}), 400
    ok_ibge, cid_ibge, uf_ibge, err_ibge = validar_cidade_uf_ibge(cidade, estado)
    if not ok_ibge:
        return jsonify({"error": err_ibge}), 400
    cidade, estado = cid_ibge, uf_ibge

    conn = get_db()
    cur = conn.cursor()
    qtd_pend_e = int(cur.execute("SELECT COUNT(*) FROM esteticas_pet WHERE admin_token = ? AND LOWER(COALESCE(status, '')) = 'pendente'", (admin_token,)).fetchone()[0] or 0)
    if qtd_pend_e >= 1:
        conn.close()
        return jsonify({"error": "Você já possui uma solicitação de Estética Animal em análise na Mesa. Aguarde nossa equipe concluir antes de enviar outra."}), 409
    qtd_aprov_e = int(cur.execute("SELECT COUNT(*) FROM esteticas_pet WHERE admin_token = ? AND LOWER(COALESCE(status, '')) = 'aprovada'", (admin_token,)).fetchone()[0] or 0)
    if qtd_aprov_e >= 2:
        conn.close()
        return jsonify({"error": "Limite de Páginas de Estética Animal atingido para esta conta."}), 409

    codigo = _gerar_codigo_estetica(nome)
    wa_url_est = gerar_link_whatsapp(whatsapp, f"Olá! Vi a Estética {nome} no Voz dos Pets Brasil.")
    cur.execute("""
        INSERT INTO esteticas_pet (
            nome, cnpj_mei, responsavel_nome, whatsapp, whatsapp_url, email, instagram,
            bairro, cidade, estado, bio, foto_url, capa_url, admin_token, codigo_convite, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pendente')
    """, (nome, cnpj_mei, responsavel, whatsapp, wa_url_est, email, instagram, bairro, cidade, estado, bio, foto_url, capa_url, admin_token, codigo))
    est_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify({
        "ok": True,
        "status": "pendente",
        "estetica_id": est_id,
        "nome": nome,
        "codigo_convite": codigo,
        "mensagem": f"Solicitação da estética '{nome}' enviada para análise na Mesa Operacional! Quando aprovada, sua Página e o Carrossel diário no Passeio serão liberados no aplicativo."
    }), 201


@app.route("/api/esteticas/vincular", methods=["POST"])
def api_vincular_estetica_codigo():
    """Vincula uma tosadora/sócia a uma Estética Animal aprovada usando o código oficial EST-..."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    codigo = (data.get("codigo_convite") or "").strip().upper()
    if not token or not codigo:
        return jsonify({"error": "Informe o código da página."}), 400
    conn = get_db()
    cur = conn.cursor()
    est = cur.execute("SELECT id, nome, status FROM esteticas_pet WHERE UPPER(codigo_convite) = ?", (codigo,)).fetchone()
    if not est:
        conn.close()
        return jsonify({"error": "Código de Estética Animal não encontrado."}), 404
    if est["status"] != "aprovada":
        conn.close()
        return jsonify({"error": "Esta Estética Animal ainda aguarda aprovação da Mesa ou está suspensa."}), 403
    u_row = cur.execute("SELECT nome FROM usuarios WHERE autor_token = ?", (token,)).fetchone()
    nome_u = u_row["nome"] if u_row else "Equipe Estética"
    cur.execute("""
        INSERT INTO estetica_membros (estetica_id, autor_token, nome, status)
        VALUES (?, ?, ?, 'pendente')
        ON CONFLICT(estetica_id, autor_token) DO UPDATE SET status = CASE WHEN estetica_membros.status = 'ativo' THEN 'ativo' ELSE 'pendente' END, nome = excluded.nome
    """, (est["id"], token, nome_u))
    conn.commit()
    conn.close()
    return jsonify({
        "ok": True,
        "estetica_id": est["id"],
        "nome": est["nome"],
        "mensagem": f"Solicitação enviada para a equipe '{est['nome']}'! Aguarde a aprovação da responsável."
    })


@app.route("/api/estetica/minha-rede", methods=["GET"])
def api_estetica_minha_rede():
    token = (request.args.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"estetica": None, "membros": [], "eh_dono": False})
    conn = get_db()
    cur = conn.cursor()
    est = cur.execute("SELECT * FROM esteticas_pet WHERE admin_token = ? ORDER BY id DESC LIMIT 1", (token,)).fetchone()
    eh_dono = bool(est)
    if not est:
        est = cur.execute("""
            SELECT e.* FROM esteticas_pet e
            JOIN estetica_membros em ON em.estetica_id = e.id
            WHERE em.autor_token = ? AND em.status IN ('pendente', 'ativo')
            ORDER BY e.id DESC LIMIT 1
        """, (token,)).fetchone()
    if not est:
        conn.close()
        return jsonify({"estetica": None, "membros": [], "eh_dono": False})
    est_d = dict(est)
    est_d["cnpj"] = est_d.get("cnpj_mei") or ""
    membros = [dict(m) for m in cur.execute("""
        SELECT em.id, em.autor_token, COALESCE(u.nome, em.nome) as nome, em.status,
               CASE WHEN em.status = 'ativo' THEN 1 ELSE 0 END as verificado,
               em.created_at
        FROM estetica_membros em
        LEFT JOIN usuarios u ON u.autor_token = em.autor_token
        WHERE em.estetica_id = ? AND em.status IN ('pendente', 'ativo')
        ORDER BY CASE WHEN em.status = 'pendente' THEN 0 ELSE 1 END, em.id DESC
    """, (est["id"],)).fetchall()]
    conn.close()
    return jsonify({"estetica": est_d, "membros": membros, "eh_dono": eh_dono})


@app.route("/api/estetica/gerenciar-membro", methods=["POST"])
def api_estetica_gerenciar_membro():
    data = request.get_json(silent=True) or {}
    admin_tok = (data.get("autor_token") or "").strip()[:100]
    membro_tok = (data.get("membro_token") or data.get("protetor_token") or "").strip()[:100]
    acao = (data.get("acao") or "").strip().lower()
    conn = get_db()
    cur = conn.cursor()
    est = cur.execute("SELECT id, nome, status FROM esteticas_pet WHERE admin_token = ? ORDER BY id DESC LIMIT 1", (admin_tok,)).fetchone()
    if not est:
        conn.close()
        return jsonify({"error": "Apenas o responsável da estética pode gerenciar a equipe."}), 403
    if acao == "renovar_codigo":
        novo = _gerar_codigo_estetica(est["nome"])
        cur.execute("UPDATE esteticas_pet SET codigo_convite = ? WHERE id = ?", (novo, est["id"]))
        conn.commit()
        conn.close()
        return jsonify({"ok": True, "codigo_convite": novo})
    if acao == "aprovar" and membro_tok:
        cur.execute("UPDATE estetica_membros SET status = 'ativo' WHERE estetica_id = ? AND autor_token = ?", (est["id"], membro_tok))
        conn.commit()
        conn.close()
        return jsonify({"ok": True})
    if acao in ("remover", "expulsar") and membro_tok:
        cur.execute("UPDATE estetica_membros SET status = 'removido' WHERE estetica_id = ? AND autor_token = ?", (est["id"], membro_tok))
        conn.commit()
        conn.close()
        return jsonify({"ok": True})
    conn.close()
    return jsonify({"error": "Ação inválida."}), 400


@app.route("/api/admin/esteticas/pendentes", methods=["GET"])
def api_admin_esteticas_pendentes():
    conn = get_db()
    cur = conn.cursor()
    rows = []
    for r in cur.execute("""
        SELECT * FROM esteticas_pet
        ORDER BY CASE status WHEN 'pendente' THEN 0 WHEN 'suspensa' THEN 1 WHEN 'aprovada' THEN 2 ELSE 3 END, id DESC
        LIMIT 300
    """).fetchall():
        rd = dict(r)
        rd["cnpj"] = rd.get("cnpj_mei") or ""
        rows.append(rd)
    conn.close()
    pendentes = [r for r in rows if r.get("status") == "pendente"]
    ativas = [r for r in rows if r.get("status") != "pendente"]
    return jsonify({"ok": True, "esteticas": rows, "pendentes": pendentes, "ativas": ativas})


@app.route("/api/admin/esteticas/aprovar", methods=["POST"])
def api_admin_aprovar_estetica():
    data = request.get_json(silent=True) or {}
    est_id = data.get("estetica_id")
    if not est_id:
        return jsonify({"error": "ID da estética ausente."}), 400
    conn = get_db()
    cur = conn.cursor()
    est = cur.execute("SELECT * FROM esteticas_pet WHERE id = ?", (est_id,)).fetchone()
    if not est:
        conn.close()
        return jsonify({"error": "Estética não encontrada."}), 404
    uf_r = ((est["estado"] or "PR").strip().upper()[:2]) or "PR"
    cod_reg = (est["codigo_registro"] or "").strip() or f"EST-{uf_r}-{int(est['id']):04d}"
    wa_est_norm = normalizar_telefone(est["whatsapp"] or "")
    wa_est_url = gerar_link_whatsapp(wa_est_norm, f"Olá! Vi a Estética {est['nome']} no Voz dos Pets Brasil.") if wa_est_norm else ""
    cur.execute("UPDATE esteticas_pet SET status = 'aprovada', codigo_registro = ?, whatsapp = COALESCE(NULLIF(?, ''), whatsapp), whatsapp_url = COALESCE(NULLIF(?, ''), whatsapp_url) WHERE id = ?", (cod_reg, wa_est_norm, wa_est_url, est["id"]))
    if est["admin_token"]:
        msg = (
            f"Parabéns, {est['responsavel_nome'] or est['nome']}! A página da Estética Animal '{est['nome']}' ({cod_reg}) foi homologada! "
            f"Em Pets -> Publicar -> Banho & Tosa, selecione sua Página para postar até 10 fotos/dia no Passeio (expira após 30 dias)."
        )
        cur.execute("""
            INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida)
            VALUES (?, 'estetica_homologada', ?, ?, ?, ?, 0)
        """, (est["admin_token"], f"Estética Homologada • {est['nome']}", msg, est["codigo_convite"] or "", cod_reg))
    conn.commit()
    conn.close()
    return jsonify({
        "ok": True,
        "codigo_registro": cod_reg,
        "codigo_convite": est["codigo_convite"],
        "mensagem": f"Estética '{est['nome']}' aprovada com sucesso! Página e Carrossel ativados no app."
    })


@app.route("/api/admin/esteticas/recusar", methods=["POST"])
def api_admin_recusar_estetica():
    data = request.get_json(silent=True) or {}
    est_id = data.get("estetica_id")
    if not est_id:
        return jsonify({"error": "ID ausente."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM esteticas_pet WHERE id = ? AND LOWER(COALESCE(status, '')) != 'aprovada'", (est_id,))
    removidas = cur.rowcount
    conn.commit()
    conn.close()
    if removidas <= 0:
        return jsonify({"error": "Solicitação pendente não encontrada."}), 404
    return jsonify({"ok": True})


@app.route("/api/admin/esteticas/status", methods=["POST"])
def api_admin_status_estetica():
    data = request.get_json(silent=True) or {}
    est_id = data.get("estetica_id")
    novo_status = (data.get("status") or "").strip().lower()
    if not est_id or novo_status not in ("aprovada", "suspensa", "recusada"):
        return jsonify({"error": "Dados inválidos."}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE esteticas_pet SET status = ? WHERE id = ?", (novo_status, est_id))
    if novo_status in ("suspensa", "recusada"):
        cur.execute("UPDATE alertas SET ativo = 0, status_moderacao = 'removido_mesa' WHERE entidade_tipo = 'estetica' AND entidade_id = ?", (est_id,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "status": novo_status})


@app.route("/api/admin/esteticas/excluir", methods=["POST"])
@app.route("/api/admin/esteticas/<int:est_id>/excluir", methods=["POST", "DELETE"])
def api_admin_excluir_estetica_definitivo(est_id=None):
    """Exclui definitivamente uma Estética Animal (pendente, aprovada, suspensa ou recusada) pela Mesa, limpando membros, marcações e carrosséis."""
    data = request.get_json(silent=True) or {}
    alvo_id = est_id if est_id is not None else data.get("estetica_id")
    if not alvo_id:
        return jsonify({"error": "ID da estética ausente."}), 400
    try:
        alvo_id_int = int(alvo_id)
    except (TypeError, ValueError):
        return jsonify({"error": "ID da estética inválido."}), 400

    conn = get_db()
    cur = conn.cursor()
    row = cur.execute("SELECT id, nome FROM esteticas_pet WHERE id = ?", (alvo_id_int,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Estética não encontrada."}), 404

    nome_est = row["nome"] or "Estética"
    try:
        cur.execute("DELETE FROM estetica_membros WHERE estetica_id = ?", (alvo_id_int,))
    except Exception:
        pass
    try:
        cur.execute("DELETE FROM estetica_pet_marcacoes WHERE estetica_id = ?", (alvo_id_int,))
    except Exception:
        pass
    cur.execute("UPDATE alertas SET ativo = 0, status_moderacao = 'removido_mesa' WHERE LOWER(COALESCE(entidade_tipo, '')) = 'estetica' AND entidade_id = ?", (alvo_id_int,))
    cur.execute("DELETE FROM alertas WHERE LOWER(COALESCE(entidade_tipo, '')) = 'estetica' AND entidade_id = ?", (alvo_id_int,))
    cur.execute("DELETE FROM esteticas_pet WHERE id = ?", (alvo_id_int,))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "id": alvo_id_int, "mensagem": f"Estética '{nome_est}' excluída definitivamente da Mesa e do Aplicativo."})


@app.route("/api/pagina/<entidade_tipo>/<int:entidade_id>", methods=["GET"])
def api_detalhe_pagina_entidade(entidade_tipo, entidade_id):
    """Página Pública própria de ONG, Estética Animal ou Empresa Parceira (separada do perfil pessoal do administrador)."""
    etipo = (entidade_tipo or "").strip().lower()
    if etipo == "parceiro":
        etipo = "empresa"
    if etipo not in ("ong", "estetica", "empresa"):
        return jsonify({"error": "Tipo de página inválido."}), 400
    viewer_token = (request.args.get("viewer_token") or request.args.get("autor_token") or "").strip()[:100]
    try:
        offset_ani = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset_ani = 0
    try:
        limit_ani = max(4, min(30, int(request.args.get("limit") or 12)))
    except (TypeError, ValueError):
        limit_ani = 12

    conn = get_db()
    cur = conn.cursor()
    ent = None
    membros_cnt = 0
    if etipo == "ong":
        row = cur.execute("SELECT * FROM ongs WHERE id = ? AND status = 'aprovada'", (entidade_id,)).fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Página de ONG não encontrada ou aguardando homologação."}), 404
        rd = dict(row)
        membros_cnt = int(cur.execute("SELECT COUNT(*) FROM usuarios WHERE ong_id = ? AND verificado_ong = 1", (entidade_id,)).fetchone()[0] or 0)
        ent = {
            "id": int(rd["id"]),
            "entidade_tipo": "ong",
            "autor_token": f"pagina_ong_{int(rd['id'])}",
            "admin_token": rd.get("admin_token") or "",
            "nome": rd["nome"],
            "responsavel_nome": rd.get("responsavel_nome") or "",
            "cidade": rd.get("cidade") or "Cascavel",
            "estado": rd.get("estado") or "PR",
            "bairro": rd.get("bairro") or "",
            "endereco": rd.get("endereco") or "",
            "lat": rd.get("lat") or 0,
            "lng": rd.get("lng") or 0,
            "bio": rd.get("bio") or "Instituição de proteção animal homologada no Voz dos Pets Brasil.",
            "foto_url": rd.get("logo_url") or rd.get("foto_url") or "",
            "capa_url": rd.get("foto_url") or "/static/brand/capa_perfil_01.jpg",
            "logo_url": rd.get("logo_url") or "",
            "whatsapp": normalizar_telefone(rd.get("whatsapp") or ""),
            "whatsapp_url": rd.get("whatsapp_url") or gerar_link_whatsapp(rd.get("whatsapp") or "", f"Olá! Gostaria de apoiar a ONG {rd['nome']} no Voz dos Pets Brasil."),
            "email": rd.get("email") or "" if (viewer_token and rd.get("admin_token") == viewer_token) else "",
            "cnpj": rd.get("cnpj") or "" if (viewer_token and rd.get("admin_token") == viewer_token) else "",
            "codigo_registro": rd.get("codigo_registro") or "",
            "instagram": "",
            "verificado": 1,
            "badge_perfil": f"ONG Homologada • {rd.get('codigo_registro') or ''}".strip(" •"),
            "eh_admin": bool(viewer_token and rd.get("admin_token") == viewer_token),
            "membros_count": membros_cnt,
            "patrocinadores": [],
        }
        try:
            _ensure_patrocinadores_table(cur)
            pats_ong = cur.execute("""
                SELECT id, nome, segmento, cidade, estado, tag_selo, titulo_campanha, descricao,
                       logo_data, banner_data, whatsapp, site_url, plano_tipo, apadrinhamento_modo,
                       COALESCE(teto_mensal_rs, 0) AS teto_mensal_rs
                FROM patrocinadores_campanhas
                WHERE ativo = 1 AND ong_id = ? AND COALESCE(apadrinhamento_modo, 'ong_especifica') != 'patrocinador_master'
                ORDER BY ordem ASC, id DESC
            """, (int(entidade_id),)).fetchall()
            ent["patrocinadores"] = [dict(pr) for pr in pats_ong]
        except Exception:
            pass
    elif etipo == "estetica":
        row = cur.execute("SELECT * FROM esteticas_pet WHERE id = ? AND status = 'aprovada'", (entidade_id,)).fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Página de Estética Animal não encontrada ou suspensa."}), 404
        rd = dict(row)
        eh_membro = bool(viewer_token and (rd.get("admin_token") == viewer_token or cur.execute("SELECT 1 FROM estetica_membros WHERE estetica_id = ? AND autor_token = ? AND status = 'ativo'", (entidade_id, viewer_token)).fetchone()))
        ent = {
            "id": int(rd["id"]),
            "entidade_tipo": "estetica",
            "autor_token": f"pagina_estetica_{int(rd['id'])}",
            "admin_token": rd.get("admin_token") or "",
            "nome": rd["nome"],
            "cidade": rd.get("cidade") or "Cascavel",
            "estado": rd.get("estado") or "PR",
            "bairro": rd.get("bairro") or "",
            "bio": rd.get("bio") or "Estética Animal / Banho & Tosa integrante da comunidade Alerta Pet Brasil.",
            "foto_url": rd.get("foto_url") or "",
            "capa_url": rd.get("capa_url") or "/static/brand/capa_perfil_01.jpg",
            "whatsapp": normalizar_telefone(rd.get("whatsapp") or ""),
            "whatsapp_url": rd.get("whatsapp_url") or gerar_link_whatsapp(rd.get("whatsapp") or "", f"Olá! Vi a Estética {rd['nome']} no Voz dos Pets Brasil."),
            "instagram": "",
            "verificado": 0,
            "badge_perfil": "Estética Animal • Banho & Tosa",
            "eh_admin": eh_membro,
            "membros_count": 0,
        }
    else:
        row = cur.execute("SELECT * FROM parceiros WHERE id = ? AND ativo = 1", (entidade_id,)).fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Página da empresa não encontrada."}), 404
        rd = dict(row)
        ent = {
            "id": int(rd["id"]),
            "entidade_tipo": "empresa",
            "autor_token": f"pagina_empresa_{int(rd['id'])}",
            "admin_token": rd.get("admin_token") or "",
            "nome": rd["nome"],
            "cidade": rd.get("cidade") or "Cascavel",
            "estado": "PR",
            "bairro": rd.get("bairro") or "",
            "bio": rd.get("descricao") or rd.get("subtitulo") or "Empresa Parceira oficial no Alerta Pet Brasil.",
            "foto_url": rd.get("logo_url") or "",
            "capa_url": rd.get("foto_capa") or "/static/brand/capa_perfil_01.jpg",
            "whatsapp": normalizar_telefone(rd.get("telefone_whatsapp") or ""),
            "whatsapp_url": rd.get("whatsapp_url") or gerar_link_whatsapp(rd.get("telefone_whatsapp") or "", f"Olá! Vi sua empresa ({rd['nome']}) no Voz dos Pets Brasil."),
            "instagram": "",
            "verificado": 1,
            "badge_perfil": "Empresa Parceira",
            "eh_admin": bool(viewer_token and rd.get("admin_token") == viewer_token),
            "membros_count": 0,
        }

    animais, tot_ani, tot_ado, tem_mais = _consultar_animais_perfil_publico(
        cur, "entidade_tipo = ? AND entidade_id = ?", (etipo, entidade_id), offset_ani, limit_ani
    )
    seg_tok = ent["autor_token"]
    seg_count = int(cur.execute("SELECT COUNT(*) FROM seguidores_perfil WHERE seguido_token = ?", (seg_tok,)).fetchone()[0] or 0)
    eu_sigo = bool(viewer_token and cur.execute("SELECT 1 FROM seguidores_perfil WHERE seguidor_token = ? AND seguido_token = ? LIMIT 1", (viewer_token, seg_tok)).fetchone())
    conn.close()

    ent["animais"] = animais
    ent["total_animais"] = tot_ani
    ent["total_adocao"] = tot_ado
    ent["tem_mais"] = tem_mais
    ent["seguidores_count"] = seg_count
    ent["eu_sigo"] = eu_sigo
    return jsonify({"ok": True, "entidade": ent})


@app.route("/api/carrossel/publicar", methods=["POST"])
def api_publicar_carrossel_passeio():
    """Publica/agrupa até 10 fotos no dia no Card Carrossel do Passeio (1 carrossel/dia por página/protetor; 30d p/ Estética, permanente p/ ONG e Protetor)."""
    data = request.get_json(silent=True) or {}
    autor_token = (data.get("autor_token") or "").strip()[:100]
    ctx_tipo = (data.get("contexto_tipo") or data.get("entidade_tipo") or "protetor").strip().lower() or "protetor"
    if ctx_tipo == "parceiro":
        ctx_tipo = "empresa"
    try:
        ctx_id = int(data.get("contexto_id") or data.get("entidade_id") or 0)
    except (TypeError, ValueError):
        ctx_id = 0
    titulo_raw = (data.get("titulo") or "").strip()[:120]
    desc_raw = (data.get("descricao") or "").strip()[:900]
    fotos_raw = data.get("fotos") or []
    if isinstance(fotos_raw, str):
        fotos_raw = [fotos_raw]
    fotos_novas = []
    for f in fotos_raw:
        u = str(f.get("url") if isinstance(f, dict) else f or "").strip()
        if u and u not in fotos_novas:
            fotos_novas.append(u)
    if not autor_token:
        return jsonify({"error": "Faça login para publicar no Carrossel."}), 401
    if ctx_tipo != "estetica":
        return jsonify({"error": "Publicação Banho & Tosa exclusiva para Estéticas Animais aprovadas."}), 403
    if re.search(r"(?i)(\bpix\b|chave[\s_:-]*pix|copia[\s_:-]*e[\s_:-]*cola|pagar[\s]+via[\s]+pix)", f"{titulo_raw} {desc_raw}"):
        return jsonify({"error": "Sem chance de PIX: não é permitido informar chave PIX ou links de pagamento na publicação."}), 400
    if not fotos_novas:
        return jsonify({"error": "Adicione pelo menos 1 foto para o Carrossel."}), 400
    if len(fotos_novas) > 10:
        return jsonify({"error": "Limite máximo de 10 fotos por Carrossel diário."}), 400

    conn = get_db()
    cur = conn.cursor()

    ent_nome = ""
    cid_p = (data.get("cidade") or "").strip()[:80]
    uf_p = (data.get("estado") or "PR").strip().upper()[:10]
    bairro_p = (data.get("bairro") or "").strip()[:80]

    if ctx_tipo == "ong":
        o_row = cur.execute("SELECT id, nome, cidade, estado, bairro, status FROM ongs WHERE id = ? AND admin_token = ?", (ctx_id, autor_token)).fetchone()
        if not o_row or o_row["status"] != "aprovada":
            conn.close()
            return jsonify({"error": "Apenas o presidente de uma ONG homologada pode postar pela página da ONG."}), 403
        ent_nome = o_row["nome"]
        cid_p = cid_p or o_row["cidade"] or "Cascavel"
        uf_p = uf_p or o_row["estado"] or "PR"
        bairro_p = bairro_p or o_row["bairro"] or "Centro"
    elif ctx_tipo == "estetica":
        e_row = cur.execute("""
            SELECT id, nome, cidade, estado, bairro, status FROM esteticas_pet
            WHERE id = ? AND (admin_token = ? OR EXISTS (SELECT 1 FROM estetica_membros em WHERE em.estetica_id = esteticas_pet.id AND em.autor_token = ? AND em.status = 'ativo'))
        """, (ctx_id, autor_token, autor_token)).fetchone()
        if not e_row:
            conn.close()
            return jsonify({"error": "Sem permissão para postar nesta Estética Animal."}), 403
        if e_row["status"] != "aprovada":
            conn.close()
            return jsonify({"error": "Esta página de Estética Animal ainda não está ativa ou foi suspensa pela moderação."}), 403
        # Diretriz Rigo (15/12/2026): divulgacao comercial (valores, promocoes) liberada no Carrossel de Estetica Animal neste primeiro momento
        ent_nome = e_row["nome"]
        cid_p = cid_p or e_row["cidade"] or "Cascavel"
        uf_p = uf_p or e_row["estado"] or "PR"
        bairro_p = bairro_p or e_row["bairro"] or "Centro"
    elif ctx_tipo == "empresa":
        p_row = cur.execute("SELECT id, nome, cidade, bairro, ativo FROM parceiros WHERE id = ? AND admin_token = ? AND ativo = 1", (ctx_id, autor_token)).fetchone()
        if not p_row:
            conn.close()
            return jsonify({"error": "Empresa parceira não autorizada."}), 403
        ent_nome = p_row["nome"]
        cid_p = (cid_p or (p_row["cidade"] or "Cascavel").split(" - ")[0]).strip()
        bairro_p = bairro_p or p_row["bairro"] or "Centro"
    else:
        u_row = cur.execute("SELECT id, nome, cidade, COALESCE(estado, uf, 'PR') as uf, bairro, tipo_perfil, COALESCE(verificado, 0) as verificado, COALESCE(verificado_ong, 0) as verificado_ong FROM usuarios WHERE autor_token = ?", (autor_token,)).fetchone()
        if not u_row or not (int(u_row["verificado"] or 0) == 1 or int(u_row["verificado_ong"] or 0) == 1):
            conn.close()
            return jsonify({"error": "O Carrossel de protetor exige verificação pela sua ONG ou pela Diretoria na Mesa."}), 403
        ctx_id = int(u_row["id"])
        ent_nome = u_row["nome"] or "Protetor Verificado"
        cid_p = cid_p or u_row["cidade"] or "Cascavel"
        uf_p = uf_p or u_row["uf"] or "PR"
        bairro_p = bairro_p or u_row["bairro"] or "Centro"

    hoje_prefix = datetime.now().strftime("%Y-%m-%d")
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    expira_em = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S") if ctx_tipo == "estetica" else ""

    if ctx_tipo == "protetor":
        existente = cur.execute("""
            SELECT id, titulo, descricao, foto_url, carrossel_fotos_json
            FROM alertas
            WHERE tipo = 'carrossel_passeio' AND entidade_tipo = 'protetor' AND autor_token = ?
              AND ativo = 1 AND COALESCE(status_moderacao, 'ativo') = 'ativo'
              AND substr(created_at, 1, 10) = ?
            ORDER BY id DESC LIMIT 1
        """, (autor_token, hoje_prefix)).fetchone()
    else:
        existente = cur.execute("""
            SELECT id, titulo, descricao, foto_url, carrossel_fotos_json
            FROM alertas
            WHERE tipo = 'carrossel_passeio' AND entidade_tipo = ? AND entidade_id = ?
              AND ativo = 1 AND COALESCE(status_moderacao, 'ativo') = 'ativo'
              AND substr(created_at, 1, 10) = ?
            ORDER BY id DESC LIMIT 1
        """, (ctx_tipo, ctx_id, hoje_prefix)).fetchone()

    titulo_final = titulo_raw or f"Banho & Tosa • {ent_nome}"
    desc_final = desc_raw or f"Pets atendidos com carinho hoje no {ent_nome}."

    if existente:
        fotos_existentes = _parse_carrossel_fotos(existente["carrossel_fotos_json"], existente["foto_url"])
        combinadas = list(fotos_existentes)
        adicionadas = 0
        for fn in fotos_novas:
            if fn not in combinadas:
                if len(combinadas) >= 10:
                    conn.close()
                    return jsonify({"error": f"O Carrossel de hoje já atingiu o limite máximo de 10 fotos ({len(combinadas)}/10)."}), 400
                combinadas.append(fn)
                adicionadas += 1
        nova_desc = existente["descricao"] or desc_final
        if desc_raw and desc_raw not in nova_desc:
            nova_desc = f"{nova_desc}\n• {desc_raw}"[:900]
        cur.execute("""
            UPDATE alertas
            SET foto_url = ?, carrossel_fotos_json = ?, descricao = ?, titulo = ?, created_at = ?
            WHERE id = ?
        """, (combinadas[0], json.dumps(combinadas, ensure_ascii=False), nova_desc, titulo_raw or existente["titulo"], agora, existente["id"]))
        alerta_id = int(existente["id"])
        total_fotos = len(combinadas)
        agrupado = True
    else:
        combinadas = fotos_novas[:10]
        cid_norm = normalizar_cidade_busca(cid_p)
        cur.execute("""
            INSERT INTO alertas (
                tipo, pilar, cidade, cidade_norm, estado, uf, titulo, descricao, rua, bairro, lat, lng,
                peso, foto_url, autor_token, autor_nome, fonte_tipo, fonte_nome,
                especie, porte, status_pet, sigiloso, total_apoios,
                carrossel_fotos_json, entidade_tipo, entidade_id, expira_em, denuncias_qtd, status_moderacao, created_at
            )
            VALUES ('carrossel_passeio', 'pet', ?, ?, ?, ?, ?, ?, '', ?, 0, 0,
                    1, ?, ?, ?, 'comunidade_pet', ?,
                    'Pet', 'Carrossel', 'carrossel', 0, 1,
                    ?, ?, ?, ?, 0, 'ativo', ?)
        """, (
            cid_p, cid_norm, uf_p, uf_p, titulo_final, desc_final, bairro_p,
            combinadas[0], autor_token, ent_nome, ent_nome,
            json.dumps(combinadas, ensure_ascii=False), ctx_tipo, ctx_id, expira_em, agora
        ))
        alerta_id = cur.lastrowid
        total_fotos = len(combinadas)
        agrupado = False

    marcacoes_enviadas = []
    fcm_destinos_marc = []
    marcacoes_raw = data.get("marcacoes")
    if ctx_tipo == "estetica" and isinstance(marcacoes_raw, list) and marcacoes_raw:
        for item_m in marcacoes_raw[:10]:
            try:
                pid_m = int(item_m.get("pet_id") if isinstance(item_m, dict) else item_m or 0)
            except (TypeError, ValueError):
                pid_m = 0
            if pid_m <= 0:
                continue
            mp_m = cur.execute("""
                SELECT id, autor_token, nome, COALESCE(visibilidade, 'publico') AS visibilidade, COALESCE(status_ciclo, 'seguro') AS status_ciclo
                FROM meus_pets WHERE id = ?
            """, (pid_m,)).fetchone()
            if not mp_m or str(mp_m["visibilidade"]).lower() == "discreto":
                continue
            tutor_tok_m = (mp_m["autor_token"] or "").strip()
            if not tutor_tok_m:
                continue
            foto_m = ""
            leg_m = ""
            if isinstance(item_m, dict):
                foto_cand = str(item_m.get("foto_url") or "").strip()
                if foto_cand and foto_cand in combinadas:
                    foto_m = foto_cand
                leg_m = str(item_m.get("legenda") or "").strip()[:140]
            if not foto_m:
                foto_m = fotos_novas[-1] if fotos_novas else combinadas[-1]
            dup_m = cur.execute("""
                SELECT id FROM estetica_pet_marcacoes
                WHERE estetica_id = ? AND pet_id = ? AND foto_url = ? AND status IN ('pendente', 'aprovada')
                LIMIT 1
            """, (ctx_id, pid_m, foto_m)).fetchone()
            if dup_m:
                continue
            cur.execute("""
                INSERT INTO estetica_pet_marcacoes
                (alerta_carrossel_id, estetica_id, estetica_nome, pet_id, tutor_token, autor_marcacao_token, foto_url, legenda, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pendente', ?)
            """, (alerta_id, ctx_id, ent_nome, pid_m, tutor_tok_m, autor_token, foto_m, leg_m, agora))
            marc_id = cur.lastrowid
            fam_toks_m = _obter_familia_tokens(cur, tutor_tok_m) or {tutor_tok_m}
            tit_notif_m = f"Banho & Tosa marcou {mp_m['nome']}"
            msg_notif_m = (
                f"{ent_nome} publicou uma foto de {mp_m['nome']} no Carrossel de hoje. "
                "Aceite abaixo para exibir no perfil do seu animal (o app guarda até as 5 mais recentes)."
            )
            for tok_dest_m in fam_toks_m:
                cur.execute("""
                    INSERT INTO notificacoes_usuario (autor_token, tipo, titulo, mensagem, codigo_extra, link_extra, lida, created_at)
                    VALUES (?, 'marcacao_estetica', ?, ?, ?, ?, 0, ?)
                """, (tok_dest_m, tit_notif_m, msg_notif_m, f"marcacao:{marc_id}", foto_m, agora))
                try:
                    u_fcm = cur.execute("SELECT fcm_token FROM usuarios WHERE autor_token = ?", (tok_dest_m,)).fetchone()
                    if u_fcm and u_fcm["fcm_token"]:
                        fcm_destinos_marc.append((u_fcm["fcm_token"], tit_notif_m, msg_notif_m, {"tipo": "marcacao_estetica", "marcacao_id": str(marc_id), "pet_id": str(pid_m)}))
                except Exception:
                    pass
            marcacoes_enviadas.append({"marcacao_id": marc_id, "pet_id": pid_m, "pet_nome": mp_m["nome"]})

    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    for fcm_tok, fcm_tit, fcm_msg, fcm_extra in fcm_destinos_marc:
        try:
            enviar_push_firebase(fcm_tok, fcm_tit, fcm_msg, fcm_extra)
        except Exception:
            pass
    msg_ok = f"Carrossel publicado no Passeio com {total_fotos}/10 fotos!" if not agrupado else f"Novas fotos agrupadas no Carrossel de hoje ({total_fotos}/10 fotos)!"
    if marcacoes_enviadas:
        msg_ok += f" {len(marcacoes_enviadas)} tutor(es) notificado(s) para aprovar a marcação."
    return jsonify({
        "ok": True,
        "alerta_id": alerta_id,
        "agrupado": agrupado,
        "total_fotos": total_fotos,
        "expira_em": expira_em,
        "marcacoes_enviadas": len(marcacoes_enviadas),
        "mensagem": msg_ok,
    }), 200


@app.route("/api/estetica/buscar-pets-marcacao", methods=["GET"])
def api_estetica_buscar_pets_marcacao():
    """Busca animais públicos cadastrados em Meus Pets para marcação no Banho & Tosa (respeita Modo Discreto/LGPD)."""
    token = (request.args.get("autor_token") or "").strip()[:100]
    q = (request.args.get("q") or "").strip()[:80]
    try:
        est_id = int(request.args.get("estetica_id") or 0)
    except (TypeError, ValueError):
        est_id = 0
    if not token:
        return jsonify({"error": "Autenticação necessária."}), 401
    conn = get_db()
    cur = conn.cursor()
    est_ok = cur.execute("""
        SELECT id, cidade FROM esteticas_pet
        WHERE ( ? = 0 OR id = ? )
          AND status = 'aprovada'
          AND (admin_token = ? OR EXISTS (SELECT 1 FROM estetica_membros em WHERE em.estetica_id = esteticas_pet.id AND em.autor_token = ? AND em.status = 'ativo'))
        ORDER BY id DESC LIMIT 1
    """, (est_id, est_id, token, token)).fetchone()
    if not est_ok:
        conn.close()
        return jsonify({"error": "Disponível apenas para equipes aprovadas de Estética Animal."}), 403
    cidade_salao = (est_ok["cidade"] or "Cascavel").strip()
    like_q = f"%{q}%"
    if q:
        rows = cur.execute("""
            SELECT mp.id AS pet_id, mp.nome AS pet_nome, mp.especie, mp.raca, mp.foto_url, mp.cidade,
                   COALESCE(u.nome, 'Tutor') AS tutor_nome
            FROM meus_pets mp
            JOIN usuarios u ON u.autor_token = mp.autor_token
            WHERE COALESCE(mp.visibilidade, 'publico') != 'discreto'
              AND COALESCE(mp.status_ciclo, 'seguro') != 'memorial'
              AND (LOWER(mp.nome) LIKE LOWER(?) OR LOWER(COALESCE(mp.raca, '')) LIKE LOWER(?) OR LOWER(u.nome) LIKE LOWER(?))
            ORDER BY CASE WHEN LOWER(COALESCE(mp.cidade, '')) = LOWER(?) THEN 0 ELSE 1 END, mp.id DESC
            LIMIT 15
        """, (like_q, like_q, like_q, cidade_salao)).fetchall()
    else:
        rows = cur.execute("""
            SELECT mp.id AS pet_id, mp.nome AS pet_nome, mp.especie, mp.raca, mp.foto_url, mp.cidade,
                   COALESCE(u.nome, 'Tutor') AS tutor_nome
            FROM meus_pets mp
            JOIN usuarios u ON u.autor_token = mp.autor_token
            WHERE COALESCE(mp.visibilidade, 'publico') != 'discreto'
              AND COALESCE(mp.status_ciclo, 'seguro') != 'memorial'
            ORDER BY CASE WHEN LOWER(COALESCE(mp.cidade, '')) = LOWER(?) THEN 0 ELSE 1 END, mp.id DESC
            LIMIT 12
        """, (cidade_salao,)).fetchall()
    conn.close()
    pets_out = [{
        "pet_id": int(r["pet_id"]),
        "pet_nome": r["pet_nome"] or "Pet",
        "especie": r["especie"] or "cachorro",
        "raca": r["raca"] or "",
        "foto_url": r["foto_url"] or "/static/patinha_amarela_vazada.png",
        "cidade": r["cidade"] or "",
        "tutor_nome": r["tutor_nome"] or "Tutor",
    } for r in rows]
    return jsonify({"pets": pets_out})


@app.route("/api/estetica/marcacoes/<int:marc_id>/responder", methods=["POST"])
def api_responder_marcacao_estetica(marc_id):
    """Tutor aceita (exibindo no perfil do pet, máx. 5 recentes) ou recusa uma marcação do Banho & Tosa."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    acao = (data.get("acao") or "").strip().lower()
    if not token or acao not in ("aprovar", "aceitar", "recusar"):
        return jsonify({"error": "Dados inválidos para responder marcação."}), 400
    novo_status = "aprovada" if acao in ("aprovar", "aceitar") else "recusada"
    conn = get_db()
    cur = conn.cursor()
    m_row = cur.execute("SELECT id, pet_id, tutor_token, estetica_nome FROM estetica_pet_marcacoes WHERE id = ?", (marc_id,)).fetchone()
    if not m_row:
        conn.close()
        return jsonify({"error": "Marcação não encontrada."}), 404
    fam_tokens = _obter_familia_tokens(cur, m_row["tutor_token"]) or {m_row["tutor_token"]}
    if token not in fam_tokens:
        conn.close()
        return jsonify({"error": "Apenas o tutor deste pet pode aprovar ou recusar esta foto."}), 403
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute(
        "UPDATE estetica_pet_marcacoes SET status = ?, respondida_em = ? WHERE id = ?",
        (novo_status, agora, marc_id),
    )
    if novo_status == "aprovada":
        _aplicar_limite_5_marcacoes_pet(cur, m_row["pet_id"])
    cur.execute(
        "UPDATE notificacoes_usuario SET lida = 1 WHERE tipo = 'marcacao_estetica' AND codigo_extra = ?",
        (f"marcacao:{marc_id}",),
    )
    marc_pet = _obter_marcacoes_estetica_por_pets(cur, [m_row["pet_id"]]).get(int(m_row["pet_id"]), [])
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({
        "ok": True,
        "marcacao_id": marc_id,
        "pet_id": int(m_row["pet_id"]),
        "status": novo_status,
        "marcacoes_estetica": marc_pet,
    })


@app.route("/api/meus-pets/<int:pet_id>/marcacoes/<int:marc_id>/remover", methods=["POST"])
def api_remover_marcacao_estetica_meu_pet(pet_id, marc_id):
    """Permite ao tutor remover do perfil do seu animal uma foto marcada por Estética."""
    data = request.get_json(silent=True) or {}
    token = (data.get("autor_token") or "").strip()[:100]
    if not token:
        return jsonify({"error": "Sessão inválida."}), 400
    conn = get_db()
    cur = conn.cursor()
    mp = cur.execute("SELECT autor_token FROM meus_pets WHERE id = ?", (pet_id,)).fetchone()
    if not mp:
        conn.close()
        return jsonify({"error": "Pet não encontrado."}), 404
    fam_tokens = _obter_familia_tokens(cur, mp["autor_token"]) or {mp["autor_token"]}
    if token not in fam_tokens:
        conn.close()
        return jsonify({"error": "Sem permissão para remover marcação deste pet."}), 403
    cur.execute("DELETE FROM estetica_pet_marcacoes WHERE id = ? AND pet_id = ?", (marc_id, pet_id))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "pet_id": pet_id, "marcacao_id": marc_id})


@app.route("/api/carrossel/<int:alerta_id>/denunciar", methods=["POST"])
def api_denunciar_carrossel(alerta_id):
    """Denúncia comunitária do Carrossel: com 3 denúncias únicas, pausa preventivamente e envia à Mesa Operacional."""
    data = request.get_json(silent=True) or {}
    reporter = (data.get("autor_token") or "").strip()[:100]
    motivo = (data.get("motivo") or "Uso indevido / propaganda comercial").strip()[:240]
    if not reporter:
        return jsonify({"error": "Login necessário para reportar."}), 401
    conn = get_db()
    cur = conn.cursor()
    al = cur.execute("SELECT id, tipo, autor_token, entidade_tipo FROM alertas WHERE id = ?", (alerta_id,)).fetchone()
    if not al or al["tipo"] != "carrossel_passeio":
        conn.close()
        return jsonify({"error": "Carrossel não encontrado."}), 404
    cur.execute("""
        INSERT OR IGNORE INTO carrossel_denuncias (alerta_id, reporter_token, motivo)
        VALUES (?, ?, ?)
    """, (alerta_id, reporter, motivo))
    total_den = int(cur.execute("SELECT COUNT(*) FROM carrossel_denuncias WHERE alerta_id = ?", (alerta_id,)).fetchone()[0] or 0)
    suspenso = total_den >= 3
    if suspenso:
        cur.execute("""
            UPDATE alertas SET denuncias_qtd = ?, ativo = 0, status_moderacao = 'suspenso_denuncia'
            WHERE id = ?
        """, (total_den, alerta_id))
    else:
        cur.execute("UPDATE alertas SET denuncias_qtd = ? WHERE id = ?", (total_den, alerta_id))
    conn.commit()
    conn.close()
    if suspenso:
        invalidar_cache_alertas()
    return jsonify({
        "ok": True,
        "denuncias_qtd": total_den,
        "suspenso": suspenso,
        "suspenso_para_mesa": suspenso,
        "mensagem": "Este Carrossel atingiu 3 denúncias e foi pausado preventivamente para análise da equipe." if suspenso else f"Denúncia registrada ({total_den}/3 para pausa automática de revisão)."
    })


@app.route("/api/mesa/carrosseis/denunciados", methods=["GET"])
def api_mesa_carrosseis_denunciados():
    conn = get_db()
    cur = conn.cursor()
    rows = [dict(r) for r in cur.execute("""
        SELECT a.id, a.titulo, a.descricao, a.autor_nome, a.cidade, a.estado, a.bairro,
               a.carrossel_fotos_json, a.foto_url, COALESCE(a.entidade_tipo, '') as entidade_tipo,
               COALESCE(a.entidade_id, 0) as entidade_id, COALESCE(a.denuncias_qtd, 0) as denuncias_qtd,
               COALESCE(a.status_moderacao, 'ativo') as status_moderacao, a.created_at
        FROM alertas a
        WHERE a.tipo = 'carrossel_passeio'
          AND (COALESCE(a.status_moderacao, 'ativo') = 'suspenso_denuncia' OR COALESCE(a.denuncias_qtd, 0) > 0)
        ORDER BY CASE WHEN COALESCE(a.status_moderacao, 'ativo') = 'suspenso_denuncia' THEN 0 ELSE 1 END, a.id DESC
        LIMIT 120
    """).fetchall()]
    for r in rows:
        r["carrossel_fotos"] = _parse_carrossel_fotos(r.get("carrossel_fotos_json"), r.get("foto_url"))
        dens = [dict(d) for d in cur.execute("SELECT motivo, created_at FROM carrossel_denuncias WHERE alerta_id = ? ORDER BY id DESC LIMIT 10", (r["id"],)).fetchall()]
        r["motivos"] = dens
    conn.close()
    return jsonify({"ok": True, "carrosseis": rows})


@app.route("/api/mesa/carrosseis/<int:alerta_id>/moderar", methods=["POST"])
def api_mesa_moderar_carrossel(alerta_id):
    data = request.get_json(silent=True) or {}
    acao = (data.get("acao") or "").strip().lower()
    if acao not in ("reativar", "remover", "suspender_estetica"):
        return jsonify({"error": "Ação inválida."}), 400
    conn = get_db()
    cur = conn.cursor()
    al = cur.execute("SELECT id, entidade_tipo, entidade_id FROM alertas WHERE id = ?", (alerta_id,)).fetchone()
    if not al:
        conn.close()
        return jsonify({"error": "Carrossel não encontrado."}), 404
    if acao == "reativar":
        cur.execute("UPDATE alertas SET ativo = 1, status_moderacao = 'ativo', denuncias_qtd = 0 WHERE id = ?", (alerta_id,))
        cur.execute("DELETE FROM carrossel_denuncias WHERE alerta_id = ?", (alerta_id,))
    elif acao == "remover":
        cur.execute("UPDATE alertas SET ativo = 0, status_moderacao = 'removido_mesa' WHERE id = ?", (alerta_id,))
    elif acao == "suspender_estetica":
        cur.execute("UPDATE alertas SET ativo = 0, status_moderacao = 'removido_mesa' WHERE id = ?", (alerta_id,))
        if (al["entidade_tipo"] or "") == "estetica" and int(al["entidade_id"] or 0) > 0:
            cur.execute("UPDATE esteticas_pet SET status = 'suspensa' WHERE id = ?", (int(al["entidade_id"]),))
            cur.execute("UPDATE alertas SET ativo = 0, status_moderacao = 'removido_mesa' WHERE entidade_tipo = 'estetica' AND entidade_id = ?", (int(al["entidade_id"]),))
    conn.commit()
    conn.close()
    invalidar_cache_alertas()
    return jsonify({"ok": True, "acao": acao})


def _norm_busca_global(texto):
    import unicodedata
    raw = str(texto or "").strip().lower()
    if not raw:
        return ""
    return "".join(ch for ch in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(ch))


@app.route("/api/esteticas", methods=["GET"])
def api_listar_esteticas_publicas():
    """Lista Estéticas Animais (Banho & Tosa gratuitas) aprovadas na cidade (dados públicos LGPD-safe)."""
    cidade_param = (request.args.get("cidade") or "").strip()
    cidade_norm = _norm_cidade_rede(cidade_param) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""
    conn = get_db()
    cur = conn.cursor()
    rows = cur.execute("""
        SELECT id, nome, bairro, cidade, estado, bio, foto_url, capa_url, instagram, whatsapp, codigo_registro, created_at
        FROM esteticas_pet
        WHERE status = 'aprovada'
        ORDER BY id DESC
        LIMIT 200
    """).fetchall()
    conn.close()
    esteticas = []
    for r in rows:
        rd = dict(r)
        if cidade_norm and _norm_cidade_rede(rd.get("cidade") or "Cascavel") != cidade_norm:
            continue
        wa_est_p = normalizar_telefone(rd.get("whatsapp") or "")
        esteticas.append({
            "id": int(rd["id"]),
            "entidade_tipo": "estetica",
            "nome": rd["nome"],
            "bairro": rd.get("bairro") or "Centro",
            "cidade": rd.get("cidade") or "Cascavel",
            "estado": rd.get("estado") or "PR",
            "bio": rd.get("bio") or "Estética Animal (Banho & Tosa) homologada no Alerta Pet Brasil.",
            "foto_url": rd.get("foto_url") or "",
            "capa_url": rd.get("capa_url") or "",
            "instagram": "",
            "whatsapp": wa_est_p,
            "whatsapp_url": rd.get("whatsapp_url") or (gerar_link_whatsapp(wa_est_p, f"Olá! Vi a Estética {rd['nome']} no Voz dos Pets Brasil.") if wa_est_p else ""),
            "codigo_registro": rd.get("codigo_registro") or "",
            "categoria": "Banho & Tosa • Estética Animal",
        })
    return jsonify({"ok": True, "esteticas": esteticas})


@app.route("/api/busca-global", methods=["GET"])
def api_busca_global():
    """Busca global unificada por perfis públicos, ONGs, estéticas, empresas e pegadas/pets (sem expor dados privados)."""
    q_raw = (request.args.get("q") or "").strip()[:80]
    q_norm = _norm_busca_global(q_raw)
    tipo_req = (request.args.get("tipo") or "").strip().lower()
    perfil_req = (request.args.get("perfil") or "").strip().lower()
    vinculo_req = (request.args.get("vinculo") or "").strip().lower()
    ong_nome_req = _norm_busca_global((request.args.get("ong_nome") or "").strip()[:80])
    if len(q_norm) < 2 and tipo_req != "pessoas":
        return jsonify({"ok": True, "pessoas": [], "paginas": [], "pets": []})

    cidade_param = (request.args.get("cidade") or "").strip()
    cid_norm = _norm_busca_global(_norm_cidade_rede(cidade_param)) if (cidade_param and cidade_param.lower() not in ("todas", "all", "*")) else ""

    conn = get_db()
    cur = conn.cursor()

    pessoas = []
    for u in cur.execute("""
        SELECT autor_token, nome, tipo_perfil, COALESCE(categorias_perfil, '') AS categorias_perfil,
               bairro, cidade, estado, foto_url, COALESCE(verificado, 0) AS verificado,
               COALESCE(verificado_ong, 0) AS verificado_ong, COALESCE(ong_id, 0) AS ong_id,
               COALESCE(ong_nome, '') AS ong_nome
        FROM usuarios
        WHERE COALESCE(TRIM(nome), '') != ''
        ORDER BY COALESCE(verificado, 0) DESC, COALESCE(verificado_ong, 0) DESC, id DESC
        LIMIT 800
    """).fetchall():
        ud = dict(u)
        if cid_norm and _norm_cidade_rede(ud.get("cidade") or "Cascavel") and _norm_busca_global(_norm_cidade_rede(ud.get("cidade") or "Cascavel")) != cid_norm:
            continue
        if tipo_req == "pessoas":
            if perfil_req:
                if ud["autor_token"] == "alerta_pet_brasil_oficial":
                    continue
                tp_low = (ud.get("tipo_perfil") or "").strip().lower()
                cats_low = (ud.get("categorias_perfil") or "").strip().lower()
                if perfil_req == "protetor":
                    eh_prot = (
                        ("protetor" in tp_low) or ("protetor" in cats_low)
                        or ("ong" in tp_low) or ("ong" in cats_low)
                        or int(ud.get("verificado") or 0) == 1
                        or int(ud.get("verificado_ong") or 0) == 1
                    )
                    if not eh_prot:
                        continue
                else:
                    if (perfil_req not in tp_low) and (perfil_req not in cats_low):
                        continue
            if vinculo_req == "ong" and not (ud.get("ong_nome") or "").strip():
                continue
            if vinculo_req == "independente" and (ud.get("ong_nome") or "").strip():
                continue
            if ong_nome_req and _norm_busca_global(ud.get("ong_nome") or "") != ong_nome_req:
                continue
        hay = _norm_busca_global(f"{ud.get('nome')} {ud.get('tipo_perfil')} {ud.get('categorias_perfil')} {ud.get('bairro')} {ud.get('ong_nome')}")
        if not q_norm or q_norm in hay:
            pessoas.append({
                "autor_token": ud["autor_token"],
                "nome": ud["nome"],
                "tipo_perfil": ud.get("tipo_perfil") or "tutor",
                "categorias_perfil": ud.get("categorias_perfil") or "",
                "bairro": ud.get("bairro") or "",
                "cidade": ud.get("cidade") or "Cascavel",
                "estado": ud.get("estado") or "PR",
                "foto_url": ud.get("foto_url") or "",
                "verificado": int(ud.get("verificado") or 0),
                "verificado_ong": int(ud.get("verificado_ong") or 0),
                "ong_id": int(ud.get("ong_id") or 0),
                "ong_nome": ud.get("ong_nome") or "",
            })
            if len(pessoas) >= (80 if tipo_req == "pessoas" else 20):
                break
    if tipo_req == "pessoas":
        conn.close()
        return jsonify({"ok": True, "pessoas": pessoas, "paginas": [], "pets": []})

    paginas = []
    for o in cur.execute("""
        SELECT id, nome, bairro, cidade, estado, COALESCE(logo_url, foto_url) AS foto_url
        FROM ongs
        WHERE status = 'aprovada'
        ORDER BY id DESC
        LIMIT 250
    """).fetchall():
        od = dict(o)
        if cid_norm and _norm_busca_global(_norm_cidade_rede(od.get("cidade") or "Cascavel")) != cid_norm:
            continue
        if q_norm in _norm_busca_global(f"{od.get('nome')} ong {od.get('bairro')} {od.get('cidade')}"):
            paginas.append({
                "entidade_tipo": "ong",
                "entidade_id": int(od["id"]),
                "nome": od["nome"],
                "subtitulo": "ONG Homologada",
                "bairro": od.get("bairro") or "",
                "cidade": od.get("cidade") or "Cascavel",
                "foto_url": od.get("foto_url") or "",
            })

    for e in cur.execute("""
        SELECT id, nome, bairro, cidade, estado, foto_url
        FROM esteticas_pet
        WHERE status = 'aprovada'
        ORDER BY id DESC
        LIMIT 250
    """).fetchall():
        ed = dict(e)
        if cid_norm and _norm_busca_global(_norm_cidade_rede(ed.get("cidade") or "Cascavel")) != cid_norm:
            continue
        if q_norm in _norm_busca_global(f"{ed.get('nome')} estetica banho tosa {ed.get('bairro')} {ed.get('cidade')}"):
            paginas.append({
                "entidade_tipo": "estetica",
                "entidade_id": int(ed["id"]),
                "nome": ed["nome"],
                "subtitulo": "Estética Animal • Banho & Tosa",
                "bairro": ed.get("bairro") or "",
                "cidade": ed.get("cidade") or "Cascavel",
                "foto_url": ed.get("foto_url") or "",
            })

    for pr in cur.execute("""
        SELECT id, nome, categoria, bairro, cidade, COALESCE(logo_url, foto_capa) AS foto_url
        FROM parceiros
        WHERE ativo = 1
        ORDER BY id DESC
        LIMIT 250
    """).fetchall():
        pd = dict(pr)
        if cid_norm and _norm_busca_global(_norm_cidade_rede(pd.get("cidade") or "Cascavel")) != cid_norm:
            continue
        if q_norm in _norm_busca_global(f"{pd.get('nome')} {pd.get('categoria')} empresa {pd.get('bairro')} {pd.get('cidade')}"):
            paginas.append({
                "entidade_tipo": "empresa",
                "entidade_id": int(pd["id"]),
                "nome": pd["nome"],
                "subtitulo": (pd.get("categoria") or "Empresa Parceira").replace("_", " ").title(),
                "bairro": pd.get("bairro") or "",
                "cidade": pd.get("cidade") or "Cascavel",
                "foto_url": pd.get("foto_url") or "",
            })

    pets = []
    for a in cur.execute("""
        SELECT id, tipo, status_pet, titulo, especie, porte, bairro, cidade, foto_url, autor_nome, descricao
        FROM alertas
        WHERE ativo = 1
          AND COALESCE(sigiloso, 0) = 0
          AND COALESCE(tipo, '') NOT IN ('pet_denuncia_maustratos', 'pet_denuncia_golpe', 'pet_denuncia_moderacao')
        ORDER BY id DESC
        LIMIT 800
    """).fetchall():
        ad = dict(a)
        if cid_norm and _norm_busca_global(_norm_cidade_rede(ad.get("cidade") or "Cascavel")) != cid_norm:
            continue
        hay = _norm_busca_global(f"{ad.get('titulo')} {ad.get('especie')} {ad.get('porte')} {ad.get('bairro')} {ad.get('autor_nome')} {ad.get('descricao')}")
        if q_norm in hay:
            pets.append({
                "id": int(ad["id"]),
                "tipo": ad.get("tipo") or "",
                "status_pet": ad.get("status_pet") or "",
                "titulo": ad.get("titulo") or "Pegada",
                "especie": ad.get("especie") or "",
                "bairro": ad.get("bairro") or "",
                "cidade": ad.get("cidade") or "Cascavel",
                "foto_url": ad.get("foto_url") or "",
                "autor_nome": ad.get("autor_nome") or "",
            })
            if len(pets) >= 24:
                break

    conn.close()
    return jsonify({
        "ok": True,
        "pessoas": pessoas[:20],
        "paginas": paginas[:25],
        "pets": pets[:24],
    })


if __name__ == "__main__":
    print("Iniciando Alerta Urbano v3.0 na porta 5000...")
    app.run(host="0.0.0.0", port=5000, debug=False)