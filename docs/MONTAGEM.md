# Bancada · Orange Pi 3 LTS, Songle e AGL

**Não energize a montagem completa ainda.** O modelo da placa foi informado pelo usuário. O [mapa do fabricante no wiringOP, seção Orange Pi 3/3 LTS](https://github.com/orangepi-xunlong/wiringOP#orange-pi-33-lts) identifica o conector de 26 vias. Confira o marcador do pino 1 na placa. Não use o mapa do 3B.

| Pino físico | Identificação | Uso neste projeto |
|---|---|---|
| 16 | PD15, wPi 9, GPIO histórico 111 | Saída lógica 3,3 V para o estágio de interface |
| 6 | GND | Referência do estágio de controle |
| 2 ou 4 | 5 V | Reservados, sem ligação na proposta com fonte de 5 V externa |

Use a alimentação apropriada do Orange Pi pelo conector de energia. O Allwinner H6 usa núcleos Cortex-A53 ARMv8-A de 64 bits. A arquitetura do SO, distribuição, kernel e revisão da placa instalada ainda precisam ser conferidos. Execute `./deploy/board.sh` no Orange Pi. Identifique o cabeçalho gpiochipN que contém a linha chamada PD15 e o offset mostrado nessa linha. Verifique se está livre e sem PWM, periférico ou overlay conflitante. O 111 da tabela não garante o offset Linux. **Não use 16 nem 9 como offset por conversão automática**. Se gpioinfo não expuser PD15 de modo unívoco, a V3 bloqueia o modo físico. Resolva a identificação no kernel/device tree antes de prosseguir.

## Alimentação e sinal

O código SRD-05VDC-SL-C identifica um relé Songle de bobina de 5 V. A placa com IN, GND e VCC contém eletrônica que precisa ser identificada separadamente. Confira serigrafia dos dois lados, esquema, tensão de VCC, corrente de entrada, nível que ativa IN e proteção da bobina. Não presuma isolação. Identifique os contatos pelos rótulos ou por continuidade com tudo desligado.

Exemplo **condicionado a módulo de 5 V ativo em nível baixo**, IN com pull-up a 5 V e corrente compatível com o transistor. Módulo de nível alto requer outra interface, por exemplo buffer 3,3 → 5 V não inversor com entrada mantida baixa no boot e habilitação segura. Não use o circuito abaixo com um módulo de polaridade desconhecida.

```text
Controle, fonte regulada de 5 V separada do circuito de 12 V

Orange Pi 3 LTS          Interface de coletor aberto        Módulo
16 PD15 ── 2,2 kΩ ──┬──── base Q1 (2N3904)   coletor ───── IN
                    │             emissor                   VCC ─── +5 V
                  47 kΩ              │                      GND ─┐
6 GND ──────────────┴────────────────┴───────────────────────────┴── 0 V de 5 V

Potência, apenas para fecho que destrava ao energizar em 12 V CC

+12 V CC ── fusível ── COM do relé
                       NA/NO ────────┬──── positivo do fecho
                                     │
                            supressor em paralelo
                                     │
0 V de 12 V ─────────────────────────┴──── negativo do fecho
```

Q1 é um componente adicional. Verifique a posição real de E, B, C no datasheet do encapsulamento. Com 2,2 kΩ a corrente de base estimada é cerca de 1,1 mA. Confirme a capacidade do PD15 e a saturação para a corrente real de IN antes de montar. O resistor de 47 kΩ mantém a base baixa quando a saída flutua. Com este inversor, PD15 alto leva IN a baixo, portanto **gpio_ativo_alto=true** para esse circuito específico. A polaridade configurada descreve o GPIO. Nunca ligue uma bobina ao GPIO ou injete 5 V ou 12 V nele. Não alimente o módulo de 5 V com 12 V. O lado dos contatos secos não exige união do negativo de 12 V ao Orange Pi.

## Sequência de validação

1. Com o fecho desconectado, confira a tensão e polaridade da fonte e da carga. AGL 12 V e 6 W indica corrente nominal de 0,5 A em CC. A fonte 12 V/2 A tem margem nominal, sujeita a pico, queda de tensão e regime de operação. Confirme no manual se aceita **CC ou CA**, duração máxima e se destrava energizado. Não use uma fonte CC se a carga exigir CA.
2. Teste o módulo isolado da placa, com fonte limitada e de acordo com sua ficha. Verifique que o estado de repouso é seguro com IN desligado e durante a sequência de alimentação. Meça COM–NA e COM–NF em repouso e durante ativação. Não coloque o multímetro em continuidade num circuito energizado de potência.
3. Teste o estágio lógico com a carga desligada. No arquivo de configuração mantenha gpio_nome=PD15, copie gpio_chip e gpio_linha_rele confirmados, ajuste gpio_ativo_alto conforme o estágio. Comece com tempo_acionamento_rele=1.0 apenas se permitido. Configure rele_ativo=true e simulacao=false somente nessa fase de manutenção. Execute os dois comandos do README. Observe o nível inicial, o pulso e o retorno. Verifique também boot, encerramento, reinício e queda de alimentação. Qualquer pulso indevido exige corrigir o hardware antes de continuar.
4. Se o fecho destrava ao energizar, use COM e NA conforme diagrama. Se destrava quando desenergizado, COM e NF podem ser adequados somente se a carga suportar serviço contínuo e o comportamento de emergência tiver sido aprovado. Confirme com o manual e teste fora da porta. A potência sozinha não determina os contatos.
5. Instale fusível junto à fonte dimensionado pela corrente de partida e pelos cabos. Verifique a capacidade dos contatos para carga indutiva em CC. Para bobina CC simples, se permitido pela AGL, dimensione um diodo de roda livre junto à carga, faixa no positivo e ânodo no negativo. Verifique o atraso de soltura. Para CA ou fecho com eletrônica interna, siga a proteção indicada pelo fabricante. Não use esse diodo em CA. Use borne e cabo adequados na potência, sem protoboard nem jumpers nesse trecho.
6. Valide o conjunto com supervisão, primeiro sem instalar na porta. Use temporizador físico independente para limitar o pulso se a carga não aceitar energização contínua. Preveja saída de emergência independente, acesso mecânico alternativo e comportamento aprovado para queda de energia. Linux, transistor e relé podem falhar ou travar. Não use o log como prova de porta aberta.
