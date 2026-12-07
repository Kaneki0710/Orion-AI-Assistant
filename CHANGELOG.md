# Changelog

## v0.2.1-alpha (07/12/2026)
**Novidades**
- **Luz noturna** liga e desliga na hora ("liga a luz noturna")
- **Assistente de foco**: só alarmes, só prioridade ou desligado, sem precisar mexer na página
- **Ajustes rápidos**: brilho do monitor, Bluetooth, modo de jogo, velocidade do mouse, mostrar extensões e arquivos ocultos,
  tempo para desligar a tela / suspender e bloquear o PC
- Transparência do Windows liga/desliga

**Correções**
- Respostas curtas como "pode" e "sim" não são mais descartadas quando ele está esperando uma confirmação
- Confirmações (resolução, energia, desligar) resolvidas na hora, sem passar pela IA
- Resolução nova: os 15 segundos para dizer "mantém" só começam depois que ele termina de falar
- Orb e Galáxia se recentralizam sozinhos quando a resolução ou a barra de tarefas mudam
- "Desliga o assistente de foco" não fecha mais o Orion

## v0.2.0-alpha (07/12/2026)
**Novidades**
- **Instalador** (`Instalar-Orion-AI-Assistant-v0.2.0-alpha.exe`): confere o Python, cria atalhos, desinstalador e atualização sem perder `dados/`
- **Visual Galáxia (teste)**: sem bolinha, uma galáxia que gira e pulsa com a sua voz e com a dele (Configurações → Aparência)
- **Orb grande flutuando no centro** quando chamado na Área de Trabalho (configurável)
- **Lembretes e timers**, com aviso na hora (e os atrasados quando o Orion abrir)
- **Rotinas**: "modo estudo" abre o VS Code no monitor principal e a Udemy no Edge no segundo
- **Ler a tela** com IA de visão, **texto copiado** (traduzir/resumir/corrigir), **clima** e **notícias**
- **Ditado**: "escreve o que eu falar" até "pronto"
- **Status do PC** e "o que está deixando o PC lento"
- **Configurações do PC**: tema do Windows, papel de parede, páginas de configuração; resolução e plano de energia com confirmação
- **Desligar / reiniciar / suspender** com confirmação e 30 s para cancelar
- **Tecla de atalho** (Ctrl+Alt+O) para chamar ou esconder o Orion

**Melhorias**
- Mandar janelas para outro monitor ficou mais confiável: confere se a janela chegou e tenta outros jeitos se não chegou
- Comandos de monitor ("manda o Discord pro outro monitor") resolvidos na hora, sem gastar IA
- Reconhece melhor nomes falados de programas ("o VS Code", "vscode", "o Edge")

## v0.1.0-alpha — Alpha Test (06/12/2026)
Primeira versão pública de teste.

- Assistente de voz em português com chamada **"Hey Orion"**
- **Detector local (offline)** da chamada com Vosk: só o que vem depois do "Hey Orion" vai para a internet
- IA grátis com rodízio automático de modelos (Groq + Google Gemini opcional)
- **Orb animado** (constelação de Órion) acima da barra de tarefas, 4 temas, legenda
- **Configurações** estilo Windows 11 (voz, escuta, aparência, pastas liberadas, chaves de API)
- Controle do PC: abrir programas, janelas (focar, minimizar, maximizar, fechar, **trocar de monitor**),
  volume, mídia, atalhos, digitar texto
- Arquivos: busca por nome aproximado, abrir, ler, criar e editar (só em pastas liberadas, com backup)
- **Programação**: cria, roda (.py/.java/.js) e corrige código; abre no VS Code; terminal para programas com input
- Memória do que você conta sobre você
- Lançador **Orion.exe** e instalação automática das dependências na primeira vez
