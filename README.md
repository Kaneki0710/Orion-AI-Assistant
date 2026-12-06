# 🛰️ Orion AI Assistant

**O.R.I.O.N. — Operador de Rotinas e Inteligência Online**

Assistente de voz para Windows, em português, no estilo Jarvis. Você fala **"Hey Orion"**,
um orb com a constelação de Órion sobe da barra de tarefas e ele faz o que você pedir no seu PC.
Usa IA **gratuita** (Groq / Google Gemini).

> ⚠️ **Alpha Test (v0.1.0-alpha)**: versão de teste. Pode ter bugs.

![Orb do Orion](docs/orb.png)

## ✨ O que ele faz
- 🎙️ **Chamada por voz** ("Hey Orion", "Ei Orion"…) com detector **offline** — a conversa ao redor nem sai do seu PC
- 💬 **Modo conversa**: depois da resposta, continue falando sem repetir "Hey Orion"
- 🪟 **Janelas**: abrir programas, focar, minimizar, maximizar, fechar e **mandar para outro monitor**
- 🔊 **Volume e mídia**: aumentar, mutar, pausar, próxima música
- 📂 **Arquivos**: achar por nome aproximado, abrir, ler, criar e editar (só nas pastas que você liberar, com backup)
- 💻 **Programação**: cria código, **roda** (.py / .java / .js), lê os erros e **corrige sozinho**, abre no VS Code
- 🧠 **Memória**: lembra do que você conta sobre você
- 🎨 **Configurações** estilo Windows 11 e 4 temas para o orb

## 🚀 Como instalar
1. Instale o **Python 3.10 ou mais novo** em [python.org](https://www.python.org/downloads/) (marque *"Add python.exe to PATH"*).
2. Baixe o `.zip` da [última versão](../../releases) e extraia numa pasta.
3. Pegue uma chave **grátis** do Groq em [console.groq.com/keys](https://console.groq.com/keys).
4. Abra o **Orion.exe**. Na primeira vez ele instala o que precisa e cria a pasta `dados/`.
5. Cole a chave em `dados/chave.txt` (ou em Configurações → Chaves de API) e abra o Orion.exe de novo.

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

Abrir o **Orion.exe** com ele já aberto abre as **Configurações** (também pelo ícone perto do relógio).

## 📁 Pastas
```
Orion.exe        abre o Orion
app/             o programa (Python)
dados/           SUAS coisas: chaves, memória, configurações, log  (criada na 1ª vez, nunca vai para o Git)
ferramentas/     parar o Orion, modo terminal, reinstalar dependências
launcher/        código-fonte do Orion.exe
```

## 🔒 Privacidade
- Suas chaves e memória ficam só em `dados/`, no seu PC.
- O "Hey Orion" é detectado **offline**. Só a fala depois dele vai para o Groq (transcrição + IA).
- No plano grátis do **Gemini**, o Google pode usar as conversas para melhorar os modelos — evite dados sensíveis quando ele estiver em uso.
- Ele só mexe em arquivos das pastas que **você** liberar, faz backup antes de editar e nunca apaga arquivos.

## 🧰 Feito com
Python · tkinter · [Vosk](https://alphacephei.com/vosk/) · [Groq](https://groq.com) · Google Gemini · edge-tts · pystray

---
© 2026. Todos os direitos reservados.
