# Como lançar uma versão nova com instalador

1. Mude o número em `app/orion_caminhos.py`:  `VERSAO = "0.1.2-alpha"`
2. (uma vez só) instale o compilador:  `pip install ziglang`
3. Nesta pasta, rode:  `python build_instalador.py`
4. Sai na pasta principal: **`Instalar-Orion-AI-Assistant-v<versão>.exe`**
5. No GitHub: *Releases → Draft a new release*, crie a tag `v<versão>`, marque *Pre-release*
   e anexe o instalador (e, se quiser, também o .zip).

O instalador:
- instala em `%LOCALAPPDATA%\Programs\Orion AI Assistant` (ou na pasta escolhida);
- **atualiza sem mexer na pasta `dados/`** (chaves, memória, configurações, modelo de voz);
- verifica o Python e oferece instalar (via winget) se faltar;
- cria atalhos (Menu Iniciar, Área de Trabalho opcional, abrir com o Windows opcional);
- aparece em *Configurações → Aplicativos*, com desinstalador (que pergunta se apaga os dados).
