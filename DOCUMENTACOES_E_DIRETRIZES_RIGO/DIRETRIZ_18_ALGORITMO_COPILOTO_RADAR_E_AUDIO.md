# DIRETRIZ 18 — ALGORITMO DO COPILOTO, RADAR PATINHA E DISPARO DE ÁUDIO NO TRÂNSITO
**Projeto:** Alerta Pet Brasil (`com.alertaurbano.app`)  
**Autor / Product Owner:** Rigoberto (Rigo)  
**Engenharia & Arquitetura:** Johan  
**Data:** 30 de Novembro de 2026  
**Status:** HOMOLOGADO E CONSOLIDADO SEGUNDO DIRETRIZES DO RIGO  

---

## 1. OBJETIVO E VISÃO DO PRODUTO
Definir com autoridade técnica e conceitual absoluta todas as regras de funcionamento do **Copiloto Sonoro / Botão da Patinha**, eliminando qualquer ambiguidade sobre:
1. Quando e por que o áudio toca no celular do motorista/usuário no trânsito.
2. Como funciona o geofencing tático (raios de 500m, 1.000m e 2.000m).
3. A mecânica de **Busca Geral vs. Modo Busca Personalizada (Foco em 1 Pet)**.
4. A cadência temporal antifadiga estrita: **5 minutos entre animais distintos**.
5. As proibições expressas de **agrupamento de locuções** e de **fila cumulativa de áudio**.
6. A fundamentação científica da **Janela de Ouro (primeiras 24h a 48h)**.
7. O layout de **3 botões simétricos** no card (`Vi aqui`, `Ver Rastro`, `Busca`) e o Hub nos 3 pontinhos (`...`).

---

## 2. MODOS DE OPERAÇÃO DO COPILOTO

### Modo 1: Busca Geral Comunitária (Padrão Ativo)
* **Quando está ativo:** O switch *"Pets Perdidos"* está ligado nas preferências do Copiloto.
* **Comportamento:** O GPS do celular em movimento varre periodicamente os animais cadastrados como desaparecidos.
* **Raios Selecionáveis pelo Usuário:**
  * **500 metros (Perto):** Ideal para quem caminha, passeia com pet ou roda devagar no próprio bairro.
  * **1.000 metros (Recomendado):** Raio equilibrado para trânsito urbano de motoristas e cidadãos.
  * **2.000 metros (Amplo):** Raio estendido para patrulhamento tático e vias expressas.
* **Epicentro Dinâmico de Busca:** Se o pet teve um *Avistamento Confirmado*, o centro do raio de busca migra automaticamente para o local onde ele foi visto por último; se não, usa o ponto do sumiço original.

### Modo 2: Busca Personalizada (Foco Individual / Pet do Colega)
* **Quando está ativo:** O usuário desmarca o switch *"Pets Perdidos"* (pausando avisos gerais em massa) OU marca individualmente um pet específico no botão "Busca" do feed.
* **Comportamento:**
  * Silencia 100% dos animais genéricos da cidade para não sobrecarregar quem está apenas em busca de um pet específico.
  * Dispara alerta sonoro e visual **ESTRITAMENTE para os animais em que o usuário clicou no botão "Busca"**.
  * Permite ao motorista procurar apenas pelo cachorro do vizinho, de um amigo ou um caso de resgate urgente específico.
  * Os animais em busca individual têm prioridade máxima, contam com raio tático estendido de 2.000m e furam a restrição geral de 5 minutos, tocando no ritmo individual escolhido pelo usuário.

---

## 3. CADÊNCIA TEMPORAL E PROTEÇÃO ANTIFADIGA SONORA NO TRÂNSITO

### Regra 1: Cooldown Global de 5 Minutos (300 segundos) entre Animais Distintos
* **Decisão do Rigo:** Intervalos curtos (como 15 ou 60 segundos) são inaceitáveis no trânsito real, pois geram irritação imediata e levam o usuário a desinstalar o aplicativo.
* **Parâmetro Oficial:** **300.000 ms (5 minutos)**.
* **Funcionamento:** Se o usuário entra numa região que possui vários animais perdidos cadastrados, o Copiloto toca o aviso do animal prioritário e **entra em respiro de 5 minutos para qualquer outro animal genérico**.

### Regra 2: PROIBIDO Agrupamento de Animais em Locução Única
* **VETO EXPRESSO DO RIGO:** É terminantemente proibido juntar animais em frases como *"Dois animais procurados nessa área"*.
* **Diretriz:** Cada áudio deve ser individual, claro e focado em um único animal. Se houver 2 ou mais animais na mesma rua, o sistema alerta sobre o primeiro/prioritário e **descarta/ignora** os demais durante o respiro de 5 minutos. É preferível ignorar uma ocorrência do que sobrecarregar o motorista.

### Regra 3: PROIBIDA Fila de Acúmulo (Backlog) ao Atravessar a Cidade
* **VETO EXPRESSO DO RIGO:** O sistema **NÃO enfileira ocorrências passadas**.
* Se o motorista atravessar a cidade em alta velocidade passando por 50 áreas com animais perdidos, ele **NÃO** ouvirá 50 áudios em fila após passar pelas ruas.
* O motorista ouve apenas o animal presente no raio atual quando a janela de 5 minutos estiver livre. Se ele já passou da coordenada antes do tempo liberar, a ocorrência é descartada silenciosamente.

### Regra 4: Cooldown por Animal Específico
* **Dentro da Janela de Ouro (24h):** Cadência de até **4 horas** (se o motorista passar novamente pela mesma rua após 4h, ele é relembrado).
* **Fora da Janela de Ouro:** Respeita o ritmo selecionado:
  * **Intensivo:** a cada 4 horas.
  * **Ativo:** a cada 12 horas.
  * **Padrão:** a cada 24 horas (máximo 1 vez por dia).

