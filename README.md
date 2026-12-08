# HWScope — monitor de hardware para Linux

Temperaturas e uso em tempo real, mais informações detalhadas no estilo do CPU-Z, GPU-Z,
CrystalDiskInfo e HD Tune — num único AppImage.

![Licença GPL-3.0](https://img.shields.io/badge/licença-GPL--3.0-blue)
![Plataforma Linux x86_64](https://img.shields.io/badge/Linux-x86__64-informational)
![Formato AppImage](https://img.shields.io/badge/formato-AppImage-success)

![Visão geral](docs/img/visao-geral.png)

A interface segue o KDE no visual do Plasma 6: barra lateral com ícones, o esquema de cores do
sistema (claro ou escuro), a cor de destaque, a fonte e os ícones, com animações discretas.

## Capturas de tela

| | |
|---|---|
| **CPU** — clocks, núcleos, potência e uso por thread | **Memória** — pentes, timings e uso |
| ![CPU](docs/img/cpu.png) | ![Memória](docs/img/memoria.png) |
| **SPD** — dados gravados nos pentes, JEDEC e XMP/EXPO | **Placa-mãe** — placa, BIOS e interface gráfica |
| ![SPD](docs/img/spd.png) | ![Placa-mãe](docs/img/placa-mae.png) |
| **GPU** — no estilo do GPU-Z | **GPU › Sensores** — com mínimo, máximo e média |
| ![GPU](docs/img/gpu.png) | ![Sensores da GPU](docs/img/gpu-sensores.png) |
| **Discos** — saúde (SMART) no estilo do CrystalDiskInfo | **Verificar superfície** — no estilo do HD Tune |
| ![Discos](docs/img/discos.png) | ![Verificação de superfície](docs/img/discos-superficie.png) |
| **Teste de velocidade** — SEQ e RND | **Estresse** — CPU e RAM com parada automática |
| ![Teste de velocidade](docs/img/discos-velocidade.png) | ![Estresse](docs/img/estresse.png) |
| **Dispositivos › Rede** | **Dispositivos › Ventoinhas** |
| ![Rede](docs/img/rede.png) | ![Ventoinhas](docs/img/ventoinhas.png) |
| **Sistema** — distro, kernel e swap | **Tema claro** — segue o esquema do KDE |
| ![Sistema](docs/img/sistema.png) | ![Tema claro](docs/img/visao-geral-claro.png) |

<p align="center"><img src="docs/img/sobre.png" alt="Sobre o HWScope" width="380"></p>

> As capturas usam o PC simulado dos testes (`tests/fakesys.py`), sem o aviso do Modo administrador.
> Para refazê-las: `python3 tools/readme_screenshots.py`.

## Baixar e usar

1. Baixe o `HWScope-x86_64.AppImage` na página de [Releases](../../releases).
2. Dê permissão de execução (botão direito → Propriedades → Permitir executar) ou:

       chmod +x HWScope-x86_64.AppImage
       ./HWScope-x86_64.AppImage

**Atualizações:** ao abrir, o HWScope consulta a página de releases do GitHub e avisa quando há
versão nova; um clique baixa e instala o AppImage novo (com conferência do SHA-256). A verificação
pode ser desligada no menu ☰ → “Procurar atualizações ao abrir”.

Requer x86_64 com glibc 2.28+ (Arch, Ubuntu 20.04+, Debian 10+, Fedora 29+, Mint 20+).
Se aparecer erro de FUSE, instale `fuse2` (Arch) / `libfuse2` (Ubuntu) ou rode com
`--appimage-extract-and-run`.

## O que ele mostra

- **Visão geral** — cartões de CPU, GPU, RAM e discos com gráfico dos últimos 2 min e todos os sensores (atual/mín/máx/limite).
- **CPU** — nome, codinome, soquete, tecnologia (nm), TDP, tensão do núcleo, família/modelo/stepping (e estendidos), revisão, instruções, multiplicador, cache, núcleos P/E, potência (RAPL), clocks e uso por thread.
- **Caches** — cada nível com tamanho, instâncias, associatividade, linha, conjuntos e compartilhamento.
- **Placa-mãe** — fabricante, modelo, chipset, ponte norte/sul, Super I/O, BIOS/UEFI e interface gráfica (PCIe).
- **Memória / SPD** — tipo, canais, frequência, timings e, por pente, fabricante, part number, série, data e tabela JEDEC/XMP/EXPO (DDR3, DDR4 e DDR5).
- **GPU** — codinome, processo, die, transistores, ROPs/TMUs, shaders, fillrates, TFLOPS, memória, Resizable BAR, OpenCL/CUDA/Vulkan/VA-API, e sensores com mín/máx/média.
- **Discos** — saúde Bom/Cuidado/Ruim com SMART completo e alerta de piora, verificação de superfície (somente leitura) e teste de velocidade SEQ/RND.
- **Dispositivos** — rede e Wi-Fi, bateria, ventoinhas (com nomes editáveis), USB e áudio.
- **Estresse** — carga de CPU/RAM com temperatura, clock, potência, detecção de queda de clock e parada automática.
- **Sistema** — distribuição, kernel, ambiente gráfico e swap (zram, zswap, swappiness).
- **Visual** — interface no estilo do Plasma 6 (Breeze): barra lateral com ícones, segue o esquema de cores claro ou escuro, a cor de destaque, a fonte e os ícones do sistema; animações discretas (desligue com `HWSCOPE_NO_ANIM=1`).

## Modo administrador

Um único botão no topo pede a senha uma vez e libera, até fechar o app: drivers de sensores
(disco SATA, RAM e placa-mãe — gravados em `/etc/modules-load.d/hwscope-sensors.conf`), SPD,
dmidecode, SMART completo, potência RAPL e verificação de superfície.
Um pequeno processo auxiliar roda como root, aceita só uma lista fixa de operações e fecha junto com o app.

## Quando o SPD ou os sensores da placa não aparecem

O HWScope identifica o erro e o informa na própria aba onde ele acontece (SPD ou Dispositivos ›
Ventoinhas), com a linha do log do kernel que o comprova. Ele só informa: não altera o kernel nem
o sistema. Erros reconhecidos:

- o firmware da placa reservou o barramento SMBus (onde ficam os chips SPD) ou o chip de sensores
  da placa-mãe — comum em placas Gigabyte, ASUS e MSI, em qualquer distro;
- o controlador SMBus está sem driver, ou o kernel não o reconhece;
- nenhum controlador SMBus visível (escondido pelo fabricante, comum em notebooks);
- nenhum pente respondeu no barramento;
- DDR5 sem o driver `spd5118` (Linux 6.11+);
- memória soldada (LPDDR), que não tem SPD.

Quando o kernel não entrega os EEPROMs, o SPD é lido direto pelo `/dev/i2c` (mesmo método do
`decode-dimms`, só leitura).

## Dependências

O botão **Diagnóstico** verifica tudo e mostra o comando de instalação para a sua distro.

    # Arch
    sudo pacman -S --needed polkit kmod udisks2 smartmontools dmidecode mesa-utils vulkan-tools clinfo libva-utils iw libpulse lm_sensors
    # Ubuntu / Mint / Debian
    sudo apt install pkexec kmod udisks2 smartmontools dmidecode mesa-utils vulkan-tools clinfo vainfo iw pulseaudio-utils lm-sensors

## Estrutura do projeto

    main.py            ponto de entrada
    core/              coleta de dados, sem dependência de Qt
      hwinfo.py          CPU, sensores, GPU, discos, placa-mãe, swap, dependências
      spd.py             decodificação de SPD (DDR3/DDR4/DDR5, XMP/EXPO)
      spdraw.py          leitura direta do SPD pelo /dev/i2c (sem os drivers ee1004/at24)
      diagnose.py        identifica por que o SPD/sensores da placa não foram lidos
      health.py          saúde dos discos (SMART, UDisks2, histórico)
      devices.py         rede, bateria, ventoinhas, USB, áudio
      rootbroker.py      processo do Modo administrador
      cpudb.py gpudb.py  bases de codinomes de CPU e de chips de GPU
      surface.py diskbench.py stress.py   verificação de superfície, teste de velocidade, estresse
      updater.py         atualização automática pelas releases do GitHub
    ui/                interface (PySide6), uma aba por arquivo; tema Breeze em ui/theme.py,
                       animações em ui/motion.py e barra lateral em ui/nav.py
    data/              pci.ids, usb.ids, fabricantes JEDEC e ícones Breeze de reserva (data/icons)
    tests/             testes com um PC simulado (tests/fakesys.py)
    tools/             gerar capturas de tela, ícone e enxugar o PySide6
    packaging/         AppRun e atalho .desktop do AppImage

## Desenvolvimento

    pip install PySide6-Essentials psutil pytest
    python3 main.py                  # roda direto do código
    python3 -m pytest tests          # testes (usam um PC simulado, não precisam de hardware)
    python3 tools/readme_screenshots.py     # capturas da galeria do README (docs/img)
    python3 tools/screenshots.py /tmp/shots # capturas de todas as abas, para conferência

Para gerar o AppImage localmente: `./build.sh` (requer `squashfs-tools`).

## Licença

GPL-3.0 — veja [LICENSE](LICENSE). Os ícones de reserva em `data/icons` são do tema Breeze do KDE
(LGPL-3.0). Inclui `pci.ids`/`usb.ids` (projeto linux-usb/pciids) e a tabela de fabricantes
JEDEC do `decode-dimms` (i2c-tools).

---

Desenvolvido por **Samuel Gomes**.
