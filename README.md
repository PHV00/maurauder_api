# maurauder_api — Marauder Diagnostics 0.4.0

Interface visual local para o ESP32 com firmware Marauder, usando FastAPI, PySerial,
JavaScript e SQLite. O PC assume o papel da tela: não é necessário ter display físico.
O servidor usa 127.0.0.1 e a CLI serial opera a 115200 baud.

## Instalação (Windows / PowerShell)

Para um clone novo:

```powershell
git clone https://github.com/PHV00/maurauder_api.git
cd maurauder_api
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Para atualizar um clone existente:

```powershell
git pull --ff-only
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

- Dashboard: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI: http://127.0.0.1:8000/openapi.json

Python 3.10+; Windows, Linux e macOS. Opcionalmente copie `.env.example` para
`.env` e ajuste `MARAUDER_API_PORT`. O host permanece local. Use um único worker
do Uvicorn, pois a sessão serial pertence a uma única instância. Para desenvolvimento:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Primeiro teste

1. Selecione **Simulação** na visão geral e clique em **Conectar**.
2. Abra Wi-Fi, Canais, RSSI, Bluetooth LE, Monitor defensivo e GPS, e execute
   uma amostra em cada módulo. Os resultados sintéticos sempre têm fonte `demo`.
3. Abra Telemetria, Histórico e Relatórios para acompanhar e exportar resultados.
4. Desconecte a simulação antes de abrir uma porta COM.

Para o ESP32 físico, feche o Monitor Serial do Arduino IDE, conecte o cabo USB de
dados, selecione a porta COM e clique em **Conectar**. O programa consulta `info`
para validar a CLI. Em seguida, em ambiente próprio ou autorizado, execute uma
amostra diagnóstica. Cada janela de rádio é limitada a 5 segundos, ou 7 para GPS,
mais o tempo de encerramento/verificação. O firmware precisa aceitar a consulta
fixa correspondente. Não há passthrough de comandos, transmissão de ataques,
seleção de alvos ou coleta contínua automática.

