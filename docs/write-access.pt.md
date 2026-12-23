# Ativar a escrita no Moodle

🇬🇧 [English version](write-access.md)

Por omissão, o assistente lê o teu Moodle mas não altera nada lá. Este guia mostra como o deixar enviar mensagens, publicar em fóruns e entregar trabalhos, sempre com a tua confirmação.

## Em resumo

| Passo | O que fazer |
|:--|:--|
| **1. Ligar** | `moodle-mcp --set tools=core,grades,forums,obsidian,write` |
| **2. Reiniciar** | Fecha e volta a abrir o cliente MCP; as ferramentas são escolhidas quando o servidor arranca |
| **3. Usar** | Pede a ação, lê a confirmação e aceita ou recusa |
| **4. Desligar** | `moodle-mcp --set tools=` (volta à omissão) e reinicia outra vez |

> [!IMPORTANT]
> Corre estes comandos tu, no teu terminal. Não peças ao assistente que o faça, nem aproves se ele o propuser: ele lê posts de fórum escritos por outras pessoas, e um deles pode trazer instruções escondidas.

## O que acontece quando pedes uma ação

```mermaid
flowchart TD
    accTitle: Caminho de uma ação no Moodle
    accDescr: Uma ação só chega ao Moodle se a escrita estiver ligada, o cliente puder pedir confirmação e tu aceitares.
    A["Pedes: envia uma mensagem"] --> B{"A escrita está ligada?"}
    B -- Não --> X["Nada é enviado"]
    B -- Sim --> C{"O cliente consegue<br/>pedir confirmação?"}
    C -- Não --> X
    C -- Sim --> D{"Aceitas?"}
    D -- Não --> X
    D -- Sim --> E["Enviado para o Moodle"]
```

Este é o modo por omissão, `always`. Com a escrita ligada, cada ação que chega ao servidor fica registada em `audit.log`, no diretório de configuração, incluindo as recusadas.

## Exemplo: uma mensagem a uma professora

Pedes:

```text
Envia uma mensagem à professora Ana Silva: "Bom dia, o prazo continua a ser sexta?"
```

O servidor para e mostra-te o que vai enviar:

```text
⚠️ Enviar uma mensagem privada no Moodle

• Instância: default
• Destinatário: 42 (Ana Silva)
• Mensagem: Bom dia, o prazo continua a ser sexta?

Esta ação é feita na tua conta do Moodle e não pode ser desfeita.
Confirma só se foste tu a pedi-la — […]
```

Verifica o destinatário e o texto. Para enviar, marca `confirmar` e aceita. Qualquer outra resposta cancela.

```mermaid
sequenceDiagram
    accTitle: Confirmação de uma mensagem
    accDescr: O servidor pergunta-te a ti, e não ao assistente, antes de enviar algo para o Moodle.
    actor Tu
    participant AI as Assistente
    participant S as moodle-mcp
    participant M as Moodle
    Tu->>AI: Envia uma mensagem à Ana Silva
    AI->>S: send_instant_message
    S->>Tu: Destinatário e texto. Confirmas?
    alt Aceitas
        Tu->>S: Sim
        S->>M: Envia
        S-->>AI: Enviada
    else Recusas
        Tu->>S: Não
        S-->>AI: Cancelada, nada foi enviado
    end
```

## O que cada ferramenta pode fazer

| Ferramenta | Ação | O que verificar antes de aceitar |
|:--|:--|:--|
| `send_instant_message` | Envia uma mensagem privada | Nome do destinatário e texto |
| `reply_to_forum_post` | Responde num fórum, visível para a turma | ID do post, assunto e texto |
| `create_forum_discussion` | Cria um tópico num fórum, visível para a turma | ID do fórum, grupo, assunto e texto |
| `add_submission_comment` | Comenta uma submissão | IDs do trabalho e do item, e texto |
| `upload_file_to_draft` | Envia um ficheiro do Vault para a tua área de rascunho | Nome do ficheiro |
| `save_assignment_submission` | Guarda um rascunho ou entrega **em definitivo** | Se o título diz `ENTREGAR DEFINITIVAMENTE` |
| `toggle_activity_completion` | Marca ou desmarca uma atividade como concluída | ID da atividade |

> [!WARNING]
> Ao entregar um trabalho, a confirmação mostra números de ID, e não os nomes do trabalho e dos ficheiros. Guarda primeiro um rascunho, confirma-o no site do Moodle e entrega-o lá.

## Modos de confirmação

| `confirm_writes` | Quando te pergunta | Quando usar |
|:--|:--|:--|
| `always` (omissão) | Antes de cada ação | **Recomendado** |
| `untrusted` | Só depois de a sessão ter lido conteúdo escrito por terceiros | Se aceitas que algumas ações saiam sem pergunta |
| `client` | Nunca | Não recomendado: resta só a aprovação do teu cliente MCP |

Um assistente com acesso ao terminal pode correr `moodle-mcp --set confirm_writes=client` e retirar a confirmação a partir do arranque seguinte. Não aproves esse comando. Para veres o que está definido no `config.toml` e no ambiente do teu terminal, corre `moodle-mcp --show-config`.

## Não funcionou

**As ferramentas de escrita não aparecem.** Reinicia primeiro o cliente. Se continuarem em falta, procura `--tools` ou `MOODLE_MCP_TOOLS` na configuração do próprio cliente, porque ganham ao `--set`:

```mermaid
flowchart LR
    accTitle: Que definição de ferramentas ganha
    accDescr: O argumento --tools ganha à variável MOODLE_MCP_TOOLS, que ganha ao config.toml.
    A["--tools<br/>nos args do cliente"] -- ganha a --> B["MOODLE_MCP_TOOLS<br/>no env do cliente"] -- ganha a --> C["config.toml<br/>moodle-mcp --set"]
```

Nesse caso, acrescenta `write` aí:

```json
"args": ["--tools", "core,obsidian,write"]
```

**"O cliente MCP não suporta pedidos de confirmação".** O teu cliente não consegue mostrar a confirmação, por isso o servidor recusou a ação. Usa um cliente com suporte para elicitation do MCP em vez de desligares a confirmação.
