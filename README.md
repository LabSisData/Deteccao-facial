# FaceAI V3.0 · Orange Pi 3 LTS

Terminal local em fase de bancada. Inicializa em **simulação**, com relé desativado e linha indefinida. Não instalar em uma porta em uso antes de validar biometria, elétrica, saída de emergência e comportamento na falta de energia.

- [Montagem, diagrama e pinagem](docs/MONTAGEM.md)
- [Análise da V2.4, segurança, testes e desempenho](docs/VALIDACAO.md)
- [Registro de alterações](CHANGELOG.md) e [referência histórica](docs/V2.4.md)

## Instalar

Use Linux ARM64 com systemd, Python 3.10 ou mais recente, conta dedicada sem privilégios e acesso local à câmera. Confirme a imagem da placa antes de instalar. É necessária rede para baixar as dependências na primeira instalação. Os modelos ONNX já estão no repositório.

```sh
sudo apt update
sudo apt install git python3-venv python3-pip gpiod libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0
git clone --branch feature/smartlock-v3 --single-branch https://github.com/LabSisData/Deteccao-facial.git "$HOME/faceai"
cd "$HOME/faceai"
./deploy/board.sh
./install.sh --gui
```

Omita --gui para instalar sem PySide6. O instalador usa wheels do OpenCV headless para evitar duas cópias do Qt. Se não houver wheel ARM compatível, verifique a distribuição e versão de Python antes de prosseguir. Não execute o terminal como root. Conceda ao usuário somente acesso ao dispositivo V4L2 e gpiochip necessários via grupos ou regras udev da distribuição. Teste as permissões na própria conta de serviço.

Em **cada sessão** de terminal use o mesmo diretório de dados do serviço.

```sh
cd "$HOME/faceai"
export FACEAI_DATA="$HOME/.local/share/faceai"
. .venv/bin/activate
python smartlock.py status
python smartlock.py models
python smartlock.py camera
python main.py --kiosk
```

Em bancada privada, abra Admin, crie a senha pessoalmente, cadastre os perfis e autorize apenas os nomes permitidos. Admin permite atualizar, excluir, revogar, consultar eventos, configurar e executar o diagnóstico local. A administração pausa o motor na GUI. Voltar reinicia a sessão e exige cena livre. F11 alterna tela cheia. O modo janela usa --windowed. Feche a interface antes de iniciar o serviço. Em instalação sem tela, provisione previamente os arquivos da mesma versão em ambiente confiável com GUI e transfira-os de forma privada. Nunca os adicione ao Git.

Para migrar da V2.4, pare as instâncias, faça backup protegido de config.json e dados_privados, copie o conteúdo de dados_privados para FACEAI_DATA com diretório 0700 e arquivos 0600. Mescle os parâmetros e autorizações revisados no novo config.json mantendo simulacao=true e rele_ativo=false. Sem FACEAI_DATA, o modo de desenvolvimento usa os caminhos antigos relativos ao projeto. Não misture os dois locais.

## Operar

```sh
python smartlock.py run
# Ctrl+C encerra o processo em primeiro plano
sudo loginctl enable-linger "$USER"
systemctl --user enable --now faceai.service
systemctl --user status faceai
journalctl --user -u faceai -f
```

O serviço usa o gerenciador systemd do usuário mesmo sem login. Não inicie a GUI simultaneamente. Serviço e GUI executam o mesmo motor em segundo plano. O motor precisa observar 1,5 s sem rosto ao iniciar. Aproxime-se sozinho. Após cinco confirmações válidas é registrada a decisão. Afaste-se para rearmar. O intervalo padrão é 10 s. Simulação nunca solicita a linha GPIO. Sem simulação e sem relé há somente decisão facial. O CSV local em FACEAI_DATA/acessos.csv registra horário com fuso, identidade, evidência e resultado. Não há sensor de porta.

Para revogar durante a operação, use `python smartlock.py revoke` com senha administrativa. A alteração atômica invalida a sessão observada pelo motor. Não edite a mesma configuração por dois administradores simultaneamente. Outras alterações pelo painel exigem parar o serviço, usar a GUI e depois reiniciar o serviço. Mudanças externas de configuração e perfis são detectadas por inode, tamanho e data de modificação. Não revertem um pulso já enviado.

## Manutenção local ou por SSH

Somente após as verificações da [montagem](docs/MONTAGEM.md), com entrada da porta isolada e fecho desconectado, configure o GPIO em config.json. O teste físico exige senha administrativa já criada, modo físico explícito e exclusividade. A autorização do sistema operacional é indispensável.

```sh
systemctl --user stop faceai
python smartlock.py gpio --maintenance
python smartlock.py relay --maintenance
# Restaure a simulação antes de reiniciar se a bancada não estiver validada.
systemctl --user start faceai
```

O primeiro teste solicita o nível inativo e libera a linha. O segundo produz um pulso mesmo sem rosto. Verifique com multímetro ou osciloscópio. Um comando bem-sucedido não comprova atuação mecânica. Em caso de falha, desconecte a alimentação da carga e revise o log e o circuito.

## Testes

Use um clone de desenvolvimento sem dados reais, com GUI instalada e serviço parado.

```sh
python -m pip install pytest
export FACEAI_DATA="$(mktemp -d)"
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

Feche esse shell de teste antes da operação real. O instalador não habilita o relé nem inicia o serviço automaticamente.