As consultas por CLI foram escolhidas conforme a [documentação upstream](https://github.com/justcallmekoko/ESP32Marauder/wiki/CLI-Usage).
A compatibilidade de formato serial com todos os builds não está garantida: o
parser aceita registros numéricos reconhecíveis e descarta as demais linhas.
Se uma resposta não contiver registros reconhecíveis, a API retorna `no_data`,
o que não significa ausência de tráfego. Se o encerramento serial falhar, a sessão
é invalidada e o usuário deve reiniciar o ESP32. GPS ou MicroSD onboard não são
detectados pelo nome de hardware retornado em `info`.
Em hardware com SD instalado, o próprio firmware pode salvar capturas se essa
opção estiver habilitada; desative a gravação de capturas no firmware antes de
usar a análise agregada.

## Novidades da versão 0.4.0

Compatibilidade de parsing revisada com base no código-fonte da tag
[v1.22.0](https://github.com/justcallmekoko/ESP32Marauder/tree/v1.22.0)
e na ajuda retornada pelo perfil Marauder v7. A placa física ainda precisa
ser validada. O modo simulado está disponível em todos os módulos.

| Tela | Operação | O que o resultado representa |
|---|---|---|
| Protocolo serial | Consulta estruturada de protocolo | Versão do protocolo, correspondência de transação, resultado, capacidades conhecidas e tempo de consulta |
| Configurações | Leitura de opções booleanas e alteração restrita com releitura | Estado confirmado ou desconhecido. Não retorna credenciais |
| Contador de pacotes | Janela manual limitada a 5 s | Maior contador acumulado reportado e quantidade de leituras; não soma valores acumulados, nem seleciona dispositivos |
| Canais | Consulta nativa do canal configurado e gráfico de anúncios | Canal reportado e distribuição dos registros reconhecidos; não é medição de ocupação espectral |
| Inventário Wi-Fi | Consulta da lista retida ou nova amostra de anúncios | Contagem, distribuição por canal e RSSI médio; não identifica redes, não garante propriedade; a coleta nova dura 5 s e não altera seleções |
| Bluetooth LE | Amostra agregada com histograma RSSI | Contagem de registros, média, mínimo, máximo, faixas de sinal; não identifica dispositivos individuais |

O parser Wi-Fi passou a aceitar o prefixo numérico real junto ao canal,
além do formato anterior. BLE aceita o prefixo numérico com o marcador
Device. A versão continua a marcar respostas não reconhecidas como no_data,
não como ausência de atividade. BLE mantém o histórico agregado e exporta
as faixas RSSI no CSV/JSON; os resultados das cinco novas consultas nativas
ficam apenas na tela durante a sessão, sem persistir a saída serial.

Para testar com a placa: conecte pela Visão geral; abra Protocolo serial,
execute o teste; consulte Configurações e confira os estados. O painel permite
alternar LED, ChanHop e Censor, e desativar opções de transmissão/gravação.
Antes de coletar contadores, o firmware deve confirmar SavePCAP desativado
e ter somente seleções existentes próprias/autorizadas. Se não houver
seleções, o resultado pode estar indisponível. As consultas não restauram
defaults ou enviam comandos arbitrários. Censor não garante anonimização.

As capacidades machine-mode são declaradas pelo firmware, não implicam
cartão SD presente ou acesso aos arquivos. Nenhuma operação de backup,
restauração ou transferência é exposta por esta versão.

## Ajuda do firmware

Depois de conectar o ESP32, abra **Ajuda do firmware** no menu ou na Visão geral
e clique em **Consultar help**. O texto recebido será exibido em um campo somente
leitura, com a opção **Copiar resposta**. Se a cópia automática não estiver
disponível, use Ctrl+C no campo selecionado.

A rota POST /api/help executa apenas a consulta fixa help (não recebe um comando
livre). A leitura é limitada a 10 segundos e 64 KiB; um indicador sinaliza
possível truncamento. A saída não é armazenada no SQLite ou no histórico.
Caracteres de controle e alguns identificadores incidentais são removidos.
Revise a resposta antes de compartilhar. Em modo demo, a lista é fictícia e
identificada como simulação. Nenhum comando listado é executado.

## Módulos e limitações

| Tela | Funcionalidade | Fonte |
| --- | --- | --- |
| Visão geral | portas COM, info, conexão | serial ou demo |
| Wi-Fi | contagem de registros de anúncios, RSSI | serial experimental ou demo |
| Canais | distribuição de registros por canal 2,4 GHz | amostra Wi-Fi |
| RSSI | média, mínimo, máximo e amostras | Wi-Fi/BLE |
| Bluetooth LE | quantidade de registros e intensidade | serial experimental ou demo |
| Monitor defensivo | registros de desautenticação observados, sem ataque | serial experimental ou demo |
| Telemetria | estado e última amostra de cada fonte via WebSocket | estado local |
| Histórico | retenção de até 1.000 amostras em SQLite | local |
| Relatórios | downloads CSV/JSON com filtros de fonte e módulo | local |
| GPS | indicador de fix e satélites, sem coordenadas | periférico físico opcional ou demo |
| MicroSD | contagem e tamanho de arquivos selecionados pelo navegador no PC | inventário local |

A contagem não representa número de redes/dispositivos únicos nem ocupação
espectral. RSSI não mede distância. Uma observação de desautenticação não
prova ataque. O adapter GPS é experimental e depende de um receptor físico
e formato compatível. A integração MicroSD é um inventário do cartão montado
no PC; não lê nem grava arquivos no cartão conectado diretamente ao ESP32.
O dashboard não usa endereços MAC, SSIDs, nomes Bluetooth, coordenadas,
pacotes, credenciais ou a saída serial bruta como dados persistidos.
O histórico guarda amostras agregadas em `data/diagnostics.sqlite3` (ignorado pelo
Git). A API oferece remoção do histórico; o console solicita confirmação.

## API REST e WebSocket

| Método | Rota | Uso |
| --- | --- | --- |
| GET | /api/ports | Listar portas |
| GET | /api/status | Estado da sessão |
| GET | /api/info | Informações em memória |
| POST | /api/connect | Conectar via serial ou demo |
| POST | /api/disconnect | Encerrar conexão |
| POST | /api/info/refresh | Atualizar informações |
| POST | /api/help | Consulta fixa à ajuda nativa do firmware |
| POST | /api/wifi/sample | Amostra Wi-Fi |
| POST | /api/protocol/diagnose | Verificar protocolo e transação |
| POST | /api/settings/read | Consultar opções booleanas |
| POST | /api/settings/change | Alterar opção permitida e reler |
| POST | /api/wifi/channel/read | Ler canal configurado |
| POST | /api/wifi/inventory | Inventário agregado de APs retidos |
| POST | /api/wifi/inventory/sample | Inventário de anúncios, agregado por janela |
| POST | /api/wifi/packets/sample | Amostra dos contadores nativos |
| POST | /api/ble/aggregate/sample | Amostra BLE e faixas RSSI |
| GET | /api/wifi/channels | Última distribuição por canal |
| POST | /api/wifi/deauth/sample | Observação defensiva |
| POST | /api/ble/sample | Amostra BLE |
| GET | /api/peripherals/status | Status e limitações de periféricos |
| POST | /api/peripherals/gps/sample | Consultar estado GPS |
| POST | /api/peripherals/sd/inventory | Registrar contagem/tamanho de arquivos |
| GET | /api/telemetry | Estado e últimas amostras |
| GET | /api/telemetry/rssi | Últimas amostras RSSI Wi-Fi e BLE |
| WS | /api/telemetry/ws | Atualizações somente leitura |
| GET | /api/history | Histórico filtrável |
| DELETE | /api/history | Apagar histórico |
| GET | /api/reports/csv | Exportação CSV |
| GET | /api/reports/json | Exportação JSON |

As chamadas POST/DELETE necessitam do cabeçalho
`X-Local-Client: marauder-diagnostics`. Amostras exigem corpo
`{"authorized": true}`, confirmação de uso autorizado e eventual periférico.
Contador exige também selected_authorized: true; alteração de configuração recebe name e enabled, validados em uma lista permitida. O Swagger apresenta os contratos e parâmetros. WebSocket não é representado
nativamente no OpenAPI: o endpoint HTTP `GET /api/telemetry` documenta a rota
WS. O WebSocket aceita somente a origem local exata, não aceita mensagens
de comando e não dispara coletas periódicas.

O servidor é local sem autenticação multiusuário; não o exponha à rede externa.
Não há ferramentas para injeção, fraude, rastreamento individual ou repasse
arbitrário de comandos.

## Arquitetura

```text
app/
├── main.py
├── core/                # configuração, dependências, limites de acesso
├── routers/             # serial, device, diagnostics, wifi, bluetooth,
│                        # peripherals, telemetry, reports, native
├── schemas/             # contratos Pydantic
├── services/
│   ├── serial_service.py
│   ├── marauder_service.py
│   ├── native.py        # parsers de consultas nativas
│   ├── metrics.py
│   ├── history_service.py
│   └── telemetry_service.py
├── serial_service.py    # importações de compatibilidade
└── static/              # dashboard responsivo
tests/
```

Fluxo de amostra: router → TelemetryService → DeviceService (lock serial) →
SerialTransport → parser de métricas → SQLite → resposta + telemetria.
A aplicação preserva as rotas da versão 0.2.0.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para executar também o teste de inicialização do dashboard (Node.js instalado):

```powershell
node --test tests/test_dashboard.js
```

Testes cobrem contratos, integração, simulação, serial com mocks,
privacidade, encerramento, armazenamento, exportação e WebSocket. Não
substituem validação na placa física. Se o seu ESP32 retornar formato diferente
ou não dispuser de periféricos, o resultado será incompleto ou indisponível;
a interface não inventa medições.
