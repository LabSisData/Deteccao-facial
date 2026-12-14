# Análise e validação de bancada

## Base a00d1ea · V2.4

A base usa PySide6, NumPy, OpenCV DNN/ONNX e python-periphery. FaceEngine redimensiona para YuNet, remapeia os pontos para o original, alinha SFace e compara embeddings normalizados por produto escalar. O custo da busca cresce linearmente com os perfis. PerfilStore mantém NPZ sem pickle e substituição atômica. AdminAuth usa PBKDF2 com salt e bloqueio temporário. AccessLogger migra CSV e permite consulta por filtros. O exportador e as licenças de terceiros foram preservados. Os modelos MiniFASNet são verificados por SHA-256 e exigem concordância nos dois recortes. O arquivo antispoof-sample-check.json é histórico, com três exemplos insuficientes para calibrar.

Na V2.4, RecognitionWorker mantinha só o último resultado e copiava permissões no início. SingleFace podia selecionar o maior rosto de um grupo. O temporizador Qt decidia o acesso e um thread enviava o pulso. O GPIO inicialmente solicitado como saída genérica podia gerar nível ativo transitório. A duração podia chegar a 10 s. O teste avulso não exigia senha. Não havia serviço de recuperação. Configurações e perfis locais dependiam das permissões da conta. O CSV não tem assinatura nem rotação.

## Decisões V3

Terminal reaproveita captura, modelos, janelas de evidência e publicação do worker. A GUI consome a última imagem. O modo de serviço dispensa Qt. Uma sessão ocupa a câmera e a linha GPIO. O lock é cooperativo por diretório de dados. Garanta exclusividade sobre /dev por permissões e não execute cópias com diretórios diferentes. O driver GPIO também solicita a linha de forma exclusiva. Arquivos alterados reiniciam a sessão. Uma fila com um executor e apenas um pulso pendente evita bloquear a leitura. O pulso é interrompível no encerramento normal e limitado a 0,1–2 s na configuração. O limite não é garantia de tempo real. Falha de leitura reabre a câmera após 3 s. O supervisor do serviço encerra processo sem progresso por mais de 20 s para reinício pelo systemd.

Gate começa bloqueado. Exige 1,5 s sem detecção válida para rearmar, uma face, nome autorizado estável, ao menos cinco inferências, duas redes com escore mínimo de 0,80 e variação facial na mesma sequência. Janela de 5 s, lacuna máxima entre quadros de 1 s, idade máxima de 750 ms. Limiar inicial SFace 0,46 e detecção 0,80. Brilho médio abaixo de 30/255 impede a decisão. Esses parâmetros são provisórios. Quadros idênticos são rejeitados. A ausência é inferida pela câmera e pode ser confundida com oclusão ou perda de detecção. A câmera pode ter buffers internos sem timestamp confiável. Variação visual não prova vivacidade.

O CSV registra resultado por motivo no encontro, incluindo GRANT (decisão facial), SIMULAÇÃO ou GPIO (pulso concluído), erros e mudanças administrativas. Não armazena quadros desconhecidos. Proteja o diretório, use criptografia de disco, defina retenção e descarte, restrinja SSH e acesso físico, controle o relógio e monitore espaço livre. A conta local com escrita nos dados é privilegiada. Não há garantia contra adulteração por essa conta, injeção de vídeo ou acesso físico ao cabeamento.

## Evidência de execução

Em Linux x86-64 e Python 3.12, 111 testes passaram com Qt offscreen. Houve aviso de depreciação de plugin pytest. A regressão do histórico inclui agora dois eventos de acesso e três alterações administrativas. Verificação estática de systemd-analyze --user verify com HOME temporário e interpretador substituto, sem boot real. Serviço executado em primeiro plano sem câmera registrou falhas e tentou novamente. GUI iniciada offscreen sem câmera. Não foi testada a instalação limpa em ARM.

| Cenário | Evidência e limite |
|---|---|
| Autorizado, revogado, desconhecido, perfil removido, troca de pessoa, grupo | Testes de lógica com modelos simulados |
| Permanência e retorno, reinício lógico, evidência antiga, imagem estática e câmera congelada | Simulação com quadros gerados |
| Escuro, desconexão e nova tentativa | Simulação e ausência real de dispositivo no host |
| GPIO ocupado, polaridade, cancelamento e pulsos | Driver falso, sem tensão medida |
| Configuração inválida, exemplo seguro e modelos ausentes | Arquivos temporários e testes de carregamento |
| Sem interface, inferência local | CLI e ONNX reais. Desconexão de rede não ensaiada |
| Foto impressa, foto no celular, vídeo em tela, baixa luz real | Somente respostas simuladas de rejeição/inconclusão. Ataques físicos pendentes |
| Reinício da placa, relé isolado, fecho completo, funcionamento prolongado | Pendentes no Orange Pi |

## Desempenho

[Dados brutos](benchmark-x86.json) de 30 ciclos após dois de aquecimento. Imagem sintética 640×480, YuNet a 320, pontos fixos para SFace e MiniFASNet, OpenCV 4.14 em duas threads. Medianas de 2,05 ms, 13,07 ms e 2,98 ms respectivamente. Ciclo total mediano de 18,19 ms e p95 de 19,70 ms. CPU do processo de 187% (100% por núcleo), RSS máximo de 178,6 MiB, temperatura indisponível. Não inclui câmera, GUI, pesquisa na base, auditoria ou relé. O intervalo padrão de 350 ms entre cinco amostras implica ao menos 1,4 s entre primeira e quinta inferências. A meta de 3 s está em aberto.

Na placa, execute models e camera, registre FPS, temperatura, CPU, RSS e threads com carga real. Meça com vídeo de referência e instrumento no GPIO desde a apresentação até a borda do sinal. Compare p50 e p95 com o evento TEMPO, que cobre apenas primeira confirmação até decisão. Faça ensaio prolongado de pelo menos 24 h, ciclos de energia, câmera desconectada/reconectada, rede desligada, travamento, perda de logs e atuação sem carga antes de conectar o fecho. Compare uma e duas threads, resoluções e qualquer backend acelerado mantendo o mesmo conjunto de validação. Não há aceleração ARM validada.

Use participantes consentidos, sessões de cadastro e teste separadas, impostores, diferentes distâncias, contraluz e baixa luz. Repita com papel, monitores e vídeo em diferentes brilhos. Calcule falsas aceitações, falsas rejeições, APCER e BPCER com contagens por cenário. Ajuste em conjunto de desenvolvimento e valide em outro conjunto. Interrompa a implantação diante de aceitação de ataque ou comportamento elétrico inseguro. Para uso real, exija segundo fator independente como cartão criptográfico com desafio e resposta enquanto a resistência do RGB não estiver demonstrada. Esse segundo fator ainda não está implementado.

## Revisão de integração

Todos os quatro ONNX são conferidos por SHA-256 contra referências incluídas no projeto. Isso detecta alterações dos pesos enquanto o código e o manifesto forem confiáveis. Ao atualizar modelos, revise a origem, as referências e a calibração em conjunto.

O motor bloqueia a identificação quando mais de um perfil atinge o limiar. O cadastro compara cada amostra normalizada com a primeira e rejeita similaridade inferior a 0,46. Essa regra conservadora pode aumentar recusas e ainda exige avaliação com a população real. A lista de autorizados em Configurações é somente leitura para evitar que uma edição antiga restaure permissões revogadas. Altere autorizações em Pessoas cadastradas. O controlador rejeita pulsos concorrentes e tenta restaurar a saída inativa mesmo em interrupção de Python. Isso não cobre desligamento abrupto nem falhas elétricas.
