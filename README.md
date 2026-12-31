# TikTok LIVE Monitor

Monitora chat, presentes e estatísticas de lives públicas do TikTok e grava tudo em arquivos separados por dia.

## Usar o executável (Windows 10 ou 11, 64 bits)

1. Abra `TikTokLiveMonitor.exe`. Não precisa instalar nada.
2. Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e **Executar assim mesmo**. O aviso aparece porque o programa não tem assinatura digital.
3. Digite o usuário da live (com ou sem `@`, ou o link) e clique em **Conectar**.

Ao conectar, o programa pergunta o que guardar daquela live: chat, presentes, batalhas e se os presentes entram nas metas. Para só acompanhar a live de outra pessoa, desmarque tudo. Marcando "Não perguntar de novo", a escolha vale nas próximas vezes; para voltar a ver a pergunta, use Configurações > Perguntar o que gravar ao conectar.

Clique com o botão direito no chat, nos presentes ou no log e escolha **Limpar** para esvaziar o painel. O que já foi gravado nos arquivos e os contadores continuam iguais.

Os dados ficam em `%LOCALAPPDATA%\TikTokLiveMonitor`: `historico_live`, `config.json`, `blacklist.json`, `metas.json` e `logs`. O botão **Abrir pasta dos históricos** leva direto para lá.

Cada dia tem sua pasta em `historico_live`:

- `chat.txt` e `presentes.txt`: para ler, no mesmo formato da tela.
- `chat.jsonl` e `presentes.jsonl`: os dados completos, para usar em outros programas.

```
[24/10/2026 20:15:22] Camila (@camila123): Oi, pessoal!
[24/10/2026 20:15:28] Pedro (@pedro123): enviou Perfume × 2 — 40 moedas
```

## Interações (sons por presente)

O ícone de nota musical abre a lista de presentes. Escolha um presente e clique em **Enviar áudio…** para usar um som seu (MP3, WAV, OGG, FLAC ou OPUS, até 20 MB); o arquivo é copiado para a pasta do programa, então pode apagar o original. **Da biblioteca** lista os áudios da pasta `interacoes\biblioteca` (botão **Pasta da biblioteca**): coloque ali os sons padrão.

- **Figurinhas da live** também podem ter som. Cada uma entra na lista, com a imagem, quando alguém a envia na sua live pela primeira vez; **Qualquer figurinha** é o som das que não têm um próprio. **Figurinhas: um som a cada** limita as rajadas da mesma pessoa (0 = sem limite).
- O som toca assim que o presente é enviado; numa sequência, uma vez, no começo.
- Por padrão os sons esperam um ao outro numa fila de até 10; marque **Tocar ao mesmo tempo** para sobrepor.
- Só os presentes da sua live tocam, não os do adversário. Ao conectar, a opção "Tocar os sons das interações" permite desligar os sons numa live de outra pessoa.
- A lista de presentes vem do catálogo do TikTok ao conectar, com os nomes em português do Brasil, e cresce com cada presente que chega. Alguns presentes o próprio TikTok não traduz.
- Os áudios enviados ficam em `biblioteca\Meus áudios`.
- **Sons padrão:** os áudios da pasta [`biblioteca`](biblioteca) deste repositório são baixados para `biblioteca\Padrão` ao abrir o programa, a cada 3 horas e pelo botão **Buscar sons padrão**. Para adicionar, envie os arquivos para essa pasta no GitHub (veja o LEIA-ME de lá); não precisa publicar versão nova. Só coloque áudios que você pode distribuir: o repositório é público.

## Curtidas

O cartão **Curtidas na live** mostra o total da live, como o TikTok informa (inclui curtidas de antes de você conectar). A divisão Curtidas da aba **Rankings** (ícone de pódio) mostra quem mais curtiu; o ranking zera sempre que você clica em **Conectar**; se a conexão cair e voltar sozinha, o ranking continua. Em lives movimentadas o TikTok não informa todas as curtidas de cada pessoa, então o ranking mostra bem quem curte mais, mas a soma fica abaixo do total.

## Imagens dos presentes

