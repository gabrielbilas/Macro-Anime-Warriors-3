# Anime Warriors 3 — AFK Raid Macro

Automação inteligente de cliques para o jogo **Anime Warriors 3** (Roblox). Automatiza raids, replays e starts com detecção de pixel em tempo real e interface visual moderna dark mode.

## 🎮 O que faz

O macro oferece **4 abas independentes** de automação:

- **Join**: Detecta e clica no botão verde de entrada de raid (quando alguém abre uma)
- **Card**: Clica automaticamente na carta do meio da tela de seleção de modificador
- **Replay**: Detecta e clica no botão amarelo de replay (reinicia a raid atual)
- **Start**: Detecta e clica no botão verde de início da raid (para o dono da raid)

Cada aba funciona de forma **totalmente independente** — você pode rodar apenas uma, várias, ou todas simultaneamente.

## ✨ Principais recursos

- 🎨 **Interface CustomTkinter** com tema dark mode roxa/grafite (estilo app nativo, cantos arredondados, switches estilizados)
- 🖱️ **Detecção de pixel** em tempo real — identifica cores dos botões na tela
- 📍 **Captura de posição** via F2 — aponta o mouse pro botão e a coordenada é salva automaticamente
- 🎯 **Debounce inteligente** — evita cliques duplicados quando o pixel "tremula" entre detectado/não-detectado
- ⏱️ **Timer e contadores** — mostra tempo decorrido, quantas raids entraram, quantas verificações foram feitas
- 💾 **Persistência** — todas as configurações (posições, intervalos) são salvas em JSON e restauradas na próxima vez
- 📋 **Log em tempo real** — mostra tudo que acontece (cliques detectados, erros, eventos)
- 🪟 **Windows API real** — usa `SendInput` pra simular mouse humano, não apenas automação de lib Python

## 🚀 Como usar

### Pré-requisitos

- **Python 3.7+** instalado
- **Windows** (o macro usa Windows API)
- **Roblox aberto** com Anime Warriors 3 visível na tela

### Instalação

1. Clone ou baixe o arquivo `afk_macro.py`

2. Abra o **Command Prompt (cmd)** e instale as dependências:

```bash
pip install customtkinter pyautogui keyboard
```

3. No mesmo terminal, execute o macro:

```bash
python afk_macro.py
```

A janela do macro vai abrir com 4 abas prontas pra usar.

### Primeiros passos

1. **Capturar posições** (uma vez por aba):
   - Clique no botão **"📍 F2"** na aba desejada
   - Mova o mouse até o botão que deseja monitorar (Join, Replay ou Start)
   - Pressione **F2** para salvar a coordenada
   - Pressione **ESC** para cancelar

2. **Testar cor** (verificar se a cor foi detectada corretamente):
   - Clique em **"Testar"** ao lado das coordenadas
   - Se a cor aparecer e o status mostrar "✓ Verde" ou "✓ Amarelo", está correto
   - Senão, recapture a posição ou ajuste manualmente

3. **Configurar intervalo**:
   - Use o slider **"VERIFICAR A CADA"** para escolher de 1 a 10 segundos
   - Quanto menor, mais frequente é a verificação (mais agressivo)

4. **Iniciar automação**:
   - Clique em **"▶ Iniciar"** (ou "▶ Ativar" no Card)
   - O botão muda pra **"■ Parar"** e o status mostra "Rodando"
   - O timer começa a contar e os contadores aumentam conforme cliques são detectados

## 📋 Detalhes técnicos

### Detecção de cor

- **Join / Start**: Detectam cor **verde** — R > 150, G > R+60, G > B+60
- **Replay**: Detecta cor **amarelo/dourado** — R > 180, 110 < G < 200, B < 70, R > G
- **Card**: Não detecta cor — apenas clica na posição a cada intervalo

### Debounce

Intervalo mínimo de **1.0 segundo** entre dois cliques consecutivos (apenas para Join, Replay, Start que detectam cor). Isso evita cliques duplicados quando o pixel "tremula" entre estados.

### Configuração salva

Todas as posições X/Y e intervalos são salvos automaticamente em:
- `afk_macro_config.json` (na mesma pasta do script)

Ao abrir o macro novamente, as coordenadas são restauradas.

### Log

Eventos são registrados em:
- `afk_macro_log.txt` (na mesma pasta do script)
- Também aparecem em tempo real na aba de log do macro

## 🔧 Compilar para .exe (opcional)

Se quiser distribuir o macro sem que as pessoas precisem ter Python instalado, compile pra `.exe`:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name "AFK_Macro" afk_macro.py
```

O executável estará em `dist/AFK_Macro.exe`.

## ⚙️ Configuração manual

Se preferir editar as coordenadas padrão antes de rodar, abra `afk_macro.py` e procure por:

```python
JOIN_X, JOIN_Y = 637, 484           # Botão Join
MID_CARD_X, MID_CARD_Y = 656, 350   # Carta do meio
REPLAY_X, REPLAY_Y = 656, 360       # Botão Replay
START_X, START_Y = 656, 370         # Botão Start
```

Altere os valores conforme sua resolução de tela.

## 📝 Notas importantes

- **Mantenha o Roblox visível** — se você minimizar a janela do jogo ou cobrir com outra, o macro não consegue ler os pixels (e não clica)
- **Não bloqueia o mouse** — você continua usando o computador normalmente enquanto o macro roda
- **Sem hotkey de emergência** — se o macro ficar descontrolado, feche a janela do macro ou use Alt+F4
- **Cada aba é independente** — pausar uma não afeta as outras (útil pra combinações como Join + Replay simultâneos)

## 🐛 Troubleshooting

### CMD abre e fecha sem erro
- Faltam libs instaladas. Rode: `pip install customtkinter pyautogui keyboard`

### "Pixel RGB não bate"
- A posição está errada. Recapture com F2 — aponte exatamente pro centro do botão colorido
- A resolução da tela mudou desde a última captura. Recapture novamente

### Macro clica mas não no lugar certo
- As coordenadas X/Y estão desalinhadas. Use o botão **Testar** pra verificar qual pixel está sendo lido, e recapture se necessário

### O log está muito cheio
- Você pode deletar `afk_macro_log.txt` manualmente. Ele recomeça do zero da próxima vez

## 📜 Licença

Uso pessoal. Não comercialize nem distribua sem permissão.

## 🎨 Customização

A paleta de cores ("Arcane Night") pode ser editada no topo do código:

```python
COL_BG          = "#15121e"   # fundo da janela
COL_ACCENT      = "#8B5CF6"   # violeta — cores dos sliders/abas
COL_SUCCESS     = "#22C55E"   # verde — botões de iniciar
COL_DANGER      = "#EF4444"   # vermelho — botões de parar
```

Mude os valores HEX pra sua paleta preferida e recrie o executável com PyInstaller.

---

**Desenvolvido para Anime Warriors 3 (Roblox).**  
Macro automático com detecção de pixel e interface moderna.
