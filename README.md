# 🛰️ Orion AI Assistant

**O.R.I.O.N. — Operador de Rotinas e Inteligência Online**

Assistente de voz para Windows, em português, no estilo Jarvis. Você fala **"Hey Orion"**,
um orb com a constelação de Órion sobe da barra de tarefas e ele faz o que você pedir no seu PC.
Usa IA **gratuita** (Groq / Google Gemini).

> ⚠️ **Alpha Test (v0.2.1-alpha)**: versão de teste. Pode ter bugs.

![Orb do Orion](docs/orb.png)

![Visual Galáxia](docs/galaxia.png)

## ✨ O que ele faz
- 🎙️ **Chamada por voz** ("Hey Orion", "Ei Orion"…) com detector **offline** — a conversa ao redor nem sai do seu PC
- 💬 **Modo conversa**: depois da resposta, continue falando sem repetir "Hey Orion"
- 🪟 **Janelas**: abrir programas, focar, minimizar, maximizar, fechar e **mandar para outro monitor**
- 🔊 **Volume e mídia**: aumentar, mutar, pausar, próxima música
- 📂 **Arquivos**: achar por nome aproximado, abrir, ler, criar e editar (só nas pastas que você liberar, com backup)
- 💻 **Programação**: cria código, **roda** (.py / .java / .js), lê os erros e **corrige sozinho**, abre no VS Code
- 🧠 **Memória**: lembra do que você conta sobre você
- ⏰ **Lembretes e timers**: "me lembra daqui 20 minutos de tirar a pizza"
- 📚 **Rotinas**: "modo estudo" abre e arruma os programas nos monitores (editável em `config.py`)
- 👀 **Ler a tela**: "que erro é esse na minha tela?" (só tira print quando você pede)
- 📋 **Texto copiado**: traduz, resume ou corrige o que você copiou e já deixa pronto para colar
- 🌦️ **Clima e notícias**: previsão da sua cidade (Open-Meteo) e manchetes do g1
- ✍️ **Ditado**: "escreve o que eu falar" digita onde o cursor estiver até você dizer "pronto"
- 📊 **Status do PC**: processador, memória, placa de vídeo, disco e o que está pesando
- ⚙️ **Configurações do PC**: tema claro/escuro, papel de parede, resolução e plano de energia (esses dois pedem confirmação)
- ⏻ **Desligar / reiniciar / suspender** o PC, sempre com confirmação e 30 s para cancelar
- ⌨️ **Tecla de atalho** (Ctrl+Alt+O) para chamar sem falar
- 🌙 **Ajustes rápidos**: luz noturna, Assistente de foco, brilho, Bluetooth, modo de jogo, mouse, extensões/arquivos ocultos, tempo de tela e bloquear o PC — feitos na hora
- 🎨 **Configurações** estilo Windows 11, 4 temas, orb grande flutuando na Área de Trabalho e o visual **Galáxia** (teste)

## 🚀 Como instalar
1. Baixe o **`Instalar-Orion-AI-Assistant-v….exe`** da [última versão](../../releases) e abra.
   Ele confere o Python (e oferece instalar se faltar), cria os atalhos e aparece em *Aplicativos* para desinstalar.
2. Pegue uma chave **grátis** do Groq em [console.groq.com/keys](https://console.groq.com/keys).
3. Abra o **Orion** (Menu Iniciar). Na primeira vez ele instala o que precisa e cria a pasta `dados/`.
4. Cole a chave em Configurações → Chaves de API (ou em `dados/chave.txt`).

Para atualizar, é só rodar o instalador da versão nova: **suas chaves, memória e configurações ficam como estão**.

> Se o Windows mostrar *"O Windows protegeu o computador"*: **Mais informações → Executar assim mesmo**
> (o .exe não tem assinatura digital paga).

Opcional: uma chave do **Google Gemini** ([aistudio.google.com/apikey](https://aistudio.google.com/apikey))
em `dados/chave_gemini.txt` serve de reserva quando o Groq bate o limite grátis.

## 🗣️ Comandos
| Fale | O que acontece |
|---|---|
| **"Hey Orion, abre o Discord"** | abre (ou traz para frente) |
| **"Hey Orion"** | bip → fale o pedido |
| **"Dispensado"** / "pode minimizar" / clique no orb | esconde o orb |
| **"Hey Orion, desliga"** | fecha o Orion |
| "manda o Chrome pro monitor principal" | troca a janela de monitor |
| "cria um programa em Python que… e roda" | escreve, executa e corrige |
| "procura o relatório de vendas" | acha o arquivo mesmo com nome aproximado |
| "lembra que…" | guarda na memória |
| "me lembra às 18h de ligar pro João" | lembrete (o orb aparece e fala na hora) |
| "modo estudo" | VS Code no monitor principal + Udemy no Edge no segundo |
| "que erro é esse na tela?" | olha a tela e explica |
| "traduz o que eu copiei para inglês" | traduz e copia o resultado |
| "vai chover hoje?" / "notícias de tecnologia" | clima / manchetes |
| "escreve o que eu falar" … "pronto" | ditado |
| "como tá meu PC?" | uso de processador, memória, placa de vídeo e disco |
| "liga a luz noturna" / "ativa o assistente de foco só alarmes" | muda na hora |
| "coloca o brilho em 40" / "desliga o Bluetooth" / "bloqueia o PC" | ajustes rápidos |
| "muda a resolução para 1600x900" | pede confirmação e volta sozinho em 15 s se você não disser "mantém" |

Abrir o **Orion.exe** com ele já aberto abre as **Configurações** (também pelo ícone perto do relógio).

## 📁 Pastas
```
Orion.exe        abre o Orion
app/             o programa (Python)
dados/           SUAS coisas: chaves, memória, configurações, log  (criada na 1ª vez, nunca vai para o Git)
ferramentas/     parar o Orion, modo terminal, reinstalar dependências
launcher/        código-fonte do Orion.exe
instalador/      código-fonte do instalador
```

## 🔒 Privacidade
- Suas chaves e memória ficam só em `dados/`, no seu PC.
- O "Hey Orion" é detectado **offline**. Só a fala depois dele vai para o Groq (transcrição + IA).
- No plano grátis do **Gemini**, o Google pode usar as conversas para melhorar os modelos — evite dados sensíveis quando ele estiver em uso.
- "Ler a tela" só tira print quando você pede, e manda a imagem para o modelo de visão do Groq.
- Ele só mexe em arquivos das pastas que **você** liberar, faz backup antes de editar e nunca apaga arquivos.

## 🧰 Feito com
Python · tkinter · [Vosk](https://alphacephei.com/vosk/) · [Groq](https://groq.com) · Google Gemini · edge-tts · pystray

---
© 2026. Todos os direitos reservados.