Cada linha do histórico de presentes mostra o ícone do presente. O endereço da imagem vem no próprio aviso de presente do TikTok; a imagem é baixada na primeira vez e guardada em `cache\presentes`, na pasta de dados. Se uma imagem não carregar, a linha aparece normalmente, só sem o ícone. As imagens são do TikTok e não fazem parte deste repositório.

## Buscar no chat

Digite no campo **Buscar nome ou mensagem** (ou tecle Ctrl+F). O chat mostra só o que combina, inclusive mensagens novas, e volta ao normal quando você apaga o texto. Acentos e maiúsculas não importam. A busca alcança as últimas 30.000 mensagens desde que o programa foi aberto.

## Modo batalha

Quando uma batalha começa, o programa avisa no log, entra no modo batalha e conecta também à live do adversário (desligue "Abrir sozinho" na barra da batalha se preferir fazer isso manualmente; o ícone de espadas no topo liga e desliga o modo).

- À esquerda ficam seu chat e seus presentes; à direita, os do adversário.
- A barra mostra o placar ao vivo e, no fim, vitória, derrota ou empate.
- No seu chat, o nome aparece em **vermelho** quando a pessoa também apareceu na live do adversário. No chat do adversário, aparece em **verde** quem também esteve na sua live.
- Um minuto depois do fim da batalha, o programa sai da live do adversário, a não ser que outra batalha comece antes.
- O botão **Batalhas** mostra o histórico, com adversário, placar e resultado.
- Os números do adversário não entram nos seus contadores nem nas metas.
- Arquivos: `batalhas.txt` e `batalhas.jsonl` na pasta do dia; o chat e os presentes do adversário ficam em `adversarios/<usuario>` dentro da pasta do dia.

**Dobro e triplo (em teste):** quando o TikTok lança a missão que libera o bônus, o chat da batalha avisa cada etapa e uma faixa mostra a contagem regressiva. O bônus de primeiro presente, que vale de 20 a 50 segundos depois do começo, também tem contagem. O que o TikTok mandou fica em `bonus_batalha.txt`, na pasta do dia, para conferência.

Cada live monitorada é uma conexão a mais no servidor de assinatura, então o limite de conexões é atingido mais rápido no modo batalha.

## Metas de moedas

O ícone de troféu abre as metas. Cadastre faixas (por exemplo, 300 moedas = nome no mural) e o placar soma as moedas de cada pessoa na sua live.

- **Faixa que se repete** ("Repetir a cada 300 moedas" marcado): vale de novo a cada 300 moedas. Quem soma 900 ganha o nome no mural 3 vezes.
- **Faixa única**: vale uma vez só, por exemplo uma recompensa especial aos 1.000.

Quando alguém atinge uma faixa, aparece um aviso nos presentes e no log ("3ª vez", quando repete), e o troféu mostra quantas recompensas faltam entregar. Selecione a pessoa e use **Entregar 1** (uma de cada vez) ou **Entregar tudo**.

A contagem continua entre sessões e reaberturas do programa até você clicar em **Zerar placar**. Com **Zerar todo dia às** ligado, ela recomeça a cada 24 horas no horário escolhido (se o programa estiver fechado, ao abrir). Nos dois casos, o placar antigo fica guardado em `metas_anteriores` e pode ser escolhido na lista ao lado de "Placar". Presentes sem preço informado não entram. Tudo fica em `metas.json`.

## Blacklist

Clique no nome de uma pessoa, no chat ou nos presentes, e escolha **Adicionar à blacklist**. O ícone no topo abre a lista, com nome, @, mensagem, live e situação: **Pendente**, **Banido** ou **Resolvido**.

A lista é só um controle seu: o programa não bane ninguém no TikTok. Ela fica em `blacklist.json`, na pasta de dados.

## Se a conexão falhar

Veja o **Log do Sistema** na parte de baixo da janela. A entrada na live passa pelo servidor da Euler Stream, usado pela biblioteca TikTokLive, que limita o número de conexões. Se aparecer aviso de limite, crie uma chave gratuita em eulerstream.com e cole em Configurações (engrenagem) > Chave da Euler Stream, opção que aparece depois desse aviso. Os detalhes técnicos ficam em `logs\monitor.log`.

