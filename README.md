# maurauder_api — Marauder Diagnostics

Painel e API local em Python para consultar informações de um ESP32 que já executa o firmware Marauder. A versão 0.1.0 usa USB/Serial a 115200 baud, com consulta fixa `info`. O painel também tem um modo de simulação para testar sem hardware.

## Requisitos

- Python 3.10 ou superior
- Windows, Linux ou macOS
- Cabo USB de dados; driver USB/serial da placa, se necessário
- Firmware com CLI serial operacional

## Instalação no Windows (PowerShell)

Clone o repositório e abra o PowerShell na pasta do projeto. Execute:

```powershell
git clone https://github.com/PHV00/maurauder_api.git
cd maurauder_api
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Abra **http://127.0.0.1:8000**. A documentação OpenAPI fica em **http://127.0.0.1:8000/docs**.

Se a porta 8000 já estiver ocupada, feche o outro processo ou inicie o Uvicorn em outra porta local:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

## Testar o hardware

1. Feche o Monitor Serial do Arduino IDE e qualquer programa que mantenha a porta COM aberta.
2. Conecte o ESP32 pelo USB.
3. No painel, escolha ESP32 via USB e selecione a porta COM correta.
4. Clique em Conectar. O programa consulta `info` automaticamente.
5. Use Atualizar dados para consultar as informações novamente; Desconectar libera a porta.
6. Se não receber resposta, pressione EN para reiniciar e confirme a CLI a 115200 baud no Arduino IDE antes de reconectar ao painel.
7. Se a placa retornar um perfil como "Marauder v7", isso identifica o alvo compilado do firmware, não necessariamente o hardware físico.

Para testar sem uma placa, selecione **Simulação**. Os dados são explicitamente fictícios.

## API

| Método | Rota | Uso |
| --- | --- | --- |
| GET | /api/ports | Listar portas |
| GET | /api/status | Estado da sessão |
| GET | /api/info | Último diagnóstico em memória |
| POST | /api/connect | Conectar via serial ou simulação |
| POST | /api/disconnect | Encerrar conexão |
| POST | /api/info/refresh | Consultar informações novamente |

As chamadas POST precisam do cabeçalho `X-Local-Client: marauder-diagnostics`, apresentado na documentação /docs. Exemplo PowerShell para simulação:

```powershell
$headers = @{ "X-Local-Client" = "marauder-diagnostics" }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/connect" -Method Post -Headers $headers -ContentType "application/json" -Body '{"mode":"demo"}'
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/info"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/disconnect" -Method Post -Headers $headers
```

## Arquitetura

```text
maurauder_api/
├── app/
│   ├── main.py           # API FastAPI, limites de origem
│   ├── serial_service.py # sessão serial, parser de informações, simulação
│   └── static/           # dashboard web, CSS e JavaScript
├── tests/                 # testes de parser e API local
├── requirements.txt
├── requirements-dev.txt
├── run.py
└── README.md
```

O servidor escuta somente em 127.0.0.1 por padrão. Não abra a porta para a rede ou internet. Não há autenticação remota, repasse de comandos CLI arbitrários, acionamento de funções de rádio ou armazenamento de dados sensíveis. A API consulta apenas a identificação do dispositivo e permite abrir/fechar a conexão USB. O endereço MAC e a saída bruta não são armazenados nem exibidos. Use funcionalidades de rede exclusivamente em um laboratório próprio ou autorizado.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Desenvolvimento no GitHub

O repositório está em https://github.com/PHV00/maurauder_api. Para contribuir, crie uma branch para a alteração, rode os testes e abra um pull request. Nenhuma porta serial, log ou credencial deve ser enviada ao repositório.

## Limitações

O modo de simulação e os testes de API não substituem testes em hardware real. O perfil do firmware, o comportamento do USB e as dependências do seu computador podem variar. O projeto não altera o firmware nem pressupõe acesso a API REST nativa do ESP32.
