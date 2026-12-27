# Display Atelier

Gerenciador de monitores para Linux em sessões **X11**, com interface gráfica independente em Python + Tkinter. Visual escuro, monocromático e minimalista.

## Recursos

### Monitor
- Detecta monitores conectados pelo XRandR.
- Lista as resoluções anunciadas pelo servidor XRandR/driver.
- Orientação: normal, esquerda, direita e invertida.
- Reflexão: normal, horizontal, vertical e horizontal + vertical.
- Aplica geometria somente quando solicitado.

### Cor e filtros
- Brilho digital pelo XRandR.
- Ajuste independente dos canais vermelho, verde e azul.
- Ajustes rápidos: Natural, Pouca luz azul, Luz azul reduzida, Luz azul mínima, Quase sem azul, Canal azul desligado, Baixo brilho, Noite, Âmbar e Sépia.
- Os sliders RGB e de brilho alteram somente os valores exibidos; não modificam a tela enquanto são movimentados.
- Um único botão, **Aplicar e salvar cores**, aplica o ajuste manual, um preset padrão ou as cores de um perfil personalizado salvo/importado.
- Depois da confirmação temporizada, a configuração de cor aplicada é salva automaticamente e restaurada nos controles na próxima abertura.

### Perfis completos
- Um único gerenciador de perfis para geometria e cores.
- Salvar, carregar, importar e excluir perfis completos.
- O perfil inclui monitor-alvo, resolução, orientação, reflexão, brilho e canais RGB.
- Formato `.datelier`: arquivo JSON puro, legível e editável em qualquer editor de texto.
- Compatibilidade de leitura com os perfis `.display-preset.json` exportados por versões anteriores.

### Segurança de alterações
- Alterações de resolução, orientação e reflexão abrem uma confirmação temporizada de 10 segundos.
- Ajustes de brilho/gamma e aplicação de perfis completos também exigem confirmação.
- Se o usuário escolher Reverter, fechar a confirmação ou não responder, o aplicativo tenta restaurar automaticamente o estado anterior.
- Se a aplicação falhar, o aplicativo também tenta restaurar o estado anterior e informa se a restauração falhar.
- Ao iniciar, os últimos valores salvos são carregados nos controles, mas não são aplicados silenciosamente. Use **Aplicar perfil completo** para aplicar e confirmar tudo de uma vez.

### Interface e UX
- Área principal rolável com barra vertical e suporte à roda do mouse.
- Conteúdo acompanha a largura da janela; controles do gerenciador de perfis são organizados para evitar corte em janelas estreitas.
- Menu Arquivo/Monitor/Ajuda, atalhos de teclado, botões com estados visuais e barra de estado.
- Diálogos de confirmação dimensionados após a montagem dos controles, com botões de largura fixa, duas ações explícitas e contagem regressiva visível.
- Botões com geometria estável entre os estados normal, hover e pressionado; ações dos perfis usam colunas de largura uniforme.
- Janela “Sobre” em formato de banner, com descrição, motivação, autoria e principais recursos.
- Direção visual: hierarquia e espaçamento inspirados no Aqua do Mac OS X; menus, abas de propriedades e controles com estados de botão inspirados nos utilitários do Windows 95/98, mantendo a paleta monocromática escura existente.
- Atalhos: `Ctrl+S` salva a configuração atual; `Ctrl+O` importa um perfil; `Ctrl+Shift+S` salva um perfil como; `Esc` fecha.

## Requisitos (Arch Linux)

```bash
sudo pacman -S python tk xorg-xrandr
```

Recomendado para abrir o seletor GTK nativo de arquivos (importar/salvar presets):

```bash
sudo pacman -S zenity
```

Em ambientes KDE, o aplicativo também reconhece `kdialog`. Se nenhum dos dois estiver instalado, usa o seletor de arquivos do Tkinter como alternativa.

## Executar sem instalar

```bash
./bin/display-atelier
```

Ou:

```bash
python3 monitor_filters/app.py
```

## Instalar ou atualizar

```bash
chmod +x install.sh
./install.sh
```

O instalador remove os arquivos conhecidos da instalação antiga `Monitor Filters` (`~/.local/share/monitor-filters`, `~/.local/bin/monitor-filters` e seu atalho de menu) antes de instalar a versão atual. Também substitui os arquivos da instalação anterior do Display Atelier.

As configurações em `~/.config/display-atelier/` e os perfis em `~/.local/share/display-atelier/presets/` são preservados.

Depois execute `~/.local/bin/display-atelier` ou `display-atelier`, se `~/.local/bin` estiver no `PATH`.

## Arquivos
- Configuração atual: `~/.config/display-atelier/settings.json`
- Perfis: `~/.local/share/display-atelier/presets/`
- Formato dos perfis: JSON com `format: display-atelier-preset`, versão 2 e extensão `.datelier`.

Exemplo simplificado de um perfil:

```json
{
  "format": "display-atelier-preset",
  "version": 2,
  "name": "Noite 1366",
  "monitor": {
    "output": "LVDS-1",
    "mode": "1366x768",
    "rotation": "normal",
    "reflection": "normal"
  },
  "color": {
    "brightness": 0.7,
    "red": 1.0,
    "green": 0.85,
    "blue": 0.55
  }
}
```

## Modo terminal de contingência

Se a GUI não puder ser iniciada, o aplicativo tenta avisar por `zenity`/`kdialog` e abrir `xfce4-terminal`, `kitty`, `st` ou `xterm`.

```bash
python3 monitor_filters/app.py --cli
```

## Limitações
- Compatível com X11; não controla saídas Wayland.
- As resoluções listadas são apenas as anunciadas pelo monitor/driver; o app não cria modos personalizados.
- `--brightness` é ajuste digital, não controla a iluminação física do painel.
- Gamma RGB não mede nem garante ausência física de luz azul.
- Alterar resolução/orientação pode reorganizar janelas.