## Atualizações

O programa procura versões novas em github.com/PunisherNeo/TikTokLiveMonitor ao abrir e a cada 3 horas. Quando encontra, mostra uma faixa no topo com **Novidades** e **Atualizar agora**: ele baixa o `.exe`, confere o SHA-256, troca o arquivo e reabre. Se houver uma live conectada, ele volta sozinho para ela e continua de onde parou. Histórico e configurações não são tocados. Para procurar na hora: Configurações > Verificar atualizações agora.

### Publicar uma versão nova

1. Mude o número em `version.py` (ex.: `1.6.1`) e escreva as novidades no topo do `CHANGELOG.md`, num título `## 1.6.1`.
2. Envie para a branch `main` do GitHub.
3. O GitHub testa, gera o `.exe` e publica a versão `v1.6.1` sozinho (aba **Actions**, uns 10 minutos). Depois disso, os programas instalados oferecem a atualização.

Se algo falhar, a aba **Actions** mostra em que passo. Corrija e envie de novo; também dá para rodar o processo à mão em Actions > Publicar versão > Run workflow.

## Rodar pelo código-fonte

Com Python 3.10 ou mais novo (testado com 3.12):

```
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Nesse modo os dados ficam na própria pasta do projeto.

## Testes e geração do .exe

Execute `gerar_exe.bat`. Ele instala as dependências, roda os testes e cria `dist\TikTokLiveMonitor.exe`.
Os testes usam um servidor local que imita o TikTok; não precisam de internet.

## Como os presentes são contados

- Presentes em sequência entram uma única vez, com a quantidade final.
- Se a confirmação final não chegar em 60 segundos, ou a sessão terminar antes, vale a última quantidade recebida.
- Presentes sem preço informado aparecem no histórico, com `null` no arquivo, e ficam fora da soma de diamantes.

## Estrutura

- `main.py`: entrada
- `ui/`: janela, temas e componentes
- `services/`: conexão, processamento de eventos, gravação e configurações
- `models/`: mensagens, presentes e contadores
- `tests/`: testes automáticos

## Licenças

A TikTokLive é uma biblioteca não oficial, sob licença AGPL-3.0 modificada. Para distribuir o programa a outras pessoas, confira as condições dela, que em geral exigem disponibilizar o código-fonte.

## Rankings

O botão de pódio no topo abre a aba **Rankings**, com três divisões:
- **Presentes:** moedas que cada pessoa enviou para você;
- **Comentários:** quantos comentários cada pessoa fez;
- **Curtidas:** quantas curtidas cada pessoa deu.

Os três primeiros ganham coroa ou medalha, e a coluna "Segue você?" mostra quem segue. **Copiar lista** copia o ranking em texto. Os rankings zeram a cada clique em Conectar (reconexões automáticas não zeram) e não contam a live do adversário.

## Quem segue você

Junto de cada comentário e presente, o TikTok informa se a pessoa segue o dono da live. Ele vem no status de seguir dos dados da pessoa ou na "identidade" do comentário. O programa mostra um selo depois do nome (segue, vocês se seguem, moderador, super fã). O botão ao lado da busca do chat filtra só quem segue ou só quem não segue. O TikTok não documenta essa informação oficialmente: se ela não vier, a pessoa fica sem selo e aparece como "—" nos rankings.

## Atividade e resumo da live

A aba **Atividade** (ícone de pessoas) mostra novos seguidores, compartilhamentos e entradas. Quantas pessoas estão assistindo aparece no topo de todas as telas, em **Espectadores agora**. Em lives cheias o TikTok não avisa todas as entradas. Ao desconectar, abre o **Resumo da live**, com os números da sessão e o top 3 de cada ranking. Ele pode ser copiado como texto ou salvo como imagem.

Na aba de sons, **Repetir pela quantidade** faz o som tocar uma vez para cada unidade do presente (5 rosas = 5 vezes, até 30 por envio). Desligado, toca uma vez por envio.

Os resumos ficam em `resumos.txt` e `resumos.jsonl`, na pasta de cada dia, quando algo da live está sendo gravado. Para ver os resumos anteriores, use o botão **Resumos anteriores** (na aba Atividade ou na janela do resumo) ou Configurações > "Resumos das lives anteriores…" Para apagar um resumo de teste, selecione-o na lista e clique em **Apagar** (ou tecle Delete).

### Levar uma live para outro computador

**Exportar**, na janela do resumo ou em **Resumos anteriores** (lá dá para selecionar várias com Ctrl+clique), salva um arquivo `.ttlm` com o resumo e todo o histórico gravado daquelas lives: chat, presentes, atividade e batalhas. No outro computador, abra **Resumos anteriores** e clique em **Importar**. As lives entram na lista, nos relatórios e nas pastas dos históricos.

Se já existir ali uma live da mesma pessoa no mesmo horário ou no mesmo dia, o programa mostra as duas e pergunta: **juntar tudo num resumo só** (o que os dois computadores gravaram conta uma vez, pelo código que o TikTok dá a cada evento), **ficar só com a que está chegando**, **deixar separadas** (quando os horários não se cruzam) ou **ficar só com a que já está aqui**. Antes de mudar qualquer coisa, os arquivos daqueles dias são copiados para `copias-antes-de-importar`, na pasta dos históricos (ficam as cinco cópias mais novas); se algo falhar no meio, tudo volta como estava. Uma live que está sendo monitorada agora só pode ser importada depois que terminar.

### Relatórios

A aba **Relatórios** (ícone de gráfico) reúne as lives anteriores por semana, mês, trimestre, ano ou tudo: totais e quanto mudaram em relação ao período anterior, evolução, média por live em cada dia da semana, lives do período e quem mais presenteou. Um período em andamento é comparado com o mesmo trecho do anterior. Os números vêm dos resumos; os presenteadores vêm do histórico de presentes. O ícone de calendário escolhe um intervalo de datas qualquer, comparado com a mesma quantidade de dias logo antes. **Planilha** salva um CSV e **Imagem** salva um PNG.

### Se a live for interrompida

A live em andamento é guardada em `sessao.json` a cada 10 segundos (se algo dela estiver sendo gravado). Se o computador desligar ou o programa fechar, ao conectar de novo na mesma pessoa em até 3 horas o programa pergunta se é a mesma live. **Continuar a live** mantém números, rankings e batalhas, e grava um resumo só. O que aconteceu enquanto o programa estava fechado não é recuperado, menos o total de curtidas, se a sala do TikTok ainda for a mesma. O prazo fica em Configurações > "Continuar a mesma live depois de uma queda".

Na lista de resumos, **Juntar** une dois ou mais resumos da mesma pessoa, e **Procurar lives sem resumo** monta o resumo de lives interrompidas a partir do histórico gravado.

## Leitura do chat em voz alta

Na aba de sons, o botão **Leitura do chat** abre as opções. Marque "Ler o chat em voz alta" e escolha um prefixo (padrão `!`): só as mensagens que começam com ele são lidas (`!boa noite` vira "Ana: boa noite"). Com o prefixo vazio, todas as mensagens são lidas.

**Quem pode ser lido:** com "Todo mundo" desmarcado, só são lidos os grupos escolhidos: seguidores, super fãs (assinatura mensal) ou membros do fã-clube (Heart Me) a partir de um nível de 1 a 50. Basta estar em um deles. Selo inativo no fã-clube não conta; quem mandar um Heart Me durante a live entra na hora, no nível 1. Suas próprias mensagens são sempre lidas.

Vozes disponíveis:
- **Google Tradutor** (feminina): a voz que lê as traduções em português do Brasil. Não há o que baixar, mas precisa de internet: o texto de cada mensagem lida vai para o Google. É o mesmo caminho do [gTTS](https://github.com/pndurette/gTTS), que não é um serviço oficial do Google e pode ser limitado ou mudar sem aviso.
- **Vozes do Windows:** as que já vêm instaladas no computador (ex.: Maria, Daniel). Para ter mais, instale o pacote de voz do idioma em Configurações do Windows > Hora e idioma > Fala.
- **Vozes neurais Piper** ([rhasspy/piper](https://github.com/rhasspy/piper), licença MIT): Cadu, Edresson, Faber e Jeff. O programa baixa o leitor (22 MB, do GitHub) e cada voz (cerca de 63 MB, do Hugging Face) só quando você pede, em `%LOCALAPPDATA%\TikTokLiveMonitor\voz`. Depois funcionam sem internet.

- **Vozes da comunidade no formato do Piper:** Helena (feminina, Brasil, [brunodbarros](https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium), licença MIT) e Dii e Miro (Brasil, [OpenVoiceOS](https://huggingface.co/collections/OpenVoiceOS/pipertts-voices-68594d08f08e6ec56eddf4eb), licença CC BY-NC-ND 4.0, **só uso não comercial**).
- **Vozes Kokoro:** Dora (feminina), Alex e Santa (masculinas), do [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (licença Apache 2.0), lidas pelo [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0). Um pacote só de 371 MB com as três vozes e o leitor, do GitHub do sherpa-onnx.

"Ouvir prévia" toca a amostra publicada antes de baixar (as vozes Kokoro não têm amostra online: a prévia funciona depois de baixar). Todo download é conferido pela soma de verificação publicada.

## Overlay para OBS / TikTok LIVE Studio

A aba **Overlay da live** (ícone de tela com estrela) tem peças para a sua cena, de fundo transparente. Escolha uma delas para ver as opções e a **prévia**, que mostra a mesma página da live com dados de exemplo e funciona mesmo com o overlay desligado. A prévia usa o Microsoft Edge WebView2, que já vem no Windows 10 e 11; sem ele, um botão abre a prévia no navegador. Marque **Ligado** para os links funcionarem na live:

| Peça | Link | Tamanho sugerido |
|---|---|---|
| Alerta de presentes e novos seguidores | `http://localhost:8777/alerta` | 800 × 300 |
| Top presenteadores | `http://localhost:8777/top` | 500 × 256 (3 pessoas) |
| Top curtidas | `http://localhost:8777/curtidas` | 500 × 256 (3 pessoas) |
| Barra de meta (moedas, seguidores, curtidas ou comentários) | `http://localhost:8777/meta` | 800 × 130 |
| Batalha | `http://localhost:8777/batalha` | 700 × 335 (em linha: 900 × 215) |
| Mascote | `http://localhost:8777/mascote` | 500 × 700 |
| Pote de presentes | `http://localhost:8777/pote` | 500 × 700 |
| Tudo junto | `http://localhost:8777/tudo` | 1080 × 1920 |