### Regra 5: Algoritmo de Rodízio Comunitário Justo (Fair Share) em Ruas Binárias
* **Problema Identificado pelo Rigo:** Em vias de sentido único (binários ou avenidas de fluxo contínuo), se houver dois ou mais animais na mesma quadra (Animal A e Animal B), o algoritmo geográfico simples sempre priorizaria o Animal A (primeiro na rota), causando o silenciamento total e injusto do Animal B.
* **Solução Oficial de Rodízio:**
  1. O algoritmo mantém um contador de avisos comunitários entregues por animal.
  2. Quando um motorista entra em uma zona com múltiplos animais cadastrados, o sistema não escolhe cegamente o que está a poucos metros mais perto; ele avalia o **equilíbrio de voz**:
     * **Carro 1 (ex: João):** Ouve o Animal A.
     * **Carro 2 (ex: Maria, passando logo atrás):** Ouve o Animal B.
     * **Carro 3:** Volta a equilibrar a atenção para o animal com menor número de avisos ou mais recente.
  3. **Resultado:** Ninguém ouve mensagens duplicadas (1 aviso a cada 5 min por motorista mantido), mas a atenção visual dos carros na avenida é dividida com 100% de justiça entre todos os animais daquela área.

### Regra 6: Score de Engajamento Cívico / Reputação do Motorista (Perfil Socorrista)
* **Diretriz Estratégica do Rigo:** Reconhecer e alavancar os usuários que realmente ajudam e se engajam no aplicativo:
  * **Motorista Passivo:** Usa o app casualmente, não interage muito e prefere menos interrupções sonoras. O sistema mantém proteção máxima com alertas espaçados a cada 5 minutos.
  * **Motorista "Anjo" / Rastreador Ativo:** Usuário engajado que clica em "Vi aqui", já ajudou a resgatar animais, participa de buscas ativas e está atento às calçadas.
* **Mecânica de Priorização:**
  1. Os casos de extrema urgência (**Janela de Ouro - primeiras horas**) são roteados preferencialmente para os motoristas de alto engajamento que estão trafegando na rota, aumentando drasticamente a probabilidade de avistamento real com vida.
  2. Motoristas ativos que configuraram o modo de busca individual ("Ativo" ou "Intensivo") recebem os dados com raio tático estendido e prioridade soberana sobre o tráfego geral.

---

## 4. FUNDAMENTAÇÃO DA JANELA DE OURO (ESTUDOS DE RESGATE ANIMAL)
* **Conceito:** A "Janela de Ouro" compreende as primeiras **24 a 48 horas** após o sumiço ou avistamento recente do animal.
* **Justificativa Biológica e Urbana:**
  1. Nas primeiras horas, animais domésticos desorientados tendem a se abrigar em um raio de até 500m a 1.500m do ponto de fuga (sob marquises, garagens, terrenos baldios).
  2. Conforme o tempo passa sem resgate, aumenta exponencialmente o risco de atropelamento, fome, desidratação e dispersão para bairros distantes.
  3. Portanto, animais recém-cadastrados ou com avistamento nas últimas 24h recebem **peso e prioridade máxima** no motor do Copiloto.

---

## 5. ESTRUTURA VISUAL: 3 BOTÕES NO CARD E HUB DE OPÇÕES

### Card do Pet no Feed (3 Botões Simétricos)
```
+-----------------------------------------------------------+
| [Olho] Vi aqui     | [Mapa] Ver Rastro   | [Lupa] Busca   |
+-----------------------------------------------------------+
```
1. **`Vi aqui`:** Abre a câmera e mapa de avistamento em 1 clique.
2. **`Ver Rastro`:** Abre a trilha de deslocamento histórico no mapa.
3. **`Busca`:** Abre seletor de ritmo para aquele pet específico (`Padrão`, `Ativo`, `Intensivo`, `Pausar`). Quando ativo, sinaliza com destaque visual (ex: `Busca • Ativo`).

### Menu de Três Pontinhos (`...`): Hub Completo
Concentra todas as ações institucionais sem duplicidade:
* Definir ritmo de busca para esse animal.
* Vi aqui (informar avistamento).
* Ver rastro no mapa.
* Compartilhar publicação (card oficial WhatsApp/Instagram).
* Denunciar publicação (canal de moderação).
* Bloquear publicações deste autor.
* Cancelar.

---

## 6. BATISMO OFICIAL E TERMINOLOGIA
1. **Nome da Patinha:** Nenhuma das nomenclaturas anteriormente sugeridas por IA (*patinha radar, patinha guardiã, copiloto patinha, modo faro, alerta faro, patinha alerta*) foi aprovada. O Product Owner (Rigo) definirá pessoalmente o nome oficial da funcionalidade. Até a decisão soberana, o recurso é tratado tecnicamente como **Copiloto** ou **o botão da Patinha**.
2. **Termos Banidos:** Termos distorcidos provenientes de erros de transcrição de voz (como menções a *"xupim"* ou *"Shopee"*) estão terminantemente banidos de todo o código, documentação e comunicação.
3. **Identidade do Aplicativo:** O projeto é estritamente **Alerta Pet Brasil** (`com.alertaurbano.app`). Zero referências a "Vórtice Mídia" em telas ou avisos públicos.
4. **Política Financeira:** **Zero Pix** por dentro da plataforma. Toda a gestão financeira corporativa é restrita à mesa administrativa e canais contratuais oficiais.
