# Robô de Processamento de Notas Fiscais 2.0

## Descrição

Este robô automatiza o processamento de notas fiscais em PDF, extraindo informações relevantes usando IA (Groq API) e OCR (EasyOCR), organizando os arquivos e armazenando os dados em banco Oracle.

## Funcionalidades

- **Extração de texto**: Suporte a PDFs com texto e imagens (OCR)
- **Processamento com IA**: Extração inteligente de dados usando Groq API
- **Validação de dados**: Verificação de campos obrigatórios e valores
- **Organização automática**: Classificação por filial, data e status
- **Detecção de duplicatas**: Verificação no banco de dados
- **Logs detalhados**: Rastreamento completo do processamento

## Processo do Robô

### 1. Inicialização
- Configura conexões com API Groq e banco Oracle
- Inicializa o OCR (EasyOCR)
- Cria estrutura de logs

### 2. Processamento de PDFs
1. **Busca arquivos**: Localiza todos os PDFs na pasta de processamento
2. **Extração de texto**: 
   - Tenta extrair texto diretamente do PDF
   - Se falhar, usa OCR na primeira página
3. **Identificação da filial**: Busca CNPJ ou nome da filial Rohden
4. **Processamento IA**: Envia texto para Groq API extrair:
   - Fornecedor
   - Data de emissão
   - Data de vencimento
   - Valor da nota fiscal
   - Número da nota fiscal

### 3. Validação e Organização
- **Validação**: Verifica campos obrigatórios e valores zerados
- **Verificação de duplicatas**: Consulta banco Oracle
- **Classificação**:
  - ✅ **Completos**: Movidos para estrutura organizada por ano/mês/filial/data
  - ⚠️ **Incompletos**: Sem filial ou número NF (pasta incompletos)
  - ❌ **Não processados**: Erros de extração ou validação
  - 🔄 **Duplicados**: Já existem no banco

### 4. Armazenamento
- Grava dados no banco Oracle (tabela `TB_NOTASNF_TI`)
- Mantém referência do caminho do arquivo

## Estrutura de Pastas

```
\\192.168.1.250\Dados-G\Tecnologia\NOTAS\
├── base_robo_nf_ti\
│   ├── processar\           # PDFs para processar
│   └── nao processados\
│       ├── duplicado\       # Notas duplicadas
│       └── incompletos\     # Notas sem filial/número
└── [ANO]\
    └── [MES]-[NOME_MES]\
        └── [FILIAL]\
            └── [DATA]\      # Notas processadas com sucesso
```

## Filiais Suportadas

| CNPJ | Código | Nome |
|------|--------|------|
| 75853168000149 | RAM | Salete |
| 75853168000734 | RES | - |
| 05959604000183 | RV | Taio |
| 05959604000264 | RVF | - |
| 01735959000138 | RPP | Pouso Redondo |
| 75853168000491 | RAMF4 | - |

## Instalação

### Pré-requisitos

```bash
pip install -r requirements.txt
```

**Dependências principais:**
- `PyMuPDF` (fitz) - Manipulação de PDFs
- `easyocr` - OCR para imagens
- `cx_Oracle` - Conexão com Oracle
- `requests` - Chamadas para API
- `Pillow` - Processamento de imagens
- `numpy` - Operações numéricas
- `python-dotenv` - Carregamento de variáveis de ambiente

### Configuração

1. **Crie o arquivo `.env`** na raiz do projeto:

```env
# Configurações da API Groq
GROQ_API_KEY=sua_chave_api_groq_aqui
GROQ_URL=https://api.groq.com/openai/v1/chat/completions
GROQ_MODEL=llama-3.1-8b-instant

# Configurações do Banco Oracle
ORACLE_IP=seu_ip_oracle
ORACLE_PORT=1521
ORACLE_SERVICE_NAME=seu_service_name
ORACLE_USER=seu_usuario_oracle
ORACLE_PASSWORD=sua_senha_oracle

# Caminhos de Rede
PASTA_PDF=\\seu_servidor\caminho\para\processar
PASTA_NAO_PROCESSADOS=\\seu_servidor\caminho\para\nao_processados
PASTA_DUPLICADOS=\\seu_servidor\caminho\para\duplicados
PASTA_INCOMPLETOS=\\seu_servidor\caminho\para\incompletos
PASTA_DESTINO_BASE=\\seu_servidor\caminho\base

# Configurações de Log
PASTA_LOGS_REDE=logs
PASTA_LOGS_LOCAL=C:\caminho\local\logs

# Senha para PDFs criptografados
PDF_PASSWORD=sua_senha_pdf
```

2. **Configure o Oracle Client** no sistema

3. **Verifique as permissões** de acesso às pastas de rede

## Uso

### Execução Manual
```bash
python robo2.0.py
```

### Execução Automática
Configure um agendador (Task Scheduler no Windows) para executar periodicamente.

## Logs

O sistema gera logs detalhados em:
- **Rede**: `logs/log_YYYYMMDD_HHMMSS.txt`
- **Local** (fallback): `C:\Robo_nf_ti\Robo2.0\logs\log_YYYYMMDD_HHMMSS.txt`

### Informações registradas:
- Início e fim do processamento
- Detalhes de cada PDF processado
- Erros e exceções
- Estatísticas finais
- Caminhos dos arquivos movidos

## Banco de Dados

### Tabela: `SYSROH.TB_NOTASNF_TI`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| FILIAL_ROHDEN | VARCHAR | Código da filial |
| FORNECEDOR | VARCHAR | Nome do fornecedor |
| NUMERO_NF | VARCHAR | Número da nota fiscal |
| DATA_EMISSAO | DATE | Data de emissão |
| DATA_VENCIMENTO | DATE | Data de vencimento |
| VALOR_NF | VARCHAR | Valor da nota |
| CAMINHO_PDF | VARCHAR | Caminho do arquivo |

## Tratamento de Erros

- **PDFs criptografados**: Tenta senha padrão (7585)
- **Texto ilegível**: Usa OCR automaticamente
- **Rate limit da API**: Retry automático com delay
- **Falhas de rede**: Logs locais como fallback
- **Duplicatas**: Move para pasta específica
- **Dados incompletos**: Categoriza e armazena separadamente

## Monitoramento

### Indicadores de Sucesso:
- ✅ PDFs movidos para estrutura organizada
- ✅ Registros inseridos no banco
- ✅ Logs sem erros críticos

### Indicadores de Atenção:
- ⚠️ Muitos arquivos em "incompletos"
- ⚠️ Erros recorrentes de OCR
- ⚠️ Falhas de conexão com banco/API

## Manutenção

### Limpeza Periódica:
- Arquivar logs antigos
- Verificar espaço em disco
- Monitorar performance da API

### Atualizações:
- Manter dependências atualizadas
- Revisar mapeamentos de fornecedores
- Ajustar prompts da IA conforme necessário

---

## Créditos

**Desenvolvido por: RUDIERI MACHADO**

*Sistema de automação para processamento inteligente de notas fiscais*
