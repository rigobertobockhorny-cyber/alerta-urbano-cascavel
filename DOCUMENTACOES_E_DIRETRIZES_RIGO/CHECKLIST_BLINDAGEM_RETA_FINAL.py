#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CHECKLIST AUTOMATICO DE BLINDAGEM — ALERTA PET BRASIL (RETA FINAL 99% -> 100%)
Roda automaticamente em todo build para GARANTIR ZERO REGRESSAO (ZERO PASSO PARA TRAS).
Se qualquer item homologado pelo Rigo falhar, o build e abortado imediatamente.
"""

import os
import re
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX_HTML = os.path.join(BASE_DIR, "static", "index.html")
MESA_HTML = os.path.join(BASE_DIR, "static", "mesa_operacional.html")
SERVER_PY = os.path.join(BASE_DIR, "server.py")
GRADLE_KTS = os.path.join(BASE_DIR, "android_app", "app", "build.gradle.kts")
DB_PATH = os.path.join(BASE_DIR, "alertas_cascavel.db")
DEPLOY_HTML = r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\index.html"


def executar_checklist():
    html = open(INDEX_HTML, encoding="utf-8").read()
    mesa = open(MESA_HTML, encoding="utf-8").read()
    srv = open(SERVER_PY, encoding="utf-8").read()
    gradle = open(GRADLE_KTS, encoding="utf-8").read()
    bubble_kt = open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "FloatingBubbleService.kt"), encoding="utf-8").read()
    main_kt = open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read()
    manifest_xml = open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "AndroidManifest.xml"), encoding="utf-8").read()

    # Extrai ordem real dos botoes no menu superior
    nav_start = html.index('id="facebook-top-nav"')
    nav_end = html.index("</nav>", nav_start)
    tabs_ordem = re.findall(r'id="(fb-tab-[a-z]+)"', html[nav_start:nav_end])

    # Verifica banco SQLite
    cgn_db = 0
    ongs_db = 0
    if os.path.exists(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cgn_db = cur.execute(
            "SELECT COUNT(*) FROM alertas WHERE LOWER(COALESCE(autor_nome,'')) LIKE '%cgn%' OR LOWER(COALESCE(fonte_nome,'')) LIKE '%cgn%'"
        ).fetchone()[0]
        ongs_db = cur.execute("SELECT COUNT(*) FROM ongs WHERE status = 'aprovada'").fetchone()[0]
        conn.close()

    deploy_ok = (not os.path.exists(DEPLOY_HTML)) or (open(DEPLOY_HTML, encoding="utf-8").read() == html)

    checks = [
        ("01. Ordem Simetrica Onda 1 do Menu (Inicio, Pets, Urbano, Mapa, Copiloto/Patinha)",
         tabs_ordem == ["fb-tab-inicio", "fb-tab-pets", "fb-tab-urbano", "fb-tab-mapa", "fb-tab-copiloto"]),
        ("02. Header 1:1 Estilo Facebook sem chute (Inicio, Pets, Rede)",
         "anexarScrollFacebookProporcional" in html and "transition: none !important;" in html),
        ("03. Aba Pets com botao Filtro tela cheia homologado",
         'id="btn-pets-sub-filtro"' in html and 'id="modal-filtro-pets-avancado"' in html),
        ("04. Botao 3 Pontinhos nos 3 Cards (Inicio, Super Card Pets e Modal)",
         html.count("pet-card-dots-btn") >= 4 and not re.search(r"isModal\s*\?[\s\S]{0,60}pet-card-dots-btn", html)),
        ("05. Tela dos 3 Pontinhos na paleta oficial Clarinho + Verde Dengue Predominante (sem foto, sem pilula, sem botao preto)",
         "ANIMAL DESAPARECIDO</span>" not in html and ".btn-ritmo-pet-tela.active" in html and "#15803D !important" in html),
        ("06. Barra social 3 botoes (Na Busca #FFDF00, Comentarios, Compartilhar)",
         "Na Busca" in html and "#FFDF00" in html and html.count("abrirComentariosPet(") >= 2 and "compartilharPet(" in html),
        ("07. Gaveta de Comentarios estilo Instagram + APIs no server.py",
         'id="modal-comentarios-pet"' in html and "/api/alertas/<int:alerta_id>/comentarios" in srv and "/api/comentarios/<int:comentario_id>/fixar" in srv),
        ("08. Folder PNG com fonte Plus Jakarta Sans, logo oficial e Voz dos Pets Brasil",
         'FONTE_MARCA = \'"Plus Jakarta Sans"' in html and "fillText('Voz dos Pets Brasil'" in html and "Baixar Folder" in html),
        ("09. ZERO mencao CGN no banco e protecao Imprensa Local ativa",
         cgn_db == 0 and "Imprensa Local" in srv and "sanitizarImprensaFolder" in html),
        ("10. Estrutura ONGs (pilulas Protetores/Tutela e reset limpo para testadores sem dados demo automaticos)",
         "Protetores Homologados" in html and "Sob Tutela" in html and "AUTO_SEED_DEMO" in srv and "reset_producao_v1" in srv),
        ("11. Frase de campanha oficial ativa no App",
         "Alerta Pet: a primeira rede social de busca e proteção animal." in html),
        ("12. Expansao Nacional + Central de Denuncias Sigilosas (Diretriz 19)",
         "cidades_liberadas" in srv and "/api/mesa/denuncias" in srv),
        ("13. Mesa Operacional padrao Excel (filtros, CSV, metricas reais)",
         "baixarCSVExcel" in mesa and "exportarComercialCSV" in mesa and "|| 6" not in mesa),
        ("14. Chave Play Store com caminho relativo em build.gradle.kts",
         "rootProject.projectDir.parentFile" in gradle),
        ("15. Sincronia byte-a-byte entre static/index.html e pasta Deploy Render",
         deploy_ok),
        ("16. Paleta Fundo Branco (#FFFFFF) + Blocos Verde Claro (#F0FDF4/#DCFCE7) + Botoes Verde Escuro (#16A34A/#15803D) no Perfil, Filtros Pets e sem botao preto",
         "#FFFFFF" in html and "#DCFCE7" in html and ".btn-filtro-modal-chip.active" in html and 'onclick="aplicarFiltrosPetsModalEFechar()" style="width:100%; height:48px; border-radius:14px; background:#15803D;' in html),
        ("17. Legenda limpa com link Play Store, Compartilhar restrito e zero categoria AVISTADO solta",
         "play.google.com/store/apps/details?id=com.alertaurbano.app" in html and "podeCompartilharPet" in html and "statusWordLabel = 'AVISTADO'" not in html and "temSubstatusAvistado" in html),
        ("18. Android respeita 100% o volume do celular (ZERO setStreamVolume em FloatingBubbleService)",
         "setStreamVolume" not in bubble_kt),
        ("19. Gestao Animais na Minha Busca (Perfil + Copiloto + trava automatica anti-cansaco)",
         'id="modal-subtela-minha-busca"' in html and "abrirTelaAnimaisNaBusca" in html and "sairDaBuscaAnimal" in html and "obterPetsAnimaisNaBusca" in html),
        ("20. Avistamento Eu Vi via GPS blindado (tabelas usuarios_bloqueados/leads_parceiros no init_db)",
         "CREATE TABLE IF NOT EXISTS usuarios_bloqueados" in srv and "CREATE TABLE IF NOT EXISTS leads_parceiros" in srv and "if (ok) {\n        fecharModal('modal-avistamento');" in html),
        ("21. ZERO pilula inferior (.toast) — todos os avisos no Card Central oficial sem emojis coloridos",
         "display: none !important;\n      visibility: hidden !important;" in html and "sanitizarTextoSemEmojis" in html and 'id="modal-alerta-card"' in html and 'stroke="#16A34A"' not in html and 'stroke="#DC2626"' not in html),
        ("22. ZERO campo Recompensa no app/servidor + Diretriz sem exposicao de WhatsApp no Avistamento/Reivindicacao",
         'id="wrap-pet-recompensa"' not in html and 'id="pet-recompensa"' not in html and 'recompensa = ""' in srv and "Sem exposição de WhatsApp:" in html),
        ("23. Minhas Notificacoes + Escudo Antigolpe + Denuncia de Golpe na Mesa + Termos Antifraude",
         'id="modal-subtela-notificacoes"' in html and 'id="modal-escudo-antigolpe"' in html and "abrirTelaMinhasNotificacoes" in html and "pet_denuncia_golpe" in srv and "PROIBIÇÃO ABSOLUTA DE COMÉRCIO, RECOMPENSAS E EXTORSÃO" in html),
        ("24. Conta Google obrigatoria no cadastro + Push Protetores/ONGs + Frase reencontro apos anos",
         "Conta Google Obrigatória" in html and "/api/auth/google-verify" in srv and "alerta_protetor_novo_pet" in srv and "Nunca desista, os anos passam, mas a esperança fica." in html),
        ("25. Cor Unica Oficial dos Cards Pet (tema-pet-unico Amber/Ouro) com pilula de distancia harmonizada + ultimo avistamento",
         ".pet-card.tema-pet-unico .pet-card-dist-badge" in html and "tema: 'tema-pet-unico'" in html and "Visto a ${distTxtRaw}" in html),
        ("26. Modal Quero Acolher/Adocao separado na paleta Clarinho + Botao unico 100% de fora a fora (com-1-botao) + ZERO Ver Historia",
         "<span>Ver História</span>" not in html and "PROTOCOLO OFICIAL DE ADOÇÃO" in html and "PROTOCOLO OFICIAL DE LAR TEMPORÁRIO" not in html and "CRIME GRAVE com pena de 2 a 5 anos" in html and 'id="btn-confirmar-adocao-wa"' in html and "⚖️" not in html and ".pet-card-action-btns.com-1-botao" in html and "grid-column: 1 / -1 !important;" in html),
        ("27. Feed Aba Inicio e Pets em Ordem Cronologica estilo Facebook (mais novo/recem-avistado em 1o lugar)",
         "obterTimestampAtividadePet" in html and "distribuirPorEspecie" not in html),
        ("28. Algoritmo Anti-Fadiga completo na Patinha (2min personalizado, decaimento 4h/6h/72h/7d, prioridade semanal e Ronda justa)",
         "COOLDOWN_PERSONALIZADO_MS" in bubble_kt and "obterIdadeEfetivaHoras" in bubble_kt and "prioridadeSemanalHistorico" in bubble_kt and "maisAntigoCanto" in bubble_kt),
        ("29. Menu 3 Pontinhos contextual por categoria (Ritmo/Vi aqui/Rastro so em Perdido; Quero Acolher e E o meu animal separados em Resgatado)",
         "const ehPerdidoMenu =" in html and "if (ehPerdidoMenu)" in html and "É o meu animal / Quero Acolher" not in html and "abrirModalReivindicarTutor(" in html and "Divulgar Folder / Compartilhar" in html),
        ("30. Status e Fim de Ciclo padronizados pixel a pixel no Card e Super Card + Modal Confirmacao Verde Dengue",
         "function gerarBlocoStatusCardPet" in html and "text-decoration:line-through; opacity:0.58" in html and "padding:0 14px 6px;" not in html and 'id="btn-confirmar-desfecho-pet" onclick="submeterFeedbackReencontro(event)" style="flex:1.4; height:44px; background:linear-gradient(135deg, #16A34A 0%, #15803D 100%);' in html),
        ("31. Final Feliz automatico 24h no Passeio + Barra Rede limpa sem Filtro redundante e sem botao Final Feliz avulso no Farejar",
         'id="btn-rede-sub-filtro"' not in html and 'id="btn-destaque-final-feliz-pets"' not in html and 'id="btn-filtro-final-feliz"' not in html and 'id="btn-destaque-final-feliz-rede"' not in html and ">Reencontros</button>" not in html and "function obterPetsFinalFeliz" in html),
        ("32. Ritmo de Busca sincronizado com Copiloto (ZERO pop-up ao trocar ritmo/raio, botao largo Pausar Radar e pets_pausados no Android)",
         'id="btn-pausar-radar-pet-tela"' in html and "au_pets_curtidos" not in html and "prefsCop.pet !== undefined" in html and "Busca Intensiva ativada para" not in html and "Ritmo de busca definido para:" not in html and "Busca pausada para este pet." not in html and "pets_pausados" in html and "lerPetsPausados" in bubble_kt),
        ("33. Resgatado com 2 botoes (Quero Acolher + E o meu animal) + Tela exclusiva Reconhecimento de Tutor unificada com Minhas Notificacoes/Escudo Antigolpe",
         'id="modal-reivindicar-tutor"' in html and "<span>É o meu animal</span>" in html and "POSSÍVEL TUTOR • É O MEU ANIMAL" in html and "/api/pets/<int:pet_id>/reivindicar-tutor" in srv and "pet_reivindicacao_tutor" in srv),
        ("34. Exclusao de conta limpa ONG pendente e gera novo token + Tipo de Cadastro no Perfil + Cancelar Solicitacao + Sincronia ONGs sem cache",
         'id="perfil-badge-tipo-cadastro"' in html and "cancelarSolicitacaoOng(" in html and "/api/ong/cancelar-solicitacao" in srv and "ONG Sou Amigo" not in html and "⏳ EM ANÁLISE NA MESA" not in html and "const novoToken = 'usr_'" in html),
        ("35. Badge vermelho numerado na bolinha do Perfil no topo (polling 45s) + Meus Registros filtra eventos filhos/reivindicacoes",
         'id="topbar-badge-notificacoes"' in html and "badgeTopbar" in html and "45000" in html and "AND pet_pai_id IS NULL" in srv),
        ("36. Moderacao Preventiva 3 Camadas (Aviso comentarios + Filtro contextual Art 286/287 CP + Log Mesa + Termos Marco Civil)",
         'id="coment-drawer-aviso-diretrizes"' in html and "MODERACAO_BLOQUEADA" in html and "def analisar_moderacao_comentario" in srv and "pet_denuncia_moderacao" in srv and "Incitação e Apologia ao Crime (Arts. 286 e 287" in html),
        ("37. Clima oficial INMET ao vivo + Periodo do dia + LGPD Denuncias + Filtro Anonimas/Identificadas/Reincidentes + Maps/Dossie Mesa + Especie Outro",
         "def buscar_avisos_inmet_ativos" in srv and "Madrugada calma em" in html and "Denunciante Sigiloso (Não autorizou contato)" in srv and "codigo_sigilo_conta" in srv and 'id="den-filtro-sigilo"' in mesa and "copiarDossieAnonimoMesa" in mesa and 'id="pet-especie-outro"' in html),
        ("38. Aprovacao ONG envia comunicado oficial em Minhas Notificacoes (com Registro Oficial + Codigo Equipe + Push/Email) + Barra laranja Mesa removida + Limpa form ONG",
         "CREATE TABLE IF NOT EXISTS notificacoes_usuario" in srv and "COMUNICADO OFICIAL" in html and "COMUNICADO OFICIAL • ONG HOMOLOGADA" not in html and "marcarNotificacaoUsuarioLida(" in html and "limparFormularioCadastroOng()" in html and "Barra laranja superior desativada permanentemente" in mesa),
        ("39. Notificacao automatica de Boas-Vindas para todo novo cadastro (Tutor/Voluntario/Protetor/Presidente) + Disco Persistente /var/data no Render",
         "def montar_notificacao_boas_vindas" in srv and "tipo = 'boas_vindas'" in srv and "BOAS-VINDAS • ALERTA PET BRASIL" in html and "Conhecer a Patinha" not in html and "Abrir Painel da ONG" not in html and "Excluir Mensagem" in html and "USE_PERSISTENT_DISK" in srv and "def servir_upload_persistente" in srv),
        ("40. Minhas Notificacoes modelo Caixa de E-mail (lista compacta lidas/nao-lidas + leitor em tela cheia + excluir sem duplicar)",
         'id="modal-leitura-notificacao"' in html and "function abrirLeituraNotificacao" in html and "function renderizarCaixaEntradaNotificacoes" in html and "excluirNotificacaoUsuario(" in html and "/api/notificacoes/<int:notif_id>/excluir" in srv),
        ("41. Pilula clima/campanha 100% lisa sem borda/sombra + Cadastro em 3 passos (Passo 1 Perfil obrigatorio antes do Google)",
         "PASSO 1 (OBRIGATÓRIO): COMO VOCÊ ATUA NA PROTEÇÃO ANIMAL?" in html and 'id="cadastro-input-tipo-perfil" value=""' in html and "Escolha seu Perfil Primeiro" in html and "SEM BORDA E SEM MARGEM/HALO" in html),
        ("42. Governanca ONG Modelo B (Registro Oficial ONG-UF-0000 + Codigo Equipe renovavel sem link web + Transferencia Presidencia App e Mesa + Clausula 3.3 Termos)",
         "ADD COLUMN codigo_registro" in srv and "/api/ong/renovar-codigo" in srv and "Registro Oficial da ONG" in html and "Renovar Código" in html and "Link Direto de Afiliação" not in html and "3.3. Governança Institucional de ONGs" in html and "modal-mesa-transferir-presidencia" in mesa),
        ("43. Pacote LLM & Central de Ajuda Publica (/llms.txt + /ajuda com FAQPage + /robots.txt protegendo /mesa + /sitemap.xml)",
         os.path.isfile(os.path.join(BASE_DIR, "static", "llms.txt")) and os.path.isfile(os.path.join(BASE_DIR, "static", "ajuda.html")) and "FAQPage" in open(os.path.join(BASE_DIR, "static", "ajuda.html"), encoding="utf-8").read() and "def rota_llms_txt" in srv and "def rota_central_ajuda" in srv and "def rota_robots_txt" in srv and "def rota_sitemap_xml" in srv and "Disallow: /mesa" in srv),
        ("44. Submenu Pets + Tela Filtros na paleta verde (ZERO botao preto) + Filtro ?cidade= em ONGs/Protetores/Parceiros",
         '<div class="subtela-titulo-areia">Busca por Filtro</div>' in html and "background: #2E2417 !important;" not in html and "def _norm_cidade_rede" in srv and "/api/ongs?cidade=" in html and "/api/protetores?cidade=" in html and "/api/parceiros?cidade=" in html),
        ("45. Patinha Android: card fecha exatamente 2s apos o fim do audio (CARD_POS_AUDIO_DELAY_MS) + trava global unificada Pet+Clima contra alertas colados",
         "CARD_POS_AUDIO_DELAY_MS = 2000L" in bubble_kt and "fun agendarFechamentoAposAudio" in bubble_kt and "UtteranceProgressListener" in bubble_kt and "if (miniCardView != null) return" in bubble_kt and "mainHandler.postDelayed(syncRunnable, 90_000L)" in bubble_kt),
        ("46. Aba Rede espelho da Aba Pets + Tela Cheia Filtro Rede (Bairro > Tipo > Vinculo/Segmento) + Botao Grande Final Feliz",
         'id="subtela-filtro-rede"' in html and ">Toda a Rede</button>" not in html and 'data-val="parceiros" onclick="selecionarFiltroRedeFs(\'tipo\', \'parceiros\', this)"' in html and "function abrirTelaFiltroRede" in html and "function abrirFinalFelizDiretoDoFiltroPets" in html and "function abrirFinalFelizDiretoDoFiltroRede" in html and 'id="filtro-rede-fs-ong-select"' in html and 'id="grid-filtro-rede-segmento"' in html),
        ("47. Mesa Operacional: Filtro global no topo da Diretoria + Radar Cidades/Perfis/Visitantes Anonimos LGPD + KPIs Comercial + Filtro ONG e CNPJ Operacao",
         "CREATE TABLE IF NOT EXISTS dispositivos_visitantes" in srv and "def api_mesa_diretoria_resumo" in srv and "def api_ping_dispositivo" in srv and 'id="dir-top-filtro-cidade"' in mesa and 'id="tbody-dir-ranking-cidades"' in mesa and 'id="com-kpi-total"' in mesa and 'id="op-filtro-ong"' in mesa and "registrarPingDispositivoAnonimo" in html),
        ("48. Blindagem de Senha na Mesa Operacional (Cookie HttpOnly HMAC-SHA256 + Anti-Forca-Bruta 5x/15min + Bloqueio 401 no servidor + Botao Sair/Bloquear)",
         "def proteger_rotas_mesa_operacional" in srv and "MESA_SESSION_COOKIE" in srv and "hmac.compare_digest" in srv and "/api/mesa/auth/login" in srv and "/api/mesa/auth/logout" in srv and "sairMesaOperacional()" in mesa),
        ("49. Mesa em 2 Camadas (Tela Login com Logo + Senha por Setor letras/numeros + Sem barra de abas superior + Hub 7 nomes limpos + Acoes Rapidas 6 setores + Gerenciar Senhas Diretoria)",
         "CREATE TABLE IF NOT EXISTS mesa_setores_senhas" in srv and "/api/mesa/auth/setor" in srv and "/api/mesa/auth/senhas" in srv and "patinha_amarela_vazada.png" in srv and '<div class="view-switcher">' not in mesa and 'id="modal-mesa-senha-setor"' in mesa and 'id="modal-mesa-senhas-setores"' in mesa and "abrirModalSenhasSetoresMesa()" in mesa),
        ("50. Notificacoes estilo e-mail limpo (sem etiqueta repetida no topo + assinatura Atenciosamente, Equipe Voz dos Pets Brasil) + Google nao preenche nome colado do e-mail",
         "Equipe Voz dos Pets Brasil</strong>" in html and "Atenciosamente,<br>" in html and "text-transform:uppercase;\">BOAS-VINDAS • ALERTA PET BRASIL</div>" not in html and "function limparNomeSugeridoDoGoogle" in html),
        ("51. 4 Capas Oficiais do Perfil (Capa 1 padrao sem barquinho Unsplash + Modal Editar Capa: Foto do celular ou 4 Capas Alerta Pet)",
         "images.unsplash.com/photo-1534447677768" not in html and 'id="modal-escolher-capa-perfil"' in html and "abrirModalEscolherCapaPerfil()" in html and "selecionarCapaOficialPerfil(" in html and all(os.path.isfile(os.path.join(BASE_DIR, "static", "brand", f"capa_perfil_0{i}.jpg")) for i in range(1, 5))),
        ("52. Modo Pioneiro espacoso + Perfil Oficial Alerta Pet Brasil na Rede + Faixa fixa Voltar para minha cidade + Mapa preciso por cidade (COORDENADAS_CIDADES_BR)",
         'id="barra-voltar-minha-cidade"' in html and 'id="btn-voltar-minha-cidade"' in html and "function atualizarBarraVoltarMinhaCidade" in html and "COORDENADAS_CIDADES_BR" in html and "PERFIL OFICIAL • BRASIL" in html),
        ("53. 1o Acesso Nacional (abre direto em Acesso & Cadastro sem Cascavel pre-preenchido + Splash 100% Alerta Pet Brasil sem Cascavel + opcao visitante com escolha de cidade)",
         "CASCAVEL • PARANÁ</div>" not in html and 'id="cadastro-input-cidade" value=""' in html and 'id="box-escolher-cidade-visitante"' in html and "function confirmarCidadeVisitante" in html and "window.__onboardingPrimeiroAcesso = true;" in html),
        ("54. Patinha Android: Rodizio Circular Persistente ao abrir/fechar (alerta_urbano_rodizio_circular) + ANDROID_ID anonimo SHA-256",
         "alerta_urbano_rodizio_circular" in bubble_kt and "rodizio_cantados_ids" in bubble_kt and "aguardandoPrimeiroCantoAbertura" in bubble_kt),
        ("55. Tela de Abertura (Splash) 5s + Frase oficial 'Rede de Proteção e Reencontro Animal' / 'Conectando corações e protegendo vidas' (sem A maior/Quem ama/Cascavel)",
         "Rede de Proteção e Reencontro Animal" in html and "QUEM AMA, CUIDA E PROCURA JUNTO" not in html and "A maior rede de proteção, resgate e reencontro animal." not in html),
        ("56. Patinha Android: Card e voz unica ao ativar em regiao sem pets (dispararAvisoRegiaoSemAlertas) + ZERO texto Cascavel no card vazio",
         "fun dispararAvisoRegiaoSemAlertas" in bubble_kt and "fun aplicarVozTtsPreferidaUsuario" in bubble_kt and "nesta área de Cascavel" not in bubble_kt and "Copiloto Ativo na sua região" in bubble_kt),
        ("57. Passo 1 Cadastro com subtitulo explicativo dentro de cada botao (Tutor/Dono de animal, Voluntario/Apoio a sociedade, Protetor/Ligado a uma ONG)",
         "Dono de animal</span>" in html and "Apoio à sociedade</span>" in html and "Ligado a uma ONG</span>" in html),
        ("58. Patinha Android: ZERO pets demo falsos embutidos (Mel Siames 5501..5515 removidos) + filtro pela cidade ativa do perfil (lerCidadeAtivaPerfil)",
         "Mel • Siamês Legítimo" not in bubble_kt and "fun lerCidadeAtivaPerfil" in bubble_kt and "jaSincronizouServidor" in bubble_kt),
        ("59. Blindagem total do 1o Acesso contra botao Voltar fisico (popstate/fecharModalPerfil) + ZERO carregamento de Cascavel em segundo plano",
         "function precisaConcluirPrimeiroAcesso" in html and "if (precisaConcluirPrimeiroAcesso() && !window.__espiandoPiloto)" in html and "perfil_onboarding" in html),
        ("60. Diretoria Mesa: Acoes Rapidas no topo + Painel 1 Consolidado Brasil (fixo/kpis_brasil) + Filtro Estado/Municipio + Painel 2 Regiao + Planilha 100% largura",
         '"kpis_brasil":' in srv and 'id="painel-consolidado-brasil"' in mesa and 'id="metric-br-perfis"' in mesa and '<select id="dir-top-filtro-uf"' in mesa and "grid-template-columns: 300px 1fr;" not in mesa),
        ("61. Trava total de voltarNavegacao/trocarAba/renderizarAbaRede no 1o Acesso + Card Modo Pioneiro centralizado + Empresas na paleta Areia sem pet_vet cru",
         "lastFs.id === 'modal-perfil' && typeof precisaConcluirPrimeiroAcesso" in html and "const mapCatEmpresa =" in html and "🏷️" not in html and "width:calc(100% - 24px);" in html),
        ("62. Tela Acesso & Cadastro Opcao B com 2 portas claras no topo (Acesso Visitante somente leitura vs Cadastro Oficial) sem pilula redundante + placeholder Sua cidade sem corte",
         'id="seletor-modo-acesso-inicial"' in html and "function alternarModoAcessoInicial" in html and "MODO LEITURA • SEM CADASTRO" not in html and "Somente leitura" in html and 'placeholder="Sua cidade"' in html),
        ("63. Cadastro Progressivo (ZERO WhatsApp/Bairro obrigatorios na tela inicial + Sem WhatsApp exposto em Adocao/Avistamento/Reivindicacao)",
         "function salvarWhatsappProgressivoPerfil" in html and 'id="cad-adocao-whatsapp"' not in html and "Por favor, informe seu WhatsApp para receber avisos sobre pets." not in html),
        ("64. Tela Acesso limpa (sem mencao previa a WhatsApp/botao redundante/popup Google pedindo WhatsApp) + Quero Acolher em tela cheia (.full-screen-view) com botao Voltar sem X",
         "WhatsApp e bairro" not in html and "Quero criar meu Cadastro Oficial agora" not in html and "Seu WhatsApp não é pedido agora" not in html and '<div class="full-screen-view" id="modal-protocolo-adocao"' in html),
        ("65. Blindagem cards pet: bairro sem duplicacao nem exposicao de rua, pilula distancia sem ponto solto, trava anti-autofill no Nome do Animal e sigla SRD padronizada",
         "let localStr = localBairro;" in html and "Só o Bairro é exibido" in html and 'name="animal_apelido_pet" autocomplete="off"' in html and "ficou preenchido com o seu nome" in html and "racaRaw.toLowerCase() === 'srd'" in html),
        ("66. Intercambio Protegido LGPD + Escudo Antigolpe unificado nas 4 categorias (Perdido/Avistamento, Perdido/Resgatado, Resgatado/E meu animal e Adocao via Minhas Notificacoes -> Chat de Transparencia)",
         '<input type="hidden" id="cadastro-input-whatsapp" value="">' in html and "WhatsApp para Contato (Opcional — Sigilo LGPD)" in html and "pet_interesse_adocao" in srv and "Ir p/ Chat de Transparência" in html),
        ("67. Zero pedido de WhatsApp em entrega/adocao P2P (Avistamento/Resgate, E o meu animal, Quero Adotar) — conversa 100% no Chat de Transparencia / Mediacao",
         'id="reiv-wa-input"' not in html and 'id="av-wa-input"' not in html and 'id="cad-adocao-whatsapp"' not in html and "Sem exposição de WhatsApp:" in html),
        ("68. Especie customizada (Outro ex: Cabra) e Raca reais preservadas no banco/Super Card + ZERO Castrado/Vacinado falso em Pet Perdido + Tela cheia Editar Informacoes funcional (abrirEditarPet)",
         '("raca", "TEXT DEFAULT \'\'")' in srv and "def editar_alerta_usuario" in srv and "function abrirEditarPet" in html and '<div class="full-screen-view" id="modal-editar-pet"' in html and 'id="pet-castrado" checked' not in html),
        ("69. Governanca Inteligente de Exclusao de Conta (Tutor comum desativa cards orfaos LGPD; Protetor transfere pets para Presidente da ONG; Presidente preserva ONG/pets em custodia institucional)",
         "ong_custodia_" in srv and "pets_transferidos_ong" in srv and "pets_desativados" in srv and "Animais transferidos para" in srv),
        ("70. Patinha Android: fim do falso positivo Ave (Cascavel/Avenida com regex \\b), sincronia total Card+Audio com protecao anti-toque 1.2s e botao Apoio padronizado para Na Busca (+1 real)",
         "\\b(ave|aves|calopsita" in bubble_kt and 'criarBotaoNaBuscaSlim' in bubble_kt and '"Na Busca"' in bubble_kt and "Você está Na Busca" in bubble_kt and "cardExibidoEmMs >= 1200L" in bubble_kt),
        ("71. Patinha Android: roteamento REAL no canal de Navegacao/GPS (igual Waze e Google Maps) com setAudioAttributes ANTES de prepare() via criarMediaPlayerNavegacao",
         "private fun criarMediaPlayerNavegacao" in bubble_kt and "= MediaPlayer.create(" not in bubble_kt and "USAGE_ASSISTANCE_NAVIGATION_GUIDANCE" in bubble_kt),
        ("72. Patinha Android: blindagem antitravamento do radio do carro (AudioFocus com timeout automatico 12s + liberacao imediata se TTS nao pronto + onStop)",
         "private var audioFocusTimeoutRunnable" in bubble_kt and "override fun onStop(utteranceId: String?, interrupted: Boolean)" in bubble_kt and "if (!ttsReady || tts == null) return@post" in bubble_kt),
        ("73. Patinha Android: blindagem automotiva 360 graus completa (respeito a ligacoes MODE_IN_CALL, setAcceptsDelayedFocusGain(false), OnAudioFocusChangeListener, ACTION_AUDIO_BECOMING_NOISY e afd.close finally)",
         "private fun estaEmLigacaoTelefonica" in bubble_kt and "setAcceptsDelayedFocusGain(false)" in bubble_kt and "ACTION_AUDIO_BECOMING_NOISY" in bubble_kt and "private fun silenciarAudioELiberarFoco" in bubble_kt),
        ("74. Patinha Android: sincronia instantanea Card+Audio (0ms de atraso artificial — sem postDelayed 250ms/220ms/350ms entre card, som do animal e voz)",
         "postDelayed({ tocarSomAnimalDepoisVoz" not in bubble_kt and "postDelayed(dispararVoz, 220L)" not in bubble_kt and "0ms de delay artificial" in bubble_kt),
        ("75. Patinha Android: anti-auto-cancelamento de AudioFocus (audioFocusAtivo + audioFocusGenId sem abandonar/repedir no mesmo alerta) + voz pre-carregada em 0ms",
         "private var audioFocusAtivo = false" in bubble_kt and "private var audioFocusGenId = 0L" in bubble_kt and "private var vozPreCarregadaPlayer: MediaPlayer?" in bubble_kt),
        ("76. Blindagem Anti-Duplicacao de Voz (silenciarPreviaVozWebView ao trocar voz/ativar Patinha/ocultar tela + alertaAudioSessionGen + timeout 4500ms na Patinha nativa)",
         "function silenciarPreviaVozWebView()" in html and "silenciarPreviaVozWebView();" in html and "private var alertaAudioSessionGen: Long = 0L" in bubble_kt and "mainHandler.postDelayed(dispararVoz, 4500L)" in bubble_kt),
        ("77. Novo Som Oficial do Cao Anti-Susto (Lote 2 Opcao 3: grunhido suave + 2 latidinhos medios 1.76s sincronizado byte-a-byte entre static, res/raw e assets)",
         __import__("hashlib").sha256(open(os.path.join(BASE_DIR, "static", "sons_animais_oficiais", "som_alerta_cao_oficial.mp3"), "rb").read()).hexdigest() == "0676f6607fa401b5ddf29f56f0abc828f067b4b874f32231cd1b2ed5698d4134" and
         __import__("hashlib").sha256(open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "res", "raw", "som_alerta_cao_oficial.mp3"), "rb").read()).hexdigest() == "0676f6607fa401b5ddf29f56f0abc828f067b4b874f32231cd1b2ed5698d4134" and
         __import__("hashlib").sha256(open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "assets", "sons_animais_oficiais", "som_alerta_cao_oficial.mp3"), "rb").read()).hexdigest() == "0676f6607fa401b5ddf29f56f0abc828f067b4b874f32231cd1b2ed5698d4134"),
        ("78. Mapa do Rastro sem corte e sem botao preto (#trail-bar dinamico abaixo do header real, botao #btn-trail-voltar Areia/Copiloto sem btn-slim preto, enquadramento paddingTopLeft e sem circulo de raio extra no Ponto 0)",
         "class=\"trail-bar-voltar-btn\"" in html and "top: 104px !important;" not in html.split(".trail-bar")[1][:260] and "trailBar.style.setProperty('top', topoSeguro + 'px', 'important')" in html and "paddingTopLeft: [28, 190]" in html),
        ("79. Blindagem de Escala Render + Alerta de Vencimentos Mesa (render.yaml plan:starter + disk /var/data 1GB, Pillow no requirements.txt, Cache RAM + ETag 304 em /api/alertas e Alerta de Pagamentos 5 dias antes na Mesa)",
         "plan: starter" in open(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\render.yaml", encoding="utf-8").read() and
         "mountPath: /var/data" in open(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\render.yaml", encoding="utf-8").read() and
         "Pillow" in open(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\requirements.txt", encoding="utf-8").read() and
         "def invalidar_cache_alertas():" in srv and "If-None-Match" in srv and "mesa-alerta-vencimentos-hub" in mesa and "atualizarAlertasVencimentoMesa" in mesa),
        ("80. Diretoria Mesa: Painel Projecao 12M & Escala Real vs Projetado (/api/mesa/diretoria/projecao-real + Espelho Render API + Grafico SVG 12M R$43,50->R$221 + Escada 1M downloads + Comparativo Redes Sociais)",
         "/api/mesa/diretoria/projecao-real" in srv and "def _consultar_espelho_render_api():" in srv and
         "id=\"view-projecao\"" in mesa and "PROJECAO_12M_OFICIAL" in mesa and "ESCADA_ESCALA_COMPLETA" in mesa and
         "COMPARATIVO_MERCADO_REAL" in mesa and "renderizarGraficoProjecao12M" in mesa and
         open(os.path.join(BASE_DIR, "server.py"), "rb").read() == open(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\server.py", "rb").read() and
         open(os.path.join(BASE_DIR, "static", "mesa_operacional.html"), "rb").read() == open(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\mesa_operacional.html", "rb").read()),
        ("81. Compressao GZIP Nativa Gratuita (79.6% HTML / 93.2% JSON) + Espelho Render API Multi-Servicos com unidade MB real (unit=mb)",
         "import gzip" in srv and "def _after_request_gzip_compress(resp):" in srv and
         "gzip.compress(raw" in srv and "if unit == \"mb\":" in srv and "servicos_detalhe" in srv),
        ("82. Financeiro Mesa v3 Auditado (Render pago Dez/26, Dark Planner Dia 04 R$109,99, Google Familia Dia 26 R$200, Suno pago ate 01/09/2027, OffStep pendencia unificada, Cloudflare R2 Pendente) + Cofre Privado /var/data fora do GitHub",
         "apb_custos_reais_rigo_v3" in mesa and "Dark Planner Pro" in mesa and "Pago até 01/09/2027" in mesa and
         "mesa-barra-alertas-unificada" in mesa and "id=\"view-cofre\"" in mesa and "/api/mesa/diretoria/cofre" in srv and
         "CREATE TABLE IF NOT EXISTS cofre_diretoria" in srv),
        ("83. Mesa Operacional Otimizada (Logo grande Alerta Pet Brasil + Mesa Operacional pequeno, sem Organograma Empresarial, indicador #mesa-onde-estou, menus suspensos #dd-setores-mesa e #dd-acoes-mesa sem duplicidade, faixa unica congelada de alertas e Consolidado Brasil + Filtros no topo da Diretoria)",
         "Organograma Empresarial" not in mesa and "btn-topo-hub-geral" not in mesa and "AÇÕES RÁPIDAS DE COMANDO:" not in mesa and
         "id=\"mesa-onde-estou\"" in mesa and "id=\"dd-setores-mesa\"" in mesa and "id=\"dd-acoes-mesa\"" in mesa and
         "id=\"mesa-barra-alertas-unificada\"" in mesa and "alternarDropdownMesa" in mesa),
        ("84. Modulo Alerta Urbano & Utilidade Publica (Aba dedicada Urbano #tab-urbano + 4o filtro Urbano no Mapa + auto-expiracao + blindagem juridica + Guia Castramovel/Coleta Lixo/ValeSim/Emergencias)",
         "/api/comunidade/alertas" in srv and "_COMUNIDADE_BLOQUEIO_RE" in srv and "COMUNIDADE_CATEGORIAS" in srv and
         "id=\"btn-mapa-sub-comunidade\"" in html and "id=\"mapa-comunidade-bar\"" in html and
         "id=\"home-comunidade-feed\"" in html and "id=\"tab-urbano\"" in html and
         "Castramóvel" in html and 'id="btn-urbano-meio-ambiente"' in html and "ValeSim" in html and "renderizarPinosComunidadeMapa" in html),
        ("85. Caminho 2 Onda 1: Aba Urbano #fb-tab-urbano + Checklist 100% fechado sem texto livre + Cards Coloridos Hello sem pilula + Cooldown 2h anti-malandro + Painel Alerta Urbano na Mesa",
         "id=\"fb-tab-urbano\"" in html and "ehCidadeAlertaUrbanoAtivo" in html and "alternarUniversoApp" in html and
         "URBANO_CHECKLIST_SUBTIPOS" in html and "urbano-hello-card" in html and "id=\"com-input-desc\"" not in html and
         "id=\"btn-inicio-sub-comunidade\"" not in html and "datetime('now', '-2 hours')" in srv and
         "/api/mesa/diretoria/urbano" in srv and "id=\"view-urbano\"" in mesa and "carregarAlertaUrbanoMesa" in mesa),
        ("86. UX Mobile Alerta Urbano na Aba #tab-urbano (Logo pino amarelo #FED700 limpo sem setas piscando, 2 etapas com Voltar Categorias, 6 Cores tom-sobre-tom + bloco 100% colorido)",
         "urbano-seta-pisca" not in html and "#FED700" in html and
         "id=\"com-etapa-1\"" in html and "id=\"com-etapa-2\"" in html and "id=\"com-input-numero\"" in html and
         "abrirEtapa2Urbano" in html and "addr.house_number" in html and
         "#1E3A8A" in html and "#2563EB" in html and "#7C3AED" in html and "#5B21B6" in html and "#A21CAF" in html and "#C026D3" in html and
         "AND categoria = ?" in srv and "próx. ao nº" in srv),
        ("87. Aba Urbano + Card Clima/Tempestade INMET no Passeio Inicio + Pets Submenu 3 Botoes (Publicar, Farejar, Credenciar) + Estudio /studio-rigo",
         "logo_rigo_amarela_ruas_pretas_pino_vermelho_miolo_branco.png" in html and
         "id=\"home-clima-card-feed\"" in html and "function renderizarCardClimaInicio" in html and
         "body.tab-inicio #home-submenu-inclusao {\n      display: none !important;" in html and
         "id=\"btn-pets-publicar\"" in html and "id=\"btn-pets-sub-filtro\"" in html and "id=\"btn-pets-sub-credenciar\"" in html and
         os.path.isfile(os.path.join(BASE_DIR, "static", "studio_rigo.html")) and "def rota_studio_rigo" in srv),
        ("88. Paleta Base + Splash Android + Foto/Nome Perfil no Card Urbano + Previsao 5 Dias real + Confirmacao Normalizou + Mapa sem botoes extras + Patinha Atenta + Farejar com reset ao voltar",
         "#FFFFFF" in html and "#15803D" in open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read() and
         "autor_foto" in srv and "autor_foto" in html and
         "id=\"modal-previsao-clima-5dias\"" in html and "function abrirModalPrevisao5Dias" in html and
         "id=\"modal-confirmar-normalizou\"" in html and "+ Avisar o Bairro" not in html and "Utilidade Pública</button>" not in html and
         "Patinha Atenta" in html and "ATIVAR PATINHA ATENTA" in html and
         "Farejar" in html and "Pequeno (P)" not in html and "function resetarEstadoFiltrosPets" in html and "justify-content:center" in html),
        ("89. Topo Aba Urbano com Voltar limpo nas Etapas + Cor Unica Oficial dos Cards Pet (tema-pet-unico)",
         'voltarEtapa1Urbano()' in html and
         "Localização automática pelo GPS • 100% por botões (sem texto livre)" not in html and
         "tema: 'tema-pet-unico'" in html and
         ".pet-card.tema-pet-unico" in html and ".bloco-ritmo-integrado.tema-pet-unico" in html),
        ("90. Remocao total da margem/borda amarelada dourada nos Cards dos Animais e na bolinha do perfil",
         "corBorda: 'transparent'" in html and "const corBordaAnamnese = 'transparent';" in html and
         "border: 2px solid #FED700;" not in html),
        ("91. Preset Verdao da Dengue salvo em DOCUMENTACOES_E_DIRETRIZES_RIGO/PALETA_SALVA_VERDAO_DENGUE_CHECK91.md",
         os.path.isfile(os.path.join(BASE_DIR, "DOCUMENTACOES_E_DIRETRIZES_RIGO", "PALETA_SALVA_VERDAO_DENGUE_CHECK91.md"))),
        ("92. Lixo / Foco Dengue isolado sem colidir com o Verde da paleta do app nem Vermelho do Clima + Splash Verde",
         "#C026D3" in html and "#A21CAF" in html and "#15803D" in open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read()),
        ("93. Menus ativos em Verde Dengue (#15803D) sem amarelo no menu + zero titulo branco em header claro",
         ".fb-top-tab.active {\n      color: #15803D !important;" in html and
         ".btn-sub-inclusao.active {\n      color: #15803D !important;" in html and
         ".subtela-titulo-areia {\n      font-size: 16px;\n      font-weight: 900;\n      color: #111827 !important;" in html),
        ("94. Fundo Branco (#FFFFFF) + Cards e Super Card dos Animais brancos c/ patinhas amareladas (#FBBF24) + Blocos Verde Claro (#F0FDF4/#DCFCE7) + Botoes Verde Escuro (#16A34A -> #15803D) + Bolinha Perfil sem margem amarela",
         "--cor-fundo-padrao: #FFFFFF;" in html and
         ".pet-card.tema-pet-unico,\n    #tab-pets .pet-card.tema-pet-unico {\n      background: #FFFFFF !important;" in html and
         "#FBBF24" in html and "#DCFCE7" in html and "#F0FDF4" in html and
         "linear-gradient(135deg, #16A34A 0%, #15803D 100%)" in html and
         ".btn-topbar-avatar {\n      width: 38px;\n      height: 38px;\n      border-radius: 50%;\n      border: none !important;" in html),
        ("95. Check #95: Restauracao total do JS do Alerta Urbano (zero #KEEP#/#NOP#, filtrarMapaComunidade integra com botoes verde escuro, sincronizarAlternadorCascavel ativo no boot)",
         "#KEEP#" not in html and "#NOP#" not in html and
         'id="fb-tab-urbano"' in html and 'id="tab-urbano"' in html and
         "window.filtrarMapaComunidade = function(cat, btn)" in html and
         "b.style.borderColor = '#E2E8F0';" in html and
         "if (typeof sincronizarAlternadorCascavel === 'function') sincronizarAlternadorCascavel();" in html),
        ("96. Check #96: Purge total de telefones ficticios em parceiros/perfis/ONGs + higienizacao runtime DB + Compartilhar/Como Chegar retorno a Rede + remocao Final Feliz da Rede e Farejar + filtros brancos/legiveis + Guia sem quebra + Etapa 2 Voltar + Splash Android gradiente",
         "99801-3456" not in open(os.path.join(BASE_DIR, "static", "darkplanner_parceiros_completos.json"), encoding="utf-8").read() and
         "45998011111" not in open(os.path.join(BASE_DIR, "static", "darkplanner_perfis_completos.json"), encoding="utf-8").read() and
         '"45999881122"' not in srv and '"45999887766"' not in srv and '"(45) 99933-2144"' not in srv and
         "45999990001" not in html and "45999990002" not in html and
         "window.compartilharAppGeral = async function" in html and
         "window.__origemRetornoAba" in html and
         'id="btn-destaque-final-feliz-rede"' not in html and
         'id="btn-destaque-final-feliz-pets"' not in html and
         "color:#BBF7D0; font-size:13px" not in html and
         "white-space: nowrap;" in html and
         'id="tab-urbano"' in html and
         "GradientDrawable" in open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read()),
        ("97. Check #97: Falta de Energia + Falta de Agua e todas 6 categorias urbanas com 4 opcoes padronizadas + contraste sem colidir com Clima/Verde + GPS faixa entre os nos + Clima/Urbano intercalados no feed Inicio",
         "Falta de Energia" in html and "Falta de Energia" in srv and
         "Acidente com dano em poste" in html and "Acidente com dano em poste" in srv and
         "Transformador com defeito ou estalo" in html and
         "Rede sem abastecimento de água" in html and "Abastecimento interrompido / manutenção" in html and
         "entre os nºs" in html and "overpass-api.de" in html and
         "gerarHtmlCardClimaFeed" in html and "gerarHtmlCardsComunidade" in html),
        ("98. Check #98: Blindagem anti-recursao em renderizarDashboard (sem loop mutuo com renderizarCardClimaInicio/renderizarFeedComunidadeInicio) + Escala Nacional por cidade ativa",
         "window.__renderizandoDashboard" in html and
         "atualizarBlocoAlertaCidade();" in html and
         "cidAtivaNorm" in html),
        ("99. Check #99: Painel Patrocinadores & Escassez na Mesa (logo mini card + banner ocorrencias por cidade e intervalo) + Motor hibrido na esteira unica e ocorrencias + Rejuvenescimento diario + Vocabulario Ocorrencias",
         "def api_mesa_patrocinadores():" in srv and "def api_patrocinadores_ativos():" in srv and
         "def _calcular_escassez_mercado" in srv and "patrocinadores_campanhas" in srv and
         'id="view-patrocinadores"' in mesa and "carregarPatrocinadoresMesa" in mesa and
         "gerarHtmlCardPatrocinadorOcorrencia" in html and "abrirDetalhePatrocinador" in html and
         "rejuvVisiveis" in html and "Feed Principal" not in html),
        ("100. Check #100: Aba Pets 3 botoes (Publicar, Farejar, Rede) + 6 cores exclusivas Urbano tom-sobre-tom + Audio Patinha exclusivo Transito/Clima/Perdidos",
         'id="btn-pets-publicar"' in html and 'id="grid-seletor-tipo-pet-modal"' in html and
         "Publicar" in html and "Farejar" in html and
         "Bueiro / Vazamento" not in html and "#C026D3" in html and "#A21CAF" in html and "#1E3A8A" in html and
         "/api/copiloto/urbano-audio" in srv and
         "processarAlertasUrbanosAudio" in bubble_kt and "Alerta Vermelho para a região e estado" in bubble_kt and
         "_FRASES_AUDIO_TRANSITO" in srv),
        ("101. Check #101: Todas as 24 frases do Alerta Urbano em redacao objetiva sem 'aqui' ou 'neste ponto/local'",
         "Poste com lâmpada apagada" in html and "Poste com lâmpada apagada" in srv and
         "elétrica aqui" not in html and "elétrica aqui" not in srv and
         "neste ponto" not in html.split("URBANO_CHECKLIST_SUBTIPOS")[1].split("};")[0] and
         "neste ponto" not in srv),
        ("102. Check #102: 5 categorias urbanas sem barras (Problemas na Via + Acumulo de Lixo), titulos grandões (24px/23px) nos cards e confirmacao rapida 'Ocorrência registrada' auto-fechavel em 2.2s sem 'Entendido'",
         "Problemas na Via" in html and "Problemas na Via" in srv and
         "Acúmulo de Lixo" in html and "Acúmulo de Lixo" in srv and
         "Alagamento / Via" not in html and "Lixo / Foco Dengue" not in html and
         "font-size:24px" in html and "font-size:23px" in html and
         "Ocorrência registrada" in html and "autoFecharMs: 2200" in html and
         "Aviso publicado no Alerta Urbano e no Início!" not in html),
        ("103. Check #103: Retorno em nivel unico na Aba Urbano (Etapa 2 -> Etapa 1 Categorias -> Dashboard), sem botao duplicado Voltar as Categorias",
         "voltarEtapa1Urbano()" in html and
         "Voltar às Categorias" not in html and
         "painelAvisar && painelAvisar.style.display !== 'none' && etapa2 && etapa2.style.display !== 'none'" in html and
         "urbano_etapa2" in html),
        ("104. Check #104: Trava oficial IBGE (27 UFs + 5.571 municipios) em todos os cadastros frontend e backend (impede cidade inventada ou UF incompatível como Vitoria/PB ou Curitiba/AM)",
         os.path.isfile(os.path.join(BASE_DIR, "static", "municipios_ibge.json")) and
         os.path.isfile(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\municipios_ibge.json") and
         "def validar_cidade_uf_ibge(" in srv and "validarCidadeUfIbgeFront" in html and
         "conectarSeletorCidadeIbge" in html and '<option value="OUTRO">' not in html and
         '<select class="form-select" id="ong-cad-estado"' in html and '<select id="lead-cidade-uf"' in html),
        ("105. Check #105: Cruzamento automatico pela quadra no GPS Urbano via Overpass (entre as ruas X e Y / cruzamento com Rua X) no front e backend",
         "entre as ruas " in html and "cruzamento com" in html and
         "api/geo/quadra-urbana" in html and
         '("entre ", "cruzamento ")' in srv),
        ("106. Check #106: Alertas rapidos em verde (#15803D, zero marrom #7A6242, VOZ DOS PETS) auto-fechaveis em 2.5s sem Entendido + submenus Mapa/Pets/Rede limpos + Globo Alerta Urbano no Mapa + Rede sem botao Tudo carregando tudo ao entrar",
         "color:#15803D; text-transform:uppercase; margin-bottom:10px;\">VOZ DOS PETS</div>" in html and
         "autoFecharMs = Number(opts.autoFecharMs || (apenasMensagem ? 2500 : 0))" in html and
         "EXIBIR NO MAPA" not in html and "OCORRÊNCIAS • BUSCA" not in html and "<span>BUSCA POR FILTRO</span>" not in html and
         'id="btn-rede-sub-tudo"' not in html and "<span>Alerta Urbano</span>" in html and
         '<ellipse cx="12" cy="12" rx="4.2" ry="9.5"></ellipse>' in html),
        ("107. Check #107: Motor local instantaneo /api/geo/quadra-urbana com grafo de 3.613 ruas de Cascavel (static/cascavel_ruas.json.gz) retornando 'entre as ruas X e Y' sem termo 'Quadra de'",
         os.path.isfile(os.path.join(BASE_DIR, "static", "cascavel_ruas.json.gz")) and
         os.path.isfile(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\cascavel_ruas.json.gz") and
         "def resolver_quadra_cascavel(" in srv and "def api_geo_quadra_urbana():" in srv and
         "Quadra de " not in html and "Quadra de " not in srv),
        ("108. Check #108: Card Patrocinador limpo no feed e detalhe (zero pilula verde PATROCINADOR e zero cidade/patrocinado no cabecalho, endereco completo + WhatsApp abaixo do banner e campo pat-endereco na Mesa)",
         'id="pat-endereco"' in mesa and "endereco TEXT DEFAULT ''" in srv and
         "_montarEnderecoPatrocinador" in html and "Falar no WhatsApp" in html and
         "• Patrocinado" not in html and "tag_selo || 'PATROCINADOR'" not in html),
        ("109. Check #109: Capa de abertura sem 'A maior' e alternando entre as 2 frases oficiais ('Rede de Proteção e Reencontro Animal' e 'Conectando corações e protegendo vidas') no Web e Android sem trocar no meio do loading",
         "A maior rede" not in html and "A maior rede" not in open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read() and
         "Rede de Proteção e Reencontro Animal" in html and "Conectando corações e protegendo vidas" in html and
         "au_splash_frase_idx" in html),
        ("110. Check #110: Para Adocao com ordem Foto>Especie>Porte(Ninhada)>Nome opcional, quantidade da ninhada, selo de filhotes disponiveis e botao -1 filhote adotado (endpoint /baixa-adocao, Final Feliz em zero) + padrao de imagens do patrocinador 400x400 / 1200x630",
         "organizarFluxoAdocaoPet" in html and 'id="pet-qtd-ninhada"' in html and "filhotes disponíveis" in html and
         "-1 filhote adotado" in html and "/baixa-adocao" in srv and "quantidade_adocao" in srv and
         "1200×630" in mesa and "400×400" in mesa),
        ("111. Check #111: Alerta Urbano usa bairro proximo por GPS (resolverBairroProximoCascavel / buscarBairroProximoOverpass) em vez de 'Centro' ou bairro do perfil + Edicao em Meus Registros abre modal completo (#modal-editar-pet sem editarMeuPetRapido)",
         "resolverBairroProximoCascavel" in html and "buscarBairroProximoOverpass" in html and
         "if (!bairro) bairro = 'Centro'" not in html and "editarMeuPetRapido" not in html and
         'id="edit-pet-qtd"' in html),
        ("112. Check #112: Filtro por Bairro na Aba Pets (Farejar Animal #filtro-fs-bairro com contagem por bairro/cidade em obterPetsFiltradosPorCriterio e faixa #pets-filtro-ativo-aviso)",
         'id="filtro-fs-bairro"' in html and 'id="btn-aplicar-farejar-pets"' in html and
         "obterPetsFiltradosPorCriterio" in html and "atualizarOpcoesBairroFiltroFs" in html and
         "atualizarResumoBarraFiltroPets" in html),
        ("113. Check #113: Card flutuante da Patinha (FloatingBubbleService.kt) no padrao Clean Slim Vertical Neutro (sem bordas coloridas/cabecalho no topo, foto sem corte FIT_CENTER, nome autoSize 24->14sp, bairro/pilula neutros e botoes brancos empilhados)",
         "#FFE0EE" not in bubble_kt and "#DCF0FF" not in bubble_kt and "#EAE0FF" not in bubble_kt and
         "#FAF8F5" not in bubble_kt and "ALERTA PET • POR PERTO" not in bubble_kt and
         "Voz dos Pets • Patinha Atenta" not in bubble_kt and "dp(216)" in bubble_kt and
         "criarTituloPetAutoSize" in bubble_kt and "criarPillStatusNeutro" in bubble_kt and
         "aplicarFotoSemCorteSlim" in bubble_kt and "extrairNomeCurtoAnimal" in bubble_kt),
        ("114. Check #114: Alerta Urbano com 6a categoria Transito (grade 2x3 fechada, 4 ocorrencias no checklist e chip no mapa)",
         'data-cat="transito"' in html and 'acidente_colisao' in html and 'acidente_colisao' in srv and
         'semaforo_defeito' in html and 'bloqueio_acesso' in html and
         'congestionamento_bloqueio' in html and '#7C3AED' in html and
         'data-cat="lixo_dengue" onclick="abrirEtapa2Urbano(\'lixo_dengue\')" style="grid-column:1 / -1;' not in html),
        ("115. Check #115: Pacote UI/UX Rigo (4 verdes oficiais, sem botoes #DFD5C2, sem Faixa Etaria, Previsao 7 dias + INMET regional, Urbano 100% colorido + subfiltros mapa, Distancia fora da foto + Visto no rastro, Patrocinadores iguais, Camera Android runtime + Voltar 3 pontinhos)",
         "#DFD5C2" not in html and 'id="pet-faixa-etaria"' not in html and
         "Previsão da Semana" in html and "previsao_7_dias" in srv and "Visto no rastro" in html and
         "mapa-comunidade-subtipo-bar" in html and "renderizarSubfiltrosMapaComunidade" in html and
         "REQ_CAMERA_PERMISSION" in open(os.path.join(BASE_DIR, "android_app", "app", "src", "main", "java", "com", "alertaurbano", "cascavel", "MainActivity.kt"), encoding="utf-8").read()),
        ("116. Check #116: Cards bloco unico sem linha divisoria, cores status Perdido/Resgatado/Adocao, Comentarios tela cheia, Rede sem PIX com scroll liberado, modal-pet bordas nitidas e Servicos verde unificado",
         "#EA580C !important" in html and "#2563EB !important" in html and "#DC2626 !important" in html and
         "Chave PIX" not in html and "border-top: none;" in html and
         ".rede-scroll-viewport" in html and "#tab-rede.active" in html and
         'class="full-screen-view coment-drawer-overlay" id="modal-comentarios-pet"' in html and
         "Tutor Localizado / Encerrar Resgate" in html and
         'border:1.5px dashed #CBD5E1' in html and
         'background:#DCFCE7; border:none; color:#15803D; font-size:11.5px; font-weight:900; text-decoration:none;">App ValeSim</a>' in html),
        ("117. Check #117: Ferramenta Meio Ambiente Cascavel (5a subaba no Mapa com poligonos Seletiva/Comum, Ecopontos, Aterro, Provopar, coleta de moveis/colchoes SEMA e orientacao roupas rasgadas)",
         'id="btn-mapa-sub-meio_ambiente"' in html and 'id="modal-meio-ambiente"' in html and
         "Provopar Cascavel" in html and "Colchões" in html and 'id="btn-ma-excluir-foto"' in html and "5545991461501" in html and
         os.path.exists(os.path.join(BASE_DIR, "static", "cascavel_coleta_meio_ambiente.json")) and
         os.path.exists(r"C:\PROJETOS\5-FERRAMENTAS\DEPLOY_NUVEM_ALERTA_URBANO\static\cascavel_coleta_meio_ambiente.json")),
        ("118. Check #118: Farejar unificado com 5 alvos (Animais/Perfis/ONGs/Protetores/Empresas — sem Filtro redundante) + subfiltros contextuais + Credenciamento Seja Parceiro + reset automatico",
         'id="btn-farejar-sub-animais"' in html and 'id="btn-farejar-sub-perfis"' in html and
         'id="btn-rede-sub-ongs"' in html and 'id="btn-rede-sub-protetores"' not in html and 'id="btn-rede-sub-parceiros"' in html and
         'id="btn-rede-sub-filtro"' not in html and 'id="rede-submenu-grid" style="grid-template-columns: repeat(4, 1fr);"' in html and
         'id="btn-pets-sub-credenciar"' in html and
         'id="rede-subfiltro-perfis-bar"' in html and
         'data-perfil="protetor"' in html and 'id="rede-subfiltro-empresas-bar"' in html and
         'id="modal-incluir-rede"' in html and 'id="modal-cadastro-empresa-rede"' in html and
         "Solicitar Credenciamento" in html and "Seja Parceiro" in html and
         'id="rede-filtro-ativo-aviso"' in html and "function resetarEstadoFiltrosRede" in html and
         "function selecionarSubfiltroPerfilRede" in html and "function selecionarSubfiltroRedeEmpresa" in html and
         "function enviarSolicitacaoEmpresaRede" in html and
         "['emp-cad-cidade', 'emp-cad-estado']" in html),
        ("119. Check #119: Mapa sempre abre em Pets ao entrar/sair, sem botao Descarte/inclusao no Mapa, botoes Meio Ambiente no verde vivo Alerta Urbano e bolinhas/margens padronizadas (Pets #DC2626/#EA580C + clusters #15803D, ONGs #0D9488, Parceiros #D97706, Meio Ambiente #059669/#064E3B/#DB2777 e Alerta Urbano 3px branca)",
         "function resetarMapaParaPets" in html and
         "Agendar Móvel / Colchão" not in html and
         "class=\"ma-map-chip active\" data-camada=\"seletiva\" onclick=\"selecionarCamadaMapaMeioAmbiente('seletiva', this)\" style=\"flex-shrink:0; padding:6px 11px; border-radius:9px; border:none; background:linear-gradient(135deg,#16A34A 0%,#15803D 100%); color:#FFFFFF;" in html and
         "pin-pet-perdido" in html and "pin-pet-resgatado" in html and
         "background:#0D9488; border:3px solid #FFFFFF" in html and
         "background:#D97706; border:3px solid" in html and
         "p.tipo === 'doacao' ? '#DB2777' : (p.tipo === 'aterro' ? '#064E3B' : '#059669')" in html and
         "background:${meta.cor}; border:3px solid #FFFFFF" in html),
        ("120. Check #120: Alerta Urbano Etapa 1 com texto limpo na Aba Urbano, Etapa 2 e Meio Ambiente sempre entram resetados sem selecao previa, Preview rotulado e troca automatica ao mudar selecao interna",
         "Toque no card para publicar uma ocorrência urbana" in html and
         "Toque no que está acontecendo perto de você:" not in html and
         "Toque na situação específica para publicar:" in html and
         "PREVIEW</div>" in html and
         "Selecione uma opção acima" in html and
         "window.__maDescarteTipoAtual = '';" in html and
         'id="ma-bloco-cadastro-wrap"' in html and
         "Toque em uma das ocorrências acima para selecionar o problema antes de registrar." in html),
        ("121. Check #121: Correcoes Blocos A-F (Acesso & Cadastro sem MODO LEITURA e sem e Patinha, inputs brancos #FFFFFF, Mapa Pets esconde card pioneiro, Apenas Avistei sem WhatsApp e Pet Resgatado oculto no feed + msg entrega, whitelist telefones Rigo, modal-adesao-ong + Voltar Credenciar + Como Chegar retorno Empresas, botoes separados Perfil + Meus Registros & Ocorrencias + modal-detalhe zIndex 2900)",
         "Entre como visitante para acompanhar os alertas da causa animal" in html and
         "e Patinha na sua região" not in html and
         "registrar uma ocorrência, comentar, marcar" in html and
         "elAvPet.style.display = 'none'" in html and
         "const labelBotaoChatMed = ehInteresseAdocao ? 'Ir p/ Chat de Transparência' : 'Combinar no Chat de Transparência';" in html and
         "AND pet_pai_id IS NULL" in srv and
         "99985280" in srv and "98143263" in srv and
         'id="modal-adesao-ong"' in html and
         "function confirmarAdesaoEquipeOngModal" in html and
         "function fecharCadastroOngModal" in html and
         "btn-acao-empresa-rede" in html and
         "Meus Registros & Ocorrências" in html and
         'id="modal-detalhe" style="display:none; flex-direction:column; z-index:2900;"' in html),
        ("122. Check #122: Card pioneiro fora de Cascavel sem .pet-card padding-0 nem fundo areia, ONGs no Mapa sem TDZ ReferenceError, Clima/INMET por cidade+UF fora de Cascavel e Alerta Urbano sincronizado no ato da troca de cidade",
         'class="card-pioneiro-brasil"' in html and
         "class=\"pet-card tema-areia\" style=\"width:calc(100% - 24px)" not in html and
         "function _resolver_coord_por_cidade(cidade_str, uf_str" not in srv and
         'def _resolver_coord_por_cidade(cidade_str, uf_str="")' in srv and
         "gpsCombinaComCidadeAtiva" in html and
         "sincronizarAlternadorCascavel" in html),
        ("123. Check #123: Card INMET por cidade (escopo_cidade) + Previsao da Semana • Saiba mais abrindo previsao local e links diretos para site da cidade/INMET",
         "nivelLabel: 'Alerta Amarelo'" in html and
         "ALERTA AMARELO • ${evTit" not in html and
         "Previsão da Semana • Saiba mais</button>" in html and
         "avisos.inmet.gov.br" in html and
         "{prefixo_sev}{tipo_evento} em {escopo_cidade}: {acao_pet}" in srv),
        ("124. Check #124: Conversao UTC -> fuso local do celular em formatarHora() (corrige Lida +3h nas notificacoes e rastro) e cartoes lidos em branco limpo sem bege/marrom",
         "const temTz = /([zZ]|[+-]\\d{2}:?\\d{2})$/.test(raw);" in html and
         "#E6DCCE" not in html),
        ("125. Check #125: Correcao Vento ${vent} em abrirModalPrevisao5Dias (elimina ReferenceError vento is not defined ao clicar em Previsao da Semana) e prioridade de escopo municipal no INMET",
         "Vento ${vent} km/h" in html and
         "Vento ${vento} km/h</div>" not in html and
         "const estadoCard = limparTxt(dados.estado || '')" in html and
         "escopo_cidade = (cidade or \"\").strip()" in srv),
        ("126. Check #126: Limpeza geral para testadores Play Store (reset_producao_v1 + AUTO_SEED_DEMO=0) e modelo agil de validade do Alerta Urbano (Transito 45min, Energia 4h, Agua 6h, Via 24h, Iluminacao/Lixo 72h + reducao para 15min no 1o Normalizou)",
         "reset_producao_v1" in srv and
         "AUTO_SEED_DEMO" in srv and
         '"minutos": 45' in srv and
         '"minutos": 240' in srv and
         '"minutos": 360' in srv and
         '"minutos": 1440' in srv and
         '"minutos": 4320' in srv and
         "prazo: '45 minutos'" in html),
        ("127. Check #127: Previsao 7 dias por cidade calibrada com precipitation_sum e precipitation_probability_max (_WMO_DAILY_PT sem exagero de granizo/garoa constante)",
         "_WMO_DAILY_PT" in srv and "precipitation_sum" in srv),
        ("128. Check #128: Dialogo nativo proprio #modal-confirmacao-app (pedirConfirmacaoApp) substituindo window.confirm() em Excluir Conta, Sair da Conta e acoes do app sem URL do Render na tela",
         'id="modal-confirmacao-app"' in html and
         "function pedirConfirmacaoApp(" in html and
         "if (confirm('Atenção: Deseja realmente excluir" not in html and
         "if (confirm('Deseja sair da sua conta" not in html),
        ("129. Check #129: Previsao 100% real por cidade (preserva hifen em Xique-Xique + fallback Nominatim, limpa au_last_lat/state.clima no Cadastro/Exclusao/Edicao, sincroniza cidade no abrirModalPrevisao5Dias e calibra dia seco <1.5mm com sunshine_duration)",
         "sunshine_duration" in srv and
         "nominatim.openstreetmap.org/search" in srv and
         "re.split(r\"\\s+-\\s+\"" in srv and
         "if sum_dia < 1.5:" in srv and
         "Buscando previsão atualizada de " in html),
        ("130. Check #130: Recuperacao automatica Google Android (/api/perfil/recuperar-google + allowBackup=false), layout simetrico logo/texto botao Google, seed Cascavel-PR testadores (2 tutores, 2 voluntarios, 2 protetores, 3 ONGs, 4 empresas 3D, 6 Alerta Urbano sem token IA) e Cidade-Piloto com Alerta Urbano ativo",
         "def api_perfil_recuperar_google():" in srv and
         "seed_cascavel_piloto_v1" in srv and
         "empresa_logo_01.png" in srv and
         "empresa_logo_04.png" in srv and
         "/api/perfil/recuperar-google" in html and
         "if (window.__espiandoPiloto) return true;" in html and
         "padding: 0 16px !important;" in html),
        ("131. Check #131: Confirmacao Recuperar Conta vs Novo Cadastro no Google Android (evita puxar cidade antiga) e exclusao/gravacao deduplicada por email",
         "let climaInserido =" in html and
         "textoCancelar: 'Novo Cadastro'" in html and
         "DELETE FROM usuarios WHERE LOWER(TRIM(COALESCE(email, ''))) = ?" in srv),
        ("132. Check #132: Frase de campanha 'A primeira rede social para animais abandonados.' ativa na esteira rotativa do topo",
         "A primeira rede social para animais abandonados." in html),
        ("133. Check #133: Bloco climatico hibrido (dias normais/amarelo no meio do feed; Laranja/Vermelho/Tempestade trava no topo) + Revisao juridica completa (#modal-termos, termos_uso.html, politica_privacidade.html, cartaz server.py) sem alertas policiais/recompensa e com cobertura total de Alerta Pet, Alerta Urbano, Meio Ambiente, Patinha, Clima/INMET, Google Auth/Recuperacao e Exclusao LGPD",
         "['laranja', 'vermelho'].includes(nivelClima)" in html and
         "Fatos Policiais" not in html and
         "Ocorrências Policiais" not in open(os.path.join(BASE_DIR, "static", "termos_uso.html"), encoding="utf-8").read() and
         "recompensa opcional" not in open(os.path.join(BASE_DIR, "static", "politica_privacidade.html"), encoding="utf-8").read() and
         "com.alertaurbano.cascavel" in open(os.path.join(BASE_DIR, "static", "politica_privacidade.html"), encoding="utf-8").read() and
         "Alerta Urbano (Utilidade Pública Colaborativa)" in html),
        ("134. Check #134: Mesa Operacional 100% alinhada (Perfis Cadastrados conta apenas cidadaos tutor/voluntario/protetor sem ONGs/institucional, KPIs Animais Resgatados e Empresas Parceiras em Diretoria, Central de Alertas na Diretoria e tabela de leads Seja Parceiro no Comercial)",
         "('tutor', 'voluntario', 'protetor')" in srv and
         "/api/mesa/comercial/leads" in srv and
         "animais_resgatados" in srv and
         "empresas_parceiras" in srv and
         "CENTRAL DE ALERTAS DA MESA DIRETORA" in mesa and
         "metric-br-resgatados" in mesa and
         "metric-br-empresas" in mesa and
         "tbody-comercial-leads" in mesa),
        ("135. Check #135: Persistencia real de Apoiar em ONGs e Protetores (tabela apoios_rede, endpoints /api/ongs/<id>/apoiar e /api/protetores/<id>/apoiar, estado .liked/#FFDF00 preservado ao sair e voltar da aba)",
         "CREATE TABLE IF NOT EXISTS apoios_rede" in srv and
         "/api/ongs/<int:ong_id>/apoiar" in srv and
         "/api/protetores/<int:protetor_id>/apoiar" in srv and
         "_alternarApoioRede" in html and
         "_ehAlvoRedeApoiado" in html),
        ("136. Check #136: Botao social contextual por categoria de Pet (Na Busca exclusivo para Perdido; Apoiar em Resgatado e Adocao sem entrar na lista Animais na Minha Busca)",
         "function _obterRotuloApoioPet(" in html and
         "function _ehPetPerdidoParaBusca(" in html and
         "return _ehPetPerdidoParaBusca(p) ? 'Na Busca' : 'Apoiar';" in html and
         "else if (_ehPetPerdidoParaBusca(pet))" in html),
        ("137. Check #137: Tela unificada de Empresa Parceira (mini-card/card Inicio + Rede Empresas abrem #modal-parceiro completo com logo grande, promocoes, Navegar GPS, Ver no Mapa e Compartilhar) + botao Navegar nos popups de Mapa ONGs e Parceiros",
         "_resolverParceiroCompleto" in html and
         "Navegar (GPS)" in html and
         "abrirGpsNativo(" in html and
         "window.__marcadoresRedeMapa" in html and
         "window.__pilarMapaPendente" in html),
        ("138. Check #138: Modal #modal-parceiro com cabecalho subtela-header-areia (safe-area longe do relogio Android, Voltar limpo sem Voltar ao Mapa) e bloco elegante Canais Oficiais (Site, E-mail, WhatsApp) sem numeros ficticios",
         'id="modal-parceiro"' in html and
         "← Voltar ao Mapa" not in html and
         "Canais Oficiais da Empresa" in html and
         "COALESCE(email, '') as email" in srv and
         "COALESCE(site_url, '') as site_url" in srv),
        ("139. Check #139: Fix z-index #modal-detalhe (2900 !important) acima de #modal-subtela-minha-busca (2750) e #modal-pet-sheet (2950) para Ver/Card em Animais na Minha Busca abrir no primeiro plano",
         "z-index: 2900 !important;" in html and
         'id="modal-pet-sheet" style="display:none; z-index:2950;' in html and
         'id="modal-avistamento" style="background:#FFFFFF !important; z-index:3450;' in html),
        ("140. Check #140: Perfil tutor Imprensa (sem telefone) + 51 pets perdidos reais unicos de Cascavel sanitizados (sem duplicados, sem telefone, sem CGN) exibidos completos na esteira Inicio",
         "seed_imprensa_56_perdidos_v1" in srv and
         "dedup_imprensa_51_v1" in srv and
         "seed_tutor_imprensa_cvel" in srv and
         "petsParaRastros.forEach((p, idxP) =>" in html and
         "imprensa_pets_perdidos.json" in srv and
         os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "imprensa_pets_perdidos.json"))),
        ("141. Check #141: Otimizacao de performance e escala (cache 24h para imagens imutaveis sem Clear-Site-Data, /api/alertas RAM cache 400, carregarDados em paralelo Promise.allSettled e feed progressivo)",
         'Clear-Site-Data' not in srv and
         'public, max-age=86400' in srv and
         'len(_ALERTAS_CACHE_MEM) > 400' in srv and
         'Promise.allSettled([' in html and
         'window.__expandirFeedInicio' in html),
        ("142. Check #142: Blindagem absoluta contra card/audio em primeiro plano (isAppInForeground + START_NOT_STICKY + servicoDestruido) + Switch Som dos animais no Copiloto",
         "var isAppInForeground: Boolean = false" in main_kt and
         "START_NOT_STICKY" in bubble_kt and
         "START_STICKY" not in bubble_kt and
         "servicoDestruido" in bubble_kt and
         "if (servicoDestruido || MainActivity.isAppInForeground) return" in bubble_kt and
         "lerSomAnimalAtivo()" in bubble_kt and
         'id="pref-som-animal"' in html and
         "som_animal:" in html and
         "function verificarRadarProximidadeWeb(lat, lng) {\n      // REGRA OFICIAL SUPREMA RIGO:\n      // Com o aplicativo aberto em primeiro plano, NENHUM áudio ou card invasivo é emitido.\n      // O usuário navega e pesquisa livremente pelas abas.\n      // Avisos sonoros e sobreposição acontecem EXCLUSIVAMENTE quando a Patinha Flutuante for ativada!\n      return;" in html),
        ("143. Check #143: Blindagem AndroidManifest Play Store (remove permissoes nao usadas USE_FULL_SCREEN_INTENT e ACCESS_BACKGROUND_LOCATION + exige HTTPS com usesCleartextTraffic=false)",
         "USE_FULL_SCREEN_INTENT" not in manifest_xml and
         "ACCESS_BACKGROUND_LOCATION" not in manifest_xml and
         'android:usesCleartextTraffic="false"' in manifest_xml and
         "FOREGROUND_SERVICE_LOCATION" in manifest_xml and
         "SYSTEM_ALERT_WINDOW" in manifest_xml),
        ("144. Check #144: Exclusao de conta limpa fila circular e cooldowns nativos do Copiloto (limparDadosCopilotoNativo + alerta_urbano_rodizio_circular)",
         "fun limparDadosCopilotoNativo()" in main_kt and
         "alerta_urbano_rodizio_circular" in main_kt and
         "limparDadosCopilotoNativo" in html),
        ("145. Check #145: Blindagem foto de perfil retroativa (sem corte [:300] em api_perfil/comentarios + sincronia em alertas_comunidade), Clima estadual exclusivo INMET (sem falso Alerta Vermelho em Cascavel + Agora pelo Estado) e Ninhada numerada (ninhada_itens + /ninhada-toggle)",
         'foto_url = (data.get("foto_url") or "").strip()[:300]' not in srv and
         "UPDATE alertas_comunidade SET autor_foto = ? WHERE autor_token = ?" in srv and
         "def _buscar_clima_cidades_estado(" in srv and
         "Agora pelo Estado" in html and
         "def toggle_item_ninhada_adocao(" in srv and
         "gerarBlocoNinhadaCardHtml" in html),
        ("146. Check #146 (Onda 1): Aba Urbano dedicada (#fb-tab-urbano + #tab-urbano + Meio Ambiente inline sem duplo card), Pets (Publicar/Farejar/Credenciar) e vocabulário Passeio / Rastros de Hoje / Publicar / Tipo de Publicação",
         tabs_ordem == ["fb-tab-inicio", "fb-tab-pets", "fb-tab-urbano", "fb-tab-mapa", "fb-tab-copiloto"] and
         'id="tab-urbano"' in html and 'id="btn-pets-sub-credenciar"' in html and
         'id="urb-ma-inline-host"' in html and 'id="ma-conteudo-paineis"' in html and
         "selecionarModoInlineMeioAmbiente" in html and
         "Rastros de Hoje" in html and "Passeio" in html and
         "2. Tipo de Publicação" in html and 'id="wrap-meu-pet-estado"' in html and 'id="wrap-resgate-prenha"' in html),
        ("147. Check #147 (Onda 1): Pegada unificada (+ sobre o pet), scroll lock no Modal Detalhe, Espelho 1-para-1 aberto (zero Ficha Técnica), Compartilhar restrito e Perfil Publico",
         "+ sobre o pet" in html and "Ver Ficha / Saiba mais" not in html and
         "Ficha Técnica Completa" not in html and "_setScrollFundoDetalheTravado" in html and
         "renderizarFichaPetForm" in html and "gerarHtmlEspelhoFichaPet" in html and
         "ficha_pet_json" in srv and 'id="btn-perfil-ver-publico"' in html and
         'id="lista-carteira-resgates-adocoes"' in html),
        ("148. Check #148 (Onda 1): Escala Nacional indexada (cidade_norm SQL antes de LIMIT 500/300) + Perfil Publico paginado (Carregar mais antigos) sem vazamento de WhatsApp para Tutor",
         "AND cidade_norm = ?" in srv and "idx_alertas_ativo_pilar_cidnorm" in srv and
         "idx_comunidade_ativo_cidnorm" in srv and "LIMIT ? OFFSET ?" in srv and
         "carregarMaisAnimaisPerfilPublico" in html and "Carregar mais antigos" in html and
         "eh_ong_ou_prot_verif" in srv),
        ("149. Check #149 (Onda 1): Privacidade Bairro-only nos cards/Pegada/PNG, zero palavra-chave secreta e ficha adaptativa real por especie (Peixe/Ave/Cavalo/Reptil)",
         "let localStr = localBairro;" in html and "Só o Bairro é exibido" in html and
         "Responde a palavra-chave" not in html and "Palavra-chave de chamado" not in html and
         "_normalizarChaveEspecie" in html and "_obterConfigFichaEspecie" in html and
         "alternarEspecieMeuPet" in html and "Água Doce (Aquário/Lago)" in html),
        ("150. Check #150 (Onda 2): Co-Tutor / Familia em Meus Pets + Modo Discreto + Seguir perfil publico",
         "familia_cotutores" in srv and "/api/meus-pets/cotutores" in srv and
         "seguidores_perfil" in srv and "visibilidade" in srv and
         'id="card-cotutor-familia-meus-pets"' in html and "carregarCoTutoresFamilia" in html and
         'id="meu-pet-visibilidade"' in html and "toggleSeguirPerfilPublico" in html),
        ("151. Check #151 (Onda 2): Animal Comunitario + Modal Legal Saiba mais + Perfil Aquarista + Doacao de Equipamentos",
         '"animal_comunitario"' in srv and '"doacao_equipamento"' in srv and
         'id="modal-saiba-mais-comunitario"' in html and "17.422/2012" in html and
         "Eu também cuido" in html and 'id="btn-tipo-aquarista"' in html and
         "Já foi doado" in html and "Aquarismo" in html),
        ("152. Check #152 (Onda 2): Farejar nos 2 Mundos (Alertas + Meus Pets compativeis) e Inicio limpo sem barra de filtro",
         "api_farejar_meus_pets_compativeis" in srv and "/api/farejar/compativeis" in srv and
         'id="home-filtro-bairro-bar"' not in html and "definirFiltroBairroHome" not in html and
         'id="pets-compativeis-farejar-box"' in html and "Achei este animal!" in html),
        ("153. Check #153 (Refino UX): Topo Perfil sem barra verde (Banner + Voltar em pilula) + Banner real no Perfil Publico + Ficha Cards Uniformes c/ Raca e Outros",
         "capa_url" in srv and "/api/perfil/capa" in srv and
         'id="btn-perfil-voltar-capa"' in html and 'id="perfil-topo-barra-branca"' in html and
         "perfil-capa-pub-wrap" in html and "_renderUniformCardHtml" in html and
         "pet-u-card" in html and "raca_sel" in html),
        ("154. Check #154 (Doacao Separada, Espelho 1:1 no Card/Detalhes/Folder/Rastro, + sobre o pet, Curtir e Exclusao Conta instantanea)",
         "Adoção / Doar" not in html and
         "DOAÇÃO GRATUITA" not in html and
         "Doação Grátis" not in html and
         "disponibilizar gratuitamente" not in html and
         'data-modo="doacao_equipamento"' in html and
         "+ sobre o pet" in html and "+ Mais sobre o pet" not in html and
         "+ Ver detalhes do item" in html and
         "return 'Curtir';" in html and
         "else if (ehDoacaoEquip) {\n        statusLabel = 'DOAÇÃO';" in html and
         "frasePincel = 'Retire sem custo no app!';" in html and
         "window.__excluindoContaEmAndamento" in html),
        ("155. Check #155 (Patinha Pura sem Contorno, Selo Oficial Amarelo, Publicar Anti-Erro, Farejar Espelhado e Chips sem Select Nativo)",
         ".topbar .paw-viva-path { fill: #FED700 !important; stroke: none !important;" in html and
         "gerarSeloPatinhaValidadaHtml" in html and
         'id="perfil-selo-patinha-inline"' in html and
         'id="wrap-pet-form-corpo"' in html and
         "Publicar pegada no Passeio" in html and
         "1. Características do Animal" in html and
         'id="grid-filtro-fs-pelagem"' in html and
         'id="grid-filtro-fs-idade"' in html and
         'id="grid-filtro-fs-extras"' in html and
         'id="filtro-fs-bairro-busca"' in html and
         '<select class="form-select" id="pet-especie"' not in html and
         '<select id="cad-tipo-moradia"' not in html and
         '<select id="filtro-fs-bairro"' not in html),
        ("156. Check #156 (Perfil Publico Full Cards, Gestao Doacoes, Multi-Categorias, Banner 5 Subtelas, Confirmacao Vermelho/Cancelar Verde e Dica Foto)",
         "ocultarAutorPerfil" in html and
         "Meus Pets, Pegadas &amp; Doações" in html and
         "_normalizar_categorias_perfil" in srv and
         "eh_dono_linha = bool(token" in srv and
         'id="grid-edit-categorias-perfil"' in html and
         "subtela-banner-topo-host" in html and
         "renderizarBannersSubtelasPerfil" in html and
         "textoConfirmar: 'Sair da Conta',\n        perigoso: true" in html and
         'id="txt-pet-foto-dica"' in html),
        ("157. Submenus Publicar, Farejar (Pets) e Credenciar (Rede) operam inline abaixo dos menus mantendo topo e abas visíveis",
         'id="pets-inline-publicar-host"' in html and
         'id="pets-inline-farejar-host"' in html and
         'id="rede-inline-credenciar-host"' in html and
         'id="pet-inline-corpo-conteudo"' in html and
         'id="farejar-inline-corpo-conteudo"' in html and
         'id="rede-incluir-inline-corpo"' in html and
         "function fecharSeletorIncluirRedeInline" in html and
         "window.fecharPaineisInlinePets" in html),
        ("158. Doacao gerenciada no Perfil (Grade 2x2: Editar, Ja foi doado/Entregue, Renovar +48h, Excluir), sem 3 pontinhos em Doacao, sem clique redundante no card e Selo Patinha Validada via Diretoria na Mesa",
         "Denúncias ficam em sigilo" not in html and
         "${(ehDoacaoEquip || ocultarDotsSocialCard) ? '' :" in html and
         "const ocultarDotsSocialCard = ehSeguro || Boolean(p._ehMemorialCarteiraSomente);" in html and
         "fecharModal('modal-detalhe');" in html and
         "renovarMeuPet(" in html and
         "/api/mesa/diretoria/usuarios/verificar" in srv and
         "usuarios_todos" in srv and
         "alternarPatinhaOficialUsuario" in mesa and
         "Todos os Perfis Cadastrados" in mesa and
         "verif_por_token" in srv),
        ("159. Seletor de Capas do Perfil (#modal-escolher-capa-perfil) em tela cheia branca sem scroll com as 10 capas em grade 2x5",
         'id="modal-escolher-capa-perfil" style="display:none; position:fixed; inset:0; width:100%; height:100dvh; background:#FFFFFF;' in html and
         "grid-template-rows:repeat(5, minmax(0, 1fr))" in html),
        ("160. Selo Verificado (Patinha Amarela) fixo antes do nome com reticencia limpa sem quebrar linha abaixo de nomes longos",
         "Perfil Verificado • Alerta Pet Brasil" in html and
         "ONG Verificada • Alerta Pet Brasil" in html and
         "flex-wrap:nowrap;" in html and
         "✓ Verificado" in mesa),
        ("161. Meu Pet Perfil Publico em Card Completo, Privacidade LGPD no +sobre o pet, Renovar +48h exclusivo Doacao, GPS/Alfinete no Sumiu e Comemoracao Encontrado 24h",
         "_ehSeguroEmCasa: !ehMemorialMp && !mp.alerta_ativo_id" in html and
         "(ehDoacaoEquip || ehSeguro || p._ehMemorialCarteiraSomente)" in html and
         'id="btn-atalho-sumiu-meu-pet"' in html and
         'id="ciclo-perdido-mini-mapa"' in html and
         "trocarModoLocCicloPerdido" in html and
         "stories-reel-card-comemoracao" in html and
         "if (ehAtivo && ehDoacaoItem) {\n            btnsCart.push({ label: 'Renovar +48h'" in html and
         '"clinica_vet_nome", "clinica_vet_tel", "pet_shop_nome", "rga_sinpatinhas"' in srv and
         "SET ativo = 1, status_pet = ?, data_reencontro = ?" in srv),
        ("162. Memorial com Modal de Homenagem e Foto + Destaque 24h no Passeio e Rastros de Hoje",
         'id="modal-homenagem-memorial"' in html and
         "function abrirModalMemorial(tipoAlvo, idAlvo)" in html and
         "stories-reel-card-memorial" in html and
         "status-txt-memorial" in html and
         '"pet_memorial"' in srv and
         "COALESCE(status_pet, '') IN ('reencontrado', 'encontrado', 'adotado', 'memorial')" in srv),
        ("163. Zero Microchip (Antigolpe) + Capa/Avatar Unificados c/ Borda Branca em Todas Telas Perfil + Ordem Oficial dos Botoes e Edicao Capa/Foto Somente em Editar Dados",
         "microchip_numero" not in srv and
         "microchip_status" not in srv and
         'data-extra="microchip"' not in html and
         "Possui Microchip?" not in html and
         'data-editavel="1"' in html and
         "border:3px solid #16A34A" not in html and
         "border:3.5px solid #FFFFFF;" in html and
         (lambda p0: p0 > 0 and html.index("abrirSubtelaPerfil('ongs')", p0) < html.index('id="row-meus-pets-carteira"', p0) < html.index("abrirTelaAnimaisNaBusca()", p0) < html.index("abrirTelaMinhasNotificacoes()", p0) < html.index("abrirSubtelaPerfil('editar')", p0) < html.index("abrirSubtelaPerfil('termos')", p0))(html.find('id="btn-perfil-ver-publico"'))),
        ("164. Auto-Reload Nuvem (html_ver), Chavinha Minhas Paginas (ONG/Estetica Gratuita sem RG), Carrossel 10 Fotos/Dia (30d Estetica / Permanente ONG) e Moderacao 3 Denuncias na Mesa",
         '"html_ver"' in srv and
         "verificarAtualizacaoHtmlNuvem" in html and
         "Minhas Páginas (ONG &amp; Estética)" in html and
         'id="box-chavinha-paginas"' in html and
         'id="modal-cadastro-estetica"' in html and
         "esteticas_pet" in srv and
         "divulgacao comercial (valores, promocoes) liberada" in srv and
         "/api/carrossel/publicar" in srv and
         "/api/carrossel/<int:alerta_id>/denunciar" in srv and
         'id="btn-modo-carrossel-passeio"' in html and
         'id="tbody-op-esteticas-pend"' in mesa and
         'id="tbody-op-carrosseis-den"' in mesa and
         "LGPD: carteira de vacinação" not in html and
         "Por segurança e privacidade (LGPD), dados de saúde" not in html),
        ("165. Propagacao imediata de autor_nome ao editar Perfil (SQL + GET /api/alertas + Cache Front) e Pull-to-Refresh ao puxar o Passeio para baixo",
         "UPDATE alertas SET autor_nome = ? WHERE autor_token = ?" in srv and
         "nome_por_token" in srv and
         "inicializarPullToRefreshAbas" in html and
         "executarPullToRefreshManual" in html and
         "ptr-indicador" in html),
        ("166. Diretoria Mesa limpa com 1 unico scroll (#dir-scroll-unico), Dashboard clicavel (inclui Meus Pets/Comunitario/Doacao/Memorial), gestao/exclusao definitiva de ONGs (/api/admin/ongs/excluir + criar)",
         'id="dir-scroll-unico"' in mesa and
         'id="dir-dashboard-regiao"' in mesa and
         'id="dir-subtab-ongs"' in mesa and
         "excluirOngDefinitivoMesa" in mesa and
         "abrirModalCriarOngMesa" in mesa and
         "/api/admin/ongs/criar" in srv and
         "/api/admin/ongs/excluir" in srv and
         '"animais_todos"' in srv and
         '"em_casa_seguro"' in srv),
        ("167. Submenu Pets (Publicar/Farejar/Credenciar), Farejar Unificado 4 Alvos (Animais/Perfis/ONGs/Empresas), Credenciar Estetica (c/ trava anti-spam), Com a Familia, Normal e Zero Chavinha",
         'id="btn-topbar-buscar"' not in html and
         'id="pets-inline-credenciar-host"' in html and
         'id="btn-farejar-sub-animais"' in html and
         'id="btn-farejar-sub-perfis"' in html and
         'id="input-farejar-perfis-q"' in html and
         "selecionarAlvoFarejar" in html and
         "/api/busca-global" in srv and
         'id="btn-incluir-rede-estetica"' in html and
         "/api/esteticas" in srv and
         "solicitação de ONG em análise" in srv and
         "solicitação de Estética Animal em análise" in srv and
         "COM A FAMÍLIA" in html and
         "EM SEGURANÇA" not in html and
         "EM CASA • SEGURO" not in html and
         "Em Casa • Seguro" not in html and
         "Girar a chavinha" not in html and
         "Girar a Chavinha" not in html and
         "girar a chavinha" not in html and
         "reprodutivoOpts: ['Normal'" in html and
         "Normal / Sem alteração" not in html and
         "Condição / Fase (Opcional)" in html),
        ("168. Remocao do botao Final Feliz avulso do Farejar e remocao de bordas/margens verdes em cards, blocos e botoes",
         'id="btn-destaque-final-feliz-pets"' not in html and
         'id="btn-filtro-final-feliz"' not in html and
         '<div id="wrap-pet-selecione-hint" style="background:#FFFFFF; border:none;' in html and
         'border:1.5px dashed #BBF7D0' not in html and
         'border:1.5px solid #BBF7D0' not in html and
         'border:1.5px solid #15803D' not in html and
         'border:1.5px solid #16A34A' not in html and
         'border: 1.5px solid #15803D' not in html and
         'border: 1.5px solid #BBF7D0' not in html and
         'border:2px solid #15803D' not in html and
         'border:2px solid #16A34A' not in html and
         'border: 1px solid #BBF7D0' not in html),
        ("169. Remocao total de links de Instagram ficticios e unificacao de Farejar em 4 alvos + Carrossel Protetor Verificado",
         'https://instagram.com/' not in html and
         'Instagram Oficial' not in html and
         'id="cadastro-input-instagram"' not in html and
         'id="ong-cad-instagram"' not in html and
         '"@thiago_protecao"' not in srv and
         '"@vidaanimaloeste"' not in srv and
         '"@patinhasdooeste"' not in srv and
         '"@amigos4patas_cvel"' not in srv and
         'id="btn-rede-sub-protetores"' not in html and
         'id="rede-submenu-grid" style="grid-template-columns: repeat(4, 1fr);"' in html and
         'selecionarSubfiltroPerfilRede' in html and
         'data-perfil="protetor"' in html and
         'elif etipo == "protetor":' in srv),
        ("170. Margem cinza suave (#CBD5E1) padronizada nos botoes do Passeio/Inicio (+ sobre o pet, Perfil Oficial, Ver Mapa, Compartilhar, Ver Perfil) e zero bordas verdes/turquesa em blocos e cards",
         'border:1px solid #CBD5E1' in html and
         'border:1.5px solid #99F6E4' not in html and
         'border:1px solid #99F6E4' not in html and
         'border:1.5px solid #14B8A6' not in html and
         'border:1.5px solid rgba(0,155,58,0.35)' not in html and
         'border: 1px solid rgba(0, 155, 58, 0.22)' not in html and
         'border: 1px solid rgba(0, 155, 58, 0.25)' not in html),
        ("171. Menu Perfil (Minhas Paginas abaixo de Perfil Publico), Voltar unificado, Termos/LGPD em preto (alertapetbrasil@gmail.com), Escudo Antigolpe revisado, Memorial tela cheia sem borda roxa/Raca SRD e Comentario Fixado no Reencontro",
         "Sem vínculo institucional no momento." in html and
         "Você não possui vínculo institucional com nenhuma ONG." not in html and
         "não precisa digitar código" not in html and
         "Zero Recompensa e Zero Pix" in html and
         "Ponto Seguro Parceiro" in html and
         "alertapetbrasil@gmail.com" in html and
         "rigobertobockhorny@gmail.com" not in html and
         '<div class="full-screen-view subtela-perfil-fullscreen" id="modal-homenagem-memorial"' in html and
         "border:2px solid #7C3AED" not in html and
         "border: 2.5px solid #7C3AED" not in html and
         "border:1.5px dashed #A78BFA" not in html and
         'id="modal-comentario-fixado-reencontro"' in html and
         "pedirComentarioFixadoReencontro" in html and
         "def _registrar_comentario_fixado_tutor" in srv and
         "comentario_fixado" in srv and
         "Chave de Ciclo (1 Toque):" not in html),
        ("172. Telemetria Real Android vs Web + Reset/Transparencia de Filtro UF/Cidade na Mesa Diretoria + Projecao Real Alinhada",
         "alertaurbanoapp" in srv and
         "etapa_acesso" in srv and
         '"dispositivos_todos":' in srv and
         '"total_cidades_brasil":' in srv and
         '"perfis_reais_novos":' in srv and
         "AlertaUrbanoApp/i.test" in html and
         "ehPrimeiroAcessoTela ? 'Tela Inicial'" in html and
         'id="dir-top-filtro-uf" autocomplete="off"' in mesa and
         'id="dir-ranking-filtro-banner"' in mesa and
         'id="dir-visitantes-filtro-banner"' in mesa and
         "filtrarPlataformaVisitantesDiretoria" in mesa and
         "_mesaFmtDataBrt" in mesa),
        ("173. Upload progressivo nativo sem limite visivel + clipData Android + transicao Resgatado->Adocao e Sumiu com foto atual no mesmo card",
         "def _normalizar_fotos_pet_payload" in srv and
         "fotos_json" in srv and
         "foto_atual" in srv and
         "clipData" in main_kt and
         'id="pet-foto-file" accept="image/*" multiple' not in html and
         'id="edit-pet-foto-file" accept="image/*" multiple' not in html and
         'id="meu-pet-foto-input" accept="image/*" multiple' not in html and
         'id="carrossel-fotos-input" accept="image/*" multiple' not in html and
         "Fotos do Animal (até 3)" not in html and
         "Fotos do Item (até 3)" not in html and
         "window.renderizarGradeFotos3" in html and
         "window.trocarFoto3" in html and
         "window.definirFoto3ComoCapa" in html and
         'id="pub-fotos3-grid"' in html and
         'id="edit-fotos3-grid"' in html and
         'id="mp-fotos3-grid"' in html and
         'id="modal-transicao-adocao-foto"' in html and
         'id="ciclo-perdido-foto-input"' in html and
         "alterarStatusMeuPet(${petId}, 'adocao')" in html),
        ("174. Tela cheia em Meus Pets + Capa Identificacao vs 2 Momentos sobrescreviveis + Marcacao Banho & Tosa com aprovacao do tutor e limite automatico de 5 recentes",
         'class="full-screen-view subtela-perfil-fullscreen" id="modal-form-meu-pet"' in html and
         "CAPA • IDENTIFICAÇÃO" in html and
         "+ Foto de momento" in html and
         "+ Adicionar outro momento" in html and
         'id="carrossel-estetica-marcacao-box"' in html and
         "window.buscarPetsParaMarcarCarrossel" in html and
         "responderMarcacaoEstetica" in html and
         "window.gerarBlocoMarcacoesEsteticaHtml" in html and
         "estetica_pet_marcacoes" in srv and
         "def _aplicar_limite_5_marcacoes_pet" in srv and
         "/api/estetica/buscar-pets-marcacao" in srv and
         "/api/estetica/marcacoes/<int:marc_id>/responder" in srv and
         "/api/meus-pets/<int:pet_id>/marcacoes/<int:marc_id>/remover" in srv),
        ("175. Botoes empilhados 100% largura em + sobre o pet, grade simetrica sem duplicidade em Meus Pets, 1 foto no 1o cadastro + extras na edicao e foto no Reencontro",
         ".pet-card-action-btns.empilhados" in html and
         "pet-card-action-btns empilhados" in html and
         "window._podeExtrasFoto3" in html and
         "Editar / + Fotos" in html and
         "Editar Dados e Incluir Fotos" in html and
         "previewFotoDesfechoReencontro" in html and
         'id="cfix-foto-input"' in html and
         "foto_reencontro" in srv and
         "foto_reenc_mp" in srv),
        ("176. Sem botao morto Animal Encontrado em + sobre o pet, faixa de reencontro + comentario fixado visivel e rota /confirmar-reencontro corrigida",
         "pet-desfecho-banner-detalhe" in html and
         "registrarComentarioFixadoNoPet" in html and
         "nao repetir o botao dead CTA" not in html and
         "// Já estamos dentro de + sobre o pet (#modal-detalhe)" in html and
         "submeterFeedbackReencontro" in html and
         '@app.route("/api/alertas/<int:alerta_id>/confirmar-reencontro", methods=["POST"])\n@app.route("/api/alertas/<int:alerta_id>/reencontrado"' in srv and
         '@app.route("/api/alertas/<int:alerta_id>/encontrado", methods=["POST"])\ndef _autor_pode_encerrar_alerta' not in srv and
         "comentario_fixado_txt" in srv),
        ("177. Carrossel infinito circular (setas e swipe), cards individuais de foto com botoes uniformes e Ficha Veterinaria visual completa com foto e anamnese",
         "iniciarSwipeCarrossel" in html and
         "finalizarSwipeCarrossel" in html and
         "((idxAtual + delta) % total + total) % total" in html and
         "pet-foto3-card-top" in html and
         "pet-foto3-card-acoes" in html and
         "Definir como capa" in html and
         'toque em "Trocar" por cima' not in html and
         'id="modal-ficha-veterinaria-pet"' in html and
         "compartilharFichaVeterinariaVisual" in html and
         "_extrairDadosFichaVetCompleta" in html),
        ("178. Teto maximo de 4 fotos por pet (grade 2x2: Capa + 3 Momentos) e Guia do Testador controlado por flag (reativado apos gravacao de videos)",
         "mais 3 fotos em Editar" in html and
         "incluir até 3 fotos extras" in html and
         "slice(0, podeExtras ? 4 : 1)" in html and
         "if (lista.length < 4)" in html and
         "window.EXIBIR_GUIA_TESTADOR_AUTO = true;" in html and
         "window.EXIBIR_GUIA_TESTADOR_AUTO && !localStorage.getItem('alerta_guia_testador_visto')" in html and
         "limite=3" not in srv and
         "max_itens=3" not in srv and
         '"carrossel_passeio" else 3' not in srv and
         "def _normalizar_fotos_pet_payload(data, fotos_existentes=None, limite=4):" in srv),
        ("179. Sincronia Visto no rastro vs trilha real (recalcula/limpa ultimo_avistamento_* orfao ao descartar/denunciar/iniciar e exibe somente com avistamento ativo)",
         "def _recalcular_ultimo_avistamento_pai_cur(" in srv and
         '@app.route("/api/avistamentos/<int:av_id>/descartar", methods=["POST"])\ndef descartar_avistamento_tutor' in srv and
         'r["qtd_avistamentos"] = av_cnt' in srv and
         "p.avistamentos_count !== undefined ? p.avistamentos_count : p.qtd_avistamentos" in html and
         "WHERE f.pet_pai_id = alertas.id AND f.ativo = 1" in srv),
        ("180. Documento Quero Acolher / Quero Adotar com fundo branco limpo, grades simetricas e alto contraste nos botoes selecionados",
         "#modal-protocolo-adocao .pet-chip-row.cols-3" in html and
         "#modal-protocolo-adocao .pet-chip-btn.active" in html and
         'id="wrap-protocolo-lar-questionario" style="background:#FFFFFF;' in html and
         "doc-termo-item" in html),
        ("181. Botoes limpos em Meus Pets sem redundancia (+ Cadastrar Pet / + Cadastrar Mais Pets, Cadastrar Pet e Salvar Pet)",
         'id="btn-cadastrar-meu-pet-carteira"' in html and
         "+ Cadastrar Mais Pets" in html and
         "Cadastrar Pet em Meus Pets" not in html and
         "Cadastrar em Meus Pets" not in html),
        ("182. Protocolo Adocao/Resgate por especie (9 especies), ZERO pre-selecao e bloqueio obrigatorio (lar + 4 pilares + aceite digital)",
         "const PROTOCOLO_PERFIS_ESPECIE" in html and
         "peixe: {" in html and
         "ave: {" in html and
         "reptil: {" in html and
         "roedor: {" in html and
         "coelho: {" in html and
         "cavalo: {" in html and
         'id="chk-prot-seguro" checked' not in html and
         'id="chk-prot-crime" checked' not in html and
         "if (el) el.checked = false;" in html and
         "if (pilaresFaltando.length > 0)" in html and
         "if (faltandoLar.length > 0)" in html and
         "if not all([tipo_moradia, seguranca_imovel, criancas_casa, qtd_moradores, outros_pets])" in srv),
        ("183. Doacao/Doado fora de Rastros de Hoje (somente Passeio) e valores/promocoes liberados no Carrossel de Estetica Animal",
         "const petsParaRastros = petsCronologicos.filter" in html and
         "p.tipo === 'doacao_equipamento' || p.status_pet === 'doacao' || p.status_pet === 'doado'" in html and
         "Proibido divulgar valores (R$), PIX ou taxas" not in html and
         "Proibido preços (R$), PIX ou descontos" not in html and
         "const rxPreco =" not in html and
         "(sem preços)" not in html and
         "if _TERMOS_PRECO_ESTETICA_RE.search(txt_audit):" not in srv),
        ("184. Remocao total de Quero Acolher / Lar Temporario — Resgatado exclusivo p/ Tutor (E o meu animal) + Adocao com Quero Adotar",
         "Quero Acolher" not in html and
         "Quero Acolher" not in srv and
         "Lar Temporário (LT)" not in html and
         "Interessado em Acolher" not in srv and
         "Interessado em Adotar" in srv and
         "<span>Quero Adotar</span>" in html and
         "<span>É o meu animal</span>" in html and
         "Ir p/ Chat de Transparência" in html),
        ("185. Rastros de Hoje (janela 24h + Comunitario continuo + par riscado sem selo Voltou p/ Casa/Novo Lar), botoes diretos no Resgatado e patrocinadores 15 (min 10)",
         "stories-reel-status-antigo" in html and
         "stories-reel-status-novo" in html and
         "stories-reel-selo-retorno" not in html.split("const itemsBelt")[1].split("beltPets.innerHTML")[0] and
         "labelRetornoBelt" not in html and
         "Math.max(10, Number(patsMini[0].intervalo_minicards || 15))" in html and
         "Math.max(10, Number(patsOcc[0].intervalo_ocorrencias || 15))" in html and
         "ultima_atividade_at" in srv and
         "intervalo_ocorrencias = 15" in srv and
         "Adotado (Final Feliz)" in html and
         "Tutor Localizado (Encontrado)" in html),
        ("186. Padronizacao dos 9 nomes de especie em todas as telas (Cachorro, Gato, Ave, Peixe, Coelho, Roedor, Cavalo / Equino, Reptil, Outro)",
         "Cachorro / Cão" not in html and
         "Ave / Pássaro" not in html and
         "Peixe / Aquário" not in html and
         ">Cavalo / Equino<" in html and
         "data-val=\"roedor\"" in html and
         "data-val=\"cavalo\"" in html and
         "data-val=\"reptil\"" in html and
         "if (fEsp === 'cavalo')" in html and
         "if (fEsp === 'reptil')" in html and
         "if (fEsp === 'roedor')" in html),
        ("187. Entrar como Visitante, Cadastro Oficial ou Google sempre fecha modal-perfil e abre na aba Inicio (carregarPerfilUsuario antes do onboarding + botoes Passo 1 brancos)",
         html.index("carregarPerfilUsuario();") < html.index("const jaTemCadastroOuCidade = Boolean") and
         "fecharModalPerfil(true);\n      if (typeof trocarAba === 'function') trocarAba('inicio');" in html and
         "background: #FFFFFF !important;" in html.split(".btn-tipo-perfil:not(.active)")[1].split("}")[0]),
        ("188. Trocar foto de perfil ou capa dentro de Editar Meus Dados Cadastrais nunca apaga nome/apelido ou outros campos ja digitados",
         "function atualizarVisualLogado(opcoes = null)" in html and
         "preservarFormularioEdicao" in html and
         "const editandoAgora = Boolean(modalSubEdit" in html and
         "if (!preservarEdit)" in html and
         "atualizarVisualLogado({ preservarFormularioEdicao: true });" in html),
        ("189. Medicao real de Tempo no App (heartbeat ativo 30s + sendBeacon + trava server 120s/elapsed) e coluna Tempo no App + CSV na Mesa Operacional",
         "tempo_uso_segundos" in srv and
         "ultimo_batimento" in srv and
         "iniciarMedidorTempoUsoApp" in html and
         "navigator.sendBeacon('/api/ping-dispositivo'" in html and
         ">Tempo no App<" in mesa and
         "_mesaFmtTempoUso" in mesa),
        ("190. Foto de perfil do autor exibida nas Pegadas/Cards (GET /api/alertas retorna autor_foto de usuarios + fallback imediato no front + propagacao em state.alertas)",
         'r["autor_foto"] = foto_por_token[tok_r]' in srv and
         "const fotoAutorCard = String(" in html and
         "itemAl.autor_foto = fotoComprimida;" in html),
        ("191. Sem rotulos redundantes 'Rastros de Hoje' / 'Passeio • Cidade' no topo das abas Inicio e Pets + complemento de vitrine reversivel (sem poluir banco) quando ha < 8 itens em 24h",
         "<span>Rastros de Hoje</span>" not in html and
         'id="home-passeio-titulo"' not in html and
         'id="pets-passeio-titulo"' not in html and
         "MODO_VITRINE_RASTROS_COMPLEMENTAR" in html),
        ("192. Onda 1 Dossie Escala (faxina segura cobrindo carrossel/meus_pets/capas/marcacoes + conversao WebP anti-Base64 + ETag 304 em urbano-audio/comunidade + no-cache sem &_t= nos pollings + LGPD endereco aproximado)",
         "carrossel_fotos_json" in srv.split("def _limpar_uploads_orfaos_se_necessario")[1].split("def _converter_data_image_para_upload_webp")[0] and
         "meus_pets" in srv.split("def _limpar_uploads_orfaos_se_necessario")[1].split("def _converter_data_image_para_upload_webp")[0] and
         "estetica_pet_marcacoes" in srv.split("def _limpar_uploads_orfaos_se_necessario")[1].split("def _converter_data_image_para_upload_webp")[0] and
         "def _converter_data_image_para_upload_webp(" in srv and
         "_URBANO_AUDIO_CACHE" in srv and
         'etag_com = f\'W/"com-' in srv and
         "alertas_get_ip" in srv and
         "fetch(`/api/alertas?cidade=${qsCidadeRede}&autor_token=${encodeURIComponent(state.autorToken || '')}`, { cache: 'no-cache' })" in html and
         "nunca é exibido publicamente nas publicações de animais" in open(os.path.join(BASE_DIR, "static", "politica_privacidade.html"), encoding="utf-8").read()),
        ("193. Tela Marcar Onde Vi (#modal-avistamento) blindada: Câmera Ao Vivo (sem Galeria), GPS Real (sem alfinete/endereço manual) e margem #CBD5E1",
         "acionarFotoAvistamento('camera')\" style=\"flex:1; background:#FFFFFF; color:#15803D; border:1.5px solid #CBD5E1;" in html and
         'id="av-foto-galeria"' not in html and
         'id="av-loc-tipo-mapa"' not in html and
         'id="av-loc-tipo-end"' not in html and
         'id="av-loc-tipo-gps"' in html),
        ("194. Privacidade 200m server-side padronizada (mascara deterministica em GET /api/alertas e /trilha + circulo 200m no mapa + escolha opcional Ponto Exato so no Perdido + sem endereco residencial em Publicar/Sumiu)",
         "def _resolver_precisao_local(" in srv and
         "def _aplicar_mascara_area_200m(" in srv and
         '"raio_privacidade_m": 200 if prec_pai == "aproximada_200m" else 0' in srv and
         "selecionarPrecisaoPet(" in html and
         "selecionarPrecisaoCicloPerdido(" in html and
         "radius: 200" in html),
        ("195. Correcoes UX mapa/edicao/chip (mapa geral limpo so bolinha sem circulos tracejados + circulo 200m somente no Mapa do Rastro + chip Assustado curto + auto-save fotos em Editar + Salvar Alteracoes fixo no rodape + pull-to-refresh firme)",
         "areasPrivacidadeLayer.addLayer(circ)" not in html and
         "markersLayer.addLayer(circ)" not in html and
         "radius: 200" in html and
         "Assustado (motor/telhado)" in html and
         "window.salvarFotosEdicaoPetAuto = async function" in html and
         "if (dy > 28)" in html and
         "puxada >= 72" in html),
        ("196. Carrossel circular sem rebobinamento (salto direto 4->1 e 1->4 com behavior auto + micro animacao lateral)",
         "const ehVolta = total > 2 &&" in html and
         "track.scrollTo({ left: norm * w, behavior: 'auto' });" in html),
        ("197. Mesa Operacional simplificada (Filtro Regional unico + 7 cards clicaveis da regiao filtrada + 5 abas sem duplicidade + Tempo no App vinculado a Perfis)",
         'id="dir-barra-filtro-regional"' in mesa and
         'id="dir-subtab-visitantes"' in mesa and
         'id="metric-tempo-total"' in mesa and
         'id="metric-aparelhos-total"' in mesa and
         "autor_token TEXT DEFAULT ''" in srv and
         "tempo_por_tok" in srv and
         "trocarModoRadarDiretoria" in mesa and
         '"ranking_estados":' in srv and
         '"tempo_resumo_brasil":' in srv),
        ("198. Blindagem Meus Pets contra 502/restart do Render (checa r.ok, retry automatico, backup local por autor_token e nunca exibe vazio falso)",
         "function _salvarBackupMeusPets(" in html and
         "function _lerBackupMeusPets(" in html and
         "apb_meus_pets_bak_" in html and
         "Servidor atualizando ou sem conexão. Exibindo seus pets salvos." in html),
        ("199. Farejar flexivel (>= 50% compativel): Exatos 100% no topo e Parecidos 50%+ abaixo com contagem Y/X, lendo cor/raca/pelagem tambem de ficha_pet",
         "const minPct = criterios.length >= 2 ? 50 : 100;" in html and
         "Correspondência exata (100%)" in html and
         "Parecidos (50% ou mais compatíveis)" in html and
         "fc.cor_secundaria" in html),
        ("200. Mesa Operacao em abas (zero scroll infinito) + Patrocinadores no Comercial + Exclusao sincronizada Parceiros/Patrocinadores + Exclusao Estetica",
         'id="op-subtab-ongs"' in mesa and
         'id="op-subtab-esteticas"' in mesa and
         'id="op-subtab-animais"' in mesa and
         'id="op-subtab-carrosseis"' in mesa and
         "trocarSubabaOperacao(" in mesa and
         "excluirParceiroComercialMesa(" in mesa and
         "excluirEsteticaDefinitivoMesa(" in mesa and
         "'patrocinadores': 'comercial'" in mesa and
         'return {"diretoria", "comercial"}' in srv and
         "def api_admin_excluir_estetica_definitivo" in srv and
         "sync_patrocinador" in srv and
         "sync_parceiros" in srv),
        ("201. Mesa Aparelhos & Tempo: pilulas de atividade (Online 2 min, 24h, 7d, 30d, Parados +30d, Historico Total), 4 cards resumo cruzados por Origem e server_now_utc/ultimo_batimento",
         '"server_now_utc":' in srv and
         '"ultimo_batimento":' in srv and
         'id="dir-visitantes-resumo-cards"' in mesa and
         'id="dir-visitantes-periodo-pills"' in mesa and
         "filtrarPeriodoVisitantesDiretoria(" in mesa and
         "_mesaParseUtcMs(" in mesa and
         'data-plat="cadastrados"' in mesa),
        ("202. Solicitacoes ONG, Estetica Animal e Seja Parceiro limpam o formulario e retornam a tela anterior ao fechar o card de confirmacao (onClose em fecharAlertaCentral)",
         "window.__alertaCentralOnClose" in html and
         "window.limparFormularioCadastroEstetica = function()" in html and
         "onClose: () => { if (typeof fecharCadastroOngModal === 'function') fecharCadastroOngModal(); }" in html and
         "onClose: () => { if (typeof fecharCadastroEsteticaModal === 'function') fecharCadastroEsteticaModal(); }" in html and
         "onClose: () => { if (typeof fecharCadastroEmpresaRedeModal === 'function') fecharCadastroEmpresaRedeModal(); }" in html),
        ("203. Botao Memorial disponivel diretamente em Meus Pets para animais perdidos/adocao (sem precisar marcar Esta com a Familia antes)",
         "if (s === 'perdido' || s === 'adocao') {" in html and
         "const titStatusVerde = s === 'adocao' ? 'Adotado / Com a Família' : 'Está com a Família';" in html and
         html.split("if (s === 'perdido' || s === 'adocao') {")[1].split("} else if (s === 'memorial') {")[0].count("abrirModalMemorial('meu_pet'") == 1 and
         'novo_status in ("seguro", "resgatado", "memorial")' in srv),
        ("204. Painel Semaforico Vermelho/Verde do Plano de Acao Voz dos Pets Brasil (13 itens) no topo da Mesa Operacional com persistencia SQLite",
         "CREATE TABLE IF NOT EXISTS mesa_plano_rebranding" in srv and
         "/api/mesa/plano-rebranding" in srv and
         'id="mesa-banner-plano-rebranding"' in mesa and
         'id="modal-plano-rebranding-mesa"' in mesa and
         "PLANO_REBRANDING_ITENS_OFICIAIS" in mesa and
         "alternarItemPlanoRebrandingMesa(" in mesa and
         "vozdospets.com.br" in mesa and
         "vozdospetsbrasil.com.br" in mesa),
        ("205. Blindagem Antifurto/Anti-Apropriacao (Meus Pets Discreto por padrao + Identificacao Privada Tutor + Quarentena 15 dias Art 169 CP)",
         'id="meu-pet-visibilidade" value="discreto"' in html and
         "COALESCE(visibilidade, 'discreto') = 'publico'" in srv and
         "_FICHA_PET_SECRETO_KEYS" in srv and
         "QUARENTENA_RESGATADO_DIAS = 15" in srv and
         "aceite_art_169" in srv and
         'id="chk-resgate-art169"' in html and
         "_calcularStatusQuarentenaResgate" in html),
        ("206. Embriao Farejar pela Foto (IA Visual em Pillow puro + cache SQLite + hook opcional GEMINI_API_KEY + privacidade Meus Pets discreto)",
         "CREATE TABLE IF NOT EXISTS alerta_visao_assinaturas" in srv and
         "def api_farejar_por_foto" in srv and
         "def _extrair_assinatura_visual_pet" in srv and
         "def _analisar_pet_gemini_vision" in srv and
         'id="card-farejar-ia-foto"' in html and
         'id="input-farejar-ia-camera"' in html and
         'id="farejar-ia-resultados-host"' in html and
         "executarFarejarPorFotoIA" in html),
        ("207. Migracao Meus Pets legado seguro para discreto + Farejar separado em Modo Filtro vs Modo Foto padronizado no feed oficial",
         "migracao_trava1_meus_pets_discreto_v1" in srv and
         "ALTER TABLE meus_pets ADD COLUMN visibilidade TEXT DEFAULT 'discreto'" in srv and
         "blank_error" in srv and
         'id="wrap-farejar-modo-filtro"' in html and
         'id="btn-modo-farejar-filtro"' in html and
         'id="btn-modo-farejar-foto"' in html and
         "alternarModoFarejarAnimais(" in html and
         "aplicarResultadosFarejarFotoNoFeed" in html),
        ("208. Filtro INMET 100% Municipal exato por Cidade + UF (zero falso positivo estadual ou colisao de homonimo/substring)",
         "def _inmet_casa_municipio(" in srv and
         "if mun_cid == cid_norm:" in srv and
         '"escopo": "municipal"' in srv and
         "INMET (MUNICIPAL)" in html and
         "INMET MUNICIPAL • SEM AVISOS SEVEROS" in html and
         "Agora pelo Estado" in html),
        ("209. URL ativa do Mapa INMET (avisos.inmet.gov.br), clareza do link Google e calibracao anti-garoa falsa (<=0.15mm)",
         "https://avisos.inmet.gov.br/" in html and
         "alertas2.inmet.gov.br" not in html and
         "Ver Previsão Completa de" in html and
         "precip_atual <= 0.15" in srv),
        ("210. Card Clima V2 Degrade Puro estrito INMET (Amarelo/Laranja/Vermelho apenas — sem card azul inventado, zero emojis/pilulas no topo, patinha ampliada e Dica Voz dos Pets)",
         "if (!['amarelo', 'laranja', 'vermelho'].includes(nivel)) return '';" in html and
         "Dica Voz dos Pets • Tempestade" in html and
         "Dica Voz dos Pets • Calor Intenso" in html and
         "Dica Voz dos Pets • Frio Intenso" in html and
         "Dica Voz dos Pets • Proteção Urgente" in html and
         "linear-gradient(135deg,#0284C7 0%,#0369A1 100%)';" not in html),
        ("211. Blindagem Rigida Resgate->Adocao (sem Adocao avulsa, sem Quero Adotar ou Adotado Feliz em Resgatado por 15 dias para todos/ONGs)",
         'data-modo="pet_adocao"' not in html and
         'id="btn-meu-pet-estado-adocao"' in html and
         'id="chk-meu-pet-adocao-tutor"' in html and
         'Adoção (libera em ${qResgCart.diasRestantes}d)' in html and
         'if not eh_robo_autorizado and tipo == "pet_adocao":' in srv and
         "eh_ainda_resgate_adot = (post[\"tipo\"] == \"pet_resgatado\"" in srv and
         "eh_resg_prot = (pet[\"tipo\"] == \"pet_resgatado\")" in srv and
         "resgate_origem_at" in srv),
        ("212. Anti-Emboscada e Anti-IA no Mapa do Rastro (Trava 24h, Camera Ao Vivo + GPS Real sem Galeria, Metadados Pre-Compressao, dHash Anti-Copia, Gemini Sob Demanda e Ponto Seguro)",
         "_lerMetadadosFotoPreCompressao" in html and
         "capturarGpsAvistamentoAoVivo" in html and
         "Ponto Seguro Parceiro" in html and
         "horas_passadas < 24.0" in srv and
         "def _calcular_dhash_de_imagem_pil(" in srv and
         "def _verificar_foto_copiada_anuncio(" in srv and
         "def _avaliar_risco_foto_avistamento(" in srv and
         "def _auditar_foto_risco_gemini(" in srv and
         '/api/avistamentos/<int:av_id>/auditar-ia' in srv),
        ("213. Chat de Transparencia WhatsApp-style (textarea quebra linha, ordem cronologica embaixo, excluir so autor, sem Fixar), Zero WhatsApp P2P, Nome sem raca, GPS obrigatorio e Mediacao no Card",
         "Chat de Transparência" in html and
         '<textarea id="input-novo-comentario-pet"' in html and
         "window.autoAjustarCaixaChatTransparencia = function" in html and
         "window.limparNomePetExibicao = function" in html and
         "window.gerarFaixaMediacaoCardHtml = function" in html and
         "def _limpar_titulo_pet_sem_raca(" in srv and
         "if not (eh_autor_com or eh_admin):" in srv and
         "rolarParaOFim = true" in html and
         'id="coment-foto-camera"' in html and
         'id="modal-mediacao-pet"' in html and
         "falarComTutorWhatsApp(" not in html.split("function falarComTutorWhatsApp")[0] and
         "window.gerarHrefWhatsappEmpresa = function" in html and
         "Falar no WhatsApp (Banho &amp; Tosa)" in html and
         "def gerar_link_whatsapp(" in srv and
         "def _sincronizar_links_whatsapp_entidades(" in srv and
         "def _analisar_foto_tela_ou_estatica_pil(" in srv and
         "def _contem_contato_ou_pix(" in srv and
         "mediacoes_pets" in srv and
         '/api/mediacoes' in srv),
        ("214. Zero Telefone/WhatsApp nos Folders e /cartaz (contato, avistamento e encontro 100% pelo aplicativo por seguranca e transparencia)",
         "_limparTelefonesParaFolder" in html and
         "Avistamento, encontro e conversa só no app" in html and
         "Sem telefone ou WhatsApp no folder" in html and
         "Sem telefone ou WhatsApp no folder:" in srv and
         "Falar com a Central no WhatsApp" not in srv and
         "wa.me/" not in srv.split("def ver_cartaz(")[1].split("def registrar_aceite_adocao(")[0]),
        ("215. Tutor pode atualizar local da busca (epicentro/pino) + Ponte dupla no Chat de Transparencia sem afrouxar trava de terceiros",
         "/api/pets/<int:pet_id>/atualizar-epicentro-tutor" in srv and
         "def atualizar_epicentro_tutor_pet(" in srv and
         'id="modal-atualizar-local-busca"' in html and
         'id="btn-trail-mover-busca"' in html and
         "abrirModalAtualizarLocalBuscaFromChat" in html and
         "btn-chat-vi-agora-gps" in html and
         "Atualizado pelo Tutor" in srv and
         "Atualizado pelo Tutor" in html),
        ("216. Gerenciamento de Pontos do Rastro + Exclusao Individual no PIN pelo Tutor (preservando os demais avistamentos e Ponto 0)",
         "def _resumo_trilha_pai_cur(" in srv and
         "pontos_restantes" in srv and
         "COALESCE(av.subtipo_evento, '') != 'atualizacao_tutor'" in srv and
         'id="modal-gerenciar-pontos-rastro"' in html and
         'id="btn-trail-gerenciar-pontos"' in html and
         "onClickPontoRastro" in html and
         "abrirGerenciarPontosRastro" in html and
         "_executarRemocaoPontoRastro" in html),
        ("217. Etapa 1 Concluida: Termos/LGPD Anti-Emboscada + Limpeza Campos Provisorios + Ninhada Enxuta + Privacidade Seguidores CPF",
         '"seguidores_privado": True' in srv and
         "Lista de Seguidores Protegida (LGPD)" in html and
         "mostrarColeiraEMedalha" in html and
         "permiteVacEPara" in html and
         "ehNinhadaEnxuta" in html and
         "Arquitetura Anti-Emboscada" in html and
         "Gerenciar Pontos do Rastro" in html),
        ("218. 4 Botoes Gemeos padronizados nas pegadas e Super Cards (.btn-pet-cta-twin 40px, sem padding duplo e Transparencia no grid)",
         ".btn-pet-cta-twin" in html and
         ".pet-card-content .pet-card-action-btns" in html and
         ".btn-pet-carrossel-wa" in html and
         "<span>Transparência</span>" in html and
         "<span>Chat de Transparência</span>" in html and
         "+ sobre o pet" in html and
         "+ Ver detalhes do item" in html),
        ("219. Tela Marcar Onde Vi (#modal-avistamento) enxuta e definitiva: sem #av-obs, sem coords visiveis, sem Atualizar GPS/Enviar Aqui ao Tutor, com Fotografar Agora e Enviar Avistamento ao Tutor",
         'id="av-obs"' not in html and
         'id="av-painel-loc-gps"' not in html and
         "Tirar Foto com a Câmera" not in html and
         "Enviar Aqui ao Tutor" not in html and
         "capturarGpsAvistamentoAoVivo(true)" not in html and
         "GPS real conectado (" not in html and
         "Fotografar Agora" in html and
         "Enviar Avistamento ao Tutor" in html and
         "Enviar Foto do Resgate ao Tutor" in html and
         'id="av-loc-tipo-gps" value="gps_real"' in html),
        ("220. Escudo Anti-Clonagem (dHash + miolo central, Radar Silencioso sem bloquear animais reais, antídoto microchip sigiloso, lastro IP Marco Civil e denúncia Clone/Falso Tutor)",
         "_calcular_dhash_miolo_pil" in srv and
         "_auditar_e_proteger_clonagem_anuncio" in srv and
         "tentativas_clonagem_log" in srv and
         "/api/mesa/anti-clonagem" in srv and
         "cidade_tem_microchip_semelhante" in srv and
         "autor_conta_nova" in srv and
         "clone_falso_tutor" in srv and
         "Denunciar Anúncio Clonado / Falso Tutor" in html and
         'id="denuncia-tipo-select"' in html and
         'id="denuncia-alerta-original"' in html),
        ("221. Rede de Clínicas Parceiras Ponto Seguro (Leitor de Microchip + 24h) + ONGs + Pontos Públicos 24h (Delegacia/PM) integrados no App, Mesa e Parceria",
         "ponto_seguro_mediacao" in srv and
         "possui_leitor_microchip" in srv and
         "atendimento_24h" in srv and
         'id="med-alerta-microchip-box"' in html and
         "Delegacia de Polícia Civil" in html and
         'id="emp-cad-leitor-chip"' in html),
        ("222. Tela Publicar simetrica (Publicar pegada no Passeio / Registrar pet seguro em casa / botao Meu Pet), Resgate/Comunitario somente camera ao vivo e Farejar por Foto enxuto sem galeria/privacidade/onde-procurar",
         "Publicar pegada no Passeio" in html and
         "Registrar pet seguro em casa" in html and
         'id="btn-modo-cadastrar-meu-pet-casa"' in html and
         "<span>Meu Pet</span>" in html and
         "Cadastrar Meu Pet (Seguro em Casa" not in html and
         "O que você deseja publicar?" not in html and
         'id="pet-foto-camera"' in html and
         "_ehCtxCameraAoVivoPub" in html and
         'id="btn-farejar-ia-camera"' in html and
         'id="input-farejar-ia-galeria"' not in html and
         'id="btn-farejar-ia-galeria"' not in html and
         'id="grid-farejar-ia-tipo"' not in html and
         "Privacidade ativa: analisa apenas alertas" not in html),
        ("223. Redesign Opcao 1 dos Cards do Passeio: botoes gelo #F1F5F9/#E2E8F0/#0F172A, fonte Fredoka em 1 linha c/ ellipsis, maxlength 25 no nome, gabarito unico (_montarDescricaoPadraoCard/_formatarEspecieCard/_montarMetaFichaCardPet), sem 'Sem descricao adicional' e respiro Android 15+",
         "family=Fredoka:" in html and
         "background: #F1F5F9 !important;\n      color: #0F172A !important;\n      border: 1px solid #E2E8F0 !important;" in html and
         'maxlength="25"' in html and
         "_montarDescricaoPadraoCard" in html and
         "_formatarEspecieCard" in html and
         "_montarMetaFichaCardPet" in html and
         "cachorr[oa]s?" in html and
         "android-edge-fix" in html),
        ("224. Cabecalho Perfil enxuto em 2 linhas (Nome + Cidade • Conta ativa), sem Conta Pessoal CPF / ONG Homologada CNPJ / Presidente ONG-PR no topo, e pilulas alinhadas a esquerda com reticencias",
         ".perfil-sub-linha-fb" in html and
         ".perfil-modo-switcher-pill-txt" in html and
         "perfil-ver-publico-hero" in html and
         "_montarLocPerfilCompacta" in html and
         "justify-content: flex-start;\n      text-align: left;" in html and
         "align-items: flex-start;\n      justify-content: center;\n      text-align: left;" in html and
         "Conta Pessoal (CPF)" not in html and
         "ONG Homologada (CNPJ)" not in html),
        ("225. Padronizacao sem corte de fotos (celular em pe, Rastros horizontais com blur, previas/miniaturas em contain e sem corte em avatares/cards)",
         "ajustarEnquadramentoStoryReel" in html and
         "is-horizontal-contain" in html and
         "stories-reel-blur-bg" in html and
         ".pet-foto3-slot img {\n      width: 100%;\n      height: 100%;\n      object-fit: contain;" in html and
         "celular em pé (vertical)" in html),
        ("226. Patrocinador Master na Mesa com botao proprio, redundancia multipla ignorando cidade e auto-padronizacao 400x400/1200x630 sem corte",
         "def _eh_patrocinador_master(" in srv and
         "if not eh_master_p and cidade_norm" in srv and
         'id="btn-pat-alcance-master"' in mesa and
         'id="pat-master-alcance-banner"' in mesa and
         "selecionarAlcancePatrocinadorMesa" in mesa and
         "_detectarFundoCantosImagemMesa" in mesa and
         "fallbackOccPos" in html),
        ("227. Master e Cards Patrocinadores limpos (Mini Card so logo, zero pilula PATROCINADOR MASTER / Midia Oficial / nome repetido no rodape, rodape opcional pat-exibir-texto-rodape desmarcado por padrao, segmentos nacionais e grade 2x2 sem corte em Vencimento)",
         "exibir_texto_rodape" in srv and
         'id="pat-exibir-texto-rodape"' in mesa and
         'value="varejo_departamento"' in mesa and
         'id="pat-ong-wrap"' in mesa and
         "grid-template-columns:minmax(0, 1fr) minmax(0, 1fr)" in mesa and
         "Mídia Oficial • Todo o Brasil" not in mesa and
         "const ehMasterCard = sc.modo === 'patrocinador_master'" in html and
         "Number(pat.exibir_texto_rodape || 0) === 1" in html),
        ("228. Esteira Completa Patrocinador Local sem Perfil (zero bolinha de perfil nos cards, Seja Parceiro com CNPJ/Email/Pix-6x/Artes sem conta, limpeza logos + 10 solicitacoes simuladas, feedback/contrato/email/publicacao na Mesa)",
         'id="emp-cad-cnpj"' in html and 'id="emp-cad-email"' in html and 'id="emp-cad-forma-pgto"' in html and
         "lerArtePatrocinadorSolicitacao" in html and
         "Patrocinador Local" in html and
         "abrirDetalhePatrocinador" in html and
         "compartilharPatrocinadorApp" in html and
         "_seed_10_leads_patrocinio_simulacao" in srv and
         "limpeza_logos_app_simulacao_20261230_v1" in srv and
         "def api_mesa_comercial_lead_acao(" in srv and
         "_gerar_minuta_contrato_causa_maior" in srv and
         'id="modal-lead-esteira-mesa"' in mesa and
         "abrirModalAnaliseLeadMesa" in mesa and
         "executarAcaoLeadComercialMesa" in mesa and
         "resetarSimulacaoLeadsMesa" in mesa and
         os.path.isfile(os.path.join(BASE_DIR, "static", "simulacao_leads", "01_Mundo_dos_Bichos_Logo_400x400.png")) and
         os.path.join(BASE_DIR, "static", "simulacao_leads", "10_Do_Seu_Joao_Super_Banner_1200x630.png") and
         os.path.isfile(os.path.join(BASE_DIR, "static", "simulacao_leads", "10_Do_Seu_Joao_Super_Banner_1200x630.png"))),
        ("229. Algoritmo Justo 24h+Horario Nobre, 3 Trilhos Alternados (Local/Master/Campanha), Semaforo Auto-Destravavel de Baixa Demanda + Nacionalizacao de ONGs e Cotas por Populacao na Mesa",
         "def _rotacionar_fila_24h_e_horario(" in srv and
         "def _regua_cotas_por_populacao(" in srv and
         "def _calcular_saude_cidade(" in srv and
         "def _obter_destaques_nacionais_baixa_demanda(" in srv and
         "def _seed_volume_pets_cascavel_simulacao(" in srv and
         "apadrinhamento_modo || '').trim().toLowerCase() === 'patrocinador_master'" in html and
         "/api/mesa/cidades/saude" in srv and
         "override_semaforo" in srv and
         "cota_max_locais" in srv and
         "filaPatrocinadoresSessao" in html and
         "gerarHtmlCardDestaqueNacionalOng" in html and
         "Visibilidade exclusiva na sua cidade" in html and
         "Amiga dos Animais" not in html and
         'id="exp-cidade-pop"' in mesa and
         "alternarSemaforoCidadeMesa" in mesa),
    ]

    print("=" * 70)
    print("CHECKLIST DE BLINDAGEM ANTI-REGRESSAO — ALERTA PET BRASIL")
    print("=" * 70)
    falhas = []
    for nome, ok in checks:
        status = "[OK]   " if ok else "[FALHA]"
        print(f" {status} {nome}")
        if not ok:
            falhas.append(nome)
    print("=" * 70)
    print(f" RESULTADO: {len(checks) - len(falhas)}/{len(checks)} ITENS HOMOLOGADOS BLINDADOS")
    print("=" * 70)

    if falhas:
        raise SystemExit(f"REGRESSAO DETECTADA EM: {falhas}")


if __name__ == "__main__":
    executar_checklist()