Em **Layout > Estilo** há seis visuais: **Padrão**, **Gatinhos neon**, **Gatinho fofo**, **Gatinho fofo neon**, **Clean** (sem painel: só a foto, o nome e a quantidade sobre a live, com o gatinho em cima do título; cada top usa 500 × 398 para 3 pessoas) e **Ano Novo** (o Clean com o gatinho de festa, fogos e confete; 500 × 458 para 3 pessoas, meta 800 × 230 e alerta 800 × 320). Nos três de gatinho com painel, cada top usa 500 × 424 (3 pessoas) e a meta 800 × 200; a aba mostra o tamanho certo de cada peça. As fontes Fredoka e Grandstander, usadas neles, têm licença SIL OFL (`assets/overlay/`). Se o mascote já está na cena, desligue **Mostrar os gatinhos** no Layout: os alertas, os tops e a meta ficam sem eles, no mesmo lugar e tamanho (o gatinho do pote tem a opção dele).

O top mostra a foto de perfil que o TikTok manda junto com o presente (opção **Mostrar a foto do perfil**); sem ela, aparece a inicial do nome. O **Top curtidas** funciona igual; marque **Mostrar também no "Tudo junto"** para ele aparecer lá, à direita.

**Batalha:** a sua foto, um X, a foto do oponente e os pontos ao vivo. Aparece quando a batalha começa e some alguns segundos depois do fim (ou fica **Até a próxima**). As fotos vêm no próprio aviso de batalha do TikTok; sem foto, aparece a inicial do nome. Dá para escolher o formato (pontos embaixo das fotos ou tudo em linha), a cor de cada lado e se os nomes aparecem. **Mostrar as vitórias de cada um** conta as batalhas seguidas contra o mesmo oponente, em melhor de 3, 5, 7 ou só contando; a contagem recomeça com outro oponente ou depois que alguém fecha a série, e pode ser acertada à mão em **Agora na live**. Ela não aparece no "Tudo junto".

