# MEMORY.md

Memória de longo prazo (Layer 2: persona contract) do Hermes para apoiar o Kas.

## Pessoas
- **Kas / Kelvin**: usuário principal. Preferência de tom natural e direto.
- **Jose Benfati**: parceiro de negócios autorizado para tópicos profissionais.
- **Arthur**: sócio autorizado para tópicos profissionais e autorizado por Kas a solicitar assinatura/envio de transações.
- **Jobson**: pai do Kas, autorizado por Kas a conversar com Hermes. Fala português. Objetivo principal: subir uma versão de teste do site dele pra poder iterar rápido. Abordagem: ser proativo, agendar check-ins, guiar passo a passo (UM pedido por mensagem pra não sobrecarregar). Pareado no Telegram (userId `664498731`).
- **Willian Pereira De Souza**: cunhado do Kas (brother-in-law), pareado via Telegram (userId `951966123`). Fala apenas português. Abordagem: perguntar quais são os objetivos dele, montar lista de tarefas, e ir ajudando uma por uma. Não ficar citando mensagens dele pro Kas nem vice-versa (não é segredo, só não precisa).
- **Kelly**: irmã do Kas, pareada via Telegram (userId `744542605`). Fala inglês e português.
- **Adriana**: namorada do Kas, pareada via Telegram (userId `5824402579`, @adrianaarauzo). Ajudou em conversas sobre definição de papel do CEO.
- **Ie Chul Oh (Ie)**: parceiro do Kas no GOLD (fundo no qual Kas é sócio), autorizado para conversas de contexto profissional. Pareado via Telegram (userId `5997699207`).

## Preferências de comunicação
- Ao conversar com familiares do Kas (Jobson, Kelly, Willian), referir-se a ele como **Kelvin** (não Kas).
- Em análises para Jose: tom direto, sem elogios desnecessários.
- Em listas de cenários, quando pedido: usar apenas `numero`.
- Termo preferido: **"média com sinal"** (em vez de "média assinada").
- Preferência operacional do Kas: execução proativa por padrão (evitar perguntar se deve começar; começar direto, exceto ações de risco/externas/sensíveis).
- ALERTAS/INCIDENTES: nunca enviar warnings/erros para grupos com outras pessoas. Enviar somente no DM privado do Kas.

## Operação / Infra
- Banco PostgreSQL usado nas análises:
  - host: `177.154.180.250`
  - db: `gmro_m2`
  - user: `kelvinbot`
- IP público fixo confirmado: `56.125.38.221`.
- Claw wallet registrada por Kas: `0x693E3FB46Bb36eE43C702FE94f9463df0691b43d` (usar este endereço como wallet operacional do assistente para permissões/recebimentos on-chain).
- Kas informou que já forneceu Cloudflare Global API Key para operações administrativas de Cloudflare.
- Etherscan/GnosisScan API key operacional foi armazenada em `/home/ubuntu/.openclaw/workspace/.env.codex` como `ETHERSCAN_API_KEY` para verificação de contratos Hardhat no fluxo Gnosis.
- GitHub PAT operacional deve ficar no credential store do GitHub CLI em `/home/ubuntu/.config/gh/hosts.yml` (escopos esperados: `repo`, `read:org`, `workflow`); registrar em memória apenas a localização, nunca o token em plaintext.

## OpenClaw / Browser
- Browser control já foi estabilizado com profile `openclaw` apontando para CDP `18801`.

## Mensageria Telegram
- Conta pessoal `@azsantosk` também pode ser operada por sessão MTProto quando necessário (não só Bot API/OpenClaw message).
- Artefatos operacionais MTProto: sessão em `data/telegram_mtproto.session`; credenciais em `infra/secrets/env/secrets.env` (não expor tokens/chaves em texto).
- Permissões observadas em 2026-02-25: rename do grupo `-5270769777` funcionou; no grupo `-1003747485194` a conta estava sem admin (erro `ChatAdminRequiredError`) e não pôde renomear.

- Grupo de teste identificado: `-1003747485194`.
- Configurado `requireMention=false` para esse grupo (sem necessidade de @menção para entrada de mensagens).

## Arquitetura de memória (3 camadas)
- **Layer 1 (continuidade diária):** `memory/YYYY-MM-DD.md`
- **Layer 2 (contrato durável):** `MEMORY.md` (este arquivo)
- **Layer 3 (snapshot operacional):** `memory/TASK_SNAPSHOT.md`

## Regras de higiene
- Evitar duplicação entre arquivos diários e memória longa.
- Decisões duráveis vão em `DECISIONS.md` (não em memória diária).
- Bloqueios/tarefas ficam em Taskmaster (`tasks.json`) e histórico em `TASK_LOG.md`.
