# Histórico de versões

## 1.1.0
- **Visual renovado no estilo do Plasma 6**, mantendo o tema do KDE (cores, cor de destaque, fonte e
  ícones do sistema): cantos arredondados, cartões com mais respiro, campos sem moldura, abas internas
  em "pílula", tabelas mais limpas e barras de rolagem finas.
- **Gráficos mais suaves**: curvas em vez de linhas quebradas, deslizam a cada leitura nova e marcam
  o valor atual com um ponto.
- **Animações discretas**: o realce da barra lateral desliza até a página escolhida, as páginas
  surgem suavemente, os números da Visão geral contam até o valor novo e as barras de uso deslizam.
  `HWSCOPE_NO_ANIM=1` desliga todas.
- **Busca na barra lateral** (Ctrl+F), como nas Configurações do Sistema: acha páginas pelo nome ou
  pelo assunto, com ou sem acento ("temperatura", "smart", "wi-fi"…).
- **Filtro de sensores** na Visão geral e contagem de sensores.
- **Menu do aplicativo** (☰) com Diagnóstico, Exportar, Atalhos e Sobre; o botão Diagnóstico só
  aparece no cabeçalho quando há pendências.
- **Atalhos de teclado**: Ctrl+1…9 para as páginas, Ctrl+PgUp/PgDown, F5, Ctrl+D, Ctrl+E, F1, Ctrl+Q.
- O app lembra a última página, o tamanho da janela e o intervalo de atualização.
- Código: Visão geral e Diagnóstico em módulos próprios, animações centralizadas em `ui/motion.py`
  e barra lateral em `ui/nav.py`; testes novos para busca, navegação e preferências.
- Correção: os testes não dependem mais do `pci.ids` da distro (fazia a geração do AppImage falhar).

## 1.0.1
- **Erros do SPD e dos sensores da placa-mãe identificados na própria aba.** Quando os pentes ou as
  ventoinhas/temperaturas da placa não são lidos, a aba SPD ou Dispositivos › Ventoinhas informa qual
  é o erro — firmware reservando o SMBus ou o chip de sensores (conflito ACPI), controlador sem driver
  ou não reconhecido, controlador escondido, nenhum pente respondendo, DDR5 sem o driver `spd5118`,
  memória soldada — com a linha do log do kernel que o comprova. Só informa; não altera o sistema.
- Registro da leitura do SPD mais claro: mostra o controlador SMBus e se algum driver o assumiu.
- Sensores: a estrutura dos chips é guardada e só os valores são lidos a cada ciclo (≈4× mais rápido).

## 0.9.3
- **Nova interface no estilo do KDE (Breeze)**: barra lateral com ícones, cabeçalho de página com as
  ações, mensagens embutidas e diálogos no padrão KDE. Segue o esquema de cores claro/escuro, a cor
  de destaque, a fonte e o tema de ícones do sistema.
- **SPD em muito mais placas**: leitura direta pelo `/dev/i2c` quando o kernel não expõe os EEPROMs
  (DDR4 com troca de página, DDR3); controladores Intel, AMD (todas as portas), NVIDIA nForce,
  VIA, SiS e ALi.
- **Otimizações**: abertura ~2× mais rápida (código pré-compilado), AppImage 7 MB menor,
  menos uso de CPU (cache dos dados fixos da GPU, `nvidia-smi` e dispositivos com menos chamadas).

## 0.9.2
- Código dividido em `core/` e `ui/`, testes automáticos e GitHub Actions (testes e release automática).