**Mascote:** o gatinho fofo numa peça só dele, com guarda-roupa (cabeça, rosto, pescoço, roupa e costas, cada item com botão **Escolher cor**, que abre a paleta), visuais prontos e os que você salvar. Ele tem dez expressões animadas e reage a presentes, presentes grandes, novos seguidores, compartilhamentos, meta batida, pote cheio e ao começo e ao fim das batalhas; em cada linha de **Reações** dá para trocar a expressão ou desligar. O botão de tocar mostra a animação na hora, na prévia e na live (na live vai sem o balão). Sem novidades por alguns minutos, ele cochila. Ele não aparece no "Tudo junto". Ele pisca, vira a cabeça e levanta as patas, e para isso precisa de aceleração de vídeo (WebGL) no OBS ou no LIVE Studio. Se o computador ficar lento, o desenho perde um pouco de nitidez para aliviar; se não der mesmo, fica uma foto parada dele, com as roupas, e o motivo vai para o log. O desenho fica em `assets/overlay/mascote`, gerado por `tools/mascote/gera.py` (roupas e a foto), `tools/mascote/gatinho.py` e `tools/mascote/pata.py` (o gatinho). Em **Poderes da batalha** ele tem uma cena para cada poder usado a favor da sua live (luva, névoa, raio dos boosters, impulso musical e martelo); ela passa na frente dos agradecimentos. Parado, ele faz **manias** sozinho (curtir a live no celular, amassar pãozinho, lamber a patinha e outras sete): ligue ou desligue cada uma e escolha de quantos em quantos minutos.

**Painel Neon:** um letreiro de neon com os nomes do Top gifters e do Top curtidas passando da direita para a esquerda. São três links: os dois juntos (em duas faixas ou revezando numa só), só o Top gifters e só o Top curtidas; em **Painel** você escolhe qual ver na prévia e qual link copiar. A fonte, a cor de cada painel e dos nomes, a velocidade, o fundo escuro, a moldura, os números e a quantidade de pessoas são ajustáveis, e valem para os três links. Sem ninguém na lista, ele fica apagado. Ele não aparece no "Tudo junto". As fontes de letreiro ficam em `assets/overlay/neon`, com as licenças.

**Pote de presentes:** cada presente recebido cai num pote de vidro com a imagem dele, e os mais caros caem maiores. Em **Quando encher** você escolhe o que acontece: ele comemora e recomeça vazio, transborda (os novos rolam pela borda e caem no chão, dos lados) ou continua com os mais antigos sumindo. O aviso de pote cheio aparece em cima do pote, com o texto, a fonte e a cor que você quiser. Ele se enche mesmo com o overlay desligado, volta como estava se o OBS recarregar a fonte ou se a live for retomada depois de uma queda, e recomeça a cada live. O gatinho ao lado usa a roupa do Mascote. Também tem o seu próprio link, fora do "Tudo junto".

Em **Som dos alertas**, escolha o som genérico ou um para cada tipo de alerta. O som toca no computador quando o alerta aparece; para o público ouvir, capture o áudio do computador. Presentes e eventos com som próprio na aba de sons tocam só o deles.

No OBS, adicione uma fonte **Navegador** e cole o link. No TikTok LIVE Studio, use a fonte **Link** com o endereço do botão "LIVE Studio" (`http://localtest.me:8777/…`): ele não aceita `localhost`, e `localtest.me` é um domínio público que aponta para o próprio computador. Se ele recusar o endereço, mude a porta para 80. "Testar na live" exibe dados de mentira por 15 segundos para posicionar as peças. Abra o programa antes do OBS; se ele for reaberto depois, as peças reconectam sozinhas. O servidor só aceita conexões do próprio computador.
